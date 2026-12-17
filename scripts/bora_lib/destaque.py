"""Destaque: um pedaço da tela aumentado dentro de um quadro, com o resto desfocado e mais escuro; ou um texto grande
ao lado de quem fala.

Serve pra gravação de tela (a frase da resposta, o botão, o comando) e pra print: dá pra ler no celular.
O agente só diz quando (--de, --ate) e onde (--area, em frações da tela, usando o quadro com régua do
`cena quadro`). Sem --area, usa a área onde a tela mais mudou naquele momento (o zoom de tela guarda isso).

Com --texto (vídeo de quem fala pra câmera): o texto entra 2 quadros antes do som da palavra, no lado livre, com o
topo na linha dos olhos (olhos menos 1% da altura, medida já com o zoom), e a pessoa ganha um zoom leve por baixo
(zoom.py, zoom_texto_em) que a empurra pro outro lado. Cada linha (separe com "|") entra 4 quadros depois da outra.
"""
from __future__ import annotations

import json
import re

from .caminhos import ErroBora, escrever_texto, pasta_projeto
from .projeto import Projeto, carregar

FADE = 0.25
LARG_MAX, ALT_MAX = 0.84, 0.70  # tamanho máximo do quadro aumentado (fração da tela)
AUMENTO_MAX = 3.0
BORDA = 6
Y_CENTRO = 0.44  # um pouco acima do meio: a legenda fica embaixo


def _arq(p: Projeto):
    return p.caminho("trabalho/destaques.json")


def ler(p: Projeto) -> list[dict]:
    a = _arq(p)
    return json.loads(a.read_text(encoding="utf-8")) if a.exists() else []


def _gravar(p: Projeto, ds: list[dict]) -> None:
    a = _arq(p)
    a.parent.mkdir(parents=True, exist_ok=True)
    escrever_texto(a, json.dumps(sorted(ds, key=lambda d: d["de"]), ensure_ascii=False, indent=1) + "\n")


def _area_texto(texto: str) -> tuple[float, float, float, float]:
    try:
        x0, y0, x1, y1 = (float(v) for v in re.split(r"[,; ]+", texto.strip()))
    except ValueError:
        raise ErroBora("Use --area com 4 números de 0 a 1: esquerda,cima,direita,baixo (ex.: 0.30,0.40,0.75,0.62). "
                       "O quadro com régua do 'cena quadro' mostra a tela dividida em décimos.") from None
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ErroBora("A --area precisa ter esquerda < direita e cima < baixo, tudo entre 0 e 1.")
    return x0, y0, x1, y1


def _area_auto(p: Projeto, de: float, ate: float):
    from . import tela
    arq = p.caminho("trabalho/tela-atividade.npz")
    if not arq.exists():
        raise ErroBora("Pra achar a área sozinho, rode antes o 'zoom' (num estilo de gravação de tela). Ou diga a área com --area.")
    tempos, grades, _ = tela.ler_atividade(arq)
    caixa = tela.caixa_em(tempos, grades, de, max(1.0, ate - de))
    if caixa is None:
        raise ErroBora(f"Nada mudou na tela perto de {de:g} s pra eu achar a área. Diga a área com --area.")
    return caixa


TEXTO_TAM = 0.105  # altura da letra, em fração da altura do quadro (o papel "destaque" das notas da skill 4)
TEXTO_TAM_MIN = 0.05
COLUNAS = {"direita": (0.60, 0.965), "esquerda": (0.035, 0.40)}  # onde o texto pode ficar (fração da largura)
OLHOS_MENOS = 0.01  # topo do texto = linha dos olhos menos isso da altura
TOPO_SEM_ROSTO = 0.30
ANTES_Q, LINHA_Q = 2, 4  # quadros: entra antes do som da palavra; atraso de cada linha
COR_TEXTO = "#FFF8EC"  # creme: branco puro "estoura" em cima da pele
LETRA = 0.55  # largura média de uma letra maiúscula em negrito, em fração do tamanho (medido: Arial 0,54, Segoe UI 0,44)
TEXTO_MAX_LETRAS = 60


def _dur_texto(texto: str) -> float:
    """Tempo de ler em voz alta, com folga: 1 s + 0,35 s por palavra, de 1,6 s a 4 s."""
    return min(4.0, max(1.6, 1.0 + 0.35 * len(texto.replace("|", " ").split())))


