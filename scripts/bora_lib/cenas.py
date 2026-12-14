"""Cenas animadas: a pessoa encolhe e entra numa animação (ou só a voz dela conta a história). O Claude escreve o
desenho (cena.js) com as peças de cenas/bora.js; daqui saem a pasta, a conferência, o render, o som e a montagem."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from fractions import Fraction
from pathlib import Path

from . import estilo as estilo_mod
from . import hyperframes, sons
from .caminhos import ErroBora, bora_home, escapar_caminho_filtro, escrever_texto, pasta_projeto, rodar, slug, trocar
from .midia import tamanho_saida
from .projeto import Projeto, carregar

RAIZ = Path(__file__).resolve().parent.parent.parent / "cenas"
SEGUNDOS_RENDER_POR_SEGUNDO = 12  # medido: 12 s de cena em ~2 min (Ryzen 5 4600G, 1 navegador)
DUR_MAX = 60.0
DUR_MAX_VOZ = 90.0
_COR = re.compile(r"^#[0-9A-Fa-f]{6}$")
ESQUELETO = """// Desenhe aqui. B = peças e movimentos; W e H = largura e altura da tela. Veja etapas/05b-cenas.md.
function desenhar(B, W, H) {

}
"""


# ---------------- cores ----------------

def _mistura(a: str, b: str, k: float) -> str:
    """k = 0 devolve a, k = 1 devolve b."""
    ca, cb = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b))
    return "#" + "".join(f"{round(x + (y - x) * k):02X}" for x, y in zip(ca, cb))


def tema(destaque: str, segunda: str, fundo: str) -> dict[str, str]:
    for nome, c in (("de destaque", destaque), ("segunda", segunda), ("de fundo", fundo)):
        if not _COR.match(c or ""):
            raise ErroBora(f"A cor {nome} ('{c}') precisa ter o formato #RRGGBB, por exemplo #E5121D.")
    r, g, b = (int(fundo[i:i + 2], 16) for i in (1, 3, 5))
    tinta = .25 if max(r, g, b) - min(r, g, b) <= 6 else 1.0  # fundo preto ou cinza continua neutro
    return {"destaque": destaque, "destaque2": _mistura(destaque, "#000000", .38),
            "segunda": segunda, "segunda2": _mistura(segunda, "#000000", .28),
            "fundo": fundo, "meio": _mistura(_mistura(fundo, "#FFFFFF", .03), destaque, .10 * tinta),
            "brilho": _mistura(_mistura(fundo, "#FFFFFF", .10), destaque, .22 * tinta),
            "vidro1": _mistura(_mistura(fundo, "#FFFFFF", .17), destaque, .05 * tinta), "vidro2": _mistura(fundo, "#FFFFFF", .07),
            "luz1": destaque + ("66" if tinta == 1 else "22"), "luz2": segunda + ("33" if tinta == 1 else "1A"),
            "texto": "#FFFFFF", "sobre-destaque": hyperframes.texto_sobre(destaque),
            "sobre-segunda": hyperframes.texto_sobre(segunda)}


def cores_do_canal(canal: str) -> tuple[str, str, str]:
    e = estilo_mod.carregar(canal)
    c = e.cenas or {}
    return c.get("destaque") or e.legenda.cor_destaque, c.get("segunda") or "#FFFFFF", c.get("fundo") or e.efeitos.cor_fundo


# ---------------- pastas ----------------

def pasta_cena(projeto: Projeto | None, nome: str) -> Path:
    return (projeto.pasta / "cenas" if projeto else bora_home() / "so-voz") / slug(nome)


def _ler(pasta: Path) -> dict:
    arq = pasta / "cena.json"
    if not arq.exists():
        raise ErroBora(f"Não achei a cena em {pasta}. Crie com o comando: cena nova.")
    return json.loads(arq.read_text(encoding="utf-8"))


def _gravar(pasta: Path, c: dict) -> None:
    escrever_texto(pasta / "cena.json", json.dumps(c, ensure_ascii=False, indent=1) + "\n")


def _marca_edl(p: Projeto) -> str:
    return hashlib.sha256(p.caminho("trabalho/edl.json").read_bytes()).hexdigest()[:16]


def listar(p: Projeto, *, so_aprovadas: bool = False) -> list[dict]:
    """Cenas do projeto em ordem de tempo. Cada uma ganha "pasta"."""
    achadas = []
    for arq in sorted((p.pasta / "cenas").glob("*/cena.json")):
        c = json.loads(arq.read_text(encoding="utf-8"))
        c["pasta"] = arq.parent
        if not so_aprovadas or c.get("aprovada"):
            achadas.append(c)
    return sorted(achadas, key=lambda c: c["q_ini"])


def aprovadas(p: Projeto) -> list[dict]:
    """As cenas que entram no vídeo final. Para se alguma é de antes do último corte ou se duas se cruzam."""
    lista = listar(p, so_aprovadas=True)
    if not lista:
        return []
    marca = _marca_edl(p) if p.caminho("trabalho/edl.json").exists() else None
    for c in lista:
        if c.get("edl") != marca:
            raise ErroBora(f"A cena '{c['nome']}' foi feita com os cortes de antes. Refaça com 'cena nova' no tempo novo, "
                           f"ou tire ela do vídeo: cena tirar --projeto \"<nome>\" --nome \"{c['nome']}\".")
        if not (c["pasta"] / "imagem.webm").exists():
            raise ErroBora(f"A cena '{c['nome']}' ainda não foi gerada. Rode: cena montar.")
    for a, b in zip(lista, lista[1:]):
        if b["q_ini"] < a["q_fim"]:
            raise ErroBora(f"As cenas '{a['nome']}' e '{b['nome']}' se cruzam no tempo. Tire uma delas ou refaça com outro tempo.")
    return lista


def janelas(p: Projeto) -> list[tuple[float, float]]:
    """Trechos (s) do vídeo cortado cobertos por cena aprovada."""
    return [(c["de"], c["de"] + c["dur"]) for c in listar(p, so_aprovadas=True)]


def sons_do_video(p: Projeto) -> list[dict]:
    """Os sons das cenas aprovadas, no tempo do vídeo inteiro."""
    return [dict(s, t=s["t"] + c["de"]) for c in aprovadas(p) for s in c.get("sons", [])]


# ---------------- legenda do vídeo só de voz ----------------

LEGENDA_LETRAS = 21  # cabe numa linha, longe dos botões do aplicativo
LEGENDA_PALAVRAS = 4
LEGENDA_MINIMO_S = .55  # menos que isso pisca e não dá pra ler


def frases_legenda(palavras: list[dict]) -> list[list[dict]]:
    """Pedaços curtos, de uma linha: quebram na pontuação, na pausa e quando a linha enche."""
    frases: list[list[dict]] = []
    nova_frase = True
    for w in palavras:
        if not any(c.isalnum() for c in w["p"]):
            continue
        if not nova_frase:
            atual = frases[-1]
            nova_frase = (len(atual) >= LEGENDA_PALAVRAS or w["t"] - atual[-1]["f"] > .35
                          or len(" ".join(x["p"] for x in atual)) + 1 + len(w["p"]) > LEGENDA_LETRAS)
        if nova_frase:
            frases.append([])
        frases[-1].append(w)
        nova_frase = w["p"].rstrip()[-1] in ",.;:?!"
    return _sem_piscar(frases)


def _sem_piscar(frases: list[list[dict]]) -> list[list[dict]]:
    """Pedaço rápido demais se junta ao vizinho; se não couber na linha, pega palavras dele até dar tempo de ler."""
    letras = lambda g: len(" ".join(w["p"] for w in g))  # noqa: E731
    i = 0
    while i < len(frases):
        g = frases[i]
        fim = frases[i + 1][0]["t"] if i + 1 < len(frases) else g[-1]["f"] + .3
        if fim - g[0]["t"] >= LEGENDA_MINIMO_S:
            i += 1
            continue
        antes = frases[i - 1] if i and g[0]["t"] - frases[i - 1][-1]["f"] < .35 else None
        depois = frases[i + 1] if i + 1 < len(frases) and frases[i + 1][0]["t"] - g[-1]["f"] < .35 else None
        if antes and letras(antes + g) <= LEGENDA_LETRAS and antes[-1]["p"][-1] not in ".?!":
            frases[i - 1:i + 1] = [antes + g]
        elif depois and letras(g + depois) <= LEGENDA_LETRAS and g[-1]["p"][-1] not in ".?!":
            frases[i:i + 2] = [g + depois]
        else:
            while (antes and len(antes) > 1 and antes[-1]["p"][-1] not in ",.;:?!" and fim - g[0]["t"] < LEGENDA_MINIMO_S
                   and letras([antes[-1]] + g) <= LEGENDA_LETRAS and g[0]["t"] - antes[0]["t"] > LEGENDA_MINIMO_S):
                g.insert(0, antes.pop())
            while (depois and len(depois) > 1 and g[-1]["p"][-1] not in (".?!" if len(g) == 1 else ",.;:?!") and depois[0]["t"] - g[0]["t"] < LEGENDA_MINIMO_S
                   and letras(g + [depois[0]]) <= LEGENDA_LETRAS):
                g.append(depois.pop(0))
            i += 1
    return frases


def legenda_da_cena(c: dict, saida: Path) -> Path:
    """Uma linha branca, parada, logo abaixo da animação. Só as palavras fortes levam a cor do canal."""
    from .legenda import _limpar, _tempo, cor_ass
    em_pe = c["h"] > c["w"]
    y, tam = (round(c["h"] * .78), 120) if em_pe else (round(c["h"] * .92), 92)
    limpa = lambda s: re.sub(r"[^\w]", "", s.lower())  # noqa: E731
    fortes = {limpa(x) for x in c.get("fortes", [])}
    cor = cor_ass(_mistura(c["cores"]["destaque"], "#FFFFFF", .22))  # mais clara que nas peças, pra ler no escuro
    linhas = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {c['w']}", f"PlayResY: {c['h']}", "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
              "[V4+ Styles]",
              "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, Encoding",
              f"Style: Fala,Poppins Black,{tam},&H00FFFFFF,&H00080808,&H80000000,0,1,9,3,5,1",
              "", "[Events]", "Format: Layer, Start, End, Style, Text"]
    frases = frases_legenda(c["palavras"])
    for i, g in enumerate(frases):
        depois = frases[i + 1][0]["t"] if i + 1 < len(frases) else c["dur"]
        fim = depois if depois - g[-1]["f"] < .5 else g[-1]["f"] + .3
        partes = []
        for w in g:
            t = _limpar(w["p"], False)
            t = t.rstrip(",.;:") if w is g[-1] else t
            partes.append(f"{{\\c{cor}&}}{t}{{\\c&H00FFFFFF&}}" if limpa(w["p"]) in fortes else t)
        linhas.append(f"Dialogue: 0,{_tempo(g[0]['t'])},{_tempo(fim)},Fala,{{\\pos({c['w'] // 2},{y})}}{' '.join(partes)}")
    escrever_texto(saida, "\n".join(linhas) + "\n")
    return saida


def aviso_parado(r: dict) -> str:
    """A cena que fica parada cansa: diz onde, pro Claude pôr algum movimento ali."""
    ps = r.get("parados") or []
    return "" if not ps else ("\nATENÇÃO: nada se mexe em " + ", ".join(f"{a:.1f} a {b:.1f} s" for a, b in ps)
                              + ". Ponha um movimento ligado à fala nesse trecho, ou traga as peças mais tarde.")


# ---------------- nova ----------------

def _palavras_da_cena(palavras: list[dict], de: float, ate: float) -> list[dict]:
    return [{"p": w["palavra"].strip(), "t": round(w["ini"] - de, 3), "f": round(w["fim"] - de, 3)}
            for w in palavras if de - .05 <= w["ini"] < ate]


def _base(pasta: Path, c: dict) -> dict:
    desenho = pasta / "cena.js"
    if desenho.exists() and desenho.read_text(encoding="utf-8") != ESQUELETO:
        shutil.copyfile(desenho, pasta / "cena-anterior.js")  # refazer a cena não perde o desenho de antes
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in ("imagem.webm", "cena.mp4", "folha.jpg"):
        (pasta / velho).unlink(missing_ok=True)
    escrever_texto(desenho, ESQUELETO)
    _gravar(pasta, c)
    fala = " ".join(f"[{w['t']:.2f}] {w['p']}" for w in c["palavras"])
    return {"pasta": str(pasta), "desenho": str(desenho), "dur": c["dur"], "w": c["w"], "h": c["h"], "fala": fala,
            "texto": f"Cena '{c['nome']}' criada: {c['dur']:.2f} s, {c['w']}x{c['h']}.\nDesenhe em: {desenho}\nFala: {fala}"}


def nova(p: Projeto, nome: str, de: float, ate: float, rosto: tuple[float, float] = (.5, .4)) -> dict:
    """Cena com a pessoa: o trecho [de, ate) do vídeo cortado."""
    from .edl import carregar_mapa, carregar_segmentos
    from .midia import args_script_filtro
    from .render import blocos, montar_filtro
    mapa = carregar_mapa(p)
    info = p.fontes[0].info
    fps = Fraction(info["fps_num"], info["fps_den"])
    w, h = tamanho_saida(info)
    q0, q1 = round(max(0.0, de) * fps), round(min(ate, mapa.duracao()) * fps)
    dur = float((q1 - q0) / fps)
    if not 2 <= dur <= DUR_MAX:
        raise ErroBora(f"A cena precisa ter de 2 a {DUR_MAX:.0f} segundos dentro do vídeo cortado (deu {dur:.1f} s).")
    pasta = pasta_cena(p, nome)
    de = float(q0 / fps)
    palavras = _palavras_da_cena(json.loads(p.caminho("trabalho/palavras-saida.json").read_text(encoding="utf-8")), de, de + dur)
    r = _base(pasta, {"versao": 1, "nome": nome, "projeto": p.nome, "de": de, "dur": dur, "q_ini": q0, "q_fim": q1,
                      "w": w, "h": h, "fps": [fps.numerator, fps.denominator], "video": True, "rosto": list(rosto),
                      "cores": tema(*cores_do_canal(p.canal)), "palavras": palavras, "edl": _marca_edl(p), "aprovada": False})
    segs = carregar_segmentos(p)
    filtro = montar_filtro(p, segs, zoom=None, ass=None, saida_wh=(w, h), previa=False).rstrip()
    filtro = filtro.removesuffix("[vout]") + f",trim=start_frame={q0}:end_frame={q1},setpts=PTS-STARTPTS[vout]\n"
    arq = pasta / "filtro.txt"
    arq.write_text(filtro, encoding="utf-8")
    fontes = {x.id: x.arquivo for x in p.fontes}
    entradas = [a for fid, _ in blocos(segs) for a in ("-i", fontes[fid])]
    print("Separando o trecho do seu vídeo...", file=sys.stderr, flush=True)
    rodar(["ffmpeg", "-v", "error", "-y", *entradas, *args_script_filtro(arq), "-map", "[vout]", "-an",
           "-r", f"{fps.numerator}/{fps.denominator}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-g", "15",
           "-pix_fmt", "yuv420p", pasta / "eu.mp4"])
    arq.unlink(missing_ok=True)
    rodar(["ffmpeg", "-v", "error", "-y", "-ss", f"{de:.6f}", "-t", f"{dur:.6f}", "-i", p.caminho("trabalho/voz.wav"),
           "-ar", sons.SR, pasta / "voz.wav"])
    return r


def nova_so_voz(nome: str, voz: Path, canal: str | None, formato: str, cores: tuple[str, str, str] | None = None,
                palavras: Path | None = None, permitir_download: bool = False, legenda: bool | None = None) -> dict:
    """Vídeo só com a voz: o áudio inteiro vira uma animação, em pé (9:16) ou deitada (16:9)."""
    voz = Path(voz)
    if not voz.exists():
        raise ErroBora(f"Não achei o áudio: {voz}")
    pasta = pasta_cena(None, nome)
    pasta.mkdir(parents=True, exist_ok=True)
    rodar(["ffmpeg", "-v", "error", "-y", "-i", voz, "-vn", "-ac", "1", "-ar", sons.SR, pasta / "voz.wav"])
    dur = _dur(pasta / "voz.wav")
    if not 2 <= dur <= DUR_MAX_VOZ:
        raise ErroBora(f"O áudio precisa ter de 2 a {DUR_MAX_VOZ:.0f} segundos (esse tem {dur:.1f} s). Divida em partes.")
    if palavras:
        ws = json.loads(Path(palavras).read_text(encoding="utf-8"))
    else:
        from .transcricao import transcrever_fonte
        rodar(["ffmpeg", "-v", "error", "-y", "-i", pasta / "voz.wav", "-ar", "16000", "-ac", "1", pasta / "fala.wav"])
        ws = transcrever_fonte(pasta / "fala.wav", pasta / "palavras.json", permitir_download=permitir_download)
    w, h = (1080, 1920) if formato == "9:16" else (1920, 1080)
    cores = cores or (cores_do_canal(canal) if canal else ("#E5121D", "#FFFFFF", "#0D0D0E"))
    q = int(dur * 60)
    return _base(pasta, {"versao": 1, "nome": nome, "projeto": None, "de": 0.0, "dur": q / 60, "q_ini": 0, "q_fim": q,
                         "w": w, "h": h, "fps": [60, 1], "video": False, "rosto": [.5, .4], "cores": tema(*cores),
                         "palavras": _palavras_da_cena(ws, 0, dur), "aprovada": False,
                         "legenda": formato == "9:16" if legenda is None else legenda})


def _dur(arq: Path) -> float:
    return float(rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", arq]).stdout.strip())


# ---------------- ensaio (sem navegador) e página ----------------

def ensaiar(pasta: Path, c: dict) -> dict:
    """Roda o desenho sem navegador: pega palavra que não existe, peça errada e tempo torto, e anota os sons."""
    r = rodar(["node", RAIZ / "ensaio.cjs", pasta / "cena.json", RAIZ / "bora.js", pasta / "cena.js"], checar=False)
    try:
        d = json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        raise ErroBora(f"Não consegui ler o desenho da cena ({pasta / 'cena.js'}):\n{(r.stderr or r.stdout).strip()[-600:]}") from None
    if not d["ok"]:
        raise ErroBora(f"O desenho da cena tem um problema{' (linha %d do cena.js)' % d['linha'] if d.get('linha') else ''}: {d['erro']}")
    for s in d["sons"]:
        if s["tipo"] not in sons.TIPOS:
            raise ErroBora(f"Não existe o som '{s['tipo']}'. Os que existem: {', '.join(sons.TIPOS)}.")
    if d["ultimo"] == 0:
        raise ErroBora(f"O desenho está vazio. Escreva a cena em {pasta / 'cena.js'}.")
    if c["video"]:
        if not d["usa_eu"] or d["voltou"] is None:
            raise ErroBora("Numa cena com a pessoa, ela precisa encolher (B.encolhe) e voltar pra tela cheia no fim (B.cresce).")
        if d["voltou"] > c["dur"] + .01:
            raise ErroBora(f"A pessoa só termina de voltar em {d['voltou']:.2f} s, depois do fim da cena ({c['dur']:.2f} s). "
                           "Chame o B.cresce antes.")
    return d


def imagens_da_cena(pasta: Path) -> dict[str, list[int]]:
    """{nome: [largura, altura]} dos PNG e JPG que a pessoa pôs na pasta "imagens" da cena."""
    achadas = {}
    for arq in sorted((pasta / "imagens").glob("*")):
        if arq.suffix.lower() in (".png", ".jpg", ".jpeg"):
            r = rodar(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", arq])
            achadas[arq.name] = [int(v) for v in r.stdout.strip().split("x")[:2]]
    return achadas


def compor(pasta: Path, c: dict, nome: str = "comp") -> Path:
    comp = pasta / nome
    shutil.rmtree(comp, ignore_errors=True)
    (comp / "assets").mkdir(parents=True)
    shutil.copyfile(RAIZ / "fontes" / "Poppins-Black.ttf", comp / "assets" / "titulo.ttf")
    if c["video"]:
        shutil.copyfile(pasta / "eu.mp4", comp / "assets" / "eu.mp4")
    if c.get("imagens"):
        (comp / "assets" / "imagens").mkdir()
        for nome in c["imagens"]:
            shutil.copyfile(pasta / "imagens" / nome, comp / "assets" / "imagens" / nome)
    w, h, dur, cor = c["w"], c["h"], c["dur"], c["cores"]
    maior = round(max(w, h) * .68)
    variaveis = "".join(f"--{k}:{v};" for k, v in cor.items())
    dados = json.dumps({k: c[k] for k in ("w", "h", "dur", "video", "rosto", "palavras", "imagens")}, ensure_ascii=False).replace("<", "\\u003c")
    eu = (f'<div id="eu" style="width:{w}px;height:{h}px"><video id="v" src="assets/eu.mp4" muted playsinline data-start="0" '
          f'data-duration="{dur}" data-track-index="0"></video></div>') if c["video"] else ""
    html = f"""<!doctype html><html lang="pt-BR"><head><meta charset="UTF-8"><link rel="icon" href="data:,"><style>
