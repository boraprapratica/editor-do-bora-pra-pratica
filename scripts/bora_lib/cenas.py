"""Cenas animadas: a pessoa encolhe e entra numa animação (ou só a voz dela conta a história). O Claude escreve o
desenho (cena.js) com as peças de cenas/bora.js; daqui saem a pasta, a conferência, o render, o som e a montagem."""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import sys
from fractions import Fraction
from pathlib import Path

from . import estilo as estilo_mod
from . import biblioteca, fontes, frases, gerador, hyperframes, som, sons, visuais
from .caminhos import ErroBora, bora_home, escapar_caminho_filtro, escrever_texto, pasta_projeto, rodar, slug, trocar
from .midia import tamanho_saida
from .projeto import Projeto, carregar

RAIZ = Path(__file__).resolve().parent.parent.parent / "cenas"
DUR_MAX = 60.0
DUR_MAX_VOZ = 900.0  # 15 min; acima de PARTE_MAX, o desenho é feito em partes
PARTE_MAX = 75.0
PARTE_IDEAL = 45.0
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
    tinta = .6 if max(r, g, b) - min(r, g, b) <= 6 else 1.0  # fundo preto ou cinza ganha um pouco da cor do canal (16/12)
    return {"destaque": destaque, "destaque2": _mistura(destaque, "#000000", .38),
            "segunda": segunda, "segunda2": _mistura(segunda, "#000000", .28),
            "fundo": fundo, "meio": _mistura(_mistura(fundo, "#FFFFFF", .03), destaque, .10 * tinta),
            "brilho": _mistura(_mistura(fundo, "#FFFFFF", .10), destaque, .22 * tinta),
            "vidro1": _mistura(_mistura(fundo, "#FFFFFF", .17), destaque, .05 * tinta), "vidro2": _mistura(fundo, "#FFFFFF", .07),
            "luz1": destaque + ("66" if tinta == 1 else "4D"), "luz2": segunda + ("33" if tinta == 1 else "24"),
            "texto": "#FFFFFF", "sobre-destaque": hyperframes.texto_sobre(destaque),
            "sobre-segunda": hyperframes.texto_sobre(segunda)}


def cores_do_canal(canal: str) -> tuple[str, str, str]:
    e = estilo_mod.carregar(canal)
    c = e.cenas or {}
    return c.get("destaque") or e.legenda.cor_destaque, c.get("segunda") or "#FFFFFF", c.get("fundo") or e.efeitos.cor_fundo


def fonte_do_canal(canal: str | None) -> str:
    """A fonte do canal nas cenas, se ela é do pack. Senão, Poppins."""
    if canal:
        try:
            e = estilo_mod.carregar(canal)
        except ErroBora:  # canal ainda sem estilo
            return fontes.PADRAO
        achada = fontes.achar(e.efeitos.fonte_titulo) or fontes.achar(e.legenda.fonte)
        if achada:
            return achada[0]
    return fontes.PADRAO


def aparencia(visual: str | None, canal: str | None, cores: tuple | None = None, fonte: str | None = None) -> dict:
    """Cores, fonte e visual da cena: o que a pessoa pediu vale mais que o visual, que vale mais que o canal."""
    do_canal = {}
    if not visual and canal:
        try:
            do_canal = estilo_mod.carregar(canal).cenas or {}
        except ErroBora:
            if not cores:
                raise
        visual = do_canal.get("visual")
        if visual and not cores:
            cores = tuple(do_canal.get(k) for k in ("destaque", "segunda", "fundo"))
    if visual:
        k, v = visuais.exigir(visual)
        return {"cores": tema(*visuais.cores(k, v, cores)), "fonte": fonte or (fonte_do_canal(canal) if do_canal else v["fonte"]), "visual": k}
    cores = cores or (cores_do_canal(canal) if canal else ("#E5121D", "#FFFFFF", "#0D0D0E"))
    return {"cores": tema(*cores), "fonte": fonte or fonte_do_canal(canal)}


# ---------------- pastas ----------------

def pasta_cena(projeto: Projeto | None, nome: str) -> Path:
    return (projeto.pasta / "cenas" if projeto else bora_home() / "so-voz") / slug(nome)


def imagem_da_cena(pasta: Path) -> Path:
    nova = pasta / "imagem.mp4"
    return nova if nova.exists() or not (pasta / "imagem.webm").exists() else pasta / "imagem.webm"  # .webm: cena antiga


def _pasta_parte(pasta: Path, n: int) -> Path:
    return pasta / "partes" / f"{n:02d}"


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
        if not imagem_da_cena(c["pasta"]).exists():
            raise ErroBora(f"A cena '{c['nome']}' ainda não foi gerada. Rode: cena montar.")
    for a, b in zip(lista, lista[1:]):
        if b["q_ini"] < a["q_fim"]:
            raise ErroBora(f"As cenas '{a['nome']}' e '{b['nome']}' se cruzam no tempo. Tire uma delas ou refaça com outro tempo.")
    return lista


def emendas_a_mostra(p: Projeto) -> list[float]:
    """Onde o vídeo cortado tem uma emenda (o pulo de um trecho pro outro) fora das cenas aprovadas: com a pessoa na
    tela, o corte aparece (17/12: "quando aparece eu aparecendo, aparecem os cortes"). Tempos no vídeo cortado (s)."""
    if not p.caminho("trabalho/edl.json").exists():
        return []
    from .edl import carregar_segmentos
    segs = carregar_segmentos(p)
    fontes = {f.id: f.info for f in p.fontes}
    cobre = janelas(p)
    t, saida = 0.0, []
    for a, b in zip(segs, segs[1:]):
        i = fontes[a.fonte]
        fps = i["fps_num"] / i["fps_den"]
        t += (a.q_fim - a.q_ini) / fps
        pulo = a.fonte != b.fonte or b.q_ini != a.q_fim
        if pulo and not any(x - 0.05 <= t <= y + 0.05 for x, y in cobre):
            saida.append(round(t, 2))
    return saida


def texto_emendas(p: Projeto) -> str:
    e = emendas_a_mostra(p)
    if not e:
        return ""
    ts = ", ".join(f"{int(x // 60)}:{x % 60:04.1f}" for x in e)
    return (f"\nEmendas com a pessoa na tela ({len(e)}): {ts}. Onde der, ponha essas emendas debaixo de uma cena "
            "(ou deixe ela fora da tela ali): a decupagem fica melhor quando o corte não aparece.")


def janelas(p: Projeto) -> list[tuple[float, float]]:
    """Trechos (s) do vídeo cortado cobertos por cena aprovada."""
    return [(c["de"], c["de"] + c["dur"]) for c in listar(p, so_aprovadas=True)]


