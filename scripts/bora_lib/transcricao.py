"""Áudio de trabalho e transcrição local em português (faster-whisper, só no processador).

Os ajustes do Whisper seguem as ideias descritas nas notas sobre kajisho5/ffmpeg-skill (MIT):
prompt inicial com as muletas ("éé", "hum") para o Whisper não "limpar" a fala, e sem usar o
texto anterior como contexto (evita repetição em loop). Nenhum código foi copiado.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import sys
import uuid
import wave
import zlib
from pathlib import Path
from typing import TYPE_CHECKING

from . import midia, sincronia
from .caminhos import ErroBora, bora_home, escrever_texto, pasta_projeto
from .projeto import Projeto, carregar
from .thumb import ler_tempo

if TYPE_CHECKING:  # numpy e faster-whisper só são carregados quando precisa (o conferir roda sem eles)
    import numpy as np

WhisperModel = None  # carregado na primeira transcrição (_classe_modelo); no teste é trocado por um modelo falso

PROMPT_BASE = "Ééé, hã, hum, né, tipo, então. "
_SOBREPOSICAO_S = 3.0
_ESTICADA_S = 1.2  # palavra mais longa que isso costuma esconder fala repetida que o modelo pulou
_PALAVRA_S = 0.8
_TAMANHO_MODELO = {"small": "460 MB", "medium": "1,5 GB"}


def preparar_audio(p: Projeto) -> dict[str, Path]:
    """Por fonte: trabalho/audio-<id>.wav (48 kHz estéreo, linha do tempo do vídeo) e fala-<id>.wav (16 kHz mono)."""
    saida: dict[str, Path] = {}
    for f in p.fontes:
        audio = p.caminho(f"trabalho/audio-{f.id}.wav")
        if f.audio_externo:
            ext = f.audio_externo
            if not ext.get("offset_s") and not ext.get("deriva") and p.etapas.get("sincronia") != "feito":
                raise ErroBora("Este projeto tem áudio gravado à parte, mas ele ainda não foi sincronizado com o vídeo. "
                               "Rode o comando 'sincronizar' primeiro.")
            # o externo começa no começo dele; a sincronia mediu o atraso com o mesmo corte (sincronia.sincronizar)
            ext_wav = midia.extrair_wav(Path(ext["arquivo"]), p.caminho(f"trabalho/externo-{f.id}.wav"), sr=48000, canais=2)
            sincronia.alinhar(ext_wav, audio, ext.get("offset_s", 0.0), ext.get("deriva", 0.0), f.info["dur"])
            ext_wav.unlink(missing_ok=True)
        else:
            # começa no 1º quadro do vídeo (I2); projeto antigo sem ini_video: o extrair_wav mede
            midia.extrair_wav(Path(f.arquivo), audio, sr=48000, canais=2, faixa=f.faixa_audio,
                              inicio_s=f.info.get("ini_video"))
        fala = midia.extrair_wav(audio, p.caminho(f"trabalho/fala-{f.id}.wav"), sr=16000, canais=1, inicio_s=0.0)
        saida[f"audio-{f.id}"] = audio
        saida[f"fala-{f.id}"] = fala
    return saida


def _ler_wav(caminho: Path) -> tuple[np.ndarray, int]:
    import numpy as np

    with wave.open(str(caminho), "rb") as r:
        d = np.frombuffer(r.readframes(r.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
        if r.getnchannels() > 1:
            d = d.reshape(-1, r.getnchannels()).mean(axis=1)
        return d, r.getframerate()


def _classe_modelo():
    global WhisperModel
    if WhisperModel is None:
        try:
            from faster_whisper import WhisperModel as classe
        except ImportError as e:
            py = bora_home() / "venv" / "Scripts" / "python.exe"
            raise ErroBora("Falta a parte que transcreve a fala. Rode o comando 'preparar-ambiente' e use sempre "
                           f"o Python do ambiente da skill: {py} (detalhe: {e})") from None
        WhisperModel = classe
    return WhisperModel


def modelo_no_disco(modelo: str) -> bool:
    """O modelo já foi baixado (pasta do cache do Hugging Face em <pasta bora>/modelos)?"""
    return (bora_home() / "modelos" / f"models--Systran--faster-whisper-{modelo}").exists()


def ambiente_hf() -> None:
    """Cache do Hugging Face dentro da pasta bora e sem telemetria. Vale antes de importar o faster-whisper (o
    huggingface_hub lê isso quando é importado). O modelo continua em <pasta bora>/modelos (download_root)."""
    os.environ["HF_HOME"] = str(bora_home() / "modelos" / "hf-cache")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


def _carregar_modelo(modelo: str, permitir_download: bool):
    ambiente_hf()
    raiz = bora_home() / "modelos"
    if not modelo_no_disco(modelo) and not permitir_download:
        tam = _TAMANHO_MODELO.get(modelo, "algumas centenas de MB")
        raise ErroBora(
            f"Preciso baixar o modelo de transcrição '{modelo}' (cerca de {tam}) uma única vez. "
            "Com a sua permissão eu baixo: rode de novo com --permitir-download."
        )
    raiz.mkdir(parents=True, exist_ok=True)
    classe = _classe_modelo()
    try:
        return classe(modelo, device="cpu", compute_type="int8", download_root=str(raiz),
                      local_files_only=not permitir_download)
    except ErroBora:
        raise
    except Exception as e:
        if permitir_download:
            raise ErroBora(f"Não consegui carregar o modelo de transcrição '{modelo}': {e}") from None
        tam = _TAMANHO_MODELO.get(modelo, "algumas centenas de MB")
        raise ErroBora(f"O modelo de transcrição '{modelo}' está incompleto ou faltando (cerca de {tam}). "
                       "Com a sua permissão eu baixo: rode de novo com --permitir-download.") from None


def carregar_modelo(modelo: str = "small", permitir_download: bool = False):
    """Abre o modelo uma vez só (ErroBora com instrução se faltar e não houver permissão para baixar)."""
    return _carregar_modelo(modelo, permitir_download)


def _palavras_do_trecho(modelo, audio: np.ndarray, nomes: list[str], deslocar: float) -> list[dict]:
    segmentos, _ = modelo.transcribe(
        audio, language="pt", word_timestamps=True, vad_filter=True, condition_on_previous_text=False,
        initial_prompt=PROMPT_BASE + ", ".join(nomes),
    )
    out = []
    for seg in segmentos:
        for w in seg.words or []:
            txt = w.word.strip()
            if txt:
                out.append({"palavra": txt, "ini": round(w.start + deslocar, 3), "fim": round(w.end + deslocar, 3),
                            "prob": round(float(w.probability), 3)})
    return out


def _salvar(caminho: Path, dados) -> None:
    escrever_texto(caminho, json.dumps(dados, ensure_ascii=False) + "\n")  # de uma vez (o PC pode desligar no meio)


def _ler_salvo(caminho: Path):
    """O JSON salvo, ou None se não existe ou não dá pra ler (gravado pela metade): aí o trecho é feito de novo."""
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def buracos_com_voz(palavras: list[dict], fala_wav: Path, *, limiar_db: float = -35.0,
                    min_s: float = 0.4) -> list[tuple[float, float]]:
    """Trechos com energia acima do limiar e sem nenhuma palavra transcrita."""
    import numpy as np

    x, sr = _ler_wav(Path(fala_wav))
    passo = max(1, int(sr * 0.05))
    n = len(x) // passo
    if n == 0:
        return []
    quadros = x[: n * passo].reshape(n, passo)
    db = 20 * np.log10(np.sqrt((quadros ** 2).mean(axis=1)) + 1e-9)
    ativo = db > min(limiar_db, max(-50.0, float(np.percentile(db, 95)) - 20))  # microfone baixo: o limiar desce junto com a voz
    for w in palavras:
        a = max(0, int(w["ini"] / 0.05))
        b = min(n, int(math.ceil(w["fim"] / 0.05)))
        ativo[a:b] = False
    saida, ini = [], None
    for i in range(n + 1):
        on = i < n and ativo[i]
        if on and ini is None:
            ini = i
        elif not on and ini is not None:
            if (i - ini) * 0.05 >= min_s:
                saida.append((round(ini * 0.05, 3), round(i * 0.05, 3)))
            ini = None
    return saida


def _encolher_esticadas(palavras: list[dict]) -> tuple[list[dict], dict[int, float]]:
    """Palavras com as esticadas encolhidas, e {posição: fim de antes}. O que sobrar com voz vira buraco e é ouvido de novo."""
    saida, antes = [], {}
    for k, w in enumerate(palavras):
        if w["fim"] - w["ini"] > _ESTICADA_S:
            antes[k] = w["fim"]
            w = dict(w, fim=round(w["ini"] + _PALAVRA_S, 3))
        saida.append(w)
    return saida, antes


def _desfazer_esticadas(palavras: list[dict], antes: dict[int, float], extras: list[dict]) -> list[dict]:
    """Só fica encolhida a palavra que escondia fala de verdade. Devolve os extras que valem."""
    vale = list(extras)
    for k, fim in antes.items():
        w = palavras[k]
        achadas = [x for x in vale if w["fim"] <= x["ini"] < fim]
        so_ela = [x for x in achadas if x["palavra"].strip(" ,.?!").lower() == w["palavra"].strip(" ,.?!").lower()]
        if len(achadas) <= 1 and len(so_ela) == len(achadas):
            vale = [x for x in vale if x not in achadas]
            w["fim"] = fim
    return vale


def _tirar_silencio_de_dentro(palavras: list[dict], fala_wav: Path, *, longa_s: float = 0.9, vao_s: float = 0.3) -> list[dict]:
    """O modelo às vezes estica a palavra por cima de um silêncio e a pausa passa despercebida no corte. Palavra longa
    com silêncio dentro fica só com o pedaço de som mais comprido."""
    longas = [k for k, w in enumerate(palavras) if w["fim"] - w["ini"] > longa_s]
    if not longas:
        return palavras
    from .cortes import PASSO_ENERGIA_S as h, energia_da_fala
    en = energia_da_fala(fala_wav)
    saida = list(palavras)
    for k in longas:
        w, sons = palavras[k], []
        for i in range(round(w["ini"] / h), min(len(en.db), round(w["fim"] / h))):
            if en.quieto(i):
                continue
            if sons and (i - sons[-1][1]) * h < vao_s:
                sons[-1][1] = i + 1
            else:
                sons.append([i, i + 1])
        if not sons:
            continue
        a, b = max(sons, key=lambda s: s[1] - s[0])
        ini, fim = max(w["ini"], a * h - .03), min(w["fim"], b * h + .03)
        if (w["fim"] - w["ini"]) - (fim - ini) >= vao_s and fim - ini >= .08:
            saida[k] = dict(w, ini=round(ini, 3), fim=round(fim, 3))
    return saida


def _juntar_buracos(buracos: list[tuple[float, float]], dur: float, folga: float = 0.5) -> list[tuple[float, float]]:
    jun: list[list[float]] = []
    for a, b in buracos:
        a, b = max(0.0, a - folga), min(dur, b + folga)
        if jun and a <= jun[-1][1]:
            jun[-1][1] = max(jun[-1][1], b)
        else:
            jun.append([a, b])
    return [(a, b) for a, b in jun]


def _assinatura(arq: Path) -> str:
    """Tamanho e CRC32 do arquivo de fala: muda se o áudio mudou (outro atraso na sincronia, outra faixa)."""
    crc = 0
    with open(arq, "rb") as f:
        while bloco := f.read(1 << 20):
            crc = zlib.crc32(bloco, crc)
    return f"{Path(arq).stat().st_size}-{crc:08x}"


def _validar_pedacos(pasta: Path, meta: dict) -> None:
    """Os pedaços salvos só valem para o mesmo modelo, os mesmos nomes, o mesmo tamanho de pedaço e o mesmo áudio
    (pedacos-*/meta.json). Se algo mudou, ou se não dá pra saber, apaga e começa de novo (I6)."""
    arq = pasta / "meta.json"
    if pasta.exists():
        try:
            antigo = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            antigo = None
        if antigo == meta:
            return
        shutil.rmtree(pasta)
    _salvar(arq, meta)


def transcrever_fonte(fala_wav: Path, saida_json: Path, *, modelo: str = "small", nomes: list[str] | None = None,
                      pedaco_s: int = 300, permitir_download: bool = False, modelo_carregado=None) -> list[dict]:
    """Palavras {"palavra","ini","fim","prob"} em segundos da fonte, em pedaços que podem ser retomados.

    modelo_carregado: modelo já aberto (de carregar_modelo) para quem transcreve muitos trechos curtos em fila."""
    nomes = nomes or []
    fala_wav, saida_json = Path(fala_wav), Path(saida_json)
    x, sr = _ler_wav(fala_wav)
    dur = len(x) / sr
    total = max(1, math.ceil(dur / pedaco_s))
    pasta = saida_json.parent / f"pedacos-{fala_wav.stem}"
    _validar_pedacos(pasta, {"versao": 1, "modelo": modelo, "nomes": nomes, "pedaco_s": pedaco_s,
                             "audio": _assinatura(fala_wav)})
    mod = modelo_carregado
    palavras: list[dict] = []
    for i in range(total):
        arq = pasta / f"{i:03d}.json"
        salvas = _ler_salvo(arq)
        if isinstance(salvas, list):
            palavras += salvas
        else:
            if mod is None:
                mod = _carregar_modelo(modelo, permitir_download)
            ini = i * pedaco_s
            ultimo = i == total - 1
            fim_nominal = ini + pedaco_s
            # vai 3 s além do fim do pedaço pra não cortar a palavra da emenda; a palavra é do pedaço onde começa
            trecho = x[int(ini * sr): int(min(dur, fim_nominal + _SOBREPOSICAO_S) * sr)]
            novas = [w for w in _palavras_do_trecho(mod, trecho, nomes, ini) if ultimo or w["ini"] < fim_nominal]
            if i > 0 and palavras:  # fragmento da palavra da emenda que o pedaço anterior já pegou inteira
                ant = palavras[-1]
                novas = [w for w in novas if not (w["ini"] < ini + 0.5 and w["ini"] < ant["fim"] and w["fim"] > ant["ini"])]
            _salvar(arq, novas)
            palavras += novas
        print(f"pedaço {i + 1} de {total}…", file=sys.stderr, flush=True)
    palavras.sort(key=lambda w: w["ini"])

    palavras, antes = _encolher_esticadas(palavras)
    arq_b = pasta / "buracos-3.json"
    extras = _ler_salvo(arq_b)
    if not isinstance(extras, list):
        extras = []
        buracos = _juntar_buracos(buracos_com_voz(palavras, fala_wav), dur)
        for k, (a, b) in enumerate(buracos, 1):
            print(f"trecho com voz sem texto {k} de {len(buracos)}…", file=sys.stderr, flush=True)
            if mod is None:
                mod = _carregar_modelo(modelo, permitir_download)
            for w in _palavras_do_trecho(mod, x[int(a * sr): int(b * sr)], nomes, a):
                if a <= w["ini"] <= b and not any(w["ini"] < o["fim"] and w["fim"] > o["ini"] for o in palavras):
                    extras.append(w)
        _salvar(arq_b, extras)
    extras = _desfazer_esticadas(palavras, antes, extras)
    palavras = sorted(palavras + extras, key=lambda w: w["ini"])
    palavras = _tirar_silencio_de_dentro(palavras, fala_wav)
    _salvar(saida_json, palavras)
    return palavras


def medir_ritmo(palavras: list[dict]) -> dict:
    """Pausas entre palavras seguidas (menores que 2 s) e velocidade da fala."""
    import numpy as np

    if len(palavras) < 3:
        raise ErroBora("Não encontrei fala suficiente no arquivo para medir o ritmo.")
    ordem = sorted(palavras, key=lambda w: w["ini"])
    pausas = [max(0.0, b["ini"] - a["fim"]) for a, b in zip(ordem, ordem[1:])]
    pausas = [g for g in pausas if g < 2.0]
    if not pausas:
        raise ErroBora("Não encontrei fala contínua no arquivo para medir o ritmo.")
    p90 = float(np.percentile(pausas, 90))
    span = max(ordem[-1]["fim"] - ordem[0]["ini"], 1e-6)
    return {"pausa_mediana_s": round(float(np.median(pausas)), 3), "pausa_p90_s": round(p90, 3),
            "palavras_por_min": round(len(ordem) / span * 60, 1),
            "ritmo_sugerido": "enxuto" if p90 <= 0.30 else "medio" if p90 <= 0.45 else "respirado"}


# ---------------- texto: a transcrição em frases, pra ler sem abrir o JSON ----------------

PAUSA_FRASE_S = 0.6  # pausa maior que isso entre duas palavras começa outra frase
PALAVRAS_POR_FRASE_MAX = 30
_FIM_DE_FRASE = re.compile(r"[.!?…][\"'”»)\]]*$")


def frases(palavras: list[dict], *, quebrar_por_fonte: bool = True) -> list[dict]:
    """Junta as palavras (já em ordem) em frases {"fonte","ini","fim","texto"}. Quebra em pontuação de fim de frase,
    em pausa maior que PAUSA_FRASE_S, a cada PALAVRAS_POR_FRASE_MAX palavras e (se pedir) na troca de arquivo."""
    saida: list[dict] = []
    atual: list[dict] = []

    def fechar() -> None:
        if atual:
            saida.append({"fonte": atual[0].get("fonte", ""), "ini": atual[0]["ini"], "fim": atual[-1]["fim"],
                          "texto": " ".join(w["palavra"] for w in atual)})
            atual.clear()

    for w in palavras:
        if atual:
            ant = atual[-1]
            if ((quebrar_por_fonte and w.get("fonte") != ant.get("fonte")) or w["ini"] - ant["fim"] > PAUSA_FRASE_S
                    or _FIM_DE_FRASE.search(ant["palavra"]) or len(atual) >= PALAVRAS_POR_FRASE_MAX):
                fechar()
        atual.append(w)
    fechar()
    return saida


def tempo_curto(t: float, casas: int = 1) -> str:
    """M:SS.s (ou M:SS.ss com casas=2): 65.34 -> "1:05.3"."""
    escala = 10 ** casas
    n = round(max(0.0, t) * escala)
    minutos, resto = divmod(n, 60 * escala)
    seg, frac = divmod(resto, escala)
    return f"{minutos}:{seg:02d}.{frac:0{casas}d}"


def texto(p: Projeto, *, saida_final: bool = False, de: float | None = None, ate: float | None = None,
          por_palavra: bool = False) -> dict:
    """Frases (ou palavras) da transcrição com o tempo. Original: tempos de cada arquivo, separados por arquivo.
    saida_final: tempos do vídeo cortado (palavras-saida.json, depois do 'cortar')."""
    arq = p.caminho("trabalho/palavras-saida.json" if saida_final else "trabalho/palavras.json")
    if not arq.exists():
        if saida_final:
            raise ErroBora("Ainda não tem o vídeo cortado. Rode antes o comando 'cortar'.")
        raise ErroBora("Ainda não tem transcrição neste projeto. Rode o comando 'transcrever' primeiro.")
    palavras = json.loads(arq.read_text(encoding="utf-8"))
    if saida_final:
        palavras.sort(key=lambda w: w["ini"])
    else:
        ordem = {f.id: k for k, f in enumerate(p.fontes)}
        palavras.sort(key=lambda w: (ordem.get(w.get("fonte", ""), len(ordem)), w.get("fonte", ""), w["ini"]))
    de_s = -1.0 if de is None else de
    ate_s = float("inf") if ate is None else ate
    if por_palavra:
        itens = [w for w in palavras if de_s <= w["ini"] < ate_s]
    else:
        itens = [f for f in frases(palavras, quebrar_por_fonte=not saida_final) if f["ini"] < ate_s and f["fim"] > de_s]

    nomes = {f.id: Path(f.arquivo).name for f in p.fontes}
    linhas: list[str] = []
    fonte_atual = None
    if saida_final:
        linhas.append("Vídeo cortado (tempos do vídeo cortado):")
    for it in itens:
        if not saida_final and it.get("fonte", "") != fonte_atual:
            fonte_atual = it.get("fonte", "")
            linhas.append(f"Arquivo {fonte_atual} ({nomes.get(fonte_atual, '?')}), tempos do arquivo original:")
        if por_palavra:
            linhas.append(f"[{tempo_curto(it['ini'], 2)} | {it['ini']:.2f} s] {it['palavra']}")
        else:
            linhas.append(f"[{tempo_curto(it['ini'])}] {it['texto']}")
    if not itens:
        linhas.append("Nada nesse trecho.")
    chave = "palavras" if por_palavra else "frases"
    campos = ("fonte", "ini", "fim", "palavra") if por_palavra else ("fonte", "ini", "fim", "texto")
    return {"linha_do_tempo": "cortado" if saida_final else "original",
            chave: [{k: it.get(k, "") for k in campos} for it in itens], "linhas": linhas}


def _cmd_transcrever(args):
    p = carregar(pasta_projeto(args.projeto))
    nomes = [n.strip() for n in (args.nomes or "").split(",") if n.strip()]
    prep = preparar_audio(p)
    todas: list[dict] = []
    for f in p.fontes:
        print(f"Transcrevendo {f.id}…", file=sys.stderr, flush=True)
        pal = transcrever_fonte(prep[f"fala-{f.id}"], p.caminho(f"trabalho/palavras-{f.id}.json"), modelo=args.modelo,
                                nomes=nomes, permitir_download=args.permitir_download)
        todas += [dict(w, fonte=f.id) for w in pal]
    ordem = {f.id: i for i, f in enumerate(p.fontes)}
    todas.sort(key=lambda w: (ordem[w["fonte"]], w["ini"]))
    _salvar(p.caminho("trabalho/palavras.json"), todas)
    p.modelo_transcricao = args.modelo
    p.marcar("transcricao")
    if args.json:
        return {"palavras": len(todas), "arquivo": str(p.caminho("trabalho/palavras.json"))}
    return f"Pronto: {len(todas)} palavras transcritas, salvas em {p.caminho('trabalho/palavras.json')}."


def _cmd_ritmo(args):
    arq = Path(args.arquivo)
    if not arq.exists():
        raise ErroBora(f"Não encontrei o arquivo: {arq}")
    tmp = bora_home() / "tmp" / f"ritmo-{uuid.uuid4().hex[:8]}"
    try:
        wav = midia.extrair_wav(arq, tmp / "fala.wav", sr=16000, canais=1)
        pal = transcrever_fonte(wav, tmp / "palavras.json", permitir_download=args.permitir_download)
        r = medir_ritmo(pal)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if args.json:
        return r
    nome = {"enxuto": "enxuto (cortes bem apertados)", "medio": "médio", "respirado": "respirado (com pausas)"}[r["ritmo_sugerido"]]
    return (f"Pausa típica: {r['pausa_mediana_s']:g} s (90% das pausas ficam abaixo de {r['pausa_p90_s']:g} s).\n"
            f"Velocidade da fala: {r['palavras_por_min']:g} palavras por minuto.\nRitmo sugerido: {nome}.")


def _cmd_texto(args):
    r = texto(carregar(pasta_projeto(args.projeto)), saida_final=args.saida_final,
              de=ler_tempo(args.de) if args.de else None, ate=ler_tempo(args.ate) if args.ate else None,
              por_palavra=args.palavras)
    if args.json:
        return {k: v for k, v in r.items() if k != "linhas"}
    return "\n".join(r["linhas"])


def registrar(sub) -> None:
    p = sub.add_parser("transcrever", help="transcreve a fala do projeto, palavra por palavra (pode demorar)")
    p.add_argument("--projeto", required=True)
    p.add_argument("--modelo", choices=["small", "medium"], default="small")
    p.add_argument("--nomes", help="nomes e termos que aparecem na fala, separados por vírgula")
    p.add_argument("--permitir-download", action="store_true", help="permite baixar o modelo na primeira vez")
    p.set_defaults(funcao=_cmd_transcrever)
    p = sub.add_parser("ritmo", help="mede o ritmo de fala de um vídeo de referência")
    p.add_argument("--arquivo", required=True)
    p.add_argument("--permitir-download", action="store_true")
    p.set_defaults(funcao=_cmd_ritmo)
    p = sub.add_parser("texto", help="mostra a transcrição em frases curtas, com o tempo de cada uma")
    p.add_argument("--projeto", required=True)
    p.add_argument("--saida-final", action="store_true", help="tempos do vídeo cortado (depois do 'cortar')")
    p.add_argument("--de", help="só a partir deste tempo, como 1:20 ou 80")
    p.add_argument("--ate", help="só até este tempo, como 2:05 ou 125")
    p.add_argument("--palavras", action="store_true", help="uma palavra por linha, com o tempo exato em segundos")
    p.set_defaults(funcao=_cmd_texto)
