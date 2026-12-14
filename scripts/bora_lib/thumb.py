"""Folhas de quadros para escolher a thumb e exportação do quadro escolhido (1280x720, JPG)."""
from __future__ import annotations

import math
import shutil
import sys
from pathlib import Path

from .caminhos import ErroBora, pasta_projeto, rodar
from .midia import sondar
from .projeto import carregar, video_final

FONTE_ARIAL = Path("C:/Windows/Fonts/arial.ttf")
COLUNAS, LINHAS = 5, 4
POR_FOLHA = COLUNAS * LINHAS
LARGURA_QUADRO = 384


def formatar_tempo(t: float) -> str:
    """M:SS (minutos sem zero à esquerda), arredondando para baixo."""
    s = int(max(0.0, t))
    return f"{s // 60}:{s % 60:02d}"


def rotulo_tempo(t: float) -> str:
    """M:SS.s, o tempo exato de um quadro da folha (com décimo): 24.1 -> "0:24.1". ler_tempo() devolve o mesmo t."""
    d = int(round(max(0.0, t) * 10))
    return f"{d // 600}:{d % 600 // 10:02d}.{d % 10}"


def tempos_folha(dur: float, n: int) -> list[float]:
    """Os n tempos da folha, espalhados pelo vídeo e já no décimo de segundo (o rótulo é o tempo exato do quadro:
    escolher pelo rótulo e mandar no --tempo tira o mesmo quadro)."""
    ultimo = math.floor(max(0.0, dur - 0.05) * 10) / 10
    return [min(math.floor((i + 0.5) * dur / n * 10) / 10, ultimo) for i in range(n)]


def ler_tempo(texto: str) -> float:
    """'4:37.5', '277.5' ou '0:04:37.5' em segundos."""
    try:
        partes = [float(x) for x in str(texto).strip().replace(",", ".").split(":")]
        if not 1 <= len(partes) <= 3 or any(x < 0 for x in partes):
            raise ValueError
    except ValueError:
        raise ErroBora(f"Não entendi o tempo '{texto}'. Escreva assim: 4:37.5 (minutos:segundos) ou 277.5 (só segundos).") from None
    total = 0.0
    for x in partes:
        total = total * 60 + x
    return total


def _duracao(mp4: Path) -> float:
    return sondar(mp4).dur


def folhas(mp4: Path, pasta: Path, n: int = 40) -> list[Path]:
    """Folhas 5x4 (20 quadros cada) com o tempo M:SS em cada quadro. Sem a fonte Arial, sai sem os tempos."""
    mp4, pasta = Path(mp4), Path(pasta)
    if n < 1:
        raise ErroBora("Preciso de pelo menos 1 quadro para a folha.")
    dur = _duracao(mp4)
    pasta.mkdir(parents=True, exist_ok=True)
    tmp = pasta / "_quadros"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    com_texto = FONTE_ARIAL.exists()
    if not com_texto:
        print("Aviso: não achei a fonte Arial do Windows; as folhas saem sem o tempo escrito.", file=sys.stderr, flush=True)
    try:
        for i, t in enumerate(tempos_folha(dur, n)):
            vf = f"scale={LARGURA_QUADRO}:-2"
            if com_texto:
                rotulo = rotulo_tempo(t).replace(":", "\\:")
                vf += (f",drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='{rotulo}':fontsize=22:fontcolor=white:"
                       "box=1:boxcolor=black@0.6:boxborderw=4:x=6:y=h-th-6")
            rodar(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostdin", "-ss", f"{t:.3f}", "-i", mp4,
                   "-frames:v", "1", "-vf", vf, "-q:v", "2", tmp / f"q{i:04d}.jpg"])
        saidas = []
        for k in range(math.ceil(n / POR_FOLHA)):
            saida = pasta / f"folha-{k + 1:02d}.jpg"
            rodar(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostdin", "-start_number", k * POR_FOLHA,
                   "-framerate", "1", "-i", tmp / "q%04d.jpg", "-frames:v", "1",
                   "-vf", f"tile={COLUNAS}x{LINHAS}:padding=4:color=black", "-q:v", "3", saida])
            saidas.append(saida)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return saidas


