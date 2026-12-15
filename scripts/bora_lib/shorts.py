"""Shorts tirados de um vídeo longo: o Claude lê a transcrição, escolhe os trechos, e daqui sai cada Short em pé (9:16), com a
pessoa no quadro, pausas cortadas, título, legenda de uma linha e as mesmas peças das cenas."""
from __future__ import annotations

import dataclasses
import json
import re
import shutil
import sys
from fractions import Fraction
from pathlib import Path

from . import cenas, cortes, edl, estilo as estilo_mod, sons
from .caminhos import ErroBora, escrever_texto, pasta_projeto, rodar, slug
from .midia import Info
from .projeto import Projeto, carregar

W, H = 1080, 1920
DUR_MIN, DUR_MAX = 8.0, 180.0
FOLGA_ANTES_S, FOLGA_DEPOIS_S = .07, .16  # silêncio que fica antes e depois da fala em cada corte
CAIXA = {"x": 40, "y": 452, "w": 1000, "h": 960, "r": 44, "b": 6}  # entre o título e a legenda
ZOOMS = (1.0, 1.09)  # cada corte alterna a distância: disfarça o pulo da imagem
ESQUELETO = """// O Short já sai com o título, a pessoa em pé e a legenda. Troque o título e, se ajudar, ponha peças e B.impacto.
function desenhar(B, W, H) {
  B.titulo("LINHA DE CIMA", "LINHA DE BAIXO");
}
"""


def pasta_short(p: Projeto, nome: str) -> Path:
    return p.pasta / "shorts" / slug(nome)


def _palavras(p: Projeto) -> list[dict]:
    arq = p.caminho("trabalho/palavras.json")
    if not arq.exists():
        raise ErroBora("Ainda não tem transcrição neste projeto. Rode o comando 'transcrever' primeiro.")
    return json.loads(arq.read_text(encoding="utf-8"))


def ler_trechos(texto: str, palavras: list[dict]) -> list[tuple[str, list[dict]]]:
    """"12:30.4-12:58, f2 1:10-1:22" vira [(fonte, palavras do trecho)], na ordem escrita (o gancho pode vir do fim)."""
    from .transcricao import ler_tempo
    por_fonte: dict[str, list[dict]] = {}
    for w in sorted(palavras, key=lambda w: w["ini"]):
        por_fonte.setdefault(w.get("fonte", "f1"), []).append(w)
    saida = []
    for parte in [x.strip() for x in texto.split(",") if x.strip()]:
        m = re.fullmatch(r"(?:(f\d+)\s+)?([\d:.]+)\s*-\s*([\d:.]+)", parte)
        if not m:
            raise ErroBora(f"Não entendi o trecho '{parte}'. O formato é começo-fim, separados por vírgula: 12:30.4-12:58, 13:10-13:22.")
        fonte = m[1] or next(iter(por_fonte), "f1")
        a, b = ler_tempo(m[2]), ler_tempo(m[3])
        ws = [w for w in por_fonte.get(fonte, []) if a - .06 <= w["ini"] and w["ini"] < b - .02]
        if b <= a or not ws:
            raise ErroBora(f"O trecho '{parte}' não tem nenhuma fala. Confira os tempos com: texto --palavras.")
        saida.append((fonte, ws))
    if not saida:
        raise ErroBora("Diga os trechos do Short: --trechos \"12:30.4-12:58\".")
    return saida


def ponto_de_corte(en: cortes.Energia | None, t: float, lo: float, hi: float, comeco: bool) -> tuple[float, bool]:
    """O melhor lugar pra cortar perto de t, entre lo e hi, e se ele é limpo. O tempo das palavras erra até 0,2 s: quem manda é o
    som. Com silêncio, corta nele, com uma folga até a palavra. Sem silêncio, corta no ponto mais baixo (a boca fechada antes de
    um p, t, c), que emenda sem estalo."""
    h = cortes.PASSO_ENERGIA_S
    a, b = max(0, round(lo / h)), round(hi / h)
    if en is None or b - a < 4 or b > len(en.db):
        return t, en is None
    quietos = [(x, y) for x, y in cortes._trechos_quietos(en, a, b)]
    if quietos:
        x, y = min(quietos, key=lambda q: 0 if q[0] * h <= t <= q[1] * h else min(abs(t - q[0] * h), abs(t - q[1] * h)))
        return (max(x * h, y * h - FOLGA_ANTES_S) if comeco else min(y * h, x * h + FOLGA_DEPOIS_S)), True
    k = min(range(a, b - 2), key=lambda k: sum(en.db[k:k + 3]) / 3 + abs(k * h + .015 - t) * 12)
    return k * h + .015, sum(en.db[k:k + 3]) / 3 <= en.limiar + 10


