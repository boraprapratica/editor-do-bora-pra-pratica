"""Plano de zoom: entra um pouco no quadro a cada corte (esconde o pulo) e, no estilo dinâmico, dá um soco nas palavras de ênfase.

O plano diz, na linha do tempo da SAÍDA, quando o zoom é 1,00 e quando é maior. O ffmpeg aplica tudo com o filtro
zoompan, dentro do único passo final de renderização.
"""
from __future__ import annotations

import json
import sys

from . import estilo
from .caminhos import ErroBora, pasta_projeto
from .edl import carregar_mapa
from .midia import soma_em_arvore, tamanho_saida
from .projeto import Projeto, carregar

Z_LEVE = 1.12
Z_DINAMICO = 1.18
Z_ENFASE = 1.25
DUR_ENFASE = 0.6
ZOOM_MIN_S = 1.0  # o zoom do corte só troca se o trecho antes e o depois da junção têm pelo menos isso


def plano(duracao: float, juncoes: list[float], zoom: str, enfases: list[float] = [], formato: str = "rosto") -> list[dict]:
    """Intervalos {ini, fim, z} sem buraco nem sobreposição, de 0 até duracao (segundos da saída).

    leve alterna 1,00 / 1,12 a cada junção; dinamico alterna 1,00 / 1,18 e põe 1,25 por 0,6 s em cada ênfase
    (a ênfase vale por cima do zoom do corte). nenhum, formato "tela" ou duração zero dão lista vazia.
    Junção que deixaria um trecho de zoom menor que ZOOM_MIN_S não troca o zoom: duas pausas encurtadas quase
    juntas davam 1,12 -> 1,00 -> 1,12 em poucos quadros, uma piscada.
    """
    if zoom not in ("leve", "dinamico") or formato == "tela" or duracao <= 0:
        return []
    z_alt = Z_LEVE if zoom == "leve" else Z_DINAMICO
    marcas = [0.0]
    for j in sorted(juncoes):
        if 0 < j < duracao and j - marcas[-1] >= ZOOM_MIN_S and duracao - j >= ZOOM_MIN_S:
            marcas.append(j)
    marcas.append(duracao)
    base = [(marcas[k], marcas[k + 1], z_alt if k % 2 else 1.0) for k in range(len(marcas) - 1)]
    if zoom == "dinamico" and enfases:
        socos: list[tuple[float, float]] = []
        for t in sorted(e for e in enfases if 0 <= e < duracao):
            if socos and t < socos[-1][1]:
                continue  # ênfase dentro do soco anterior: fica só a primeira
            socos.append((t, min(t + DUR_ENFASE, duracao)))
        cortes = sorted({m for a, b in socos for m in (a, b)} | set(marcas))
        itens = []
        for a, b in zip(cortes, cortes[1:]):
            meio = (a + b) / 2
            z = next((Z_ENFASE for s, e in socos if s <= meio < e), None)
            if z is None:
                z = next(zb for ba, bb, zb in base if ba <= meio < bb)
            itens.append((a, b, z))
        base = itens
    # junta vizinhos de mesmo zoom
    saida: list[dict] = []
    for a, b, z in base:
        if saida and saida[-1]["z"] == z and abs(saida[-1]["fim"] - a) < 1e-9:
            saida[-1]["fim"] = round(b, 6)
        else:
            saida.append({"ini": round(a, 6), "fim": round(b, 6), "z": z})
    return saida