def sons_do_video(p: Projeto) -> list[dict]:
    """Os sons das cenas aprovadas, no tempo do vídeo inteiro, cada um com o nome da cena (a passada anti-forçado
    troca o timbre do pop e conta o brilho por cena)."""
    return [dict(s, t=s["t"] + c["de"], cena=c["nome"]) for c in aprovadas(p) for s in c.get("sons", [])]


# ---------------- legenda do vídeo só de voz ----------------

def legendas(pasta: Path, c: dict) -> tuple[list[str], list[tuple[float, float]], list[str]]:
    """Linhas do legenda.txt (escreve um rascunho se não existe), o tempo de cada uma e os avisos."""
    em_pe, arq = c["h"] > c["w"], pasta / "legenda.txt"
    linhas = frases.ler(arq) if arq.exists() else frases.escrever_rascunho(arq, c["palavras"], em_pe)
    if not linhas:
        raise ErroBora(f"O {arq} está vazio. Escreva uma legenda por linha, ou apague o arquivo pra ter um rascunho novo.")
    ts = frases.tempos(linhas, c["palavras"], c["dur"])
    voz = pasta / ("voz-ia.wav" if (pasta / "voz-ia.wav").exists() else "voz.wav")
    if voz.exists():  # a legenda entra junto com o som da fala, não antes
        db, limiar = som.volume_da_fala(voz)
        if len(db):
            novos = []
            for i, (a, b) in enumerate(ts):
                a2 = som.comeco_real(a, db, limiar, min(a + 0.6, b - 0.15))
                if novos and abs(novos[-1][1] - a) < 1e-6:
                    novos[-1] = (novos[-1][0], a2)  # a de antes ficava até esta começar: continua emendando
                novos.append((a2, b))
            ts = novos
    return linhas, ts, frases.avisos(linhas, ts, c["palavras"], em_pe)


def legenda_da_cena(pasta: Path, c: dict) -> Path:
    from .legenda import cor_ass
    linhas, ts, _ = legendas(pasta, c)
    if c.get("fortes"):  # atalho: as palavras fortes ganham cor sem precisar marcar no arquivo
        fortes = {frases._norma(x) for x in c["fortes"]}
        linhas = [" ".join(f"*{p}*" if frases._norma(p) in fortes and "*" not in p else p for p in l.split()) for l in linhas]
    pasta_fonte = pasta / "fonte-da-legenda"  # só a fonte usada: o ffmpeg não precisa abrir o pack inteiro
    shutil.rmtree(pasta_fonte, ignore_errors=True)
    pasta_fonte.mkdir()
    fonte = fontes.da_legenda(c)[1]
    shutil.copyfile(fontes.PASTA / fonte["texto"], pasta_fonte / fonte["texto"])
    return frases.ass(linhas, ts, c["w"], c["h"], cor_ass(c["cores"]["destaque"]), pasta / "legenda.ass", fonte)


def aviso_parado(r: dict) -> str:
    """A cena que fica parada cansa: diz onde, pro Claude pôr algum movimento ali."""
    ps, n, dur = r.get("parados") or [], r.get("impactos") or 0, r.get("dur") or 0
    muito = (f"\nATENÇÃO: {n} textos gigantes (B.impacto) em {dur:.0f} s é demais: deixe no máximo {max(1, round(dur / 8))}, os mais "
             "importantes.") if dur and n > max(1, round(dur / 8)) else ""
    return muito if not ps else muito + ("\nATENÇÃO: nada se mexe em " + ", ".join(f"{a:.1f} a {b:.1f} s" for a, b in ps)
                              + ". Ponha um movimento ligado à fala nesse trecho, ou traga as peças mais tarde.")


# ---------------- nova ----------------

def _palavras_da_cena(palavras: list[dict], de: float, ate: float) -> list[dict]:
    return [{"p": w["palavra"].strip(), "t": round(w["ini"] - de, 3), "f": round(w["fim"] - de, 3)}
            for w in palavras if de - .05 <= w["ini"] < ate]


def fala_com_tempos(palavras: list[dict]) -> str:
    """[4.20] dinheiro ... [9.10] dinheiro(2): o número é a vez, do jeito que o B.em conta."""
    vezes: dict[str, int] = {}
    partes = []
    for w in palavras:
        k = re.sub(r"[^a-z0-9à-ÿ]", "", w["p"].lower())
        vezes[k] = vezes.get(k, 0) + 1
        partes.append(f"[{w['t']:.2f}] {w['p']}" + (f"({vezes[k]})" if vezes[k] > 1 else ""))
    return " ".join(partes)


PASTA_FILMES = RAIZ.parent / "estilos-filme"


def estilos_de_filme() -> list[str]:
    return sorted(p.name for p in PASTA_FILMES.iterdir() if (p / "prompt.md").exists()) if PASTA_FILMES.exists() else []


def numeros_de_filme() -> dict[str, dict]:
    arq = PASTA_FILMES / "numeros.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def estilo_de_filme(nome: str) -> str:
    """O nome da pasta do estilo, pelo número do mostruário (27 a 55), pelo nome da pasta ou pelo nome em português."""
    num = re.fullmatch(r"\s*(\d+)\s*", str(nome))
    for k, v in numeros_de_filme().items():
        if (num and v.get("numero") == int(num[1])) or (not num and slug(nome) == slug(v.get("nome", ""))):
            return k
    k = slug(nome)
    if k not in estilos_de_filme():
        perto = difflib.get_close_matches(k, estilos_de_filme(), 3, .4)
        raise ErroBora(f"Não achei o estilo de filme '{nome}'." + (f" Você quis dizer: {', '.join(perto)}?" if perto else "")
                       + f" Os que existem: {', '.join(estilos_de_filme())}.")
    return k


ESQUELETO_FILME = """<!doctype html>
<html><head><meta charset="utf-8"></head><body>
<!-- Escreva aqui o filme no estilo escolhido. Leia antes: etapas/05d-estilos-de-filme.md e o prompt.md do estilo. -->
</body></html>
"""