def juntar_vizinhos(trechos, palavras: list[dict]):
    """Trechos que continuam um no outro viram um só: cortar e colar no mesmo lugar repetiria um pedaço de palavra."""
    ordem = {id(w): k for k, w in enumerate(sorted(palavras, key=lambda w: (w.get("fonte", "f1"), w["ini"])))}
    saida = []
    for fonte, ws in trechos:
        if saida and saida[-1][0] == fonte and ordem[id(ws[0])] == ordem[id(saida[-1][1][-1])] + 1:
            saida[-1] = (fonte, saida[-1][1] + ws)
        else:
            saida.append((fonte, list(ws)))
    return saida


def limites(trechos, palavras: list[dict], energias: dict) -> tuple[list[tuple[float, float]], list[str]]:
    """(começo, fim) de cada trecho no som de verdade, e os avisos de emenda colada."""
    por_fonte: dict[str, list[dict]] = {}
    for w in sorted(palavras, key=lambda w: w["ini"]):
        por_fonte.setdefault(w.get("fonte", "f1"), []).append(w)
    saida, av = [], []
    for fonte, ws in trechos:
        todas, en = por_fonte[fonte], energias.get(fonte)
        k0, k1 = next(k for k, w in enumerate(todas) if w is ws[0]), next(k for k, w in enumerate(todas) if w is ws[-1])
        antes, depois = todas[k0 - 1] if k0 else None, todas[k1 + 1] if k1 + 1 < len(todas) else None
        t = ws[0]["ini"]
        a, bom = ponto_de_corte(en, t, max(antes["ini"] + .05, t - .6) if antes else max(0.0, t - .6), min(t + .15, ws[0]["fim"]), True)
        if not bom:
            av.append(f"o começo em {t:.2f} (\"{ws[0]['palavra']}\") está colado na palavra de antes. Comece em outra palavra, depois de um respiro.")
        t = max(ws[-1]["fim"], ws[-1]["ini"] + .06)
        b, bom = ponto_de_corte(en, t, max(ws[-1]["ini"] + .06, t - .15), min(depois["ini"] + .24, t + .6) if depois and depois["ini"] + .24 > t + .05 else t + .4, False)
        if not bom:
            av.append(f"o fim em {t:.2f} (\"{ws[-1]['palavra']}\") está colado na palavra de depois. Termine em outra palavra, antes de um respiro.")
        saida.append((a if en else max(0.0, a - FOLGA_ANTES_S), b if en else b + FOLGA_DEPOIS_S))
    return saida, av


def segmentos(trechos, infos: dict[str, Info], ritmo: str, energias: dict, lims: list[tuple[float, float]]) -> list[edl.Segmento]:
    """Quadros de cada pedaço, já sem as pausas longas de dentro dos trechos."""
    saida = []
    for (fonte, ws), (a, b) in zip(trechos, lims):
        i = infos[fonte]
        b = min(i.dur, b)
        fora = [(x, y) for f, x, y in cortes.pausas(ws, ritmo, {}, energias) if f == ws[0].get("fonte", "") and x > a and y < b]
        pos = a
        for x, y in sorted(fora) + [(b, b)]:
            q0, q1 = round(pos * i.fps), round(x * i.fps)
            if q1 - q0 >= 4:
                saida.append(edl.Segmento(fonte, q0, q1))
            pos = y
    return saida


def ouvir(pasta: Path, esperado: list[str]) -> tuple[str, list[str]]:
    """Transcreve o áudio já cortado e compara com o que devia estar lá. Devolve (o que ouviu, o que faltou ou sobrou)."""
    import difflib
    from . import transcricao
    from .frases import _norma
    wav = pasta / "ouvir.wav"
    rodar(["ffmpeg", "-v", "error", "-y", "-i", pasta / "voz.wav", "-ar", "16000", "-ac", "1", wav])
    try:
        ouvi = [w["palavra"] for w in transcricao.transcrever_fonte(wav, pasta / "ouvir.json")]
    finally:
        wav.unlink(missing_ok=True)
        (pasta / "ouvir.json").unlink(missing_ok=True)
        shutil.rmtree(pasta / "pedacos-ouvir", ignore_errors=True)
    a, b = [_norma(w) for w in esperado], [_norma(w) for w in ouvi]
    dif = []
    for tipo, a0, a1, b0, b1 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        x, y = "".join(a[a0:a1]), "".join(b[b0:b1])
        perto = abs(len(x) - len(y)) <= 3 and (x in y or y in x)  # "tá" e "está", "por" e "porque", um "o" a menos: é a mesma fala
        if tipo != "equal" and not perto and len(x) > 3 and difflib.SequenceMatcher(None, x, y).ratio() < .72:
            dif.append(f"depois de \"{' '.join(esperado[max(0, a0 - 3):a0])}\": devia ter \"{' '.join(esperado[a0:a1])}\", ouvi \"{' '.join(ouvi[b0:b1])}\"")
    return " ".join(ouvi), dif


