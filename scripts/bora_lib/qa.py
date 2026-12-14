"""Revisão automática do vídeo final: preto, quadro parado, flash nas emendas, volume, sincronia de som e imagem,
queda de áudio no meio da fala e palavras comidas nos cortes."""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

from . import transcricao
from .caminhos import ErroBora, pasta_projeto, rodar
from .cortes import normalizar, recados
from .edl import carregar_mapa
from .midia import sondar
from .projeto import Projeto, carregar, video_final
from .som import medir_lufs
from .thumb import formatar_tempo

LUFS_ALVO = -14.0
LUFS_TOLERANCIA = 1.0
PICO_MAX = -1.0
JANELA_S = 1.5  # meia janela ouvida de cada junção
PERTO_S = 0.6  # palavras tão perto assim do corte têm que aparecer
LARGURA_JUNCAO = 480
QUEDA_DB = -50  # queda de áudio: silêncio abaixo disso...
QUEDA_MIN_S = 0.15  # ...por pelo menos isso, dentro de uma palavra (ou engolindo uma palavra inteira)
QUEDA_FOLGA_S = 0.02
FLASH_FRACAO = 0.25  # flash: o quadro da emenda difere mais que isso dos dois vizinhos (brilho médio)
FLASH_PISO = 16.0  # brilho mínimo usado na conta (em quadro quase preto, 25% de quase nada não é flash)
AVISO_SEM_MODELO = ("Não conferi as palavras nos cortes porque falta o modelo de transcrição '{modelo}'. Para "
                    "conferir, com a autorização da pessoa para baixar o modelo, rode: revisar --projeto \"<nome>\" "
                    "--permitir-download")


PALAVRAS_FRACAS = {normalizar(w) for w in (
    "a o as os e é de da do das dos que um uma em no na nos nas pra pro para com se eu né aí então tipo tá vai ele ela isso "
    "esse essa").split()}


def _distancia(a: str, b: str) -> int:
    ant = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        atual = [i]
        for j, cb in enumerate(b, 1):
            atual.append(min(ant[j] + 1, atual[j - 1] + 1, ant[j - 1] + (ca != cb)))
        ant = atual
    return ant[-1]


# O Whisper escreve a mesma fala ora na forma escrita, ora na falada ("estou" / "tô"), conforme o trecho que ouve.
_FORMAS_FALADAS = [{"estou", "to"}, {"esta", "ta"}, {"estava", "tava"}, {"estavam", "tavam"},
                   {"estamos", "tamos", "tamo"}, {"estao", "tao"}, {"voce", "ce", "oce"}, {"voces", "ces"},
                   {"para", "pra"}]
_MESMA_PALAVRA = {forma: grupo for grupo in _FORMAS_FALADAS for forma in grupo}


def _achou(esperada: str, achadas: list[str]) -> bool:
    """Palavra já normalizada; palavras com 5 letras ou mais aceitam 1 letra de diferença (ruído da transcrição),
    e a forma falada vale pela escrita ("tô" por "estou")."""
    aceitas = _MESMA_PALAVRA.get(esperada, {esperada})
    for f in achadas:
        if f in aceitas or (len(esperada) >= 5 and len(f) >= 4 and _distancia(esperada, f) <= 1):
            return True
    return False


def _detectar_preto_e_parado(mp4: Path, dur: float) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    r = rodar(["ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-i", mp4, "-an",
               "-vf", "blackdetect=d=0.5:pix_th=0.10,freezedetect=n=-60dB:d=3", "-f", "null", "-"], checar=False)
    texto = r.stderr or ""
    pretos = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)", texto)]
    inicios = [float(x) for x in re.findall(r"freeze_start:\s*([\d.]+)", texto)]
    fins = [float(x) for x in re.findall(r"freeze_end:\s*([\d.]+)", texto)]
    paradas = [(a, fins[k] if k < len(fins) else max(dur, a)) for k, a in enumerate(inicios)]
    return pretos, paradas


def _duracoes_fluxos(mp4: Path) -> tuple[float, float]:
    """(duração do vídeo, duração do áudio) pelos pacotes de cada fluxo."""
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "json", mp4], checar=False)
    try:
        fluxos = json.loads(r.stdout)["streams"]
    except (ValueError, KeyError):
        raise ErroBora(f"Não consegui ler o vídeo '{Path(mp4).name}'.") from None
    d = {}
    for f in fluxos:
        try:
            d.setdefault(f["codec_type"], float(f["duration"]))
        except (KeyError, ValueError):
            pass
    if "video" not in d or "audio" not in d:
        raise ErroBora("O vídeo final precisa ter imagem e som, e não achei um dos dois.")
    return d["video"], d["audio"]


