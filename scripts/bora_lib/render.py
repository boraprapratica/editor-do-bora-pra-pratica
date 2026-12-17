"""Renderização: um passo só do ffmpeg que junta tudo o que foi decidido antes (cortes, cor, zoom, legenda e som).

Filtro (fica em trabalho/filtro.txt; na prévia, filtro-previa.txt, como o progresso e o registro), um ramo por bloco. Bloco = trechos seguidos da mesma fonte, em ordem
crescente de quadro; com a lista do comando 'cortar' é um bloco por fonte. Se a lista voltar a uma fonte já usada,
o novo bloco abre o arquivo de novo como outra entrada (o select só anda pra frente).

    [k:v:0] fps=<fps guardado>        TODA fonte (R3/R3b): o quadro n passa a ser o do tempo n/fps. Em VFR e em
                                      arquivo "CFR" com quadros perdidos (que o sondar não pega), repete o quadro
                                      anterior no buraco; em CFR de verdade não muda nada
            tpad=stop_mode=clone      rede de segurança: até 0,1 s de cópia do último quadro no fim, usada só se a
                                      lista pedir quadro além do fim do vídeo. A duração do sondar já é a do vídeo
                                      (R8), então normalmente nada disso entra; diferença maior aparece na revisão
            select='between(n,a,b)+…' os quadros exatos da lista de cortes (q_fim é exclusivo: b = q_fim - 1). A soma
                                      vai em árvore, no máximo TERMOS_POR_NIVEL por nível de parênteses: o ffmpeg 9
                                      recusa expressão com mais de ~100 níveis (101 between() em fila já falham)
            setpts=N/FRAME_RATE/TB    tempos colados, sem buraco
            fps=<fps da 1ª fonte>     só se a fonte tiver outro fps: o concat recebe tudo no mesmo ritmo
            scale+pad                 sempre (não faz nada quando o tamanho já é o de saída): cabe no tamanho de
                                      saída, com barra preta se a proporção for diferente. O concat exige o mesmo
                                      tamanho, e o vídeo de celular girado chega aqui já desvirado pelo ffmpeg
            zscale (só SDR bt601 ou     converte de verdade para bt709 de faixa normal antes de marcar bt709 (R20.7);
              de faixa cheia)         vem antes do pad, para as barras ficarem no preto certo
            setsar=1                  pixel quadrado em todas as entradas do concat
            CADEIA_HDR | format=yuv420p   HDR (HLG/PQ) vira SDR bt709; os dois terminam em yuv420p
    concat=n=<blocos>:v=1:a=0 → zoompan (se tiver) → subtitles (se tiver) → [prévia: trim, setpts, scale 540p]
    → format=yuv420p → setparams bt709 → [vout]

A marcação bt709 vai no filtro (setparams) além das opções -colorspace/-color_primaries/-color_trc: no ffmpeg 9 o
codificador usa a cor marcada nos quadros, e o zoompan cria quadros sem marcação (medido: sem o setparams, a saída
ficava com transfer/primaries "unknown").

O tamanho e o fps de saída são os da 1ª fonte do projeto (tamanho_saida), os mesmos da legenda e do zoom.
A redução de tamanho vem antes da cadeia HDR de propósito: medido com 2 s de 4K HLG 10 bits, reduzir antes leva
1,6 s e reduzir depois leva 4,0 s, com diferença média de 1/255 por pixel na imagem final.
A legenda usa fontsdir = trabalho/fontes, com cópia só dos arquivos da fonte do estilo (R6). Apontar para a pasta de
fontes inteira do Windows fazia o libass carregar ~900 arquivos (636 MB) na memória. Sem arquivo achado, sem fontsdir
(o libass do ffmpeg do gyan acha as fontes do sistema pelo DirectWrite).

O som entra pronto, como outra entrada (mix.wav no final, voz.wav na prévia), sem -shortest: o tamanho já bate
com o vídeo, e se não bater a diferença tem que aparecer na revisão.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from .caminhos import ErroBora, escapar_caminho_filtro, escrever_texto, pasta_projeto, slug
from .edl import Segmento, carregar_mapa, carregar_segmentos
from .midia import TERMOS_POR_NIVEL, args_script_filtro, soma_em_arvore, tamanho_saida  # noqa: F401
from .projeto import Projeto, carregar
from . import estilo
from .estilo import FONTES_CONHECIDAS, arquivos_da_fonte, pastas_de_fontes  # noqa: F401
from .som import ARGS_AAC, creditos_musica, texto_checagem
from .zoom import filtro_zoompan

# HDR do celular (HLG/PQ) pra SDR. Só o tonemap deixa a pele saturada e amarela (reprovado em 17/12): depois dele,
# menos 22% de saturação e um puxão leve do vermelho pro azul, a cor que ele aprovou no iPhone.
CADEIA_HDR = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
              "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,eq=saturation=0.78,colorbalance=rm=-0.03:bm=0.03,"
              "format=yuv420p")
TAG_BT709 = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"
PREVIA_S = 60
PREVIA_ALTURA = 540
MB = 1024 * 1024
BITS_POR_PIXEL = 0.12  # CRF 18: ~15 Mbit/s em 1080p60 (cena com movimento); fala parada fica bem abaixo
BITS_POR_PIXEL_PREVIA = 0.06  # CRF 26 em 540p
MARGEM_DISCO = 1.5
AUDIO_BPS = 192_000
FOLGA_DISCO = 200 * MB
INTERVALO_PROGRESSO_S = 1.0
FIM_PROGRESSO_BYTES = 4096  # só o fim do progresso.txt é lido a cada segundo
LINHA_MAX = 300  # linhas maiores do registro são cortadas na mensagem de erro
REPETE_FIM_S = 0.1  # quanto do último quadro pode ser repetido se a lista de cortes passar do fim do vídeo
SEM_MUSICA = "Este vídeo não tem música, então não precisa pôr créditos de música na descrição."


def blocos(segmentos: list[Segmento]) -> list[tuple[str, list[Segmento]]]:
    """Agrupa trechos seguidos da mesma fonte que andam pra frente. Cada bloco vira uma entrada do ffmpeg."""
    saida: list[tuple[str, list[Segmento]]] = []
    for s in segmentos:
        if s.q_fim <= s.q_ini:
            continue
        if saida and saida[-1][0] == s.fonte and s.q_ini >= saida[-1][1][-1].q_fim:
            saida[-1][1].append(s)
        else:
            saida.append((s.fonte, [s]))
    return saida


def _fontes_do_ass(ass: Path) -> list[str]:
    nomes = []
    for linha in Path(ass).read_text(encoding="utf-8", errors="replace").splitlines():
        if linha.startswith("Style:"):
            partes = linha[len("Style:"):].split(",")
            if len(partes) > 1 and partes[1].strip() and partes[1].strip() not in nomes:
                nomes.append(partes[1].strip())
    return nomes


def preparar_fontes(ass: Path, destino: Path) -> Path | None:
    """Copia para 'destino' só os arquivos das fontes usadas na legenda. Devolve a pasta, ou None se não achou nenhum."""
    destino = Path(destino)
    if destino.is_dir():
        for antigo in destino.iterdir():
            if antigo.is_file():
                antigo.unlink()
    arquivos = [a for nome in _fontes_do_ass(ass) for a in estilo.arquivos_da_fonte(nome)]
    if not arquivos:
        return None
    destino.mkdir(parents=True, exist_ok=True)
    for a in arquivos:
        shutil.copyfile(a, destino / a.name)
    return destino


def _tamanho_previa(w: int, h: int) -> tuple[int, int]:
    if w >= h:
        return round(PREVIA_ALTURA * w / h / 2) * 2, PREVIA_ALTURA
    return PREVIA_ALTURA, round(PREVIA_ALTURA * h / w / 2) * 2


MATRIZES_601 = {"bt470bg", "smpte170m", "bt601"}
FAIXAS_CHEIAS = {"pc", "jpeg", "full"}


def conversao_sdr(info: dict) -> list[str]:
    """Fonte SDR em bt601 ou em faixa cheia (0-255) vira bt709 de faixa normal (16-235) de verdade, com zscale,
    antes de ser marcada bt709 (R20.7). Só marcar mudava as cores (medido: azul 32,96,192 virava 24,95,196) e
    deixava a saída marcada como faixa cheia. Fonte sem marcação fica como está (tratada como bt709)."""
    if info.get("hdr"):
        return []
    m601 = info.get("espaco_cor", "") in MATRIZES_601
    cheia = info.get("faixa_cor", "") in FAIXAS_CHEIAS
    if not (m601 or cheia):
        return []
    return [f"zscale=min={'470bg' if m601 else '709'}:rin={'full' if cheia else 'limited'}:m=709:r=limited",
            "format=yuv420p"]


def cadeia_quadro(info: dict, saida_wh: tuple[int, int]) -> list[str]:
    """Tamanho e cor de um quadro da fonte como no vídeo final (escala, cor bt709, barras e HDR para o normal).
    Usada na montagem e na thumb, que tira o quadro puro da fonte. A conversão de cor SDR vem antes das barras (o
    preto do pad fica no preto certo)."""
    w, h = saida_wh
    return [f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2", *conversao_sdr(info),
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2", "setsar=1", CADEIA_HDR if info["hdr"] else "format=yuv420p"]


def _ramo(k: int, info: dict, segs: list[Segmento], alvo: Fraction, saida_wh: tuple[int, int]) -> str:
    passos = [f"fps={info['fps_num']}/{info['fps_den']}",
              f"tpad=stop_mode=clone:stop={math.ceil(REPETE_FIM_S * info['fps_num'] / info['fps_den'])}"]
    termos = soma_em_arvore([f"between(n,{s.q_ini},{s.q_fim - 1})" for s in segs])
    passos += [f"select='{termos}'", "setpts=N/FRAME_RATE/TB"]
    if Fraction(info["fps_num"], info["fps_den"]) != alvo:
        passos.append(f"fps={alvo.numerator}/{alvo.denominator}")
    passos += cadeia_quadro(info, saida_wh)
    return f"[{k}:v:0]{','.join(passos)}[b{k}]"


def montar_filtro(p: Projeto, segmentos: list[Segmento], *, zoom: str | None, ass: Path | None,
                  saida_wh: tuple[int, int], previa: bool, fontsdir: Path | None = None,
                  cenas: list[tuple[int, int, int]] | None = None, destaques: list[dict] | None = None,
                  cor_destaque: str = "white", focos: list[dict] | None = None, primeira_foco: int = 0,
                  textos: Path | None = None) -> str:
    """O filtro completo (texto do arquivo de script). As entradas de vídeo são os blocos, na ordem de blocos().

    cenas: (entrada, quadro inicial, quadro final) de cada cena animada, que cobre o vídeo nesse trecho.
    fontsdir: pasta só com as fontes da legenda (preparar_fontes); None deixa sem fontsdir.
    textos: ASS dos textos grandes (destaque --texto), por cima da legenda, com a mesma fonte dela.
    """
    if not p.fontes:
        raise ErroBora("Este projeto não tem nenhum vídeo.")
    fontes = {f.id: f for f in p.fontes}
    grupos = blocos(segmentos)
    if not grupos:
        raise ErroBora("A lista de cortes ficou vazia. Rode o comando 'cortar' de novo.")
    primeira = p.fontes[0].info
    alvo = Fraction(primeira["fps_num"], primeira["fps_den"])
    linhas = []
    for k, (fid, segs) in enumerate(grupos):
        if fid not in fontes:
            raise ErroBora(f"A lista de cortes fala de um arquivo ('{fid}') que não está no projeto. Rode o comando 'cortar' de novo.")
        linhas.append(_ramo(k, fontes[fid].info, segs, alvo, saida_wh))
    n = len(grupos)
    linhas.append("".join(f"[b{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=0[junto]")
    fim = []
    if zoom:
        fim.append(zoom)
    atual = "junto"
    if destaques:  # o recorte sai do vídeo antes do zoom; o fundo desfocado e o quadro vão por cima do vídeo com zoom
        from .destaque import filtros as filtros_destaque
        extra, final, precisa = filtros_destaque(destaques, "junto", "zbase", *saida_wh, cor=cor_destaque)
        linhas.append(f"[junto]split={1 + len(precisa)}[zin]" + "".join(f"[{r}]" for r in precisa))
        linhas.append(f"[zin]{','.join(fim) or 'null'}[zbase]")
        linhas += extra
        fim, atual = [], final
    if focos:  # a linha que a pessoa está lendo, grande, com o resto desfocado
        from .focos import filtros as filtros_focos
        if fim:
            linhas.append(f"[{atual}]{','.join(fim)}[fbase]")
            fim, atual = [], "fbase"
        extra, atual = filtros_focos(focos, primeira_foco, atual, *saida_wh, f"{alvo.numerator}/{alvo.denominator}", cor_destaque)
        linhas += extra
    if cenas:  # depois do zoom e antes da legenda
        linhas.append(f"[{atual}]{','.join(fim) or 'null'}[m0]")
        fim, atual = [], f"m{len(cenas)}"
        for i, (entrada, q_ini, q_fim) in enumerate(cenas):
            t0 = Fraction(q_ini) / alvo
            linhas.append(f"[{entrada}:v:0]format=yuv420p,setpts=PTS-STARTPTS+{t0.numerator}/{t0.denominator}/TB[c{i}]")
            linhas.append(f"[m{i}][c{i}]overlay=eof_action=pass:enable='between(n,{q_ini},{q_fim - 1})'[m{i + 1}]")
    for arq_ass in (ass, textos):
        if arq_ass is None:
            continue
        leg = f"subtitles={escapar_caminho_filtro(arq_ass)}"
        if fontsdir is not None:
            leg += f":fontsdir={escapar_caminho_filtro(fontsdir)}"
        fim.append(leg)
    if previa:
        pw, ph = _tamanho_previa(*saida_wh)
        fim += [f"trim=0:{PREVIA_S}", "setpts=PTS-STARTPTS", f"scale={pw}:{ph}"]
    fim += ["format=yuv420p", TAG_BT709]
    linhas.append(f"[{atual}]{','.join(fim)}[vout]")
    return ";\n".join(linhas) + "\n"


# ---------------- progresso, disco e execução ----------------

def porcentagem(progresso: Path, total_s: float) -> int | None:
    """Quanto já foi feito (0 a 99), lendo o arquivo do -progress do ffmpeg. None se ainda não tem número."""
    try:
        with open(progresso, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - FIM_PROGRESSO_BYTES))
            texto = f.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    achados = re.findall(r"out_time_us=(\d+)", texto)
    if not achados or total_s <= 0:
        return None
    feito = int(achados[-1]) / 1_000_000
    return max(0, min(99, int(feito / total_s * 100)))


def espaco_livre(pasta: Path) -> int:
    return shutil.disk_usage(pasta).free


def estimar_bytes(w: int, h: int, fps: float, dur_s: float, *, previa: bool = False) -> int:
    """Tamanho provável do MP4, com margem: bits por pixel por quadro × pixels × fps, mais o áudio, × 1,5."""
    bpp = BITS_POR_PIXEL_PREVIA if previa else BITS_POR_PIXEL
    return int((w * h * fps * bpp + AUDIO_BPS) * dur_s * MARGEM_DISCO / 8)


def _checar_espaco(pasta: Path, estimativa: int) -> None:
    precisa = estimativa + FOLGA_DISCO
    livre = espaco_livre(pasta)
    if livre < precisa:
        raise ErroBora(
            f"Falta espaço no disco para salvar o vídeo: preciso de uns {precisa // MB} MB livres em {pasta} "
            f"e só tem {livre // MB} MB. Apague arquivos que você não usa mais (ou esvazie a lixeira) e rode de novo.")


def _executar(cmd: list, *, progresso: Path, log: Path, total_s: float) -> None:
    """Roda o ffmpeg mostrando "x% feito" no stderr. Tudo o que o ffmpeg escreve vai para o log."""
    Path(progresso).unlink(missing_ok=True)
    env = dict(os.environ, PYTHONUTF8="1")
    with open(log, "wb") as f_log:
        try:
            proc = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=f_log, env=env)
        except FileNotFoundError:
            raise ErroBora("Não encontrei o programa 'ffmpeg'. Confira se ele está instalado.") from None
        ultimo = -1
        try:
            while True:
                try:
                    proc.wait(timeout=INTERVALO_PROGRESSO_S)
                    break
                except subprocess.TimeoutExpired:
                    pass
                pct = porcentagem(progresso, total_s)
                if pct is not None and pct > ultimo:
                    ultimo = pct
                    print(f"{pct}% feito", file=sys.stderr, flush=True)
        except BaseException:
            proc.kill()
            proc.wait()
            raise
    if proc.returncode != 0:
        linhas = Path(log).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-15:]
        if any("No space left on device" in linha for linha in linhas):
            raise ErroBora("O disco encheu enquanto o vídeo era montado. Apague arquivos que você não usa mais "
                           "(ou esvazie a lixeira) e rode de novo.")
        fim = "\n".join(linha if len(linha) <= LINHA_MAX else linha[:LINHA_MAX] + "…" for linha in linhas)
        raise ErroBora(f"Deu erro ao montar o vídeo. O registro completo está em {log}\nFim do registro:\n{fim}")
    print("100% feito", file=sys.stderr, flush=True)


def _filtro_zoom(p: Projeto, w: int, h: int, info: dict, textos: list[dict] = (), rosto: dict | None = None) -> str:
    """Refaz o zoompan do plano salvo, com o tamanho e o fps DAQUI (não os valores guardados no zoom.json).
    textos: os textos grandes (com o lado), que ganham o zoom sob o texto; rosto: a trilha do rosto (rosto.ler)."""
    arq = p.caminho("trabalho/zoom.json")
    dados = json.loads(arq.read_text(encoding="utf-8"))
    if dados.get("tela"):
        from .tela import filtro as filtro_tela
        return filtro_tela(dados["tela"], w, h, info["fps_num"], info["fps_den"])
    from .rosto import pontos
    return filtro_zoompan(dados.get("plano", []), w, h, info["fps_num"], info["fps_den"],
                          pontos(rosto) if rosto is not None else None, textos)


def textos_do_video(p: Projeto, destaques: list[dict], cenas: list[tuple[float, float]], w: int, h: int,
                    info: dict) -> tuple[list[dict], Path | None, dict | None]:
    """Os textos grandes que valem (fora das cenas), o ASS deles (trabalho/textos.ass, ou None) e a trilha do rosto."""
    from . import destaque, rosto
    try:
        formato = json.loads(p.caminho("trabalho/zoom.json").read_text(encoding="utf-8")).get("formato", "rosto")
    except (OSError, ValueError):
        formato = "rosto"
    r = rosto.ler(p) if formato != "tela" else None
    ts = [d for d in destaque.textos(destaques) if not any(d["entra"] < b and d["ate"] > a for a, b in cenas)]
    arq = p.caminho("trabalho/textos.ass")
    if not ts:
        arq.unlink(missing_ok=True)
        return [], None, r
    ts = destaque.lados(ts, r)
    try:
        est = estilo.carregar(p.canal)
        cor = est.legenda.cor_destaque
    except (ErroBora, AttributeError):
        cor = "#FFD400"
    nomes = _fontes_do_ass(p.caminho("trabalho/legenda.ass"))
    plano = json.loads(p.caminho("trabalho/zoom.json").read_text(encoding="utf-8")).get("plano", [])
    destaque.ass_textos(ts, w, h, info["fps_num"] / info["fps_den"], nomes[0] if nomes else "Arial", cor, arq, r, plano)
    return (ts if formato != "tela" else []), arq, r


# planos que a montagem exige: (arquivo, o que é, comando que faz). Todos depois do último 'cortar' (I3).
PLANOS_EXIGIDOS = (("trabalho/legenda.ass", "a legenda", "legendar"), ("trabalho/zoom.json", "o plano de zoom", "zoom"))


def _amostras_wav(arq: Path) -> tuple[int, int]:
    import wave
    try:
        with wave.open(str(arq), "rb") as w:
            return w.getnframes(), w.getframerate()
    except (wave.Error, EOFError):
        return -1, 48000


def _segundos_ass(t: str) -> float:
    h, m, s = t.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def legenda_sem_os_textos(ass: Path, janelas: list[tuple[float, float]], saida: Path) -> Path:
    """Enquanto um texto grande (destaque --texto) está na tela, a legenda some: os dois juntos repetem a mesma fala
    e brigam pelo olho. Sem texto grande, devolve a legenda como está."""
    if not janelas or not ass.exists():
        return ass
    linhas = []
    for l in ass.read_text(encoding="utf-8-sig").splitlines():
        if l.startswith("Dialogue:"):
            campos = l.split(",", 3)
            a, b = _segundos_ass(campos[1]), _segundos_ass(campos[2])
            if any(a < fim and b > ini for ini, fim in janelas):
                continue
        linhas.append(l)
    escrever_texto(saida, "\n".join(linhas) + "\n")
    return saida


def conferir_planos(p: Projeto, *, previa: bool) -> Path:
    """Para antes de montar se falta um plano, se um plano é de antes do último 'cortar' ou se o som não tem o
    tamanho do vídeo cortado (diferença de mais de 1 quadro). Devolve o áudio a usar (voz.wav ou mix.wav)."""
    edl = p.caminho("trabalho/edl.json")
    if not edl.exists():
        raise ErroBora("Ainda não cortei o vídeo neste projeto. Rode o comando 'cortar' primeiro.")
    t_edl = edl.stat().st_mtime
    if previa:
        audio = p.caminho("trabalho/voz.wav")
        if not audio.exists():
            raise ErroBora("Ainda não tem a voz cortada. Rode antes o comando: cortar --projeto \"<nome>\".")
        exigidos = PLANOS_EXIGIDOS
    else:
        audio = p.caminho("trabalho/mix.wav")
        if not audio.exists():
            raise ErroBora("Ainda não tem o som final. Rode antes o comando: som --projeto \"<nome>\".")
        exigidos = PLANOS_EXIGIDOS + (("trabalho/mix.wav", "o som final", "som"),)
    for rel, nome, cmd in exigidos:
        arq = p.caminho(rel)
        if not arq.exists():
            raise ErroBora(f"Ainda não tem {nome}. Rode antes o comando: {cmd} --projeto \"<nome>\".")
        if arq.stat().st_mtime < t_edl:
            raise ErroBora(f"{nome[0].upper()}{nome[1:]} é de antes do último 'cortar' (os cortes mudaram). "
                           f"Rode de novo o comando: {cmd} --projeto \"<nome>\".")
    mapa = carregar_mapa(p)
    info = p.fontes[0].info
    n, sr = _amostras_wav(audio)
    quadro = sr * info["fps_den"] / info["fps_num"]
    if abs(n - mapa.duracao() * sr) > quadro:
        cmd = "cortar" if previa else "som"
        raise ErroBora(f"O som ({'a voz cortada' if previa else 'mix.wav'}) não tem o tamanho do vídeo cortado. "
                       f"Rode de novo o comando: {cmd} --projeto \"<nome>\".")
    return audio


def renderizar(p: Projeto, *, previa: bool = False) -> Path:
    """Prévia (primeiro minuto em 540p, com a voz) ou vídeo final (com o som pronto). Devolve o MP4."""
    if not p.fontes:
        raise ErroBora("Este projeto não tem nenhum vídeo.")
    segs = carregar_segmentos(p)
    audio = conferir_planos(p, previa=previa)
    info = p.fontes[0].info
    w, h = tamanho_saida(info)
    trab = p.caminho("trabalho")
    trab.mkdir(parents=True, exist_ok=True)
    ass = p.caminho("trabalho/legenda.ass")
    fontes_leg = preparar_fontes(ass, trab / "fontes")
    from .cenas import aprovadas
    lista_cenas = aprovadas(p)
    primeira = len(blocos(segs)) + 1  # as cenas entram depois dos vídeos e do som
    from .destaque import ler as ler_destaques
    dur_total = carregar_mapa(p).duracao()
    destaques = [d for d in ler_destaques(p) if d["ate"] <= dur_total + 0.05]
    ass = legenda_sem_os_textos(ass, [(d["de"], d["ate"]) for d in destaques if d.get("texto")], trab / f"legenda-com-textos{'-previa' if previa else ''}.ass")
    janelas_cenas = [(c["q_ini"] * info["fps_den"] / info["fps_num"], c["q_fim"] * info["fps_den"] / info["fps_num"]) for c in lista_cenas]
    textos, arq_textos, rosto = textos_do_video(p, destaques, janelas_cenas, w, h, info)
    try:
        cor = "0x" + estilo.carregar(p.canal).legenda.cor_destaque.lstrip("#")
    except (ErroBora, AttributeError):
        cor = "white"
    arq_focos = p.caminho("trabalho/focos.json")
    focos = [f for f in (json.loads(arq_focos.read_text(encoding="utf-8")) if arq_focos.exists() else [])
             if f["ate"] <= dur_total + 0.05 and p.caminho(f"trabalho/focos/{f.get('arquivo', '-')}").exists()]
    filtro = montar_filtro(p, segs, zoom=_filtro_zoom(p, w, h, info, textos, rosto), ass=ass, textos=arq_textos, saida_wh=(w, h), previa=previa, fontsdir=fontes_leg,
                           cenas=[(primeira + i, c["q_ini"], c["q_fim"]) for i, c in enumerate(lista_cenas)],
                           destaques=destaques, cor_destaque=cor, focos=focos, primeira_foco=primeira + len(lista_cenas))
    sufixo = "-previa" if previa else ""  # prévia e vídeo final com arquivos de trabalho próprios (R20.10)
    arq_filtro = trab / f"filtro{sufixo}.txt"
    arq_progresso = trab / f"progresso{sufixo}.txt"
    arq_log = trab / f"render{sufixo}.log"
    arq_filtro.write_text(filtro, encoding="utf-8")

    dur = carregar_mapa(p).duracao()
    if previa:
        dur = min(dur, PREVIA_S)
        saida = p.caminho("revisao/previa.mp4")
        preset, crf = "veryfast", "26"
    else:
        saida = p.caminho(f"entrega/{slug(p.nome)}.mp4")
        preset, crf = "medium", "18"
    saida.parent.mkdir(parents=True, exist_ok=True)
    fps = info["fps_num"] / info["fps_den"]
    _checar_espaco(saida.parent, estimar_bytes(*(_tamanho_previa(w, h) if previa else (w, h)), fps, dur, previa=previa))

    fontes = {f.id: f for f in p.fontes}
    grupos = blocos(segs)
    parcial = saida.with_name(saida.stem + ".parcial.mp4")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-nostats", "-progress", arq_progresso]
    for fid, _ in grupos:
        cmd += ["-i", fontes[fid].arquivo]
    if previa:
        cmd += ["-t", str(PREVIA_S)]
    cmd += ["-i", audio]
    from .cenas import imagem_da_cena
    for c in lista_cenas:
        cmd += ["-i", imagem_da_cena(c["pasta"])]
    for f in focos:
        cmd += ["-loop", "1", "-t", f"{f['ate'] - f['de']:.3f}", "-i", p.caminho(f"trabalho/focos/{f['arquivo']}")]
    cmd += [*args_script_filtro(arq_filtro), "-map", "[vout]", "-map", f"{len(grupos)}:a:0",
            "-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p",
            "-r", f"{info['fps_num']}/{info['fps_den']}",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            *ARGS_AAC, "-movflags", "+faststart", parcial]
    etapa = "previa" if previa else "final"
    p.marcar(etapa, "em andamento")
    print("Montando a prévia..." if previa else "Montando o vídeo final...", file=sys.stderr, flush=True)
    try:
        _executar(cmd, progresso=arq_progresso, log=arq_log, total_s=dur)
        try:
            os.replace(parcial, saida)
        except PermissionError:
            raise ErroBora(f"Não consegui salvar {saida.name}: o arquivo está aberto em outro programa. "
                           "Feche o vídeo no player e rode de novo.") from None
    except BaseException:
        parcial.unlink(missing_ok=True)
        p.marcar(etapa, "erro")
        raise
    if not previa:
        texto = creditos_musica(p) if musica_misturada(p) else SEM_MUSICA
        p.caminho("entrega/creditos.txt").write_text(texto + "\n", encoding="utf-8")
    p.marcar(etapa)
    return saida


def musica_misturada(p: Projeto) -> bool:
    """Crédito de música só se o estilo usa música E o 'som' misturou mesmo um arquivo (trabalho/som.json)."""
    try:
        if not estilo.carregar(p.canal).musica:
            return False
        return bool(json.loads(p.caminho("trabalho/som.json").read_text(encoding="utf-8")).get("musica"))
    except (ErroBora, OSError, ValueError, AttributeError):
        return False


# ---------------- linha de comando ----------------

def _cmd_previa(args):
    arq = renderizar(carregar(pasta_projeto(args.projeto)), previa=True)
    r = {"arquivo": str(arq), "texto": f"Prévia pronta (o primeiro minuto, em 540p): {arq}"}
    return r if args.json else r["texto"]


def _cmd_finalizar(args):
    p = carregar(pasta_projeto(args.projeto))
    arq = renderizar(p)
    cred = p.caminho("entrega/creditos.txt")
    r = {"arquivo": str(arq), "creditos": str(cred),
         "texto": f"Vídeo pronto: {arq}\nO texto de créditos para a descrição está em: {cred}{texto_checagem(arq)}"}
    return r if args.json else r["texto"]


def registrar(sub) -> None:
    c = sub.add_parser("previa", help="faz o primeiro minuto do vídeo em 540p, rapidinho, para conferir")
    c.add_argument("--projeto", required=True)
    c.set_defaults(funcao=_cmd_previa)
    c = sub.add_parser("finalizar", help="faz o vídeo final com cortes, cor, zoom, legenda e som")
    c.add_argument("--projeto", required=True)
    c.set_defaults(funcao=_cmd_finalizar)
