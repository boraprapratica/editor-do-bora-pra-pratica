"""Gravação de tela: acha onde a ação acontece (texto novo, clique, janela que abre) e aproxima ali, pra dar pra ler.

Tudo automático: o agente só roda `zoom`. A análise olha a gravação em 4 quadros por segundo, pequena e em cinza,
compara um quadro com o anterior e soma o que mudou numa grade. O plano é uma lista de pontos-chave
{t, z, cx, cy} (tempo da saída, zoom, centro de 0 a 1) e o zoompan anda de um ponto pro outro com a curva de câmera
(0.7, 0, 0.14, 1) e o zoom em torno de um ponto fixo (o ponto da ação não escorrega enquanto aproxima).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from .caminhos import ErroBora
from .midia import soma_em_arvore

FPS = 4  # quadros por segundo analisados
LW, LH = 256, 144  # tamanho da análise
GRADE = 8  # pixels por célula da grade (32 x 18 células)
LIMIAR = 18  # diferença de cinza que conta como mudança
MIN_PIX = 10  # menos que isso num quadro é ruído (cursor piscando)
CELULA_PIX = 6  # pixels mudados pra célula (8x8) contar no quadro
PERSISTE = 3  # quadros (de 4 por segundo) em que a célula mudou, dentro da janela, pra valer
TROCA_TELA = 0.45  # mudou mais que isso da tela: trocou de janela, volta pra tela inteira
JANELA = 1.5  # segundos pra trás somados pra decidir o enquadramento (o que acabou de aparecer)
SEGURA = 2.5  # tempo mínimo parado num enquadramento
Z_MAX = 1.8
Z_MIN_VALE = 1.25  # zoom menor que isso não compensa: fica a tela inteira
MARGEM = 0.06  # folga em volta da área (fração da tela)
MOVE = 0.6  # segundos de movimento suave
VOLTA_PARADO = 25.0  # sem nada mudando por mais que isso, volta pra tela inteira (antes disso, fica onde a pessoa está lendo)


def _quadros(arquivo: str, ini: float, dur: float) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ini:.3f}", "-t", f"{dur:.3f}", "-i", arquivo, "-an",
                        "-vf", f"fps={FPS},scale={LW}:{LH}:flags=area,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    if r.returncode:
        raise ErroBora(f"Não consegui ler a gravação pra achar onde aproximar: {r.stderr.decode(errors='ignore')[-300:]}")
    n = len(r.stdout) // (LW * LH)
    return np.frombuffer(r.stdout[:n * LW * LH], dtype=np.uint8).reshape(n, LH, LW)


def atividade(segmentos: list, fontes: dict) -> tuple[list[float], np.ndarray, list[float]]:
    """(tempos da saída, mudança por célula [n, 18, 32], trocas de tela) de todos os trechos que ficaram.
    segmentos: lista de (arquivo, ini_s, dur_s, ini_saida_s)."""
    tempos, grades, trocas = [], [], []
    for arquivo, ini, dur, saida in segmentos:
        q = _quadros(arquivo, ini, dur).astype(np.int16)
        for k in range(1, len(q)):
            m = np.abs(q[k] - q[k - 1]) > LIMIAR
            t = saida + k / FPS
            tot = int(m.sum())
            if tot >= TROCA_TELA * m.size:
                trocas.append(t)
                continue
            # célula "acesa" no quadro: mudou pelo menos CELULA_PIX pixels dela (o mouse passando acende poucas e por pouco tempo)
            g = (m.reshape(LH // GRADE, GRADE, LW // GRADE, GRADE).sum(axis=(1, 3)) >= CELULA_PIX).astype(np.float32) \
                if tot >= MIN_PIX else np.zeros((LH // GRADE, LW // GRADE), np.float32)
            tempos.append(t)
            grades.append(g)
    return tempos, (np.array(grades) if grades else np.zeros((0, LH // GRADE, LW // GRADE))), trocas


def _grupos(forte: np.ndarray) -> list[list[tuple[int, int]]]:
    """Células vizinhas (até 2 de distância) viram um grupo."""
    gh, gw = forte.shape
    visto, grupos = np.zeros_like(forte, bool), []
    for y0, x0 in zip(*np.nonzero(forte)):
        if visto[y0, x0]:
            continue
        pilha, grupo = [(y0, x0)], []
        visto[y0, x0] = True
        while pilha:
            y, x = pilha.pop()
            grupo.append((y, x))
            for yy in range(max(0, y - 2), min(gh, y + 3)):
                for xx in range(max(0, x - 2), min(gw, x + 3)):
                    if forte[yy, xx] and not visto[yy, xx]:
                        visto[yy, xx] = True
                        pilha.append((yy, xx))
        grupos.append(grupo)
    return grupos


def _sem_bordas(soma: np.ndarray) -> np.ndarray:
    """Tira a linha de cima (barra de título) e a de baixo (barra de tarefas, relógio): mudam sem ser a ação."""
    soma = soma.copy()
    soma[0, :] = 0
    soma[-1, :] = 0
    return soma


def _area(soma: np.ndarray) -> tuple[float, float, float, float] | None:
    """Caixa (x0, y0, x1, y1, de 0 a 1) do grupo que mais mudou. 'soma' conta em quantos quadros cada célula mudou:
    só vale célula que mudou em PERSISTE quadros ou mais (texto aparecendo, rolagem), não o mouse passando."""
    forte = soma >= PERSISTE
    if not forte.any():
        return None
    grupo = max(_grupos(forte), key=lambda g: sum(soma[y, x] for y, x in g))
    ys, xs = [y for y, _ in grupo], [x for _, x in grupo]
    gh, gw = soma.shape
    return min(xs) / gw, min(ys) / gh, (max(xs) + 1) / gw, (max(ys) + 1) / gh


def enquadrar(caixa, aspecto: float) -> tuple[float, float, float]:
    """(zoom, cx, cy) que mostra a caixa inteira com folga, no formato da tela."""
    x0, y0, x1, y1 = caixa
    w = min(1.0, (x1 - x0) + 2 * MARGEM)
    h = min(1.0, (y1 - y0) + 2 * MARGEM * aspecto)
    z = min(Z_MAX, 1 / w, 1 / h)
    if z < Z_MIN_VALE:
        return 1.0, 0.5, 0.5
    meia = 0.5 / z
    cx = min(1 - meia, max(meia, (x0 + x1) / 2))
    cy = min(1 - meia, max(meia, (y0 + y1) / 2))
    return round(z, 3), round(cx, 4), round(cy, 4)


def _dentro(caixa, z: float, cx: float, cy: float) -> bool:
    meia = 0.5 / z
    x0, y0, x1, y1 = caixa
    return x0 >= cx - meia - .01 and x1 <= cx + meia + .01 and y0 >= cy - meia - .01 and y1 <= cy + meia + .01


def planejar(tempos: list[float], grades: np.ndarray, trocas: list[float], duracao: float, aspecto: float,
             cenas: list[tuple[float, float]] = (), juncoes: list[float] = ()) -> list[dict]:
    """Pontos-chave {t, z, cx, cy}. Muda de enquadramento quando a ação sai do que está na tela, fica pelo menos
    SEGURA segundos, volta pra tela inteira na troca de janela, nas cenas e quando fica muito tempo parado."""
    ts = np.array(tempos)
    atual = (1.0, 0.5, 0.5)
    chaves = [{"t": 0.0, "z": 1.0, "cx": 0.5, "cy": 0.5}]
    ultimo_mov, ultima_acao = -SEGURA, 0.0

    def muda(t: float, novo: tuple[float, float, float]) -> None:
        nonlocal atual, ultimo_mov
        if novo == atual:
            return
        t = max(t, chaves[-1]["t"])
        j = next((x for x in juncoes if abs(x - t) <= 0.5 and x >= chaves[-1]["t"]), None)
        if j is not None:  # na emenda, troca de uma vez: o corte esconde o pulo
            chaves.append({"t": round(j - 1e-3, 4), "z": atual[0], "cx": atual[1], "cy": atual[2]})
            chaves.append({"t": round(j, 4), "z": novo[0], "cx": novo[1], "cy": novo[2]})
        else:
            chaves.append({"t": round(t, 4), "z": atual[0], "cx": atual[1], "cy": atual[2]})
            chaves.append({"t": round(min(duracao, t + MOVE), 4), "z": novo[0], "cx": novo[1], "cy": novo[2]})
        atual, ultimo_mov = novo, chaves[-1]["t"]

    t = 0.0
    while t < duracao:
        if any(a - MOVE <= t < b for a, b in cenas):
            muda(t, (1.0, 0.5, 0.5))
            t += 1 / FPS
            continue
        if any(t <= x < t + 1 / FPS for x in trocas):
            muda(t, (1.0, 0.5, 0.5))
            ultima_acao = t
            t += 1 / FPS
            continue
        sel = (ts > t - JANELA) & (ts <= t)
        caixa = _area(_sem_bordas(grades[sel].sum(axis=0))) if sel.any() else None
        if caixa is not None:
            ultima_acao = t
            if not (atual[0] > 1 and _dentro(caixa, *atual)) and t - ultimo_mov >= SEGURA:
                novo = enquadrar(caixa, aspecto)
                if novo[0] > 1 or atual[0] > 1:
                    muda(t, novo)
        elif atual[0] > 1 and t - ultima_acao >= VOLTA_PARADO and t - ultimo_mov >= SEGURA:
            muda(t, (1.0, 0.5, 0.5))
        t += 1 / FPS
    return chaves


CURVA_CAMERA = (0.7, 0.0, 0.14, 1.0)  # arranca forte e chega macio (a curva de seno foi reprovada: "dura, linear")
NEWTON = 5  # passos pra achar o ponto da curva (erro < 1e-6)


def bezier(curva: tuple[float, float, float, float], p: float) -> float:
    """Curva de tempo do jeito do CSS (cubic-bezier x1, y1, x2, y2): avanço p de 0 a 1 -> quanto andou."""
    x1, y1, x2, y2 = curva
    p = min(1.0, max(0.0, p))
    s = p
    for _ in range(NEWTON + 3):
        x = 3 * (1 - s) ** 2 * s * x1 + 3 * (1 - s) * s * s * x2 + s ** 3
        dx = 3 * (1 - s) ** 2 * x1 + 6 * (1 - s) * s * (x2 - x1) + 3 * s * s * (1 - x2)
        s = min(1.0, max(0.0, s - (x - p) / max(dx, 1e-4)))
    return 3 * (1 - s) ** 2 * s * y1 + 3 * (1 - s) * s * s * y2 + s ** 3


def _expr_bezier(p: str, curva: tuple[float, float, float, float] = CURVA_CAMERA) -> str:
    """A mesma curva numa expressão do ffmpeg: guarda p em ld(0), acha o parâmetro s (ld(1)) por Newton e devolve y."""
    x1, y1, x2, y2 = curva
    s = "ld(1)"
    x = f"(3*(1-{s})*(1-{s})*{s}*{x1}+3*(1-{s})*{s}*{s}*{x2}+{s}*{s}*{s})"
    dx = f"(3*(1-{s})*(1-{s})*{x1}+6*(1-{s})*{s}*{x2 - x1:.4f}+3*{s}*{s}*{1 - x2:.4f})"
    passo = f"st(1,clip({s}-({x}-ld(0))/max({dx},0.0001),0,1))"
    y = f"(3*(1-{s})*(1-{s})*{s}*{y1}+3*(1-{s})*{s}*{s}*{y2}+{s}*{s}*{s})"
    return f"(st(0,{p});st(1,ld(0));" + ";".join([passo] * NEWTON) + f";{y})"


def _movimentos(chaves: list[dict]) -> list[dict]:
    """Cada troca de enquadramento: começo, duração, zoom de antes/depois (em log) e, por eixo, o ponto que fica
    parado na tela (zoom em torno de um ponto fixo: o conteúdo vai reto de A até B, sem "flicada")."""
    movs = []
    for a, b in zip(chaves, chaves[1:]):
        if (a["z"], a["cx"], a["cy"]) == (b["z"], b["cx"], b["cy"]):
            continue
        m = {"t": a["t"], "d": max(b["t"] - a["t"], 1e-3), "z0": a["z"], "L": float(np.log(b["z"] / a["z"]))}
        for eixo in ("cx", "cy"):
            c0, c1 = a[eixo], b[eixo]
            if abs(m["L"]) > 1e-9:
                fixo = (c1 * b["z"] - c0 * a["z"]) / (b["z"] - a["z"])
                m[eixo] = ("fixo", fixo - c0)  # anda (fixo - c0) * (1 - z0/z)
            else:
                m[eixo] = ("reto", c1 - c0)
        movs.append(m)
    return movs


def camera_em(chaves: list[dict], t: float) -> tuple[float, float, float]:
    """(zoom, centro x, centro y) no tempo t: a mesma conta do filtro, em Python."""
    z, cx, cy = chaves[0]["z"], chaves[0]["cx"], chaves[0]["cy"]
    log_z, dx, dy = 0.0, 0.0, 0.0
    for m in _movimentos(chaves):
        u = bezier(CURVA_CAMERA, (t - m["t"]) / m["d"])
        log_z += m["L"] * u
        for eixo, tipo_val in (("cx", m["cx"]), ("cy", m["cy"])):
            tipo, val = tipo_val
            anda = val * (1 - np.exp(-m["L"] * u)) if tipo == "fixo" else val * u
            if eixo == "cx":
                dx += anda
            else:
                dy += anda
    return float(z * np.exp(log_z)), float(cx + dx), float(cy + dy)


def filtro(chaves: list[dict], w: int, h: int, fps_num: int, fps_den: int) -> str:
    """Um zoompan que segue os pontos-chave com a curva de câmera e o ponto fixo de verdade. "" quando nunca aproxima.
    Zoom em escala de log (z0 * exp(L*u)); centro = c0 + (fixo - c0) * (1 - z0/z): o ponto fixo não escorrega e a
    câmera nunca encosta na borda no meio do movimento (os dois enquadramentos já cabem, e o caminho fica entre eles)."""
    if not any(c["z"] > 1 for c in chaves):
        return ""
    movs = _movimentos(chaves)
    us = [_expr_bezier(f"clip((in_time-{m['t']:.4f})/{m['d']:.4f},0,1)") for m in movs]
    z = f"{chaves[0]['z']:.4f}*exp(" + (soma_em_arvore([f"{m['L']:.5f}*{u}" for m, u in zip(movs, us) if abs(m['L']) > 1e-9]) or "0") + ")"

    def eixo(nome: str) -> str:
        termos = []
        for m, u in zip(movs, us):
            tipo, val = m[nome]
            if abs(val) < 1e-9:
                continue
            termos.append(f"{val:.5f}*(1-exp({-m['L']:.5f}*{u}))" if tipo == "fixo" else f"{val:.5f}*{u}")
        return f"{chaves[0][nome]:.4f}" + ("+" + soma_em_arvore(termos) if termos else "")
    return (f"zoompan=z='{z}':x='clip(({eixo('cx')})*iw-iw/zoom/2,0,iw-iw/zoom)':y='clip(({eixo('cy')})*ih-ih/zoom/2,0,ih-ih/zoom)'"
            f":d=1:s={w}x{h}:fps={fps_num}/{fps_den}")


def caixa_em(tempos: list[float], grades: np.ndarray, t: float, janela: float = 3.0):
    """A área de mais ação perto do tempo t (pro destaque automático)."""
    ts = np.array(tempos)
    sel = (ts >= t - 0.5) & (ts < t + janela)
    return _area(grades[sel].sum(axis=0)) if sel.any() else None


def salvar_atividade(arq: Path, tempos, grades, trocas) -> None:
    np.savez_compressed(arq, tempos=np.array(tempos), grades=grades.astype(np.float32), trocas=np.array(trocas))


def ler_atividade(arq: Path):
    d = np.load(arq)
    return list(d["tempos"]), d["grades"], list(d["trocas"])
