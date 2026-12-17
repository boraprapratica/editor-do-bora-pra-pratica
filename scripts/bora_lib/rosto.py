"""Rosto no vídeo gravado: onde está a cabeça e a linha dos olhos em cada momento do vídeo cortado.

Usa o detector de rosto que já vem dentro do opencv (classificador Haar), sem baixar nada. Sem o opencv, o editor
segue sem isso (o zoom mira o meio da tela, como antes). Olha poucos quadros por segundo, pequenos e em cinza, e
suaviza no tempo (gaussiana) pra a câmera não tremer junto com o detector. Guarda em trabalho/rosto.json, em frações
da tela e no tempo do vídeo cortado:

    t, x0, y0, x1, y1 (caixa do rosto) e olhos (altura da linha dos olhos)

Medido no teste-3min (1080p 60 fps, 3 min): rosto achado em 359 de 360 quadros; a linha dos olhos fica a 0,395 da
altura da caixa do rosto (de 0,385 a 0,413 em 80% dos quadros), o que vira o valor padrão quando os olhos não aparecem.
"""
from __future__ import annotations

import json
import subprocess
import sys

import numpy as np

from .caminhos import escrever_texto

AMOSTRAS_S = 2  # quadros olhados por segundo de vídeo
LW, LH = 640, 360  # tamanho da análise
ROSTO_MIN = 0.07  # rosto menor que isso (fração da altura) é ruído: logo, quadro na parede
RAZAO_OLHOS = 0.395  # linha dos olhos, em fração da altura da caixa do Haar, contada de cima
SIGMA_S = 0.7  # suavização no tempo (segundos)
PULO = 0.08  # o rosto andou mais que isso entre duas amostras: é outro enquadramento (corte), não suaviza junto
ACHOU_MIN = 0.3  # achou rosto em menos que isso das amostras: trata como vídeo sem rosto
CABELO = 0.45  # topo da cabeça = topo da caixa do rosto menos isso da altura da caixa (o Haar pega da testa ao queixo)
FOLGA_TOPO = 0.035  # folga acima da cabeça (fração da altura da tela)
TOLERANCIA = 0.004  # erro aceito ao simplificar a curva do rosto pro ffmpeg (fração da tela)
CAMPOS = ("x0", "y0", "x1", "y1", "olhos")


def disponivel() -> bool:
    try:
        import cv2  # noqa: F401
    except ImportError:
        return False
    return True


def _classificador(nome: str):
    import cv2
    c = cv2.CascadeClassifier(cv2.data.haarcascades + nome)
    return None if c.empty() else c


def detectar(quadros: np.ndarray) -> list[tuple | None]:
    """Para cada quadro (cinza, n x LH x LW): (x0, y0, x1, y1, olhos) em frações da tela, do maior rosto; ou None.
    olhos é None quando o detector de olhos não achou nenhum dos dois."""
    rostos, olhos = _classificador("haarcascade_frontalface_default.xml"), _classificador("haarcascade_eye.xml")
    if rostos is None:
        return [None] * len(quadros)
    saida: list[tuple | None] = []
    for q in quadros:
        h, w = q.shape
        achados = rostos.detectMultiScale(q, 1.12, 5, minSize=(int(h * ROSTO_MIN),) * 2)
        if len(achados) == 0:
            saida.append(None)
            continue
        x, y, bw, bh = (int(v) for v in max(achados, key=lambda b: b[2] * b[3]))
        linha = None
        if olhos is not None:
            topo = q[y:y + int(bh * 0.6), x:x + bw]
            es = olhos.detectMultiScale(topo, 1.1, 6, minSize=(max(4, int(bw * 0.12)),) * 2)
            if len(es):
                linha = (y + float(np.mean([e[1] + e[3] / 2 for e in es]))) / h
        saida.append((x / w, y / h, (x + bw) / w, (y + bh) / h, linha))
    return saida