def _palavras_no_short(trechos, segs: list[edl.Segmento], infos: dict[str, Info]) -> list[dict]:
    """As palavras no tempo do Short. Cada trecho casa com os seus segmentos, na ordem: um trecho pode se repetir."""
    saida, k, pos = [], 0, 0.0
    for fonte, ws in trechos:
        fps, feitas = infos[fonte].fps, set()
        while k < len(segs) and segs[k].fonte == fonte and segs[k].q_ini / fps <= ws[-1]["fim"] and segs[k].q_fim / fps >= ws[0]["ini"]:
            s = segs[k]
            ini, fim = s.q_ini / fps, s.q_fim / fps
            for n, w in enumerate(ws):
                if n not in feitas and w["ini"] < fim - .02 and w["fim"] > ini + .02:
                    feitas.add(n)
                    saida.append({"p": w["palavra"].strip(), "t": round(pos + max(0.0, w["ini"] - ini), 3),
                                  "f": round(pos + min(fim, w["fim"]) - ini, 3)})
            pos += fim - ini
            k += 1
            if len(feitas) == len(ws):
                break
    return saida


def recorte(i: Info, rosto: tuple[float, float], layout: str, zoom: float) -> str:
    """Filtro do enquadramento: "caixa" (quase quadrada, no meio), "cheia" (em pé, tela toda) ou "quadro" (o vídeo deitado inteiro)."""
    if layout == "quadro":
        return f"crop=iw/{zoom}:ih/{zoom}:(iw-ow)*{rosto[0]}:(ih-oh)*{rosto[1]},scale={W}:{_alt_quadro(i)}:flags=lanczos,setsar=1"
    w, h = (CAIXA["w"], CAIXA["h"]) if layout == "caixa" else (W, H)
    alt = min(1.0, (i.w * h / w) / i.h) / zoom  # vídeo que já está em pé entra inteiro
    larg = alt * i.h * w / h / i.w
    x = min(max(rosto[0] - larg / 2, 0), 1 - larg)
    y = min(max(rosto[1] - alt * .40, 0), 1 - alt)
    return f"crop=iw*{larg:.5f}:ih*{alt:.5f}:iw*{x:.5f}:ih*{y:.5f},scale={w}:{h}:flags=lanczos,setsar=1"


def _alt_quadro(i: Info) -> int:
    return round(W * i.h / i.w / 2) * 2