def adicionar_texto(p: Projeto, de: float, ate: float | None, texto: str) -> dict:
    """Texto grande sobre quem fala. de = começo da palavra (segundos do vídeo cortado, do 'texto --palavras')."""
    from . import som
    texto = " ".join(texto.replace("{", "").replace("}", "").replace("\\", " ").split())
    if not texto.replace("|", "").replace("*", "").strip():
        raise ErroBora("O --texto está vazio. Escreva de 1 a 6 palavras, as que ela disse.")
    if len(texto) > TEXTO_MAX_LETRAS:
        raise ErroBora(f"Texto grande demais ({len(texto)} letras): use até {TEXTO_MAX_LETRAS}, de 1 a 6 palavras. "
                       "O resto ela já está falando.")
    if de < 0:
        raise ErroBora("Diga com --de o tempo (em segundos do vídeo cortado) da palavra em que o texto entra.")
    info = p.fontes[0].info
    quadro = info["fps_den"] / info["fps_num"]
    comeco = de
    voz = p.caminho("trabalho/voz.wav")
    if voz.exists():  # o reconhecimento de fala marca a palavra um pouco antes do som: o texto entra com o som
        db, limiar = som.volume_da_fala(voz)
        if len(db):
            comeco = som.comeco_real(de, db, limiar, de + 0.6)
    entra = max(0.0, comeco - ANTES_Q * quadro)
    ate = round(ate if ate is not None else comeco + _dur_texto(texto), 3)
    if ate - entra < 1.0:
        raise ErroBora("O texto precisa ficar pelo menos 1 segundo na tela, pra dar tempo de ler.")
    ds = [d for d in ler(p) if d["ate"] <= entra or d.get("entra", d["de"]) >= ate]
    novo = {"de": round(de, 3), "entra": round(entra, 3), "ate": ate, "texto": texto}
    _gravar(p, ds + [novo])
    from . import estilo, rosto
    try:
        tela = estilo.carregar(p.canal).formato == "tela"
    except ErroBora:
        tela = False
    if not tela and p.caminho("trabalho/edl.json").exists():
        rosto.garantir(p)  # a linha dos olhos (uma vez por corte)
    return novo


def textos(ds: list[dict]) -> list[dict]:
    return [d for d in ds if d.get("texto")]


def areas(ds: list[dict]) -> list[dict]:
    return [d for d in ds if d.get("area")]


def _quebrar(texto: str, cabe: int) -> list[str]:
    """Linhas do texto: as que a pessoa marcou com "|"; sem isso, quebra no meio se passar de 'cabe' letras."""
    if "|" in texto:
        return [l.strip() for l in texto.split("|") if l.strip()]
    pal = texto.split()
    if len(_limpo(texto)) <= cabe or len(pal) < 2:
        return [texto]
    melhor = min(range(1, len(pal)), key=lambda k: max(len(_limpo(" ".join(pal[:k]))), len(_limpo(" ".join(pal[k:])))))
    return [" ".join(pal[:melhor]), " ".join(pal[melhor:])]


def _limpo(t: str) -> str:
    return t.replace("*", "")


def lados(ts: list[dict], r: dict | None) -> list[dict]:
    """Cada texto com o lado livre: o oposto ao rosto (sem rosto, à direita)."""
    from . import rosto
    saida = []
    for d in ts:
        lado = d.get("lado")
        if lado not in COLUNAS:
            lado = "esquerda" if r is not None and rosto.em(r, (d["entra"] + d["ate"]) / 2)["cx"] > 0.55 else "direita"
        saida.append(dict(d, lado=lado))
    return saida


