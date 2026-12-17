"""Foco na fala: na gravação de tela, mostra grande só a linha que a pessoa está lendo, e marca cada palavra na hora
em que ela fala (como karaokê em cima do texto da tela). O resto da tela fica desfocado.

Tudo automático, dentro do comando `zoom`:
1. tira um quadro por segundo do vídeo cortado;
2. lê o texto de cada quadro com o leitor de texto (OCR) que já vem no Windows (scripts/ocr.ps1), sem instalar nada;
3. casa as palavras faladas (palavras-saida.json) com as palavras da tela;
4. cada trecho em que ela lê 3 palavras ou mais de uma ou duas linhas vira um foco: um recorte só dessas linhas.
Os recortes são imagens paradas (o texto lido não muda enquanto ela lê) e entram na montagem como entradas próprias.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

from .caminhos import ErroBora, escrever_texto, rodar

PASSO = 1.0  # um quadro por segundo
MIN_PALAVRAS = 3  # palavras faladas que batem com a tela pra virar foco
JUNTA_S = 1.2  # buraco máximo entre duas palavras casadas do mesmo foco
MAX_LINHAS = 2
FOLGA = 14  # pixels em volta das linhas recortadas
ANTES, DEPOIS = 0.25, 0.6
DUR_MIN = 1.4
EMENDA_S = 4.0  # buraco entre focos menor que isso: o foco de antes fica na tela até o próximo
PARADAS = set("""que com uma uns umas por para pra pro dos das nos nas num numa como mais mas sem seu sua seus suas esse essa
isso este esta isto aqui ali tem ter ser foi vai vou the and you for não nao sim tá ta""".split())
OCR_PS1 = Path(__file__).resolve().parent.parent / "ocr.ps1"


def normal(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def conta(tok: str) -> bool:
    """Palavra que serve pra casar fala com tela: 3 letras ou mais, ou número, e não é palavra vazia."""
    return (len(tok) >= 3 or tok.isdigit()) and tok not in PARADAS


def iguais(a: str, b: str) -> bool:
    if a == b:
        return True
    curto, longo = sorted((a, b), key=len)
    return len(curto) >= 4 and longo.startswith(curto) and len(longo) - len(curto) <= 3  # plural, "Node" e "Node.js"


def _caixa(ps: list[dict]) -> tuple[int, int, int, int]:
    return (min(p["x"] for p in ps), min(p["y"] for p in ps), max(p["x"] + p["w"] for p in ps), max(p["y"] + p["h"] for p in ps))


def tirar_quadros(trechos: list[tuple[str, float, float, float]], duracao: float, pasta: Path) -> list[float]:
    """Um PNG por segundo do vídeo cortado (q00000.png...). trechos: (arquivo, ini na fonte, dur, ini na saída)."""
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    tempos = []
    k = 0
    t = PASSO / 2
    while t < duracao:
        for arq, ini, dur, saida in trechos:
            if saida <= t < saida + dur:
                rodar(["ffmpeg", "-v", "error", "-y", "-ss", f"{ini + t - saida:.3f}", "-i", arq, "-frames:v", "1",
                       pasta / f"q{k:05d}.png"])
                tempos.append(t)
                k += 1
                break
        t += PASSO
    return tempos


def ler_texto(pasta: Path) -> dict[str, list[dict]] | None:
    """Texto de cada PNG da pasta, pelo OCR do Windows. None se o Windows não tiver OCR."""
    saida = pasta / "texto.json"
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(OCR_PS1), str(pasta), str(saida)],
                       capture_output=True, text=True)
    if r.returncode or not saida.exists():
        print("O leitor de texto do Windows não respondeu; sigo sem o foco na fala.", file=sys.stderr, flush=True)
        return None
    return json.loads(saida.read_text(encoding="utf-8-sig"))


def casar(palavras: list[dict], tempos: list[float], texto: dict[str, list[dict]],
          cenas: list[tuple[float, float]] = ()) -> list[dict]:
    """Focos: {de, ate, quadro, linhas, caixa [x0,y0,x1,y1] em pixels, marcas [{ini, fim, caixa}]}.
    A linha é reconhecida pela posição na tela (o mesmo texto lido de quadros diferentes cai no mesmo lugar)."""
    def quadro_em(t: float) -> int:
        return max(0, min(len(tempos) - 1, round((t - PASSO / 2) / PASSO)))

    casadas = []  # (palavra falada, quadro, linha (dict), palavra da tela)
    for w in palavras:
        if any(a <= w["ini"] < b for a, b in cenas):
            continue
        q = quadro_em(w["ini"])
        linhas = texto.get(f"q{q:05d}.png") or []
        # a fala às vezes junta duas palavras ("16 GB", "para efeitos"): cada pedaço tenta casar
        for pedaco in re.split(r"[\s/-]+", w.get("palavra") or w.get("texto") or ""):
            tok = normal(pedaco)
            if not conta(tok):
                continue
            cands = [(l, pj) for l in linhas for pj in l["palavras"] if iguais(tok, normal(pj["p"]))]
            if not cands:
                continue
            if casadas:  # quem lê segue pra baixo, perto da linha de antes
                y_ant = _caixa(casadas[-1][2]["palavras"])[1]
                cands.sort(key=lambda c: abs(_caixa(c[0]["palavras"])[1] - y_ant) + (0 if _caixa(c[0]["palavras"])[1] >= y_ant - 4 else 500))
            l, pj = cands[0]
            casadas.append((w, q, l, pj))

    focos, grupo = [], []

    def fecha():
        if len(grupo) >= MIN_PALAVRAS:
            focos.append(_foco(grupo, texto))
        grupo.clear()

    def linhas_do(g):
        ys = []
        for c in g:
            y = _caixa(c[2]["palavras"])[1]
            if not any(abs(y - v) <= 6 for v in ys):
                ys.append(y)
        return ys

    for c in casadas:
        if grupo:
            wa, la = grupo[-1][0], grupo[-1][2]
            ca, cn = _caixa(la["palavras"]), _caixa(c[2]["palavras"])
            alt = max(12, ca[3] - ca[1])
            perto = abs(cn[1] - ca[1]) <= 1.8 * alt and not (cn[2] < ca[0] or cn[0] > ca[2])
            if not perto or c[0]["ini"] - wa["fim"] > JUNTA_S or len(linhas_do(grupo + [c])) > MAX_LINHAS:
                fecha()
        grupo.append(c)
    fecha()
    # sem sobrepor, e sem piscar a tela inteira num buraco curto entre dois focos: o anterior fica até o próximo entrar
    for a, b in zip(focos, focos[1:]):
        if b["de"] < a["ate"] or b["de"] - a["ate"] <= EMENDA_S:
            a["ate"] = max(a["de"] + 0.5, b["de"])
    return [f for f in focos if f["ate"] - f["de"] >= 0.8]


def _foco(grupo: list[tuple], texto: dict) -> dict:
    q = grupo[0][1]
    linhas = texto[f"q{q:05d}.png"]
    usadas = []
    for g in grupo:
        if not any(abs(_caixa(g[2]["palavras"])[1] - _caixa(u["palavras"])[1]) <= 6 for u in usadas):
            usadas.append(g[2])
    ps = [p for l in usadas for p in l["palavras"]]
    x0, y0, x1, y1 = _caixa(ps)
    topo, base = y0, y1
    x0, y0, x1, y1 = x0 - FOLGA, y0 - FOLGA, x1 + FOLGA, y1 + FOLGA
    for l in linhas:  # não deixa entrar pedaço da linha de cima nem da de baixo
        if not l["palavras"]:
            continue
        lx0, ly0, lx1, ly1 = _caixa(l["palavras"])
        if lx1 < x0 or lx0 > x1 or (ly0 >= topo - 4 and ly1 <= base + 4):
            continue
        if ly1 <= topo:
            y0 = max(y0, (ly1 + topo) // 2)
        elif ly0 >= base:
            y1 = min(y1, (ly0 + base) // 2)
    de = max(0.0, grupo[0][0]["ini"] - ANTES)
    ate = max(de + DUR_MIN, grupo[-1][0]["fim"] + DEPOIS)
    marcas = [{"ini": round(g[0]["ini"], 3), "fim": round(g[0]["fim"], 3),
               "caixa": [g[3]["x"], g[3]["y"], g[3]["x"] + g[3]["w"], g[3]["y"] + g[3]["h"]]} for g in grupo]
    return {"de": round(de, 3), "ate": round(ate, 3), "quadro": q, "linhas": [l["texto"] for l in usadas],
            "caixa": [max(0, x0), max(0, y0), x1, y1], "marcas": marcas}


def recortar(focos: list[dict], pasta_quadros: Path, pasta: Path) -> None:
    """Um PNG por foco, só com as linhas."""
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    for i, f in enumerate(focos):
        x0, y0, x1, y1 = f["caixa"]
        w, h = (x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2
        rodar(["ffmpeg", "-v", "error", "-y", "-i", pasta_quadros / f"q{f['quadro']:05d}.png",
               "-vf", f"crop={w}:{h}:{x0}:{y0}", pasta / f"foco{i:03d}.png"])
        f["arquivo"] = f"foco{i:03d}.png"


def gerar(p, trechos, duracao: float, cenas) -> list[dict]:
    """Roda tudo e grava trabalho/focos.json. Devolve os focos (lista vazia se não tiver OCR ou fala casando)."""
    arq_pal = p.caminho("trabalho/palavras-saida.json")
    if not arq_pal.exists():
        return []
    palavras = json.loads(arq_pal.read_text(encoding="utf-8"))
    quadros = p.caminho("trabalho/tela-quadros")
    print("Lendo o texto da tela pra achar o que você está falando (uns minutos)...", file=sys.stderr, flush=True)
    tempos = tirar_quadros(trechos, duracao, quadros)
    texto = ler_texto(quadros)
    focos = casar(palavras, tempos, texto, cenas) if texto else []
    recortar(focos, quadros, p.caminho("trabalho/focos"))
    escrever_texto(p.caminho("trabalho/focos.json"), json.dumps(focos, ensure_ascii=False, indent=1) + "\n")
    return focos


ESCALA_MAX = 3.2
LARG, ALT = 0.86, 0.34  # tamanho máximo do foco na tela
Y_CENTRO = 0.42
BORDA = 6
SOBE = 40  # pixels que o foco sobe ao entrar


def filtros(focos: list[dict], primeira_entrada: int, base: str, w: int, h: int, fps: str, cor: str) -> tuple[list[str], str]:
    """Linhas do filtergraph pros focos (cada foco é uma entrada -loop 1 -t dur, na ordem). Desfoca o fundo nas janelas."""
    if not focos:
        return [], base
    janelas = "+".join(f"between(t,{f['de']:.3f},{f['ate']:.3f})" for f in focos)
    linhas = [f"[{base}]boxblur=20:2:enable='{janelas}',eq=brightness=-0.25:enable='{janelas}'[ffundo]"]
    atual = "ffundo"
    for i, f in enumerate(focos):
        x0, y0, x1, y1 = f["caixa"]
        cw, ch = (x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2
        k = max(1.0, min(LARG * w / cw, ALT * h / ch, ESCALA_MAX))
        sw, sh = round(cw * k / 2) * 2, round(ch * k / 2) * 2
        marcas = "".join(
            f"drawbox=x={m['caixa'][0] - x0 - 3}:y={m['caixa'][1] - y0 - 2}:w={m['caixa'][2] - m['caixa'][0] + 6}:"
            f"h={m['caixa'][3] - m['caixa'][1] + 4}:color={cor}@0.45:t=fill:enable='between(t,{m['ini'] - f['de']:.3f},{f['ate'] - f['de']:.3f})',"
            for m in f["marcas"])
        fx = (w - sw) // 2 - BORDA
        fy = round(Y_CENTRO * h - sh / 2) - BORDA
        dur = f["ate"] - f["de"]
        linhas.append(f"[{primeira_entrada + i}:v:0]fps={fps},{marcas}scale={sw}:{sh}:flags=lanczos,"
                      f"pad={sw + 2 * BORDA}:{sh + 2 * BORDA}:{BORDA}:{BORDA}:color={cor},format=yuva420p,"
                      f"fade=t=in:st=0:d=0.2:alpha=1,fade=t=out:st={max(0, dur - 0.2):.3f}:d=0.2:alpha=1,"
                      f"setpts=PTS-STARTPTS+{f['de']:.4f}/TB[foco{i}]")
        sobe = f"{fy}+{SOBE}*(1-min(1,(t-{f['de']:.3f})/0.25))"
        linhas.append(f"[{atual}][foco{i}]overlay=x={fx}:y='{sobe}':eof_action=pass:"
                      f"enable='between(t,{f['de']:.3f},{f['ate']:.3f})'[ffim{i}]")
        atual = f"ffim{i}"
    return linhas, atual