def _video(p: Projeto, segs: list[edl.Segmento], infos: dict[str, Info], rosto, layout: str, fps: Fraction, saida: Path) -> None:
    from .render import cadeia_quadro
    tmp = saida.parent / "trechos"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    arqs = {f.id: f.arquivo for f in p.fontes}
    try:
        for k, s in enumerate(segs):
            i = infos[s.fonte]
            n = round((s.q_fim - s.q_ini) / i.fps * fps)
            info = {f.id: f.info for f in p.fontes}[s.fonte]
            passos = [f"fps={i.fps_num}/{i.fps_den}:start_time=0", "tpad=stop_mode=clone:stop=8", *([] if Fraction(i.fps_num, i.fps_den) == fps else [f"fps={fps.numerator}/{fps.denominator}"]),
                      *cadeia_quadro(info, (i.w // 2 * 2, i.h // 2 * 2)), recorte(i, rosto, layout, ZOOMS[k % 2])]
            rodar(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, (s.q_ini - .25) / i.fps):.5f}", "-i", arqs[s.fonte], "-an", "-vf", ",".join(passos),
                   "-frames:v", n, "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-bf", "0", "-pix_fmt", "yuv420p", tmp / f"{k:04d}.mkv"])
        (tmp / "lista.txt").write_text("".join(f"file '{k:04d}.mkv'\n" for k in range(len(segs))), encoding="utf-8")
        rodar(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", tmp / "lista.txt", "-c", "copy", saida])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def novo(p: Projeto, nome: str, texto_trechos: str, rosto: tuple[float, float] = (.5, .4), layout: str = "caixa",
         cores: tuple[str, str, str] | None = None, fonte: str | None = None, visual: str | None = None) -> dict:
    infos = {f.id: Info.de_dict(f.info) for f in p.fontes}
    palavras = _palavras(p)
    trechos = juntar_vizinhos(ler_trechos(texto_trechos, palavras), palavras)
    try:
        ritmo = estilo_mod.carregar(p.canal).ritmo
    except ErroBora:
        ritmo = "medio"
    energias = cortes.energias_do_projeto(p)
    lims, av = limites(trechos, palavras, energias)
    segs = segmentos(trechos, infos, ritmo, energias, lims)
    primeira = infos[trechos[0][0]]
    fps = Fraction(primeira.fps_num, primeira.fps_den)
    quadros = sum(round((s.q_fim - s.q_ini) / infos[s.fonte].fps * fps) for s in segs)
    dur = float(quadros / fps)
    if not DUR_MIN <= dur <= DUR_MAX:
        raise ErroBora(f"O Short precisa ter de {DUR_MIN:.0f} a {DUR_MAX:.0f} segundos (esses trechos dão {dur:.1f} s).")
    pasta = pasta_short(p, nome)
    c = {"versao": 1, "nome": nome, "projeto": p.nome, "short": True, "trechos": texto_trechos, "de": 0.0, "dur": dur, "q_ini": 0, "q_fim": quadros,
         "w": W, "h": H, "fps": [fps.numerator, fps.denominator], "video": True, "rosto": [.5, .4], "layout": layout,
         **cenas.aparencia(visual, p.canal, cores, fonte),
         "palavras": _palavras_no_short(trechos, segs, infos), "aprovada": False, "legenda": True}
    if layout == "caixa":
        c["eu0"] = CAIXA
    elif layout == "quadro":
        alt = _alt_quadro(primeira)
        c["eu0"] = {"x": 0, "y": round(H * .46 - alt / 2), "w": W, "h": alt}
    r = cenas._base(pasta, c)
    if (pasta / "cena.js").read_text(encoding="utf-8") == cenas.ESQUELETO:
        escrever_texto(pasta / "cena.js", ESQUELETO)
    print(f"Separando {len(segs)} pedaço(s) do vídeo...", file=sys.stderr, flush=True)
    _video(p, segs, infos, rosto, layout, fps, pasta / "eu.mp4")
    edl.cortar_audio(segs, {f: p.caminho(f"trabalho/audio-{f}.wav") for f in infos}, infos, pasta / "voz.wav")
    txt = f"Short '{nome}' criado: {dur:.1f} s, {len(segs)} pedaço(s).\nDesenhe em: {r['desenho']}\nFala: {r['fala']}"
    print("Ouvindo o corte pra ver se não comeu nenhuma palavra...", file=sys.stderr, flush=True)
    try:
        ouvi, dif = ouvir(pasta, [w["p"] for w in c["palavras"]])
        av += dif
        txt += f"\nOuvi no corte: {ouvi}"
    except ErroBora as e:
        av.append(f"não consegui ouvir o corte pra conferir ({e})")
    txt += ("\nARRUME OS TRECHOS antes de desenhar:\n  " + "\n  ".join(av)) if av else "\nCorte limpo: nenhuma palavra comida e nenhuma emenda colada."
    return {**r, "pedacos": len(segs), "avisos": av, "texto": txt}


def listar(p: Projeto) -> list[dict]:
    return [dict(json.loads(a.read_text(encoding="utf-8")), pasta=a.parent) for a in sorted((p.pasta / "shorts").glob("*/cena.json"))]


# ---------------- comandos ----------------

def _p(args) -> Projeto:
    return carregar(pasta_projeto(args.projeto))


def _cmd_novo(args):
    try:
        rosto = tuple(float(x) for x in args.rosto.split(","))
        assert len(rosto) == 2 and all(0 <= v <= 1 for v in rosto)
    except (ValueError, AssertionError):
        raise ErroBora("O --rosto é o centro do rosto na tela, de 0 a 1: largura,altura. Por exemplo: --rosto 0.48,0.38.") from None
    from .fontes import exigir
    r = novo(_p(args), args.nome, args.trechos, rosto, args.layout, cenas._tres_cores(args), exigir(args.fonte) if args.fonte else None, args.visual)
    return r if args.json else r["texto"]