@font-face{{font-family:"Titulo";src:url("assets/titulo.ttf");font-weight:100 900}}
:root{{{variaveis}}}
{(RAIZ / 'bora.css').read_text(encoding='utf-8')}
html,body,#root{{width:{w}px;height:{h}px}}
#l1{{width:{maior}px;height:{maior}px;left:{-round(w * .25)}px;top:{-round(h * .28)}px;background:radial-gradient(circle,{cor['luz1']},{cor['destaque']}00 68%)}}
#l2{{width:{maior}px;height:{maior}px;left:{round(w * .28)}px;top:{round(h * .5)}px;background:radial-gradient(circle,{cor['luz2']},{cor['segunda']}00 68%)}}
</style></head><body><div id="root" data-composition-id="cena" data-start="0" data-width="{w}" data-height="{h}" data-duration="{dur}" data-fps="{c['fps'][0]}/{c['fps'][1]}">
<div id="l1" class="luz"></div><div id="l2" class="luz"></div><div id="pts"></div><div id="palco" class="g"></div>{eu}<div id="frente" class="g" style="z-index:60"></div></div>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script><script>
{(RAIZ / 'bora.js').read_text(encoding='utf-8')}
{(pasta / 'cena.js').read_text(encoding='utf-8')}
var C={dados};C.Leitor=DOMParser;var tl=gsap.timeline({{paused:true}});desenhar(criarBora(C,gsap,tl,document),C.w,C.h);
window.__timelines=window.__timelines||{{}};window.__timelines["cena"]=tl;
</script></body></html>
"""
    escrever_texto(comp / "index.html", html)
    return comp


# ---------------- montar ----------------

def folha(pasta: Path, c: dict, tempos: list[float] | None = None) -> Path:
    fps = Fraction(*c["fps"])
    ts = tempos or [c["dur"] * (i + .5) / 12 for i in range(12)]
    ultimo = c["q_fim"] - c["q_ini"] - 1
    ns = sorted({min(ultimo, max(0, round(t * fps))) for t in ts})
    deitada = c["w"] > c["h"]
    col = min(len(ns), 4 if deitada else 6)
    saida = pasta / "folha.jpg"
    rodar(["ffmpeg", "-v", "error", "-y", "-i", pasta / "cena.mp4", "-vf",
           "select='" + "+".join(f"eq(n,{n})" for n in ns) + f"',scale={480 if deitada else 320}:-2,tile={col}x{-(-len(ns) // col)}",
           "-fps_mode", "vfr", "-frames:v", "1", "-q:v", "3", saida])
    return saida


def olhar(pasta: Path, tempos: list[float] | None = None) -> tuple[Path, str]:
    """Folha de quadros direto do navegador, em segundos, sem gerar o vídeo: é pra acertar posição antes do montar."""
    c = _ler(pasta)
    c["imagens"] = imagens_da_cena(pasta)
    _gravar(pasta, c)
    ensaio = ensaiar(pasta, c)
    loc = hyperframes.localizar()
    if not loc["ok"]:
        raise ErroBora("Pra olhar a cena precisa do Node, do HyperFrames e do Edge ou Chrome. Rode o comando 'conferir'.")
    ts = [min(max(0.0, t), c["dur"] - .02) for t in (tempos or [c["dur"] * (i + .5) / 20 for i in range(20)])]
    deitada = c["w"] > c["h"]
    comp, quadros = compor(pasta, c, "comp-olhar"), pasta / "olhar"
    shutil.rmtree(quadros, ignore_errors=True)
    quadros.mkdir()
    mods = hyperframes.pasta_hf() / "node_modules"
    gsap = mods / "hyperframes" / "dist" / "vendor" / "npm" / "gsap@3.14.2" / "dist" / "gsap.min.js"
    try:
        r = rodar(["node", RAIZ / "olhar.cjs", mods / "puppeteer-core", loc["navegador"], gsap, comp, quadros,
                   ",".join(f"{t:.3f}" for t in ts), c["w"], c["h"], .3], checar=False)
        if r.returncode:
            raise ErroBora(f"Não consegui abrir a cena no navegador: {(r.stderr or '').strip()[-400:]}")
        col = min(len(ts), 4 if deitada else 10)
        saida = pasta / "olhar.jpg"
        rodar(["ffmpeg", "-v", "error", "-y", "-i", quadros / "q%03d.png", "-vf", f"tile={col}x{-(-len(ts) // col)}:padding=6:color=white",
               "-frames:v", "1", "-q:v", "3", saida])
    finally:
        shutil.rmtree(quadros, ignore_errors=True)
        shutil.rmtree(comp, ignore_errors=True)
    return saida, aviso_parado(ensaio)


def _gerar_imagem(pasta: Path, c: dict) -> None:
    comp = compor(pasta, c)
    minutos = max(1, round(c["dur"] * SEGUNDOS_RENDER_POR_SEGUNDO / 60))
    print(f"Gerando a cena de {c['dur']:.1f} s (uns {minutos} minutos)...", file=sys.stderr, flush=True)
    hyperframes.renderizar_clipe(comp, pasta / "imagem.webm", Fraction(*c["fps"]))
    shutil.rmtree(comp, ignore_errors=True)


def montar(pasta: Path, musica: Path | None = None, *, legenda: bool | None = None, fortes: list[str] | None = None,
           reusar: bool = False) -> dict:
    """reusar=True aproveita a imagem já gerada: muda só legenda, música e som, em segundos."""
    from .som import medir_lufs
    c = _ler(pasta)
    c["imagens"] = imagens_da_cena(pasta)
    if legenda is not None:
        c["legenda"] = legenda
    if fortes is not None:
        c["fortes"] = fortes
    _gravar(pasta, c)
    r = ensaiar(pasta, c)
    if musica and not Path(musica).exists():
        raise ErroBora(f"Não achei a música: {musica}")
    if reusar and not (pasta / "imagem.webm").exists():
        raise ErroBora("A cena ainda não foi gerada. Rode o cena montar sem o --reusar.")
    if not reusar:
        _gerar_imagem(pasta, c)
    n = round(c["dur"] * sons.SR)
    sons.faixa(r["sons"], n, pasta / "sons.wav")
    lufs_voz, _ = medir_lufs(pasta / "voz.wav")
    ganho = max(-20.0, min(24.0, sons.REFERENCIA_LUFS - lufs_voz))
    entradas = ["-i", pasta / "imagem.webm", "-i", pasta / "voz.wav", "-i", pasta / "sons.wav"]
    st = "aformat=channel_layouts=stereo"
    f = f"[1:a]volume={ganho:.2f}dB,alimiter=limit=0.8:level=0,{st},asplit[v][k];[2:a]{st}[s];"
    if musica:
        lufs_mus, _ = medir_lufs(Path(musica))
        entradas += ["-stream_loop", "-1", "-i", musica]
        f += (f"[3:a]aresample={sons.SR},atrim=duration={c['dur']},volume={sons.REFERENCIA_LUFS - 12 - lufs_mus:.2f}dB,afade=t=in:d=0.2,"
              f"afade=t=out:st={max(0, c['dur'] - .8):.2f}:d=0.8,{st}[m];"
              "[m][k]sidechaincompress=threshold=0.1:ratio=2:attack=20:release=300[d];[v][s][d]amix=inputs=3")
    else:
        f += "[k]anullsink;[v][s]amix=inputs=2"
    f += f":normalize=0,alimiter=limit=0.8:level=0,apad=whole_len={n},atrim=end_sample={n}[a]"
    leg = not c["video"] and c.get("legenda")
    if leg:
        ass = legenda_da_cena(c, pasta / "legenda.ass")
        f += f";[0:v]subtitles={escapar_caminho_filtro(ass)}:fontsdir={escapar_caminho_filtro(RAIZ / 'fontes')}[v0]"
    parcial = pasta / "cena.parcial.mp4"
    rodar(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", f, "-map", "[v0]" if leg else "0:v", "-map", "[a]", "-t", c["dur"],
           "-r", f"{c['fps'][0]}/{c['fps'][1]}", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", parcial])
    trocar(parcial, pasta / "cena.mp4")
    c["sons"] = r["sons"]
    c["aprovada"] = False  # desenho novo pede aprovação nova
    _gravar(pasta, c)
    fo = folha(pasta, c)
    return {"video": str(pasta / "cena.mp4"), "folha": str(fo), "sons": len(r["sons"]),
            "texto": f"Cena pronta: {pasta / 'cena.mp4'}\nConfira os quadros em {fo} antes de mostrar.{aviso_parado(r)}"}


# ---------------- comandos ----------------

def _proj(args) -> Projeto | None:
    return carregar(pasta_projeto(args.projeto)) if args.projeto else None


def _tres_cores(args) -> tuple[str, str, str] | None:
    tres = (args.destaque, args.segunda, args.fundo)
    if any(tres) and not all(tres):
        raise ErroBora("Pra escolher as cores, passe as três: --destaque, --segunda e --fundo.")
    return tres if all(tres) else None


def _cmd_nova(args):
    p = _proj(args)
    if p:
        if args.de is None or args.ate is None:
            raise ErroBora("Diga o trecho do vídeo cortado, em segundos: --de 19.3 --ate 31.8.")
        try:
            rosto = tuple(float(x) for x in args.rosto.split(","))
        except ValueError:
            rosto = ()
        if len(rosto) != 2 or not all(0 <= v <= 1 for v in rosto):
            raise ErroBora("O --rosto é o centro do rosto na tela, de 0 a 1: largura,altura. Por exemplo: --rosto 0.48,0.38.")
        r = nova(p, args.nome, args.de, args.ate, rosto)
    elif args.voz:
        r = nova_so_voz(args.nome, Path(args.voz), args.canal, args.formato, _tres_cores(args),
                        Path(args.palavras) if args.palavras else None, args.permitir_download,
                        None if args.legenda is None else args.legenda == "sim")
    else:
        raise ErroBora("Diga de onde vem a cena: --projeto \"<nome>\" (vídeo com a pessoa) ou --voz \"<áudio>\" (só a voz).")
    return r if args.json else r["texto"]


def _cmd_montar(args):
    p = _proj(args)
    if p and args.musica:
        raise ErroBora("No projeto com a pessoa, a música vem do comando 'som'. O --musica é só pra vídeo de voz.")
    if p and (args.legenda or args.fortes):
        raise ErroBora("Dentro da cena com a pessoa não tem legenda. O --legenda e o --fortes são só pra vídeo de voz.")
    r = montar(pasta_cena(p, args.nome), Path(args.musica) if args.musica else None,
               legenda=None if args.legenda is None else args.legenda == "sim",
               fortes=args.fortes.split(",") if args.fortes else None, reusar=args.reusar)
    return r if args.json else r["texto"]


def _cmd_folha(args):
    pasta = pasta_cena(_proj(args), args.nome)
    c = _ler(pasta)
    if not (pasta / "cena.mp4").exists():
        raise ErroBora("A cena ainda não foi gerada. Rode: cena montar.")
    return str(folha(pasta, c, [float(x) for x in args.tempos.split(",")] if args.tempos else None))


def _cmd_olhar(args):
    f, aviso = olhar(pasta_cena(_proj(args), args.nome), [float(x) for x in args.tempos.split(",")] if args.tempos else None)
    return f"{f}\nOs quadros vão da esquerda pra direita, na ordem dos tempos. A legenda não aparece aqui.{aviso}"


def _cmd_quadro(args):
    from .thumb import exportar_do_projeto
    p = _proj(args)
    if not p:
        raise ErroBora("Diga o projeto: --projeto \"<nome>\".")
    saida = p.caminho("revisao/quadro-rosto.jpg")
    exportar_do_projeto(p, args.em, saida)
    grade = saida.with_name("quadro-rosto-grade.jpg")
    rodar(["ffmpeg", "-v", "error", "-y", "-i", saida, "-vf", "drawgrid=w=iw/10:h=ih/10:t=2:c=white@0.6", grade])
    saida.unlink(missing_ok=True)
    return f"{grade}\nCada quadrado é 0.1 da largura e 0.1 da altura. O --rosto é o centro do rosto: largura,altura."


def _marcar(args, sim: bool):
    p = _proj(args)
    if not p:
        raise ErroBora("Vídeo só de voz não precisa disso: o arquivo pronto é o cena.mp4.")
    pasta = pasta_cena(p, args.nome)
    c = _ler(pasta)
    if sim and not (pasta / "imagem.webm").exists():
        raise ErroBora("A cena ainda não foi gerada. Rode: cena montar.")
    c["aprovada"] = sim
    _gravar(pasta, c)
    if sim:
        try:
            aprovadas(p)
        except ErroBora:
            c["aprovada"] = False
            _gravar(pasta, c)
            raise
    return f"A cena '{c['nome']}' {'entra no' if sim else 'saiu do'} vídeo. Refaça, nesta ordem: legendar, zoom, som e finalizar."


def _cmd_listar(args):
    p = _proj(args)
    if not p:
        raise ErroBora("Diga o projeto: --projeto \"<nome>\".")
    return "\n".join(f"{c['de']:.1f} s a {c['de'] + c['dur']:.1f} s  {c['nome']}  ({'aprovada' if c.get('aprovada') else 'não aprovada'})"
                     for c in listar(p)) or "Nenhuma cena ainda."


def registrar(sub) -> None:
    raiz = sub.add_parser("cena", help="cenas animadas: com a pessoa na tela ou só com a voz")
    s = raiz.add_subparsers(dest="acao", metavar="<ação>", required=True)

    def novo(nome, ajuda, func):
        a = s.add_parser(nome, help=ajuda)
        a.add_argument("--projeto", help="projeto do vídeo (sem ele, é um vídeo só de voz)")
        if nome not in ("listar", "quadro"):
            a.add_argument("--nome", required=True, help="nome da cena")
        a.set_defaults(funcao=func)
        return a

    a = novo("nova", "cria a pasta da cena e mostra a fala com os tempos", _cmd_nova)
    a.add_argument("--de", type=float, help="começo no vídeo cortado (s)")
    a.add_argument("--ate", type=float, help="fim no vídeo cortado (s)")
    a.add_argument("--rosto", default="0.5,0.4", help="centro do rosto na tela, de 0 a 1 (largura,altura)")
    a.add_argument("--voz", help="áudio com a fala (vídeo só de voz)")
    a.add_argument("--palavras", help="transcrição pronta [{palavra, ini, fim}]; sem ela, transcreve")
    a.add_argument("--canal", help="canal de onde vêm as cores (vídeo só de voz)")
    a.add_argument("--formato", choices=("9:16", "16:9"), default="9:16", help="em pé ou deitado (vídeo só de voz)")
    for k in ("destaque", "segunda", "fundo"):
        a.add_argument(f"--{k}", help=f"cor ({k}) no formato #RRGGBB, no vídeo só de voz")
    a.add_argument("--legenda", choices=("sim", "nao"), help="legenda no vídeo só de voz (em pé já vem ligada)")
    a.add_argument("--permitir-download", action="store_true", help="pode baixar o modelo de transcrição")
    a = novo("montar", "confere o desenho, gera a cena e a folha de quadros", _cmd_montar)
    a.add_argument("--musica", help="música de fundo (só pra vídeo de voz)")
    a.add_argument("--legenda", choices=("sim", "nao"), help="liga ou desliga a legenda (só pra vídeo de voz)")
    a.add_argument("--fortes", help="palavras da legenda que saem na cor do canal, separadas por vírgula")
    a.add_argument("--reusar", action="store_true", help="aproveita a imagem já gerada e refaz só legenda, música e som")
    a = novo("quadro", "tira um quadro com régua, pra achar o --rosto", _cmd_quadro)
    a.add_argument("--em", type=float, required=True, help="tempo no vídeo cortado (s)")
    a = novo("olhar", "quadros da cena em segundos, sem gerar o vídeo", _cmd_olhar)
    a.add_argument("--tempos", help="tempos (s) separados por vírgula")
    a = novo("folha", "tira os quadros dos tempos pedidos", _cmd_folha)
    a.add_argument("--tempos", help="tempos (s) separados por vírgula")
    novo("aprovar", "põe a cena no vídeo final", lambda a: _marcar(a, True))
    novo("tirar", "tira a cena do vídeo final", lambda a: _marcar(a, False))
    novo("listar", "mostra as cenas do projeto", _cmd_listar)