def _silencios(mp4: Path, dur: float) -> list[tuple[float, float]]:
    """Trechos do som do vídeo abaixo de QUEDA_DB por QUEDA_MIN_S ou mais (silencedetect)."""
    r = rodar(["ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-i", mp4, "-vn",
               "-af", f"silencedetect=n={QUEDA_DB}dB:d={QUEDA_MIN_S}", "-f", "null", "-"], checar=False)
    texto = r.stderr or ""
    inicios = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", texto)]
    fins = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", texto)]
    return [(max(0.0, a), fins[k] if k < len(fins) else max(dur, a)) for k, a in enumerate(inicios)]


def _checar_quedas(p: Projeto, mp4: Path, dur: float, problemas: list[str]) -> None:
    """Queda de áudio: silêncio (QUEDA_DB, QUEDA_MIN_S) dentro de uma palavra do vídeo cortado, ou que engole uma
    palavra inteira. Pausa entre palavras não conta (I7)."""
    arq = p.caminho("trabalho/palavras-saida.json")
    if not arq.exists():
        return
    palavras = json.loads(arq.read_text(encoding="utf-8"))
    f = QUEDA_FOLGA_S
    for a, b in _silencios(mp4, dur):
        for w in palavras:
            dentro = a >= w["ini"] - f and b <= w["fim"] + f
            engole = w["fim"] - w["ini"] >= QUEDA_MIN_S and a <= w["ini"] + f and b >= w["fim"] - f
            if dentro or engole:
                problemas.append(f"queda de áudio perto de {formatar_tempo(a)} (o som some em \"{w['palavra']}\"): "
                                 "ouça esse trecho.")
                break


def _brilhos(mp4: Path, n0: int, fps: float, k: int = 3) -> list[float]:
    """Brilho médio (luma de 0 a 255) dos quadros n0, n0+1, ... n0+k-1 do vídeo."""
    import numpy as np

    w, h = 64, 36
    r = rodar(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-ss", f"{max(0.0, (n0 - 0.25) / fps):.4f}",
               "-i", mp4, "-frames:v", str(k), "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
              checar=False, binario=True)
    dados = np.frombuffer(r.stdout or b"", dtype=np.uint8)
    n = len(dados) // (w * h)
    return [float(q.mean()) for q in dados[: n * w * h].reshape(n, w * h)] if n else []


def _checar_flash(mp4: Path, juncoes: list[float], fps: float, avisos: list[str]) -> None:
    """Flash: o quadro da emenda tem o brilho médio mais de 25% diferente do anterior E do seguinte (I7)."""
    for k, t in enumerate(juncoes, 1):
        n = round(t * fps)
        if n < 1:
            continue
        y = _brilhos(mp4, n - 1, fps)
        if len(y) < 3:
            continue
        antes, meio, depois = y
        if (abs(meio - antes) > FLASH_FRACAO * max(antes, FLASH_PISO)
                and abs(meio - depois) > FLASH_FRACAO * max(depois, FLASH_PISO)):
            avisos.append(f"flash na emenda de {formatar_tempo(t)}: um quadro bem mais claro ou mais escuro que os "
                          f"vizinhos. Olhe a folha j{k:03d}.jpg.")


def _folha_juncao(mp4: Path, t: float, fps: float, dur: float, saida: Path) -> None:
    ultimo = max(0.0, dur - 1 / fps)
    tempos = [min(max(0.0, x), ultimo) for x in (t - 2 / fps, t, t + 2 / fps)]
    cmd: list = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostdin"]
    for x in tempos:
        cmd += ["-ss", f"{x:.4f}", "-i", mp4]
    cadeia = "".join(f"[{k}:v]scale={LARGURA_JUNCAO}:-2[v{k}];" for k in range(3)) + "[v0][v1][v2]hstack=inputs=3"
    cmd += ["-filter_complex", cadeia, "-frames:v", "1", "-q:v", "3", saida]
    rodar(cmd)