def _cmd_olhar(args):
    f, aviso = cenas.olhar(pasta_short(_p(args), args.nome), [float(x) for x in args.tempos.split(",")] if args.tempos else None)
    return f"{f}\nOs quadros vão da esquerda pra direita, na ordem dos tempos. A legenda não aparece aqui.{aviso}"


def _cmd_legenda(args):
    return cenas.texto_legenda(pasta_short(_p(args), args.nome))


def _cmd_montar(args):
    r = cenas.montar(pasta_short(_p(args), args.nome), Path(args.musica) if args.musica else None, reusar=args.reusar)
    return r if args.json else r["texto"].replace("Cena pronta", "Short pronto")


def _cmd_listar(args):
    return "\n".join(f"{c['dur']:5.1f} s  {c['nome']}  ({'pronto' if (c['pasta'] / 'cena.mp4').exists() else 'sem gerar'})  trechos: {c['trechos']}"
                     for c in listar(_p(args))) or "Nenhum Short ainda."


# ---------------- vários de uma vez ----------------

def ler_lote(texto: str) -> list[dict]:
    """Uma linha por Short: nome | trechos | LINHA DE CIMA / LINHA DE BAIXO (o título é opcional). # é comentário."""
    lote = []
    for n, linha in enumerate(texto.splitlines(), 1):
        linha = linha.split("#", 1)[0].strip()
        if not linha:
            continue
        partes = [x.strip() for x in linha.split("|")]
        if len(partes) < 2 or not partes[0] or not partes[1]:
            raise ErroBora(f"Linha {n} da lista: escreva nome | trechos | título (o título é opcional).")
        cima, _, baixo = (partes[2] if len(partes) > 2 else "").partition("/")
        lote.append({"nome": partes[0], "trechos": partes[1], "titulo": [cima.strip().upper(), baixo.strip().upper()]})
    if not lote:
        raise ErroBora("A lista de Shorts está vazia.")
    if len({slug(x["nome"]) for x in lote}) < len(lote):
        raise ErroBora("Tem dois Shorts com o mesmo nome na lista.")
    return lote


def lote(p: Projeto, itens: list[dict], **comum) -> tuple[list[dict], str]:
    """Cria todos com o mesmo estilo. Um que dê erro não para os outros."""
    feitos, linhas = [], []
    for i, x in enumerate(itens, 1):
        print(f"Short {i} de {len(itens)}: {x['nome']}...", file=sys.stderr, flush=True)
        try:
            r = novo(p, x["nome"], x["trechos"], **comum)
        except ErroBora as e:
            linhas.append(f"✗ {x['nome']}: {e}")
            continue
        if x["titulo"][0]:
            js = Path(r["desenho"])
            esq = js.read_text(encoding="utf-8")
            if esq == ESQUELETO:
                cima, baixo = x["titulo"]
                escrever_texto(js, esq.replace('B.titulo("LINHA DE CIMA", "LINHA DE BAIXO")', f"B.titulo({json.dumps(cima, ensure_ascii=False)}, {json.dumps(baixo or None, ensure_ascii=False)})"))
        feitos.append({**r, "nome": x["nome"]})
        situacao = "ARRUME OS TRECHOS" if r["avisos"] else "corte limpo"
        linhas.append(f"{'⚠' if r['avisos'] else '✓'} {x['nome']}: {r['dur']:.1f} s, {situacao}" + ("".join(f"\n    {a}" for a in r["avisos"])))
    return feitos, "\n".join(linhas)


def montar_todos(p: Projeto, musica: Path | None) -> str:
    """Gera os que já têm desenho e ainda não foram gerados, ou mudaram depois."""
    saida = []
    for c in listar(p):
        pasta = c["pasta"]
        js = pasta / "cena.js"
        if js.read_text(encoding="utf-8") == ESQUELETO:
            saida.append(f"– {c['nome']}: ainda sem título nem desenho")
            continue
        mp4 = pasta / "cena.mp4"
        if mp4.exists() and mp4.stat().st_mtime > max(js.stat().st_mtime, (pasta / "legenda.txt").stat().st_mtime if (pasta / "legenda.txt").exists() else 0):
            saida.append(f"= {c['nome']}: já estava pronto")
            continue
        print(f"Gerando {c['nome']}...", file=sys.stderr, flush=True)
        try:
            cenas.montar(pasta, musica)
            saida.append(f"✓ {c['nome']}: {mp4}")
        except ErroBora as e:
            saida.append(f"✗ {c['nome']}: {e}")
    return "\n".join(saida) or "Nenhum Short ainda."