def filtro_zoompan(plano: list[dict], w: int, h: int, fps_num: int, fps_den: int) -> str:
    """Um único filtro `zoompan=...` (sem rótulos) para entrar no filtergraph depois do concat e antes da legenda.

    Devolve "" quando o plano não tem zoom (o chamador não deve inserir nada).
    - Tempo: usa `in_time` (segundos do quadro de entrada; existe no zoompan do ffmpeg 9, conferido no teste real).
    - d=1: um quadro de saída por quadro de entrada, então a duração e a sincronia não mudam. s=WxH mantém o tamanho.
    - Cada intervalo com zoom soma `(Z-1)*gte(in_time,a)*lt(in_time,b)`. Os limites andam meio quadro para trás,
      para um quadro exatamente na junção nunca cair no intervalo errado nem somar dois (between() é fechado nos dois lados).
    - x/y deixam parado o centro na horizontal e o ponto a 1/3 da altura (onde fica o rosto).
    - A expressão vai entre aspas simples, porque tem vírgulas; no arquivo de filtro não há limite de tamanho.
    - A soma vai em árvore (soma_em_arvore): em fila, o ffmpeg 9 recusa a partir de 98 trechos com zoom.
    """
    termos = [(p["z"] - 1, p["ini"], p["fim"]) for p in plano if p["z"] > 1.0]
    if not termos:
        return ""
    meio = fps_den / (2 * fps_num)
    soma = soma_em_arvore([f"{dz:.4f}*gte(in_time,{a - meio:.6f})*lt(in_time,{b - meio:.6f})" for dz, a, b in termos])
    return (f"zoompan=z='1+{soma}':x='iw/2*(1-1/zoom)':y='ih/3*(1-1/zoom)':d=1:s={w}x{h}:fps={fps_num}/{fps_den}")


def zoom_em(plano: list[dict], t: float) -> float:
    """O zoom do plano no tempo t da saída (1,0 fora dos intervalos)."""
    return next((float(i["z"]) for i in plano if i["ini"] <= t < i["fim"]), 1.0)


def recorte_zoom(z: float, w: int, h: int) -> list[str]:
    """Filtros que fazem num quadro parado o mesmo enquadramento do zoompan (centro na horizontal, 1/3 da altura)."""
    if z <= 1.0:
        return []
    cw, ch = round(w / z), round(h / z)
    return [f"crop={cw}:{ch}:{(w - cw) // 2}:{(h - ch) // 3}", f"scale={w}:{h}"]


def gerar(p: Projeto, enfases: list[float] | None = None) -> dict:
    if not p.caminho("trabalho/edl.json").exists():
        raise ErroBora("Ainda não cortei o vídeo neste projeto. Rode o comando 'cortar' primeiro.")
    try:
        est = estilo.carregar(p.canal)
        modo, formato = est.zoom, est.formato
    except ErroBora:
        print(f"O canal '{p.canal}' ainda não tem estilo; sem zoom.", file=sys.stderr, flush=True)
        modo, formato = "nenhum", "rosto"
    mapa = carregar_mapa(p)
    itens = plano(mapa.duracao(), mapa.juncoes(), modo, enfases or [], formato)
    from .cenas import janelas
    cobertos = janelas(p)  # a cena começa e termina no quadro inteiro: sem zoom no trecho que encosta nela
    for item in itens:
        if any(item["ini"] < b and item["fim"] > a for a, b in cobertos):
            item["z"] = 1.0
    info = p.fontes[0].info
    w, h = tamanho_saida(info)
    saida = {"zoom": modo, "formato": formato, "enfases": enfases or [], "w": w, "h": h,
             "fps": [info["fps_num"], info["fps_den"]], "plano": itens}
    p.caminho("trabalho/zoom.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    p.marcar("zoom")
    com = sum(1 for i in itens if i["z"] > 1.0)
    texto = f"zoom {modo}: {com} trechos com zoom" if itens else "sem zoom neste estilo"
    # resumo só: o plano inteiro fica no zoom.json (vídeo longo tem centenas de trechos e gastaria o limite)
    return {"zoom": modo, "formato": formato, "enfases": enfases or [], "trechos_com_zoom": com,
            "arquivo": str(p.caminho("trabalho/zoom.json")), "texto": texto}


def _cmd_zoom(args):
    try:
        enf = [float(x) for x in args.enfase.split(",") if x.strip()] if args.enfase else []
    except ValueError:
        raise ErroBora("Use --enfase com tempos em segundos separados por vírgula, por exemplo: --enfase 12.4,33.0") from None
    r = gerar(carregar(pasta_projeto(args.projeto)), enf)
    return r if args.json else r["texto"]


def registrar(sub) -> None:
    c = sub.add_parser("zoom", help="planeja o zoom em cada corte e nas palavras de ênfase")
    c.add_argument("--projeto", required=True)
    c.add_argument("--enfase", default="", help="tempos (s) das palavras de ênfase no vídeo cortado, separados por vírgula")
    c.set_defaults(funcao=_cmd_zoom)