def ass_textos(ts: list[dict], w: int, h: int, fps: float, fonte: str, cor_destaque: str, saida,
               r: dict | None = None, plano: list[dict] | None = None):
    """Arquivo ASS dos textos grandes (ts já com o lado, de lados()). r: trilha do rosto (rosto.ler); plano: o plano
    de zoom, pra achar onde os olhos ficam com o zoom do momento. *palavra* sai na cor do canal."""
    from . import rosto, zoom
    from .legenda import _tempo, cor_ass
    pts = rosto.pontos(r) if r is not None else None
    creme, dest = cor_ass(COR_TEXTO), cor_ass(cor_destaque)
    k = min(w, h) / 1080
    linhas = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 2",
              "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
              "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
              "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
              "MarginR, MarginV, Encoding",
              f"Style: Texto,{fonte},{round(TEXTO_TAM * h)},{creme},{creme},&H00000000,&H90000000,-1,0,0,0,100,100,0,0,"
              f"1,{max(2, round(4 * k))},{max(1, round(3 * k))},4,0,0,0,1",
              "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for d in ts:
        x0, x1 = COLUNAS[d["lado"]]
        larg = (x1 - x0) * w
        tam = TEXTO_TAM * h
        partes = _quebrar(d["texto"].upper(), int(larg / (tam * LETRA)))
        maior = max(len(_limpo(l)) for l in partes)
        tam = max(TEXTO_TAM_MIN * h, min(tam, larg / (maior * LETRA)))
        if r is not None:
            meio = min(d["ate"], d["entra"] + zoom.TEXTO_SOBE_S)  # quando o zoom sob o texto chega
            z, _, cima = zoom.enquadramento(plano or [], meio, pts, ts)
            topo = (rosto.em(r, meio)["olhos"] - cima) * z - OLHOS_MENOS
        else:
            topo = TOPO_SEM_ROSTO
        alto = tam * 1.05
        topo = min(max(0.08 * h, topo * h), 0.78 * h - alto * len(partes))  # acima da legenda, abaixo do alto da tela
        an, px = (4, round(x0 * w)) if d["lado"] == "direita" else (6, round(x1 * w))
        for i, l in enumerate(partes):
            ini = d["entra"] + i * LINHA_Q / fps
            pinta = [False]

            def troca(_m):
                pinta[0] = not pinta[0]
                return f"{{\\c{dest}&}}" if pinta[0] else f"{{\\c{creme}&}}"
            corpo = re.sub(r"\*", troca, l)
            y = round(topo + alto * (i + 0.5))
            anim = ("\\fad(70,160)\\fscx72\\fscy72\\t(0,120,0.6,\\fscx106\\fscy106)"
                    "\\t(120,230,\\fscx100\\fscy100)")
            linhas.append(f"Dialogue: 2,{_tempo(ini)},{_tempo(d['ate'])},Texto,,0,0,0,,"
                          f"{{\\an{an}\\pos({px},{y})\\fs{int(tam)}{anim}}}{corpo}")
    return escrever_texto(saida, "\n".join(linhas) + "\n")


def adicionar(p: Projeto, de: float, ate: float, area: str | None = None) -> dict:
    if not 0 <= de < ate:
        raise ErroBora("Diga o trecho com --de e --ate em segundos do vídeo cortado, o fim depois do começo.")
    if ate - de < 1.0:
        raise ErroBora("O destaque precisa de pelo menos 1 segundo, pra dar tempo de ler.")
    x0, y0, x1, y1 = _area_texto(area) if area else _area_auto(p, de, ate)
    if (x1 - x0) > 0.8 and (y1 - y0) > 0.8:
        raise ErroBora("Essa área é quase a tela inteira: não tem o que aumentar. Escolha um pedaço menor.")
    ds = [d for d in ler(p) if d["ate"] <= de or d["de"] >= ate]  # um novo por cima de outro troca o antigo
    novo = {"de": round(de, 3), "ate": round(ate, 3), "area": [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]}
    _gravar(p, ds + [novo])
    return novo