def exportar_quadro(mp4: Path, tempo_s: float, saida: Path) -> Path:
    """O quadro do tempo pedido em 1280x720 (barra preta se a proporção for outra), JPG de boa qualidade."""
    mp4, saida = Path(mp4), Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    dur = _duracao(mp4)
    t = min(max(0.0, tempo_s), max(0.0, dur - 0.05))
    rodar(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostdin", "-ss", f"{t:.3f}", "-i", mp4, "-frames:v", "1",
           "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
           "-q:v", "2", saida])
    if not saida.exists():
        raise ErroBora(f"Não consegui tirar o quadro do tempo {formatar_tempo(tempo_s)}. Confira se o tempo está dentro do vídeo.")
    return saida


ESCALA_THUMB = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2"


def exportar_do_projeto(p, tempo_s: float, saida: Path) -> Path:
    """O quadro puro (sem legenda) do tempo pedido do vídeo final: tirado do arquivo original, pelo mesmo caminho dos
    cortes, da cor e do zoom do vídeo final. Sem o arquivo original (pendrive desligado, por exemplo) para com
    ErroBora: tirar do MP4 final traria a legenda queimada, e a thumb é o quadro puro."""
    import json

    from .edl import carregar_mapa
    from .midia import tamanho_saida
    from .render import TAG_BT709, cadeia_quadro
    from .zoom import recorte_zoom, zoom_em

    saida = Path(saida)
    mapa = carregar_mapa(p)
    fid, q = mapa.para_fonte(min(max(0.0, tempo_s), mapa.duracao()))
    fonte = next((f for f in p.fontes if f.id == fid), None)
    if fonte is None:
        raise ErroBora(f"A lista de cortes fala de um arquivo ('{fid}') que não está no projeto. "
                       "Rode o comando 'cortar' de novo.")
    if not Path(fonte.arquivo).exists():
        raise ErroBora(f"Não achei o vídeo original em {fonte.arquivo}. A thumb é o quadro puro, tirado dele sem a "
                       "legenda. Conecte de novo o pendrive ou HD, ou coloque o arquivo de volta nesse mesmo lugar e "
                       "com o mesmo nome, e rode de novo.")
    info = fonte.info
    w, h = tamanho_saida(p.fontes[0].info)
    plano = []
    arq_zoom = p.caminho("trabalho/zoom.json")
    if arq_zoom.exists():
        plano = json.loads(arq_zoom.read_text(encoding="utf-8")).get("plano", [])
    filtros = cadeia_quadro(info, (w, h)) + recorte_zoom(zoom_em(plano, tempo_s), w, h) + [TAG_BT709, ESCALA_THUMB]
    t_fonte = max(0.0, (q - 0.25) * info["fps_den"] / info["fps_num"])  # o quadro q é o 1º com tempo >= t_fonte
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.unlink(missing_ok=True)
    rodar(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostdin", "-ss", f"{t_fonte:.4f}", "-i", fonte.arquivo,
           "-frames:v", "1", "-vf", ",".join(filtros), "-q:v", "2", saida])
    if not saida.exists():
        raise ErroBora(f"Não consegui tirar o quadro do tempo {rotulo_tempo(tempo_s)}. Confira se o tempo está dentro do vídeo.")
    return saida


def _cmd_thumb(args):
    p = carregar(pasta_projeto(args.projeto))
    mp4 = video_final(p)  # recusa o MP4 feito antes do último 'cortar' (I3)
    if args.tempo:
        t = ler_tempo(args.tempo)
        saida = exportar_do_projeto(p, t, p.caminho("entrega/thumb.jpg"))
        r = {"quadro": str(saida), "tempo": rotulo_tempo(t)}
        return r if args.json else f"Pronto: o quadro de {r['tempo']} está em {saida} (1280x720), sem a legenda."
    arqs = folhas(mp4, p.caminho("revisao/folhas"))
    r = {"folhas": [str(a) for a in arqs]}
    if args.json:
        return r
    lista = "\n".join(f"  {a}" for a in arqs)
    return (f"Fiz {len(arqs)} folha(s) com quadros do vídeo, cada um com o tempo escrito:\n{lista}\n"
            "Abra, escolha o quadro e rode de novo com o tempo escrito nele (exemplo: --tempo 4:37.5) para eu exportar a thumb.")


def registrar(sub) -> None:
    c = sub.add_parser("thumb", help="mostra quadros do vídeo para escolher a thumb, ou exporta o quadro escolhido")
    c.add_argument("--projeto", required=True)
    c.add_argument("--tempo", help="tempo do quadro escolhido, como 4:37.5 ou 277.5")
    c.set_defaults(funcao=_cmd_thumb)
