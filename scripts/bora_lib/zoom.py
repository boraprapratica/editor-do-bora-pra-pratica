"""Plano de zoom: entra um pouco no quadro a cada corte (esconde o pulo) e, no estilo dinâmico, dá um soco nas palavras de ênfase.

O plano diz, na linha do tempo da SAÍDA, quando o zoom é 1,00 e quando é maior. O ffmpeg aplica tudo com o filtro
zoompan, dentro do único passo final de renderização. Com o rosto achado (rosto.py), o zoom aproxima do rosto e
segura o topo da cabeça; cada texto grande (destaque --texto) soma um zoom leve e empurra a pessoa pro outro lado.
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


Z_MAX = 1.4  # zoom do corte + ênfase + texto nunca passa disso
# zoom sob o texto (papel "destaque" das notas da skill 4): 1 -> 1,15 em 0,75 s (saída cúbica), deriva até 1,17 e volta
# a 1 nos últimos 0,58 s; a pessoa anda pro lado oposto ao texto 0,45 x o zoom do texto
Z_TEXTO, Z_DERIVA = 0.15, 0.02
TEXTO_SOBE_S, TEXTO_DESCE_S = 0.75, 0.58
TEXTO_JUNTA_S = 1.0  # textos a menos disso um do outro viram uma janela só (o zoom segura entre eles)
DESLOCA = 0.45


def janelas_texto(textos: list[dict]) -> list[tuple[float, float, int]]:
    """(começo, fim, lado) do zoom sob o texto. lado = +1 com o texto à direita (a pessoa vai pra esquerda), -1 à
    esquerda. Textos do mesmo lado a menos de TEXTO_JUNTA_S um do outro viram uma janela só."""
    saida: list[list] = []
    for d in sorted(textos, key=lambda d: d["entra"]):
        lado = -1 if d.get("lado") == "esquerda" else 1
        if saida and saida[-1][2] == lado and d["entra"] - saida[-1][1] < TEXTO_JUNTA_S:
            saida[-1][1] = max(saida[-1][1], d["ate"])
        else:
            saida.append([d["entra"], d["ate"], lado])
    return [(a, b, lado) for a, b, lado in saida if b > a]


def _rampas(a: float, b: float) -> tuple[float, float]:
    """Subida e descida do zoom sob o texto; em janela curta, cada uma fica com no máximo 1/3 dela."""
    return min(TEXTO_SOBE_S, (b - a) / 3), min(TEXTO_DESCE_S, (b - a) / 3)


def _suave(s: float) -> float:
    return s * s * (3 - 2 * s)


def zoom_texto_em(a: float, b: float, t: float) -> float:
    """Quanto o texto soma no zoom no tempo t (0 fora da janela)."""
    sobe, desce = _rampas(a, b)
    if not a <= t < b:
        return 0.0
    p = min(1.0, (t - a) / sobe)
    d = min(1.0, max(0.0, (t - a - sobe) / max(b - a - sobe - desce, 1e-3)))
    f = min(1.0, max(0.0, (t - (b - desce)) / desce))
    return (Z_TEXTO * (1 - (1 - p) ** 3) + Z_DERIVA * _suave(d)) * (1 - _suave(f))


def _expr_texto(a: float, b: float, var: str = "in_time") -> str:
    sobe, desce = _rampas(a, b)
    p = f"clip(({var}-{a:.4f})/{sobe:.4f},0,1)"
    d = f"clip(({var}-{a + sobe:.4f})/{max(b - a - sobe - desce, 1e-3):.4f},0,1)"
    f = f"clip(({var}-{b - desce:.4f})/{desce:.4f},0,1)"
    suave = lambda s: f"{s}*{s}*(3-2*{s})"  # noqa: E731
    return f"({Z_TEXTO}*(1-pow(1-{p},3))+{Z_DERIVA}*{suave(d)})*(1-{suave(f)})*gte({var},{a:.4f})*lt({var},{b:.4f})"


def _expr_linha(pts: list[tuple[float, float]], var: str = "in_time") -> str:
    """Curva que liga os pontos (t, v) em linha reta; antes do 1º e depois do último, fica parada."""
    termos = []
    for (ta, va), (tb, vb) in zip(pts, pts[1:]):
        if abs(vb - va) > 1e-6:
            termos.append(f"{vb - va:.4f}*clip(({var}-{ta:.4f})/{max(tb - ta, 1e-3):.4f},0,1)")
    return f"{pts[0][1]:.4f}" + ("+" + soma_em_arvore(termos) if termos else "")


def _linha_em(pts: list[tuple[float, float]], t: float) -> float:
    v = pts[0][1]
    for (ta, va), (tb, vb) in zip(pts, pts[1:]):
        v += (vb - va) * min(1.0, max(0.0, (t - ta) / max(tb - ta, 1e-3)))
    return v


CENTRO_PADRAO = {"px": [(0.0, 0.5)], "py": [(0.0, 1 / 3)]}  # sem rosto: meio da largura, 1/3 da altura (como antes)


def filtro_zoompan(plano: list[dict], w: int, h: int, fps_num: int, fps_den: int, rosto: dict | None = None,
                   textos: list[dict] = ()) -> str:
    """Um único filtro `zoompan=...` (sem rótulos) para entrar no filtergraph depois do concat e antes da legenda.

    Devolve "" quando o plano não tem zoom nem texto (o chamador não deve inserir nada).
    - Tempo: usa `in_time` (segundos do quadro de entrada; existe no zoompan do ffmpeg 9, conferido no teste real).
    - d=1: um quadro de saída por quadro de entrada, então a duração e a sincronia não mudam. s=WxH mantém o tamanho.
    - Cada intervalo com zoom soma `(Z-1)*gte(in_time,a)*lt(in_time,b)`. Os limites andam meio quadro para trás,
      para um quadro exatamente na junção nunca cair no intervalo errado nem somar dois (between() é fechado nos dois lados).
    - Cada texto grande soma o zoom sob o texto (zoom_texto_em) e empurra a pessoa pro outro lado.
    - x/y: o ponto que fica parado é o meio do rosto (na largura) e o topo da cabeça (na altura), seguindo a trilha
      lisa do rosto (rosto = pontos(); sem rosto, o meio da largura e 1/3 da altura). Assim o zoom aproxima do rosto e
      nunca corta a cabeça. O clip só segura o caso raro de o empurrão do texto passar da borda.
    - A expressão vai entre aspas simples, porque tem vírgulas; no arquivo de filtro não há limite de tamanho.
    - A soma vai em árvore (soma_em_arvore): em fila, o ffmpeg 9 recusa a partir de 98 trechos com zoom.
    """
    termos = [(p["z"] - 1, p["ini"], p["fim"]) for p in plano if p["z"] > 1.0]
    janelas = janelas_texto(list(textos))
    if not termos and not janelas:
        return ""
    meio = fps_den / (2 * fps_num)
    partes = [f"{dz:.4f}*gte(in_time,{a - meio:.6f})*lt(in_time,{b - meio:.6f})" for dz, a, b in termos]
    partes += [_expr_texto(a, b) for a, b, _ in janelas]
    z = f"min({Z_MAX},1+{soma_em_arvore(partes)})"
    c = rosto or CENTRO_PADRAO
    px, py = _expr_linha(c["px"]), _expr_linha(c["py"])
    sx = soma_em_arvore([f"{lado * DESLOCA:.3f}*{_expr_texto(a, b)}" for a, b, lado in janelas]) if janelas else "0"
    return (f"zoompan=z='{z}':x='clip(({px})*(iw-iw/zoom)+({sx})*iw/zoom,0,iw-iw/zoom)'"
            f":y='clip(({py})*(ih-ih/zoom),0,ih-ih/zoom)':d=1:s={w}x{h}:fps={fps_num}/{fps_den}")


def enquadramento(plano: list[dict], t: float, rosto: dict | None = None, textos: list[dict] = ()) -> tuple[float, float, float]:
    """(zoom, esquerda, cima) do recorte no tempo t, em frações da tela: a mesma conta do filtro_zoompan, em Python
    (pra pôr o texto na linha dos olhos já com o zoom e pra conferir o filtro)."""
    janelas = janelas_texto(list(textos))
    z = min(Z_MAX, zoom_em(plano, t) + sum(zoom_texto_em(a, b, t) for a, b, _ in janelas))
    c = rosto or CENTRO_PADRAO
    sx = sum(lado * DESLOCA * zoom_texto_em(a, b, t) for a, b, lado in janelas)
    livre = 1 - 1 / z
    x = min(livre, max(0.0, _linha_em(c["px"], t) * livre + sx / z))
    y = min(livre, max(0.0, _linha_em(c["py"], t) * livre))
    return z, x, y


def zoom_em(plano: list[dict], t: float) -> float:
    """O zoom do plano no tempo t da saída (1,0 fora dos intervalos)."""
    return next((float(i["z"]) for i in plano if i["ini"] <= t < i["fim"]), 1.0)


def recorte_zoom(z: float, w: int, h: int, x: float | None = None, y: float | None = None) -> list[str]:
    """Filtros que fazem num quadro parado o mesmo enquadramento do zoompan. x, y: esquerda e cima do recorte em
    frações da tela (do enquadramento()); sem eles, o centro na horizontal e 1/3 da altura."""
    if z <= 1.0:
        return []
    cw, ch = round(w / z), round(h / z)
    cx = (w - cw) // 2 if x is None else min(w - cw, max(0, round(x * w)))
    cy = (h - ch) // 3 if y is None else min(h - ch, max(0, round(y * h)))
    return [f"crop={cw}:{ch}:{cx}:{cy}", f"scale={w}:{h}"]


def plano_tela(p: Projeto, mapa) -> list[dict]:
    """Gravação de tela: acha onde a ação acontece e aproxima ali (veja tela.py)."""
    from . import tela
    from .cenas import janelas
    from .edl import carregar_segmentos
    fontes = {f.id: f for f in p.fontes}
    trechos, acum = [], 0.0
    for s in carregar_segmentos(p):
        i = fontes[s.fonte].info
        passo = i["fps_den"] / i["fps_num"]
        dur = (s.q_fim - s.q_ini) * passo
        if dur > 0:
            trechos.append((fontes[s.fonte].arquivo, s.q_ini * passo, dur, acum))
        acum += dur
    print("Procurando onde a ação acontece na tela...", file=sys.stderr, flush=True)
    tempos, grades, trocas = tela.atividade(trechos, fontes)
    tela.salvar_atividade(p.caminho("trabalho/tela-atividade.npz"), tempos, grades, trocas)
    from . import focos
    focos.gerar(p, trechos, mapa.duracao(), janelas(p))
    w, h = tamanho_saida(p.fontes[0].info)
    return tela.planejar(tempos, grades, trocas, mapa.duracao(), w / h, janelas(p), mapa.juncoes())


def gerar(p: Projeto, enfases: list[float] | None = None, tela_parada: bool = False) -> dict:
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
    chaves = plano_tela(p, mapa) if formato == "tela" and not tela_parada else []
    no_rosto = False
    if formato == "rosto" and any(i["z"] > 1.0 for i in itens):
        from . import rosto
        no_rosto = rosto.garantir(p) is not None
    saida = {"zoom": modo, "formato": formato, "enfases": enfases or [], "w": w, "h": h,
             "fps": [info["fps_num"], info["fps_den"]], "plano": itens, "tela": chaves, "rosto": no_rosto}
    p.caminho("trabalho/zoom.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    p.marcar("zoom")
    com = sum(1 for i in itens if i["z"] > 1.0)
    texto = f"zoom {modo}: {com} trechos com zoom" if itens else "sem zoom neste estilo"
    if com and formato == "rosto":
        texto += ", mirando o rosto (sem cortar a cabeça)" if no_rosto else ", mirando o meio da tela (não achei o rosto)"
    if formato == "tela":
        perto = sum(1 for a, b in zip(chaves, chaves[1:]) if b["z"] > 1 and (b["z"], b["cx"], b["cy"]) != (a["z"], a["cx"], a["cy"]))
        com = perto
        texto = (f"zoom de tela: aproxima {perto} vezes onde a ação acontece, pra dar pra ler" if perto else
                 "zoom de tela: nada pra aproximar (a ação ocupa a tela toda)") if not tela_parada else "zoom de tela desligado"
    # resumo só: o plano inteiro fica no zoom.json (vídeo longo tem centenas de trechos e gastaria o limite)
    return {"zoom": modo, "formato": formato, "enfases": enfases or [], "trechos_com_zoom": com, "rosto": no_rosto,
            "arquivo": str(p.caminho("trabalho/zoom.json")), "texto": texto}


def _cmd_zoom(args):
    try:
        enf = [float(x) for x in args.enfase.split(",") if x.strip()] if args.enfase else []
    except ValueError:
        raise ErroBora("Use --enfase com tempos em segundos separados por vírgula, por exemplo: --enfase 12.4,33.0") from None
    r = gerar(carregar(pasta_projeto(args.projeto)), enf, tela_parada=args.tela == "parado")
    return r if args.json else r["texto"]


def registrar(sub) -> None:
    c = sub.add_parser("zoom", help="planeja o zoom em cada corte e nas palavras de ênfase")
    c.add_argument("--projeto", required=True)
    c.add_argument("--enfase", default="", help="tempos (s) das palavras de ênfase no vídeo cortado, separados por vírgula")
    c.add_argument("--tela", choices=("segue", "parado"), default="segue",
                   help="gravação de tela: 'segue' aproxima onde a ação acontece (padrão); 'parado' deixa a tela inteira")
    c.set_defaults(funcao=_cmd_zoom)