def filtros(ds: list[dict], entrada: str, base: str, w: int, h: int, cor: str = "white") -> tuple[list[str], str, list[str]]:
    """Linhas do filtergraph. 'entrada' é o vídeo antes do zoom (de onde sai o recorte); 'base', o vídeo que vai pra tela.
    Devolve (linhas, rótulo final, rótulos que a 'entrada' precisa dar com split).

    Sem trim nos ramos: um ramo que só soltasse quadro no meio do vídeo faria o split guardar na memória tudo até
    lá (no teste real, acabou a memória). Os ramos andam junto com o vídeo; o desfoque só liga dentro da janela."""
    ds = areas(ds)
    if not ds:
        return [], base, []
    janelas = "+".join(f"between(t,{d['de']:.3f},{d['ate']:.3f})" for d in ds)
    linhas = [f"[{base}]boxblur=22:2:enable='{janelas}',eq=brightness=-0.2:enable='{janelas}'[dfundo]"]
    precisa, atual = [], "dfundo"
    for i, d in enumerate(ds):
        de, ate = d["de"], d["ate"]
        x0, y0, x1, y1 = d["area"]
        cw, ch = max(16, round((x1 - x0) * w / 2) * 2), max(16, round((y1 - y0) * h / 2) * 2)
        cx, cy = round(x0 * w), round(y0 * h)
        k = max(1.0, min(LARG_MAX * w / cw, ALT_MAX * h / ch, AUMENTO_MAX))
        sw, sh = round(cw * k / 2) * 2, round(ch * k / 2) * 2
        fx, fy = (w - sw) // 2 - BORDA, max(0, round(Y_CENTRO * h - sh / 2) - BORDA)
        fades = f"fade=t=in:st={de:.3f}:d={FADE}:alpha=1,fade=t=out:st={ate - FADE:.3f}:d={FADE}:alpha=1"
        r = f"dst{i}"
        precisa.append(r)
        linhas.append(f"[{r}]crop={cw}:{ch}:{cx}:{cy},scale={sw}:{sh}:flags=bicubic,"
                      f"pad={sw + 2 * BORDA}:{sh + 2 * BORDA}:{BORDA}:{BORDA}:color={cor},format=yuva420p,{fades}[dfrente{i}]")
        linhas.append(f"[{atual}][dfrente{i}]overlay={fx}:{fy}:enable='between(t,{de:.3f},{ate:.3f})'[dfim{i}]")
        atual = f"dfim{i}"
    return linhas, atual, precisa


def _cmd(args):
    p = carregar(pasta_projeto(args.projeto))
    if args.limpar:
        _gravar(p, [])
        return "Tirei todos os destaques. Rode o finalizar de novo pra valer."
    if args.tirar is not None:
        ds = ler(p)
        if not 1 <= args.tirar <= len(ds):
            raise ErroBora(f"Não tem o destaque {args.tirar}. Veja a lista com: destaque --projeto \"{p.nome}\".")
        ds.pop(args.tirar - 1)
        _gravar(p, ds)
    elif args.texto:
        if args.de is None:
            raise ErroBora("Diga com --de o tempo da palavra em que o texto entra (segundos do vídeo cortado).")
        adicionar_texto(p, args.de, args.ate, args.texto)
    elif args.de is not None or args.ate is not None:
        if args.de is None or args.ate is None:
            raise ErroBora("Diga o começo e o fim: --de e --ate.")
        adicionar(p, args.de, args.ate, args.area)
    ds = ler(p)
    if args.json:
        return {"destaques": ds}
    if not ds:
        return "Nenhum destaque neste vídeo."
    linhas = [f"  {k}. {d.get('entra', d['de']):g} s a {d['ate']:g} s, " + (f"texto \"{d['texto']}\"" if d.get("texto") else
              f"área {', '.join(f'{v:.2f}' for v in d['area'])}") for k, d in enumerate(ds, 1)]
    return "Destaques:\n" + "\n".join(linhas) + "\nRode o finalizar (ou a prévia) pra ver no vídeo."


def registrar(sub) -> None:
    c = sub.add_parser("destaque", help="aumenta um pedaço da tela num quadro e desfoca o resto, ou põe um texto grande ao lado de quem fala")
    c.add_argument("--projeto", required=True)
    c.add_argument("--de", type=float, help="começo, em segundos do vídeo cortado")
    c.add_argument("--ate", type=float, help="fim, em segundos do vídeo cortado")
    c.add_argument("--area", help="esquerda,cima,direita,baixo de 0 a 1 (veja no 'cena quadro'); sem ela, acha sozinho onde a tela mudou")
    c.add_argument("--texto", help="texto grande ao lado de quem fala (1 a 6 palavras; | quebra a linha, *palavra* na cor do canal); --de = tempo da palavra")
    c.add_argument("--tirar", type=int, help="tira o destaque com esse número")
    c.add_argument("--limpar", action="store_true", help="tira todos")
    c.set_defaults(funcao=_cmd)