def _janela_wav(mp4: Path, ini: float, dur: float, saida: Path) -> Path:
    rodar(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostdin", "-ss", f"{ini:.3f}", "-t", f"{dur:.3f}",
           "-i", mp4, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", saida])
    return saida


def modelo_da_revisao(p: Projeto) -> str:
    """O modelo do 'transcrever' deste projeto se ele está no disco; senão, o que estiver no disco; senão, o do
    projeto (ou o small), que só abre com --permitir-download (I5)."""
    gravado = getattr(p, "modelo_transcricao", "") or ""
    for nome in ([gravado] if gravado else []) + ["small", "medium"]:
        if transcricao.modelo_no_disco(nome):
            return nome
    return gravado or "small"


def _checar_palavras(p: Projeto, mp4: Path, juncoes: list[float], dur: float, problemas: list[str], avisos: list[str],
                     permitir_download: bool = False) -> None:
    arq = p.caminho("trabalho/palavras-saida.json")
    if not arq.exists():
        avisos.append("Não conferi as palavras nos cortes porque ainda não existe a transcrição do vídeo cortado.")
        return
    saida_pal = json.loads(arq.read_text(encoding="utf-8"))
    nome_modelo = modelo_da_revisao(p)
    try:
        modelo = transcricao.carregar_modelo(nome_modelo, permitir_download)
    except ErroBora:
        avisos.append(AVISO_SEM_MODELO.format(modelo=nome_modelo))
        return
    tmp = p.caminho("trabalho/qa-tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    ja_dito: set[tuple[str, float]] = set()
    sumidas: list[tuple[dict, str]] = []
    try:
        for k, t in enumerate(juncoes, 1):
            print(f"junção {k} de {len(juncoes)}…", file=sys.stderr, flush=True)
            esperadas = []
            for w in saida_pal:
                n = normalizar(w["palavra"])
                if (w["fim"] > t - PERTO_S and w["ini"] < t + PERTO_S and len(n) >= 3 and n not in PALAVRAS_FRACAS
                        and (n, w["ini"]) not in ja_dito):
                    esperadas.append((w, n))
            if not esperadas:
                continue
            ini = max(0.0, t - JANELA_S)
            fim = min(dur, t + JANELA_S)
            wav = _janela_wav(mp4, ini, fim - ini, tmp / "janela.wav")
            achadas = transcricao.transcrever_fonte(wav, tmp / "janela.json", modelo_carregado=modelo)
            shutil.rmtree(tmp / "pedacos-janela", ignore_errors=True)
            achadas_n = [n for n in (normalizar(w["palavra"]) for w in achadas) if n]
            for w, n in esperadas:
                if not _achou(n, achadas_n):
                    ja_dito.add((n, w["ini"]))
                    sumidas.append((w, n))
        # 2ª escuta, o vídeo inteiro de uma vez: a janela curta erra palavra que está lá, e é aqui que aparece o
        # "vou fazer de novo" que a transcrição do bruto engoliu
        print("ouvindo o vídeo final inteiro…", file=sys.stderr, flush=True)
        tudo = transcricao.transcrever_fonte(_janela_wav(mp4, 0.0, dur, tmp / "tudo.wav"), tmp / "tudo.json", modelo_carregado=modelo)
        for w, n in sumidas:
            perto = [normalizar(x["palavra"]) for x in tudo if abs(x["ini"] - w["ini"]) < 2.5]
            if not _achou(n, [x for x in perto if x]):
                problemas.append(f"palavra comida perto de {formatar_tempo(w['ini'])} (\"{w['palavra']}\"): ouça esse corte.")
        for rec in recados(tudo):
            problemas.append(f"sobrou recado de gravação perto de {formatar_tempo(rec['ini'])} (\"{rec['texto']}\"): ponha na leitura e corte de novo.")
        (p.caminho("revisao")).mkdir(parents=True, exist_ok=True)
        p.caminho("revisao/texto-final.txt").write_text(
            "\n".join(f"[{formatar_tempo(f['ini'])}] {f['texto']}" for f in transcricao.frases([dict(x, fonte="") for x in tudo])) + "\n",
            encoding="utf-8")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _escrever_relatorio(arq: Path, r: dict, folhas_j: list[Path]) -> None:
    linhas = ["# Revisão do vídeo", ""]
    n = len(r["problemas"])
    linhas += ["Tudo certo." if n == 0 else (f"{n} problema" + ("s" if n > 1 else "") + " para olhar."), ""]
    linhas += ["## Problemas", ""] + ([f"- {x}" for x in r["problemas"]] or ["- Nenhum."]) + [""]
    linhas += ["## Avisos", ""] + ([f"- {x}" for x in r["avisos"]] or ["- Nenhum."]) + [""]
    linhas += ["## Som e sincronia", "",
               f"- Volume: {r['lufs']:.1f} LUFS (o alvo é {LUFS_ALVO:g})",
               f"- Pico: {r['pico']:.1f} dBTP (o limite é {PICO_MAX:g})",
               f"- Diferença entre som e imagem: {r['dif_av_s'] * 1000:+.0f} ms", ""]
    linhas += ["## Quadros em cada corte", ""]
    if folhas_j:
        linhas += [f"- {formatar_tempo(t)}: {f}" for t, f in zip(r["tempos_juncoes"], folhas_j)]
    else:
        linhas += ["- Este vídeo não tem cortes."]
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def revisar(p: Projeto, mp4: Path, *, checar_juncoes: bool = True, permitir_download: bool = False) -> dict:
    mp4 = Path(mp4)
    if not mp4.exists():
        raise ErroBora(f"Não encontrei o vídeo final: {mp4}")
    problemas: list[str] = []
    avisos: list[str] = []
    info = sondar(mp4)
    fps = info.fps or 30.0

    print("Procurando quadros pretos e parados…", file=sys.stderr, flush=True)
    pretos, paradas = _detectar_preto_e_parado(mp4, info.dur)
    for a, b in pretos:
        problemas.append(f"trecho preto de {formatar_tempo(a)} até {formatar_tempo(b)} ({b - a:.1f} s).")
    for a, b in paradas:
        avisos.append(f"imagem parada de {formatar_tempo(a)} até {formatar_tempo(b)}; se a pessoa não está falando aí, vale conferir.")

    print("Medindo o volume…", file=sys.stderr, flush=True)
    lufs, pico = medir_lufs(mp4)
    if abs(lufs - LUFS_ALVO) > LUFS_TOLERANCIA:
        problemas.append(f"volume em {lufs:.1f} LUFS, fora do ideal ({LUFS_ALVO:g} com 1 de folga).")
    if pico > PICO_MAX:
        problemas.append(f"volume com pico em {pico:.1f} dBTP, acima do limite de {PICO_MAX:g} (pode estourar).")

    dv, da = _duracoes_fluxos(mp4)
    dif = da - dv
    if abs(dif) > 1 / fps + 1e-3:
        problemas.append(f"o som e a imagem têm tamanhos diferentes ({dif * 1000:+.0f} ms, mais que um quadro).")

    print("Procurando queda de áudio…", file=sys.stderr, flush=True)
    _checar_quedas(p, mp4, da, problemas)

    juncoes: list[float] = []
    try:
        juncoes = [t for t in carregar_mapa(p).juncoes() if 0 < t < dv]
    except ErroBora:
        avisos.append("Não achei a lista de cortes do projeto; conferi só a imagem e o som.")
    folhas_j: list[Path] = []
    pasta_j = p.caminho("revisao/juncoes")
    if juncoes:
        shutil.rmtree(pasta_j, ignore_errors=True)
        pasta_j.mkdir(parents=True)
        for k, t in enumerate(juncoes, 1):
            f = pasta_j / f"j{k:03d}.jpg"
            _folha_juncao(mp4, t, fps, dv, f)
            folhas_j.append(f)
        print("Procurando flash nas emendas…", file=sys.stderr, flush=True)
        _checar_flash(mp4, juncoes, fps, avisos)
        if checar_juncoes:
            _checar_palavras(p, mp4, juncoes, dv, problemas, avisos, permitir_download)

    r = {"problemas": problemas, "avisos": avisos, "ok": not problemas, "lufs": lufs, "pico": pico, "dif_av_s": dif,
         "tempos_juncoes": juncoes, "folhas_juncoes": [str(f) for f in folhas_j]}
    rel = p.caminho("revisao/relatorio.md")
    _escrever_relatorio(rel, r, folhas_j)
    r["relatorio"] = str(rel)
    return r


def _cmd_revisar(args):
    p = carregar(pasta_projeto(args.projeto))
    mp4 = video_final(p)  # recusa o MP4 feito antes do último 'cortar' (I3)
    r = revisar(p, mp4, checar_juncoes=not args.sem_juncoes, permitir_download=args.permitir_download)
    if args.json:
        # sem a lista de folhas (uma por emenda: vídeo longo tem centenas e gastaria o limite da pessoa);
        # a folha da emenda n é <pasta_juncoes>/j<n com 3 dígitos>.jpg, na ordem de tempos_juncoes
        curto = {k: v for k, v in r.items() if k != "folhas_juncoes"}
        curto["tempos_juncoes"] = [round(t, 3) for t in r["tempos_juncoes"]]
        curto["pasta_juncoes"] = str(p.caminho("revisao/juncoes"))
        return curto
    n = len(r["problemas"])
    topo = ("Tudo certo." if n == 0 else
            f"{n} {'problema' if n == 1 else 'problemas'} — veja revisao/relatorio.md\n" + "\n".join(f"  - {x}" for x in r["problemas"]))
    av = f"\n{len(r['avisos'])} aviso(s); veja no relatório." if r["avisos"] else ""
    return f"{topo}{av}\nVolume {r['lufs']:.1f} LUFS. Relatório completo: {r['relatorio']}"


def registrar(sub) -> None:
    c = sub.add_parser("revisar", help="confere o vídeo final: preto, parado, flash, volume, queda de som e palavras comidas nos cortes")
    c.add_argument("--projeto", required=True)
    c.add_argument("--sem-juncoes", action="store_true", help="não reouvir cada corte (mais rápido, não pega palavra comida)")
    c.add_argument("--permitir-download", action="store_true",
                   help="permite baixar o modelo de transcrição, se ele faltar (só com a autorização da pessoa)")
    c.set_defaults(funcao=_cmd_revisar)