def ensaio_filme(pasta: Path, c: dict) -> dict:
    """Confere o filme.html sem abrir o navegador (ele é conferido de verdade quando é gerado) e lê os sons (sons.json)."""
    html = (pasta / "filme.html").read_text(encoding="utf-8") if (pasta / "filme.html").exists() else ""
    if "window.film" not in html or "seek" not in html:
        raise ErroBora(f"O filme ainda não está escrito em {pasta / 'filme.html'}: ele precisa criar o window.film com o seek(t). "
                       "Veja a etapa 05d.")
    if re.search(r"Math\.random|Date\.now|performance\.now", html):
        raise ErroBora("O filme usa Math.random, Date.now ou performance.now: cada quadro tem que depender só do tempo. Use um gerador com semente.")
    sons_arq = pasta / "sons.json"
    lista = json.loads(sons_arq.read_text(encoding="utf-8")) if sons_arq.exists() else []
    for s in lista:
        if re.sub(r"\d+$", "", s.get("tipo", "")) not in (*sons.TIPOS, *biblioteca.efeitos()) or not 0 <= float(s.get("t", -1)) <= c["dur"]:
            raise ErroBora(f"Som estranho no sons.json: {s}. Use {{tipo, t, vol}} com os tipos de sempre e o tempo dentro do filme.")
    return {"sons": lista, "parados": [], "impactos": 0, "titulo": True, "sobre": False, "dur": c["dur"], "ultimo": c["dur"], "filme": True}


def _base(pasta: Path, c: dict) -> dict:
    desenho = pasta / "cena.js"
    if desenho.exists() and desenho.read_text(encoding="utf-8") != ESQUELETO:
        shutil.copyfile(desenho, pasta / "cena-anterior.js")  # refazer a cena não perde o desenho de antes
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in ("imagem.webm", "imagem.mp4", "imagem.marca", "cena.mp4", "folha.jpg", "legenda.txt"):
        (pasta / velho).unlink(missing_ok=True)
    if c.get("filme"):
        if not (pasta / "filme.html").exists():
            escrever_texto(pasta / "filme.html", ESQUELETO_FILME)
        desenho = pasta / "filme.html"
    else:
        escrever_texto(desenho, ESQUELETO)
    _gravar(pasta, c)
    fala = fala_com_tempos(c["palavras"])
    return {"pasta": str(pasta), "desenho": str(desenho), "dur": c["dur"], "w": c["w"], "h": c["h"], "fala": fala,
            "texto": f"Cena '{c['nome']}' criada: {c['dur']:.2f} s, {c['w']}x{c['h']}.\nDesenhe em: {desenho}"
                     + (f"\nEstilo de filme: leia {RAIZ.parent / 'estilos-filme' / c['filme'] / 'prompt.md'} e a etapa 05d." if c.get("filme") else "")
                     + f"\nFala: {fala}"}


def nova(p: Projeto, nome: str, de: float, ate: float, rosto: tuple[float, float] = (.5, .4), fonte: str | None = None, visual: str | None = None) -> dict:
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
                      **aparencia(visual, p.canal, None, fonte), "palavras": palavras, "edl": _marca_edl(p), "aprovada": False})
    segs = carregar_segmentos(p)
    filtro = montar_filtro(p, segs, zoom=None, ass=None, saida_wh=(w, h), previa=False).rstrip()
    filtro = filtro.removesuffix("[vout]") + f",trim=start_frame={q0}:end_frame={q1},setpts=PTS-STARTPTS[vout]\n"
    arq = pasta / "filtro.txt"
    arq.write_text(filtro, encoding="utf-8")
    arquivos = {x.id: x.arquivo for x in p.fontes}
    entradas = [a for fid, _ in blocos(segs) for a in ("-i", arquivos[fid])]
    print("Separando o trecho do seu vídeo...", file=sys.stderr, flush=True)
    rodar(["ffmpeg", "-v", "error", "-y", *entradas, *args_script_filtro(arq), "-map", "[vout]", "-an",
           "-r", f"{fps.numerator}/{fps.denominator}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-g", "15",
           "-pix_fmt", "yuv420p", pasta / "eu.mp4"])
    arq.unlink(missing_ok=True)
    rodar(["ffmpeg", "-v", "error", "-y", "-ss", f"{de:.6f}", "-t", f"{dur:.6f}", "-i", p.caminho("trabalho/voz.wav"),
           "-ar", sons.SR, pasta / "voz.wav"])
    return r


CABECA_VOZ = 0.08  # silêncio antes da primeira palavra no vídeo só de voz


def nova_so_voz(nome: str, voz: Path, canal: str | None, formato: str, cores: tuple[str, str, str] | None = None,
                palavras: Path | None = None, permitir_download: bool = False, legenda: bool | None = None, fps: int = 60, fonte: str | None = None, visual: str | None = None,
                filme: str | None = None) -> dict:
    """Vídeo só com a voz: o áudio inteiro vira uma animação, em pé (9:16) ou deitada (16:9)."""
    if filme and not fonte:  # cada estilo de filme tem a fonte dele (estilos-filme/numeros.json)
        fonte = numeros_de_filme().get(estilo_de_filme(filme), {}).get("fonte")
    voz = Path(voz)
    if not voz.exists():
        raise ErroBora(f"Não achei o áudio: {voz}")
    pasta = pasta_cena(None, nome)
    pasta.mkdir(parents=True, exist_ok=True)
    rodar(["ffmpeg", "-v", "error", "-y", "-i", voz, "-vn", "-ac", "1", "-ar", sons.SR, pasta / "voz.wav"])
    dur = _dur(pasta / "voz.wav")
    if not 2 <= dur <= DUR_MAX_VOZ:
        raise ErroBora(f"O áudio precisa ter de 2 a {DUR_MAX_VOZ:.0f} segundos (esse tem {dur:.1f} s). Faça em dois vídeos.")
    if palavras:
        ws = json.loads(Path(palavras).read_text(encoding="utf-8"))
    else:
        from .transcricao import transcrever_fonte
        rodar(["ffmpeg", "-v", "error", "-y", "-i", pasta / "voz.wav", "-ar", "16000", "-ac", "1", pasta / "fala.wav"])
        ws = transcrever_fonte(pasta / "fala.wav", pasta / "palavras.json", permitir_download=permitir_download)
    comeco = max(ws[0]["ini"], min(som.inicio_da_fala(pasta / "voz.wav"), ws[0]["fim"] - 0.1)) if ws else 0.0
    corte = round(comeco - CABECA_VOZ, 3) if ws else 0.0
    if corte > 0.02:  # o vídeo não pode abrir mudo: a primeira palavra vem logo (16/12)
        inteira = pasta / "voz-inteira.wav"
        trocar(pasta / "voz.wav", inteira)
        rodar(["ffmpeg", "-v", "error", "-y", "-ss", f"{corte:.3f}", "-i", inteira, "-ar", sons.SR, pasta / "voz.wav"])
        inteira.unlink(missing_ok=True)
        ws = [dict(w, ini=round(max(0.0, w["ini"] - corte), 3), fim=round(max(0.05, w["fim"] - corte), 3)) for w in ws]
        dur = _dur(pasta / "voz.wav")
    w, h = (1080, 1920) if formato == "9:16" else (1920, 1080)
    q = int(dur * fps)
    c = {"versao": 1, "nome": nome, "projeto": None, "de": 0.0, "dur": q / fps, "q_ini": 0, "q_fim": q,
                         "w": w, "h": h, "fps": [fps, 1], "video": False, "rosto": [.5, .4], **aparencia(visual, canal, cores, fonte),
                         "palavras": _palavras_da_cena(ws, 0, dur), "aprovada": False,
                         "legenda": True if legenda is None else legenda}
    if filme:
        c["filme"] = estilo_de_filme(filme)
        c["fps"] = [30, 1]  # os estilos de filme são feitos a 30 quadros por segundo
        c["q_fim"] = int(c["dur"] * 30)
    return _base(pasta, c) if c["dur"] <= PARTE_MAX else _base_em_partes(pasta, c)