def _gauss(v: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0 or len(v) < 2:
        return v.copy()
    r = max(1, int(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.pad(v, r, mode="edge")
    return np.convolve(pad, k, mode="valid")


def _mediana(v: np.ndarray, janela: int = 5) -> np.ndarray:
    r = janela // 2
    pad = np.pad(v, r, mode="edge")
    return np.array([np.median(pad[i:i + janela]) for i in range(len(v))])


def suavizar(ts: list[float], caixas: list[tuple | None], sigma_s: float = SIGMA_S) -> dict | None:
    """Junta as amostras numa trilha lisa: tapa os buracos (interpolando), tira o quadro solto que o detector errou
    (mediana de 5) e suaviza com gaussiana, sem misturar dois enquadramentos diferentes (pulo maior que PULO).
    None se achou rosto em menos de ACHOU_MIN das amostras."""
    if not ts:
        return None
    t = np.asarray(ts, float)
    ok = np.array([c is not None for c in caixas])
    if ok.mean() < ACHOU_MIN or ok.sum() < 2:
        return None
    base = np.array([c[:4] if c is not None else (np.nan,) * 4 for c in caixas], float)
    medidas = [(c[4] - c[1]) / (c[3] - c[1]) for c in caixas if c is not None and c[4] is not None and c[3] > c[1]]
    razao = float(np.median(medidas)) if len(medidas) >= 10 else RAZAO_OLHOS
    razao = min(0.5, max(0.3, razao))
    for j in range(4):
        base[:, j] = np.interp(t, t[ok], base[ok, j])
        base[:, j] = _mediana(base[:, j])
    # trechos sem pulo grande: cada um é suavizado sozinho
    cx, alt = (base[:, 0] + base[:, 2]) / 2, base[:, 3] - base[:, 1]
    quebra = np.nonzero((np.abs(np.diff(cx)) > PULO) | (np.abs(np.diff(alt)) > PULO))[0] + 1
    passo = float(np.median(np.diff(t))) if len(t) > 1 else 1.0
    lisa = np.empty_like(base)
    for a, b in zip([0, *quebra], [*quebra, len(t)]):
        for j in range(4):
            lisa[a:b, j] = _gauss(base[a:b, j], sigma_s / max(passo, 1e-3))
    r = {"t": t, "x0": lisa[:, 0], "y0": lisa[:, 1], "x1": lisa[:, 2], "y1": lisa[:, 3]}
    r["olhos"] = r["y0"] + razao * (r["y1"] - r["y0"])
    return {"razao_olhos": round(razao, 4), "achou": round(float(ok.mean()), 3), **r}


def em(r: dict, t: float) -> dict:
    """Caixa, olhos, centro e topo da cabeça no tempo t (interpolado)."""
    v = {k: float(np.interp(t, r["t"], r[k])) for k in CAMPOS}
    v["cx"] = (v["x0"] + v["x1"]) / 2
    v["topo"] = topo_cabeca(v["y0"], v["y1"])
    return v


def topo_cabeca(y0, y1):
    """Ponto fixo do zoom na altura: um pouco acima do cabelo, assim o zoom nunca corta a cabeça."""
    return np.maximum(0.0, np.asarray(y0) - CABELO * (np.asarray(y1) - np.asarray(y0)) - FOLGA_TOPO)


def simplificar(t, v, tol: float = TOLERANCIA) -> list[tuple[float, float]]:
    """Os poucos pontos que bastam pra desenhar a curva com erro menor que tol (Ramer-Douglas-Peucker)."""
    t, v = np.asarray(t, float), np.asarray(v, float)
    if len(t) <= 2:
        return [(float(a), float(b)) for a, b in zip(t, v)]
    manter = np.zeros(len(t), bool)
    manter[0] = manter[-1] = True
    pilha = [(0, len(t) - 1)]
    while pilha:
        a, b = pilha.pop()
        if b - a < 2:
            continue
        reta = v[a] + (v[b] - v[a]) * (t[a + 1:b] - t[a]) / max(t[b] - t[a], 1e-9)
        erro = np.abs(v[a + 1:b] - reta)
        k = int(np.argmax(erro))
        if erro[k] > tol:
            m = a + 1 + k
            manter[m] = True
            pilha += [(a, m), (m, b)]
    return [(round(float(a), 4), round(float(b), 4)) for a, b in zip(t[manter], v[manter])]


def pontos(r: dict) -> dict[str, list[tuple[float, float]]]:
    """Curvas simplificadas do ponto fixo do zoom: px (meio do rosto) e py (topo da cabeça)."""
    cx = (np.asarray(r["x0"]) + np.asarray(r["x1"])) / 2
    return {"px": simplificar(r["t"], cx), "py": simplificar(r["t"], topo_cabeca(r["y0"], r["y1"]))}


# ---------------- no projeto ----------------

def _quadros(arquivo: str, ini: float, dur: float) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{ini:.3f}", "-t", f"{dur:.3f}", "-i", arquivo, "-an",
                        "-vf", f"fps={AMOSTRAS_S},scale={LW}:{LH}:flags=area,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    n = len(r.stdout) // (LW * LH) if not r.returncode else 0
    return np.frombuffer(r.stdout[:n * LW * LH], dtype=np.uint8).reshape(n, LH, LW)


def amostrar(p) -> tuple[list[float], np.ndarray]:
    """Quadros pequenos do vídeo cortado: (tempos na saída, quadros). Uma leitura por arquivo, só do trecho usado."""
    from .edl import carregar_segmentos
    fontes = {f.id: f for f in p.fontes}
    segs = carregar_segmentos(p)
    por_fonte: dict[str, list] = {}
    acum = 0.0
    for s in segs:
        i = fontes[s.fonte].info
        passo = i["fps_den"] / i["fps_num"]
        if s.q_fim > s.q_ini:
            por_fonte.setdefault(s.fonte, []).append((s.q_ini * passo, s.q_fim * passo, acum))
        acum += max(0, s.q_fim - s.q_ini) * passo
    tempos, quadros = [], []
    for fid, trechos in por_fonte.items():
        ini, fim = min(a for a, _, _ in trechos), max(b for _, b, _ in trechos)
        qs = _quadros(fontes[fid].arquivo, ini, fim - ini)
        for k, q in enumerate(qs):
            ts = ini + k / AMOSTRAS_S
            for a, b, saida in trechos:
                if a <= ts < b:
                    tempos.append(saida + ts - a)
                    quadros.append(q)
                    break
    ordem = np.argsort(tempos)
    return [tempos[k] for k in ordem], (np.array([quadros[k] for k in ordem]) if quadros else np.zeros((0, LH, LW), np.uint8))


def calcular(p) -> dict | None:
    if not disponivel():
        print("Sem o opencv, o zoom mira o meio da tela (não acho o rosto).", file=sys.stderr, flush=True)
        return None
    print("Procurando o rosto no vídeo...", file=sys.stderr, flush=True)
    ts, qs = amostrar(p)
    return suavizar(ts, detectar(qs))


def salvar(arq, r: dict | None) -> None:
    dados = {"versao": 1, "rosto": r is not None}
    if r is not None:
        dados.update({"razao_olhos": r["razao_olhos"], "achou": r["achou"],
                      **{k: [round(float(x), 4) for x in r[k]] for k in ("t", *CAMPOS)}})
    escrever_texto(arq, json.dumps(dados, ensure_ascii=False) + "\n")


def ler(p) -> dict | None:
    """A trilha do rosto, se existe e é do corte atual; senão None."""
    arq, edl = p.caminho("trabalho/rosto.json"), p.caminho("trabalho/edl.json")
    if not arq.exists() or (edl.exists() and arq.stat().st_mtime < edl.stat().st_mtime):
        return None
    d = json.loads(arq.read_text(encoding="utf-8"))
    if not d.get("rosto"):
        return None
    return {k: (np.asarray(d[k], float) if k in ("t", *CAMPOS) else d[k]) for k in d}


def garantir(p) -> dict | None:
    """Lê a trilha do rosto, ou calcula e guarda se ainda não tem (ou se é de antes do último corte)."""
    arq, edl = p.caminho("trabalho/rosto.json"), p.caminho("trabalho/edl.json")
    if arq.exists() and not (edl.exists() and arq.stat().st_mtime < edl.stat().st_mtime):
        return ler(p)
    r = calcular(p)
    if r is None and not disponivel():
        return None  # sem opencv não grava nada: se instalar depois, calcula
    salvar(arq, r)
    return ler(p)