def _cmd_lote(args):
    try:
        rosto = tuple(float(x) for x in args.rosto.split(","))
        assert len(rosto) == 2 and all(0 <= v <= 1 for v in rosto)
    except (ValueError, AssertionError):
        raise ErroBora("O --rosto é o centro do rosto na tela, de 0 a 1: largura,altura. Por exemplo: --rosto 0.48,0.38.") from None
    from .fontes import exigir
    itens = ler_lote(Path(args.lista).read_text(encoding="utf-8"))
    feitos, txt = lote(_p(args), itens, rosto=rosto, layout=args.layout, cores=cenas._tres_cores(args),
                       fonte=exigir(args.fonte) if args.fonte else None, visual=args.visual)
    if args.json:
        return {"feitos": feitos, "texto": txt}
    return f"{len(feitos)} de {len(itens)} Shorts separados, todos com o mesmo estilo:\n{txt}\nA fala de cada um: short listar e o cena.js de cada pasta."


def _cmd_montar_todos(args):
    return montar_todos(_p(args), Path(args.musica) if args.musica else None)


def registrar(sub) -> None:
    raiz = sub.add_parser("short", help="Shorts em pé tirados de um vídeo longo já transcrito")
    s = raiz.add_subparsers(dest="acao", metavar="<ação>", required=True)

    def add(nome, ajuda, func):
        a = s.add_parser(nome, help=ajuda)
        a.add_argument("--projeto", required=True)
        if nome != "listar":
            a.add_argument("--nome", required=True, help="nome do Short")
        a.set_defaults(funcao=func)
        return a

    a = add("novo", "separa os trechos, corta as pausas e mostra a fala com os tempos", _cmd_novo)
    a.add_argument("--trechos", required=True, help="tempos do vídeo original, na ordem do Short: \"12:30.4-12:58, 13:10-13:22\"")
    a.add_argument("--rosto", default="0.5,0.4", help="centro do rosto na tela, de 0 a 1 (largura,altura)")
    a.add_argument("--visual", help="número ou nome do visual (visual mostrar); sem ele, o do canal")
    a.add_argument("--fonte", help="nome ou número da fonte (fontes mostrar); sem ela, a do canal ou Poppins")
    a.add_argument("--layout", choices=("caixa", "cheia", "quadro"), default="caixa",
                   help="caixa: título em cima e a pessoa numa caixa no meio; cheia: a pessoa na tela toda; quadro: o vídeo deitado inteiro")
    for k in ("destaque", "segunda", "fundo"):
        a.add_argument(f"--{k}", help=f"cor ({k}) no formato #RRGGBB, no lugar da do canal")
    a = add("olhar", "quadros do Short em segundos, sem gerar", _cmd_olhar)
    a.add_argument("--tempos", help="tempos (s) separados por vírgula")
    add("legenda", "escreve o rascunho da legenda e confere", _cmd_legenda)
    a = add("montar", "gera o Short", _cmd_montar)
    a.add_argument("--musica", help="música de fundo")
    a.add_argument("--reusar", action="store_true", help="refaz só legenda, música e som")
    add("listar", "mostra os Shorts do projeto", _cmd_listar)
    a = s.add_parser("lote", help="separa vários Shorts de uma vez, todos com o mesmo estilo")
    a.add_argument("--projeto", required=True)
    a.add_argument("--lista", required=True, help="arquivo .txt, uma linha por Short: nome | trechos | LINHA DE CIMA / LINHA DE BAIXO")
    a.add_argument("--rosto", default="0.5,0.4")
    a.add_argument("--visual")
    a.add_argument("--fonte")
    a.add_argument("--layout", choices=("caixa", "cheia", "quadro"), default="caixa")
    for k in ("destaque", "segunda", "fundo"):
        a.add_argument(f"--{k}")
    a.set_defaults(funcao=_cmd_lote)
    a = s.add_parser("montar-todos", help="gera todos os Shorts que já têm desenho (os prontos e iguais ficam)")
    a.add_argument("--projeto", required=True)
    a.add_argument("--musica")
    a.set_defaults(funcao=_cmd_montar_todos)