def dividir(palavras: list[dict], dur: float) -> list[float]:
    """Onde cortar um áudio longo em partes: na maior pausa perto de PARTE_IDEAL, de preferência no fim de uma frase."""
    cortes, ini = [], 0.0
    while dur - ini > PARTE_MAX:
        melhor = None
        for a, b in zip(palavras, palavras[1:]):
            meio = (a["f"] + b["t"]) / 2
            if ini + 20 <= meio <= ini + PARTE_MAX - 8 and dur - meio >= 12:
                nota = min(b["t"] - a["f"], 1.2) + (.8 if a["p"].rstrip()[-1:] in ".?!" else 0) - abs(meio - ini - PARTE_IDEAL) / 40
                if melhor is None or nota > melhor[0]:
                    melhor = (nota, meio)
        ini = melhor[1] if melhor else ini + PARTE_IDEAL  # trecho sem nenhuma fala: corta no tempo
        cortes.append(ini)
    return cortes


def _base_em_partes(pasta: Path, c: dict) -> dict:
    antigas = pasta / "partes"
    if antigas.exists():
        shutil.rmtree(pasta / "partes-anteriores", ignore_errors=True)
        antigas.rename(pasta / "partes-anteriores")  # refazer não perde o desenho de antes
    for velho in ("imagem.webm", "imagem.mp4", "imagem.marca", "cena.mp4", "folha.jpg", "cena.js", "legenda.txt"):
        (pasta / velho).unlink(missing_ok=True)
    fps = c["fps"][0]
    qs = [0, *(round(t * fps) for t in dividir(c["palavras"], c["dur"])), c["q_fim"]]
    c["partes"] = [[a, b] for a, b in zip(qs, qs[1:])]
    (pasta / "imagens").mkdir(exist_ok=True)
    _gravar(pasta, c)
    textos, total = [], len(c["partes"])
    for n, (a, b) in enumerate(c["partes"], 1):
        sub, de, dur = _pasta_parte(pasta, n), a / fps, (b - a) / fps
        sub.mkdir(parents=True)
        ws = [{"p": w["p"], "t": round(w["t"] - de, 3), "f": round(w["f"] - de, 3)} for w in c["palavras"] if de - .05 <= w["t"] < b / fps - .05]
        parte = {k: v for k, v in c.items() if k != "partes"}
        _gravar(sub, {**parte, "nome": f"{c['nome']} (parte {n})", "parte": n, "de_partes": total, "dur": dur, "q_ini": 0, "q_fim": b - a, "palavras": ws})
        escrever_texto(sub / "cena.js", ESQUELETO)
        rodar(["ffmpeg", "-v", "error", "-y", "-ss", f"{de:.6f}", "-t", f"{dur:.6f}", "-i", pasta / "voz.wav", sub / "voz.wav"])
        textos.append(f"Parte {n} ({de:.1f} a {b / fps:.1f} s, dura {dur:.1f} s). Desenhe em: {sub / 'cena.js'}\nFala: "
                      + fala_com_tempos(ws))
    return {"pasta": str(pasta), "dur": c["dur"], "w": c["w"], "h": c["h"], "partes": total,
            "texto": f"Vídeo '{c['nome']}' criado: {c['dur']:.1f} s, {c['w']}x{c['h']}, em {total} partes. Cada parte tem o próprio "
                     "cena.js, e os tempos da fala começam do zero em cada uma.\n\n" + "\n\n".join(textos)}


def _dur(arq: Path) -> float:
    return float(rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", arq]).stdout.strip())


# ---------------- ensaio (sem navegador) e página ----------------

def ensaiar(pasta: Path, c: dict) -> dict:
    """Roda o desenho sem navegador: pega palavra que não existe, peça errada e tempo torto, e anota os sons."""
    if c.get("filme"):
        return ensaio_filme(pasta, c)
    if c.get("partes"):
        juntos, fps = {"sons": [], "parados": [], "impactos": 0, "titulo": False, "dur": c["dur"]}, c["fps"][0]
        for n, (a, _) in enumerate(c["partes"], 1):
            sub = _pasta_parte(pasta, n)
            pc = _ler(sub)
            pc["imagens"] = c["imagens"]
            _gravar(sub, pc)
            try:
                d = ensaiar(sub, pc)
            except ErroBora as e:
                raise ErroBora(f"Parte {n}: {e}") from None
            juntos["sons"] += [dict(s, t=s["t"] + a / fps) for s in d["sons"]]
            juntos["impactos"] += d.get("impactos") or 0
            juntos["titulo"] = juntos["titulo"] or bool(d.get("titulo"))
            juntos["parados"] += [[x + a / fps, y + a / fps] for x, y in d.get("parados") or []]
        return juntos
    r = rodar(["node", RAIZ / "ensaio.cjs", pasta / "cena.json", RAIZ / "bora.js", pasta / "cena.js", *_comum(pasta)], checar=False)
    try:
        d = json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        raise ErroBora(f"Não consegui ler o desenho da cena ({pasta / 'cena.js'}):\n{(r.stderr or r.stdout).strip()[-600:]}") from None
    if not d["ok"]:
        raise ErroBora(f"O desenho da cena tem um problema{' (linha %d do cena.js)' % d['linha'] if d.get('linha') else ''}: {d['erro']}")
    for s in d["sons"]:
        if s["tipo"] not in sons.TIPOS and not re.fullmatch(r"[a-z]+\d*", s["tipo"]) or re.sub(r"\d+$", "", s["tipo"]) not in (*sons.TIPOS, *biblioteca.efeitos()):
            raise ErroBora(f"Não existe o som '{s['tipo']}'. Os que existem: {', '.join(sons.TIPOS)} e os da biblioteca: {', '.join(biblioteca.efeitos())}.")
    if d["ultimo"] == 0 and not c.get("short"):  # Short só com título e a pessoa é válido
        raise ErroBora(f"O desenho está vazio. Escreva a cena em {pasta / 'cena.js'}.")
    if c["video"] and not c.get("short") and not (d.get("sobre") and not d["usa_eu"]):  # peças por cima da pessoa em tela cheia: ela não precisa encolher
        if not d["usa_eu"] or d["voltou"] is None:
            raise ErroBora("Numa cena com a pessoa, ela precisa encolher (B.encolhe) e voltar pra tela cheia no fim (B.cresce).")
        if d["voltou"] > c["dur"] + .01:
            raise ErroBora(f"A pessoa só termina de voltar em {d['voltou']:.2f} s, depois do fim da cena ({c['dur']:.2f} s). "
                           "Chame o B.cresce antes.")
    d["dur"] = c["dur"]
    return d


def _onde_imagens(pasta: Path) -> Path:
    """As partes de um vídeo longo usam a mesma pasta "imagens", a do vídeo."""
    return (pasta.parent.parent if pasta.parent.name == "partes" else pasta) / "imagens"


def _comum(pasta: Path) -> list[Path]:
    """Desenho que se repete nas partes de um vídeo longo (os personagens da história): <vídeo>/comum.js, opcional."""
    arq = pasta.parent.parent / "comum.js"
    return [arq] if pasta.parent.name == "partes" and arq.exists() else []


def imagens_da_cena(pasta: Path) -> dict[str, list[int]]:
    """{nome: [largura, altura]} dos PNG e JPG que a pessoa pôs na pasta "imagens" da cena."""
    achadas = {}
    for arq in sorted((_onde_imagens(pasta)).glob("*")):
        if arq.suffix.lower() in (".png", ".jpg", ".jpeg"):
            r = rodar(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", arq])
            achadas[arq.name] = [int(v) for v in r.stdout.strip().split("x")[:2]]
    return achadas


def compor(pasta: Path, c: dict, nome: str = "comp") -> Path:
    comp = pasta / nome
    shutil.rmtree(comp, ignore_errors=True)
    (comp / "assets").mkdir(parents=True)
    shutil.copyfile(fontes.PASTA / fontes.da_cena(c)[1]["titulo"], comp / "assets" / "titulo.ttf")
    if c.get("filme"):  # estilo de filme: a página é o filme.html que a IA escreveu, com os dados da cena em window.C
        dados = json.dumps({k: c[k] for k in ("w", "h", "dur", "palavras", "cores", "fonte") if k in c}, ensure_ascii=False).replace("<", "\\u003c")
        html = (pasta / "filme.html").read_text(encoding="utf-8")
        injeta = f"<script>window.C = {dados};</script><style>@font-face{{font-family:'Titulo';src:url('assets/titulo.ttf')}}html,body{{margin:0;background:#000;overflow:hidden}}canvas{{display:block}}</style>"
        html = html.replace("<head>", "<head>" + injeta, 1) if "<head>" in html else injeta + html
        escrever_texto(comp / "index.html", html)
        return comp
    if c["video"]:
        shutil.copyfile(pasta / "eu.mp4", comp / "assets" / "eu.mp4")
    if c.get("recorte") and (pasta / "recorte").exists():
        shutil.copytree(pasta / "recorte", comp / "assets" / "recorte", ignore=shutil.ignore_patterns("*.txt"))
    if c.get("imagens"):
        (comp / "assets" / "imagens").mkdir()
        for nome in c["imagens"]:
            shutil.copyfile(_onde_imagens(pasta) / nome, comp / "assets" / "imagens" / nome)
    w, h, dur, cor = c["w"], c["h"], c["dur"], c["cores"]
    maior = round(max(w, h) * .68)
    variaveis = "".join(f"--{k}:{v};" for k, v in cor.items())
    dados = json.dumps({k: c[k] for k in ("w", "h", "dur", "video", "rosto", "palavras", "imagens", "parte", "de_partes", "eu0") if k in c}, ensure_ascii=False).replace("<", "\\u003c")
    e0 = c.get("eu0") or {"x": 0, "y": 0, "w": w, "h": h}  # onde a pessoa começa (no Short com o vídeo deitado, no meio)
    eu = (f'<div id="eu" style="width:{e0["w"]}px;height:{e0["h"]}px;border-radius:{e0.get("r", 0)}px;border-width:{e0.get("b", 0)}px;transform:translate({e0["x"]}px,{e0["y"]}px)"><video id="v" src="assets/eu.mp4" muted playsinline data-start="0" '
          f'data-duration="{dur}" data-track-index="0"></video></div>'
          '<div id="recorte" class="g" style="opacity:0;transform-origin:50% 60%"></div>') if c["video"] else ""
    html = f"""<!doctype html><html lang="pt-BR"><head><meta charset="UTF-8"><link rel="icon" href="data:,"><style>
{fontes.css_titulo(c)}
:root{{{variaveis}}}
{(RAIZ / 'bora.css').read_text(encoding='utf-8')}
{visuais.css(c)}
html,body,#root{{width:{w}px;height:{h}px}}
#l1{{width:{maior}px;height:{maior}px;left:{-round(w * .25)}px;top:{-round(h * .28)}px;background:radial-gradient(circle,{cor['luz1']},{cor['destaque']}00 68%)}}
#l2{{width:{maior}px;height:{maior}px;left:{round(w * .28)}px;top:{round(h * .5)}px;background:radial-gradient(circle,{cor['luz2']},{cor['segunda']}00 68%)}}
</style></head><body><div id="root" data-composition-id="cena" data-start="0" data-width="{w}" data-height="{h}" data-duration="{dur}" data-fps="{c['fps'][0]}/{c['fps'][1]}">
<div id="l1" class="luz"></div><div id="l2" class="luz"></div><div id="pts"></div><div id="palco" class="g"></div>{eu}<div id="frente" class="g" style="z-index:60"></div><div id="fixo" class="g" style="z-index:55"></div></div>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script><script>
{(RAIZ / 'bora.js').read_text(encoding='utf-8')}
{''.join(a.read_text(encoding='utf-8') for a in _comum(pasta))}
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
    if c.get("partes"):
        raise ErroBora(f"Esse vídeo tem {len(c['partes'])} partes. Diga qual quer olhar: --parte 1.")
    c["imagens"] = imagens_da_cena(pasta)
    _gravar(pasta, c)
    ensaio = ensaiar(pasta, c)
    f = gerador.ferramentas()
    ts = [min(max(0.0, t), c["dur"] - .02) for t in (tempos or [c["dur"] * (i + .5) / 20 for i in range(20)])]
    deitada = c["w"] > c["h"]
    comp, quadros = compor(pasta, c, "comp-olhar"), pasta / "olhar"
    shutil.rmtree(quadros, ignore_errors=True)
    quadros.mkdir()
    try:
        r = rodar(["node", RAIZ / "olhar.cjs", f["pptr"], f["nav"], f["gsap"], comp, quadros,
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
    if c.get("partes"):
        total = len(c["partes"])
        for n in range(1, total + 1):
            print(f"Parte {n} de {total}", file=sys.stderr, flush=True)
            _gerar_imagem(_pasta_parte(pasta, n), _ler(_pasta_parte(pasta, n)))
        lista, parcial = pasta / "lista.txt", pasta / "imagem.parcial.mp4"
        lista.write_text("".join(f"file 'partes/{n:02d}/imagem.mp4'\n" for n in range(1, total + 1)), encoding="utf-8")
        rodar(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", parcial])
        trocar(parcial, pasta / "imagem.mp4")
        lista.unlink(missing_ok=True)
        return
    comp = compor(pasta, c)
    gerador.gerar(comp, pasta / "imagem.mp4", c["w"], c["h"], Fraction(*c["fps"]), c["q_fim"] - c["q_ini"], com_pessoa=c["video"],
                  recorte=bool(c.get("recorte")), filme=bool(c.get("filme")))
    (pasta / "imagem.webm").unlink(missing_ok=True)
    shutil.rmtree(comp, ignore_errors=True)


def montar(pasta: Path, musica: Path | None = None, *, legenda: bool | None = None, fortes: list[str] | None = None,
           reusar: bool = False, permitir_download: bool = False) -> dict:
    """reusar=True aproveita a imagem já gerada: muda só legenda, música e som, em segundos."""
    from .som import medir_lufs
    c = _ler(pasta)
    c["imagens"] = imagens_da_cena(pasta)
    if legenda is not None:
        c["legenda"] = legenda
    if fortes is not None:
        c["fortes"] = fortes
    if musica:
        c["musica"] = str(Path(musica).resolve())  # pros créditos da descrição
    _gravar(pasta, c)
    r = ensaiar(pasta, c)
    if musica and not Path(musica).exists():
        raise ErroBora(f"Não achei a música: {musica}")
    if reusar and not imagem_da_cena(pasta).exists():
        raise ErroBora("A cena ainda não foi gerada. Rode o cena montar sem o --reusar.")
    c["recorte"] = bool(r.get("recorte")) and bool(c.get("video"))
    if c["recorte"]:
        from . import recorte
        recorte.preparar(pasta, permitir_download)
    _gravar(pasta, c)
    if not reusar:
        _gerar_imagem(pasta, c)
    n = round(c["dur"] * sons.SR)
    afinados, _ = sons.afinar(r["sons"])  # a passada anti-forçado (o resumo sai no aviso_sem_som)
    sons.faixa(afinados, n, pasta / "sons.wav")
    voz = voz_da_cena(pasta)
    st = "aformat=channel_layouts=stereo"
    chiado, fez = ("", "limpei o fundo com IA") if voz.name == "voz-ia.wav" else som.filtro_de_chiado(voz)
    print(f"Voz: {fez}.", file=sys.stderr, flush=True)
    cheia, trilha = pasta / "voz-cheia.wav", pasta / "trilha.wav"  # temporários: saem no fim
    som.voz_cheia(voz, cheia, antes=chiado, canais=1, amostras=round(_dur(voz) * sons.SR))
    lufs_voz, _ = medir_lufs(cheia)
    ganho = max(-20.0, min(24.0, sons.REFERENCIA_LUFS - lufs_voz))
    entradas = ["-i", imagem_da_cena(pasta), "-i", cheia, "-i", pasta / "sons.wav"]
    f = f"[1:a]volume={ganho:.2f}dB,alimiter=limit=0.8:level=0,{st},asplit[v][k];[2:a]{st}[s];"
    if musica:
        plano = som.trilha(Path(musica), c["dur"], trilha, lufs_alvo=sons.REFERENCIA_LUFS - som.DISTANCIA_PADRAO)
        print(som.texto_trilha(plano), file=sys.stderr, flush=True)
        entradas += ["-i", trilha]
        f += (f"[3:a]{st}[m];"
              "[m][k]sidechaincompress=threshold=0.1:ratio=2:attack=20:release=300[d];[v][s][d]amix=inputs=3")
    else:
        f += "[k]anullsink;[v][s]amix=inputs=2"
    f += f":normalize=0,alimiter=limit=0.8:level=0,apad=whole_len={n},atrim=end_sample={n}[a]"
    leg = (not c["video"] or c.get("short")) and c.get("legenda")
    if leg:
        ass = legenda_da_cena(pasta, c)
        f += f";[0:v]subtitles={escapar_caminho_filtro(ass)}:fontsdir={escapar_caminho_filtro(pasta / 'fonte-da-legenda')}[v0]"
    parcial = pasta / "cena.parcial.mp4"
    try:
        rodar(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", f, "-map", "[v0]" if leg else "0:v", "-map", "[a]", "-t", c["dur"],
               "-r", f"{c['fps'][0]}/{c['fps'][1]}", "-c:v", "libx264", "-preset", "medium", *(["-crf", "20", "-maxrate", "8M", "-bufsize", "16M"] if c.get("filme") else ["-crf", "18"]), "-pix_fmt", "yuv420p",
               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", parcial])
    finally:
        cheia.unlink(missing_ok=True)
        trilha.unlink(missing_ok=True)
    trocar(parcial, pasta / "cena.mp4")
    c["sons"] = r["sons"]
    c["aprovada"] = False  # desenho novo pede aprovação nova
    _gravar(pasta, c)
    fo = folha(pasta, c)
    return {"video": str(pasta / "cena.mp4"), "folha": str(fo), "sons": len(r["sons"]),
            "texto": f"Cena pronta: {pasta / 'cena.mp4'}\nConfira os quadros em {fo} antes de mostrar.{aviso_parado(r)}{aviso_sem_som(r, c)}{aviso_sem_titulo(r, c)}{som.texto_checagem(pasta / 'cena.mp4')}"}


def voz_da_cena(pasta: Path) -> Path:
    """A voz que entra na cena. Com a limpeza com IA instalada e fundo na gravação, a voz separada do fundo (guardada
    em voz-ia.wav e refeita só quando a voz muda): a pessoa não aceita o som só com o redutor comum (16/12)."""
    voz, limpa = pasta / "voz.wav", pasta / "voz-ia.wav"
    if limpa.exists() and limpa.stat().st_mtime >= voz.stat().st_mtime:
        return limpa
    if not som.tem_limpeza_ia():
        return voz
    try:
        print("Voz: limpando o fundo com IA...", file=sys.stderr, flush=True)
        som.separar_voz(voz, limpa)
        n = round(_dur(voz) * sons.SR)
        tmp = limpa.with_name("voz-ia.parcial.wav")
        rodar(["ffmpeg", "-v", "error", "-y", "-i", limpa, "-af", f"aresample={sons.SR},apad=whole_len={n},atrim=end_sample={n}", "-ac", "1", tmp])
        trocar(tmp, limpa)
        return limpa
    except ErroBora as e:
        print(f"Voz: {e} Vou usar a limpeza comum.", file=sys.stderr, flush=True)
        limpa.unlink(missing_ok=True)
        return voz


SEGUNDOS_POR_SOM = 6.0  # cena muda cansa: pelo menos um som a cada 6 s (teste do Codex, 16/12: 1 som em 39 s)
SOM_COLADO_S = 0.2  # dois sons mais perto que isso viram barulho
SOM_REPETIDO = 0.6  # o mesmo som em mais que isso dos sons soa forçado (teste do Claude, 16/12)


def aviso_sem_som(r: dict, c: dict) -> str:
    """Avisos sobre os efeitos sonoros: cena quase muda, sons colados, o mesmo som repetido demais e o que a passada
    anti-forçado tirou."""
    ss, resumo = sons.afinar(r["sons"])  # os avisos olham o que vai tocar de verdade, depois da passada anti-forçado
    dur, out = float(c["dur"]), ""
    n = len(ss)
    if sons.texto_afinar(resumo):
        out += ("\n" + sons.texto_afinar(resumo) + " A passada roda sozinha antes de mixar; se faltou som onde importa, "
                "mude o desenho.")
    if dur >= SEGUNDOS_POR_SOM and n < dur / SEGUNDOS_POR_SOM:
        out += (f"\nA cena tem só {n} efeito(s) sonoro(s) em {dur:.0f} s: ficou quase muda. Ponha pelo menos um a cada "
                f"{SEGUNDOS_POR_SOM:.0f} s, onde algo entra, bate ou cai (B.surge, B.bate, B.impacto, B.voa ou B.som; veja a "
                "etapa 05b) e rode o cena montar de novo antes de mostrar.")
    colados = [f"{b['t']:.1f}" for a, b in zip(ss, ss[1:]) if b["t"] - a["t"] < SOM_COLADO_S]
    if colados:
        out += (f"\nSons colados (menos de {SOM_COLADO_S:.1f} s um do outro) em {', '.join(colados[:6])} s: deixe só um em cada "
                "lugar (`{ som: false }` tira o som de uma peça).")
    if n >= 5:
        tipos = [re.sub(r"\d+$", "", s["tipo"]) for s in ss]
        mais = max(set(tipos), key=tipos.count)
        if tipos.count(mais) / n > SOM_REPETIDO:
            out += (f"\nO som '{mais}' é {tipos.count(mais)} de {n}: soa forçado. Varie com os da biblioteca, no que combina com a "
                    "fala (dinheiro, notificacao, carimbo, acerto, erro, risada, digitacao; `efeitos baixar` uma vez).")
    return out


def aviso_sem_titulo(r: dict, c: dict) -> str:
    """No Short só de voz, a headline fixa no alto prende (o melhor Short do teste de 16/12 tinha)."""
    if c["h"] > c["w"] and not c.get("video") and not r.get("titulo"):
        return ("\nO Short está sem headline. Ponha B.titulo(\"CIMA\", \"BAIXO\") com a frase que prende (de 2 a 6 palavras "
                "em cada faixa) e deixe livre o alto da tela pra ela.")
    return ""


# ---------------- comandos ----------------

def _proj(args) -> Projeto | None:
    return carregar(pasta_projeto(args.projeto)) if args.projeto else None


def _alvo(p: Projeto | None, args) -> Path:
    """A pasta da cena, ou a de uma parte dela (--parte)."""
    pasta = pasta_cena(p, args.nome)
    if not args.parte:
        return pasta
    total = len(_ler(pasta).get("partes") or [])
    if not 1 <= args.parte <= total:
        raise ErroBora(f"Esse vídeo tem {total} partes." if total else "Esse vídeo não tem partes: tire o --parte.")
    return _pasta_parte(pasta, args.parte)


def _tres_cores(args) -> tuple[str, str, str] | None:
    tres = (args.destaque, args.segunda, args.fundo)
    if any(tres) and args.visual:
        return tres  # troca só as cores pedidas do visual
    if any(tres) and not all(tres):
        raise ErroBora("Pra escolher as cores, passe as três: --destaque, --segunda e --fundo.")
    return tres if all(tres) else None


def _cmd_nova(args):
    p = _proj(args)
    fonte = fontes.exigir(args.fonte) if args.fonte else None
    if p:
        if args.de is None or args.ate is None:
            raise ErroBora("Diga o trecho do vídeo cortado, em segundos: --de 19.3 --ate 31.8.")
        try:
            rosto = tuple(float(x) for x in args.rosto.split(","))
        except ValueError:
            rosto = ()
        if len(rosto) != 2 or not all(0 <= v <= 1 for v in rosto):
            raise ErroBora("O --rosto é o centro do rosto na tela, de 0 a 1: largura,altura. Por exemplo: --rosto 0.48,0.38.")
        r = nova(p, args.nome, args.de, args.ate, rosto, fonte, args.visual)
    elif args.voz:
        r = nova_so_voz(args.nome, Path(args.voz), args.canal, args.formato, _tres_cores(args),
                        Path(args.palavras) if args.palavras else None, args.permitir_download,
                        None if args.legenda is None else args.legenda == "sim", int(args.fps), fonte, args.visual,
                        getattr(args, "filme", None))
    else:
        raise ErroBora("Diga de onde vem a cena: --projeto \"<nome>\" (vídeo com a pessoa) ou --voz \"<áudio>\" (só a voz).")
    return r if args.json else r["texto"]


def previa_com_musica(p: Projeto, pasta: Path, musica: Path) -> Path:
    """Só pra conferir: a cena com a pessoa e a música do vídeo por baixo, no volume do canal. O vídeo final continua
    tendo a música posta pelo 'som' (17/12: a primeira cena mostrada sem trilha "não ficou legal")."""
    if not Path(musica).exists():
        raise ErroBora(f"Não achei a música {musica}.")
    voz, mix, saida = pasta / "previa-voz.wav", pasta / "previa-mix.wav", pasta / "cena-com-musica.mp4"
    rodar(["ffmpeg", "-v", "error", "-y", "-i", pasta / "cena.mp4", "-vn", "-ac", "2", "-ar", str(som.SR), "-c:a", "pcm_s16le", voz])
    try:
        musica_db = estilo_mod.carregar(p.canal).musica_db
    except ErroBora:
        musica_db = -11.0
    som.mixar(voz, Path(musica), mix, musica_db=musica_db)
    rodar(["ffmpeg", "-v", "error", "-y", "-i", pasta / "cena.mp4", "-i", mix, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", saida])
    for f in (voz, mix):
        f.unlink(missing_ok=True)
    return saida


def _cmd_montar(args):
    p = _proj(args)
    if p and (args.legenda or args.fortes):
        raise ErroBora("Dentro da cena com a pessoa não tem legenda. O --legenda e o --fortes são só pra vídeo de voz.")
    alvo = _alvo(p, args)
    r = montar(alvo, Path(args.musica) if args.musica and not p else None,
               legenda=None if args.legenda is None else args.legenda == "sim",
               fortes=args.fortes.split(",") if args.fortes else None, reusar=args.reusar,
               permitir_download=getattr(args, "permitir_download", False))
    if p and args.musica:  # com a pessoa: a música vai só numa cópia pra conferir; no vídeo quem põe é o 'som'
        com = previa_com_musica(p, alvo, Path(args.musica))
        r["com_musica"] = str(com)
        r["texto"] += f"\nPra conferir com a música por baixo: {com} (no vídeo final a música vem do comando 'som')."
    return r if args.json else r["texto"]


def _cmd_folha(args):
    pasta = _alvo(_proj(args), args)
    c = _ler(pasta)
    if not (pasta / "cena.mp4").exists():
        raise ErroBora("A cena ainda não foi gerada. Rode: cena montar.")
    return str(folha(pasta, c, [float(x) for x in args.tempos.split(",")] if args.tempos else None))


def _cmd_olhar(args):
    f, aviso = olhar(_alvo(_proj(args), args), [float(x) for x in args.tempos.split(",")] if args.tempos else None)
    return f"{f}\nOs quadros vão da esquerda pra direita, na ordem dos tempos. A legenda não aparece aqui.{aviso}"


def _cmd_legenda(args):
    if args.projeto:
        raise ErroBora("A legenda de frase é do vídeo só de voz e dos Shorts. No vídeo gravado, use o comando 'legendar'.")
    return texto_legenda(pasta_cena(None, args.nome))


def texto_legenda(pasta: Path) -> str:
    c = _ler(pasta)
    nova_ = not (pasta / "legenda.txt").exists()
    linhas, ts, av = legendas(pasta, c)
    corpo = "\n".join(f"{n:3d} [{a:6.2f} a {b:6.2f}] {l}" for n, (l, (a, b)) in enumerate(zip(linhas, ts), 1))
    return (f"{pasta / 'legenda.txt'}" + (" (rascunho: reescreva frase por frase e rode de novo)" if nova_ else "") + f"\n{corpo}\n"
            + ("ARRUME:\n  " + "\n  ".join(av) if av else "Legenda certa: tudo cabe, dá tempo de ler e cobre a fala inteira."))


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
    if sim and not imagem_da_cena(pasta).exists():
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
    return ("\n".join(f"{c['de']:.1f} s a {c['de'] + c['dur']:.1f} s  {c['nome']}  ({'aprovada' if c.get('aprovada') else 'não aprovada'})"
                       for c in listar(p)) or "Nenhuma cena ainda.") + texto_emendas(p)


def registrar(sub) -> None:
    raiz = sub.add_parser("cena", help="cenas animadas: com a pessoa na tela ou só com a voz")
    s = raiz.add_subparsers(dest="acao", metavar="<ação>", required=True)

    def novo(nome, ajuda, func):
        a = s.add_parser(nome, help=ajuda)
        a.add_argument("--projeto", help="projeto do vídeo (sem ele, é um vídeo só de voz)")
        if nome not in ("listar", "quadro"):
            a.add_argument("--nome", required=True, help="nome da cena")
        if nome in ("montar", "olhar", "folha"):
            a.add_argument("--parte", type=int, help="só uma parte, num vídeo longo de voz")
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
    a.add_argument("--visual", help="número ou nome do visual (visual mostrar); sem ele, o do canal")
    a.add_argument("--fonte", help="nome ou número da fonte (fontes mostrar); sem ela, a do canal ou Poppins")
    a.add_argument("--legenda", choices=("sim", "nao"), help="legenda no vídeo só de voz (já vem ligada)")
    a.add_argument("--fps", choices=("30", "60"), default="60", help="quadros por segundo do vídeo só de voz (30 gera na metade do tempo)")
    a.add_argument("--filme", help="estilo de filme da pasta estilos-filme (ex.: vaporwave); a cena vira um filme.html (etapa 05d)")
    a.add_argument("--permitir-download", action="store_true", help="pode baixar o modelo de transcrição")
    a = novo("montar", "confere o desenho, gera a cena e a folha de quadros", _cmd_montar)
    a.add_argument("--musica", help="música de fundo (com a pessoa: só numa cópia pra conferir a cena)")
    a.add_argument("--legenda", choices=("sim", "nao"), help="liga ou desliga a legenda (só pra vídeo de voz)")
    a.add_argument("--fortes", help="palavras da legenda que saem na cor do canal, separadas por vírgula")
    a.add_argument("--permitir-download", action="store_true", help="pode baixar o modelo do recorte da pessoa (176 MB, uma vez)")
    a.add_argument("--reusar", action="store_true", help="aproveita a imagem já gerada e refaz só legenda, música e som")
    novo("legenda", "escreve o rascunho da legenda e confere tempo, tamanho e quebra", _cmd_legenda)
    a = novo("quadro", "tira um quadro com régua, pra achar o --rosto", _cmd_quadro)
    a.add_argument("--em", type=float, required=True, help="tempo no vídeo cortado (s)")
    a = novo("olhar", "quadros da cena em segundos, sem gerar o vídeo", _cmd_olhar)
    a.add_argument("--tempos", help="tempos (s) separados por vírgula")
    a = novo("folha", "tira os quadros dos tempos pedidos", _cmd_folha)
    a.add_argument("--tempos", help="tempos (s) separados por vírgula")
    novo("aprovar", "põe a cena no vídeo final", lambda a: _marcar(a, True))
    novo("tirar", "tira a cena do vídeo final", lambda a: _marcar(a, False))
    novo("listar", "mostra as cenas do projeto", _cmd_listar)
