"""Blocos de efeito (HyperFrames adaptados): a ficha do catálogo e o contrato de cada arquivo.

O contrato é conferido pelo texto do arquivo (sem navegador). O render de verdade fica em
test_hyperframes.py (test_render_real, só com o HyperFrames instalado).
"""
import html
import json
import re
from html.parser import HTMLParser

import pytest

from bora_lib import blocos, estilo

RAIZ = blocos.PASTA_BLOCOS.parent
PASTAS = sorted(p.name for p in blocos.PASTA_BLOCOS.iterdir() if p.is_dir() and p.name != "hyperframes")
CATALOGO = blocos.carregar_catalogo()

SONS = (None, "impacto", "whoosh", "pop", "tique", "subida")
TIPOS = ("sobre", "tela_cheia", "apontador", "transicao")
LUGARES = ("titulo", "tarja", "canto", "tela", "ponto")
EXTRAS = {"itens", "cues", "ponto"}  # variáveis opcionais além dos campos da ficha
GSAP = "https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"
URLS_PERMITIDAS = {GSAP, "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"}  # svg: nome, não rede
# tokens que o compor põe na raiz (--accent e --accent-2 existem só pra compatibilidade: bloco nosso não usa)
TOKENS = {"--fg", "--brand", "--bg", "--on-brand", "--font-display", "--font-body"}
CORES_COM_NOME = set("""
aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood
cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray
darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen
darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue
firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew
hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan
lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray
lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue
mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred
midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple
rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue
slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white
whitesmoke yellow yellowgreen
""".split())
PROPRIEDADES_DE_COR = (r"color|background(?:-color)?|backgroundColor|border(?:-[a-z]+)*|border[A-Z][A-Za-z]*|"
                       r"outline(?:-color)?|outlineColor|fill|stroke|text-shadow|textShadow|box-shadow|boxShadow|"
                       r"stop-color|stopColor|flood-color|lighting-color|text-decoration(?:-color)?|"
                       r"textDecorationColor|caret-color|accent-color|column-rule(?:-color)?|-webkit-text-stroke")
INGLES = re.compile(r"\b(the|and|your|you|ship|it|today|episode|name|title|headline|subscribe|click|here|now|new)\b",
                    re.I)


# ---------------- ajudantes ----------------

def _sem_comentarios(texto: str) -> str:
    """Tira comentários de HTML, CSS e JS (o comentário original do bloco fica, mas não conta nas regras)."""
    texto = re.sub(r"<!--.*?-->", "", texto, flags=re.S)
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
    return re.sub(r"(?m)(^|[\s;{}(),])//[^\n]*", r"\1", texto)


class _Tags(HTMLParser):
    """Guarda as tags de abertura com os atributos (como o navegador lê, entidades já desfeitas) e o texto
    solto dentro do <template> (fora de <style> e <script>)."""

    def __init__(self):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []
        self.texto_no_template: list[str] = []
        self._template = 0
        self._codigo = 0

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == "template":
            self._template += 1
        elif tag in ("style", "script"):
            self._codigo += 1

    def handle_endtag(self, tag):
        if tag == "template":
            self._template -= 1
        elif tag in ("style", "script"):
            self._codigo -= 1

    def handle_data(self, data):
        if self._template and not self._codigo and data.strip():
            self.texto_no_template.append(data.strip())


def _ler(texto: str) -> _Tags:
    p = _Tags()
    p.feed(texto)
    return p


def _tags(texto: str) -> list[tuple[str, dict]]:
    return _ler(texto).tags


def _variaveis_declaradas(texto: str) -> list[dict]:
    m = re.search(r"data-composition-variables='([^']*)'", texto)
    assert m, "o bloco precisa declarar data-composition-variables (entre aspas simples)"
    declaradas = json.loads(html.unescape(m.group(1)))
    assert isinstance(declaradas, list)
    return declaradas


# ---------------- catálogo ----------------

def test_catalogo_bate_com_as_pastas():
    assert PASTAS, "nenhum bloco em blocos/"
    assert sorted(CATALOGO) == PASTAS


# a lista de 29 blocos aprovados pro catálogo
LISTA_APROVADA = {
    "headline-slam", "per-word-rise", "kinetic-center-build", "char-slam-explode", "titlecard-lockup",
    "lt-bold-block", "lt-kicker-name", "lt-color-block",
    "marker-highlight", "vox-annotate", "spring-pop", "mk-callout-highlight",
    "count-up", "number-pop-in", "mk-progress-stat",
    "marker-checklist-card", "mk-specs-list",
    "testimonial-card", "notification-stack",
    "hw-arrow", "hw-callout-circle", "hw-underline", "yt-feather-highlight",
    "comparison-split",
    "editorial-flash-overlay", "hw-scribble-transition", "torn-paper-rip",
    "cta-lockup", "yt-lower-third",
}


def test_catalogo_tem_exatamente_os_29_blocos_da_lista():
    assert len(LISTA_APROVADA) == 29
    assert set(CATALOGO) == LISTA_APROVADA


@pytest.mark.parametrize("nome", sorted(CATALOGO))
def test_catalogo_campos_validos(nome):
    f = CATALOGO[nome]
    assert isinstance(f, blocos.Ficha) and f.nome == nome
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", nome)
    assert f.grupo in estilo.GRUPOS
    assert f.tipo in TIPOS and f.lugar in LUGARES
    ids = [c.id for c in f.campos]
    assert len(ids) == len(set(ids)), "campo repetido"
    assert not set(ids) & EXTRAS, "itens, cues e ponto são extras, não campos"
    for c in f.campos:
        assert isinstance(c, blocos.Campo)
        assert re.fullmatch(r"[a-z][a-z0-9_]*", c.id)
        assert isinstance(c.rotulo, str) and c.rotulo.strip()
        assert isinstance(c.max_letras, int) and c.max_letras > 0
        assert isinstance(c.obrigatorio, bool)
    assert isinstance(f.itens_max, int) and f.itens_max >= 0
    assert 0 < f.dur_min <= f.dur_padrao <= f.dur_max
    limite = 0.5 if f.tipo == "transicao" else 0.05
    assert 0 <= f.batida_s <= limite
    assert f.batida_s < f.dur_min
    assert f.som in SONS
    assert isinstance(f.tira_legenda, bool)
    assert isinstance(f.quando, str) and f.quando.strip()
    assert f.arquivo == f"{nome}/{nome}.html"
    assert (blocos.PASTA_BLOCOS / f.arquivo).is_file()
    # o exemplo (usado no teste de render) respeita a própria ficha
    assert isinstance(f.exemplo, dict)
    if f.exemplo:
        assert set(f.exemplo) <= set(ids) | EXTRAS
        for c in f.campos:
            if c.obrigatorio:
                assert c.id in f.exemplo, f"exemplo sem o campo obrigatório {c.id}"
            if c.id in f.exemplo:
                assert isinstance(f.exemplo[c.id], str), "valores vão sempre como texto"
                assert len(f.exemplo[c.id]) <= c.max_letras


def test_listar_para_claude_uma_linha_por_bloco():
    texto = blocos.listar_para_claude()
    linhas = texto.strip().splitlines()
    assert len(linhas) == len(CATALOGO)
    for linha, (nome, f) in zip(linhas, sorted(CATALOGO.items())):
        assert linha.startswith(nome)
        assert f.grupo in linha and f.quando in linha
        for c in f.campos:
            assert c.id in linha and str(c.max_letras) in linha
        if f.itens_max:
            assert f"até {f.itens_max} itens" in linha


def test_creditos_e_licenca_de_cada_bloco():
    assert (RAIZ / "licencas" / "hyperframes-APACHE-2.0.txt").is_file()
    licenca = (RAIZ / "licencas" / "hyperframes-APACHE-2.0.txt").read_text(encoding="utf-8")
    assert "Apache License" in licenca and "Copyright 2026 HeyGen, Inc." in licenca
    creditos = (RAIZ / "CREDITOS.md").read_text(encoding="utf-8")
    for nome in CATALOGO:
        linhas = [l for l in creditos.splitlines() if f"`{nome}`" in l and "heygen-com/hyperframes" in l]
        assert len(linhas) == 1, f"o CREDITOS.md precisa de uma linha pro bloco {nome}"


def test_catalogo_ruim_vira_erro_em_portugues(tmp_path, monkeypatch):
    from bora_lib.caminhos import ErroBora
    (tmp_path / "catalogo.json").write_text('[{"nome": "x"}]', encoding="utf-8")
    monkeypatch.setattr(blocos, "PASTA_BLOCOS", tmp_path)
    with pytest.raises(ErroBora, match="catálogo"):
        blocos.carregar_catalogo()


# ---------------- contrato de cada arquivo ----------------

@pytest.mark.parametrize("nome", PASTAS)
def test_blocos_seguem_contrato(nome):
    assert nome in CATALOGO, f"blocos/{nome}/ não tem ficha no catalogo.json"
    _conferir_contrato(nome, (blocos.PASTA_BLOCOS / nome / f"{nome}.html").read_text(encoding="utf-8"))


def _conferir_contrato(nome: str, bruto: str) -> None:
    """O contrato do bloco, conferido no texto do arquivo. Falha com AssertionError."""
    ficha = CATALOGO[nome]
    texto = _sem_comentarios(bruto)

    # cabeçalho da licença, na primeira linha
    assert re.match(
        r"<!-- Adaptado de heygen-com/hyperframes \(Apache-2\.0\), Copyright 2026 HeyGen, Inc\.: "
        rf"registry/(?:blocks|components)/{re.escape(nome)}/{re.escape(nome)}\.html\. "
        r"Mudanças: (?:(?!-->).)+\. -->", bruto, re.S), "cabeçalho de licença fora do padrão"
    antes = re.sub(r"<!--.*?-->", "", bruto, flags=re.S).lstrip()
    assert antes.lower().startswith("<!doctype"), f"texto solto fora de comentário antes do doctype: {antes[:20]!r}"
    assert re.search(r'<html[^>]*\blang="pt-BR"', texto), "o bloco é em português: <html lang=\"pt-BR\">"

    # estrutura: subcomposição elástica dentro de <template>
    assert "<template" in texto
    lido = _ler(texto)
    tags = lido.tags
    raizes = [a for _, a in tags if a.get("id") == "root"]
    assert len(raizes) == 1 and raizes[0].get("data-composition-id") == nome
    assert not any("data-width" in a or "data-height" in a for _, a in tags), "elástico: sem data-width/height"
    assert "cqw" in texto or "cqh" in texto
    assert not re.search(r"\d(?:\.\d+)?(px|vw|vh)\b", texto), "tamanhos em cqw/cqh, não em px/vw/vh"
    # nada de texto fixo no desenho (sobra de "Episode 47", "Maya Chen"): todo texto vem dos campos
    assert lido.texto_no_template == [], f"texto fixo dentro do <template>: {lido.texto_no_template}"

    # variáveis: só por getVariables; exatamente os campos da ficha (+ itens, cues, ponto), todas texto
    assert "__hyperframes.getVariables()" in texto
    declaradas = _variaveis_declaradas(bruto)
    ids = {v["id"] for v in declaradas}
    assert ids - EXTRAS == {c.id for c in ficha.campos}, f"variáveis {sorted(ids)} x campos da ficha"
    assert all(v.get("type") == "string" for v in declaradas), "todo valor chega como texto (R8): type string"
    for v in declaradas:
        padrao = v.get("default", "")
        assert isinstance(padrao, str) and not INGLES.search(padrao), f"valor padrão em inglês: {padrao!r}"
    assert "data-var-" not in texto, "texto só por getVariables + textContent"

    # texto só com textContent
    assert not re.search(r"\b(innerHTML|outerHTML|insertAdjacentHTML)\b|document\s*\.\s*write", texto)

    # cores: var(--fg), var(--brand), var(--on-brand), var(--bg); hex, rgb só preto e branco; sem cor com nome
    for cor in re.findall(r"(?<![\w&#])#([0-9a-fA-F]{3,8})(?![\w-])", texto):
        assert cor.lower() in ("000", "000000", "fff", "ffffff"), f"cor fixa #{cor}"
    for args in re.findall(r"rgba?\(([^)]*)\)", texto):
        rgb = [x.strip() for x in re.split(r"[,\s/]+", args.strip()) if x.strip()][:3]
        assert rgb in (["0", "0", "0"], ["255", "255", "255"]), f"cor fixa rgb({args})"
    assert not re.search(r"(?<![\w-])(hsla?|hwb|lab|lch|oklab|oklch|color)\(", texto), "cor fixa em outra notação"
    for _, valor in re.findall(rf"(?<![\w-])({PROPRIEDADES_DE_COR})\s*[:=]\s*([^;{{}}\n]+)", texto):
        valor = re.sub(r"var\([^)]*\)|--[\w-]+", " ", valor)
        nomeadas = {p.lower() for p in re.findall(r"[A-Za-z]+", valor)} & CORES_COM_NOME
        assert not nomeadas, f"cor com nome: {nomeadas}"
    locais = set(re.findall(r"(--[\w-]+)\s*:", texto)) | set(re.findall(r"""setProperty\(\s*["'](--[\w-]+)""", texto))
    for token in re.findall(r"var\(\s*(--[\w-]+)", texto):
        assert token in TOKENS | locais, f"var({token}) não é token do estilo nem variável do próprio bloco"
    if ficha.tipo == "tela_cheia":
        assert "var(--bg)" in texto
    else:
        assert "var(--bg" not in texto, "fundo transparente: var(--bg) é só da tela cheia"

    # fontes: var(--font-display) / var(--font-body), ou uma fonte que o próprio bloco traz (@font-face)
    proprias = {m.strip("'\" ") for m in re.findall(
        r"@font-face\s*\{[^}]*?font-family\s*:\s*([^;}]+)", texto)}
    blocos_ff = re.sub(r"@font-face\s*\{[^}]*\}", "", texto)
    for valor in re.findall(r"font-family\s*:\s*([^;}\n]+)", blocos_ff):
        primeira = valor.split(",")[0].strip().strip("'\"")
        assert valor.strip().startswith(("var(--font-display", "var(--font-body")) or primeira in proprias, \
            f"font-family: {valor}"
    for valor in re.findall(r"fontFamily\s*[=:]\s*([^;,\n]+)", blocos_ff):
        assert "var(--font-" in valor, f"fontFamily = {valor}"

    # rede: só o GSAP; arquivos do próprio bloco ficam em assets/
    urls = set(re.findall(r"https?://[^\s\"'<>)]+", texto))
    assert urls <= URLS_PERMITIDAS, f"endereço de fora: {urls - URLS_PERMITIDAS}"
    assert f'<script src="{GSAP}"></script>' in texto
    assert not re.search(r"""(?:src|href)\s*=\s*["']\s*//|@import""", texto)
    assert not re.search(r"""["'`]\s*//""", texto), "endereço sem protocolo (//...)"
    assert not re.search(r"\bfetch\s*\(|XMLHttpRequest|\bimport\s*\(|sendBeacon|WebSocket|EventSource", bruto), \
        "bloco não busca nada na rede"
    for alvo in re.findall(r"""url\(\s*["']?([^"')]*)""", texto):
        assert alvo.startswith(("assets/", "#", "data:")), f"url({alvo})"

    # linha do tempo: registrada com o nome do bloco; a duração vem de root.closest("[data-duration]")
    # (montado, o HyperFrames tira o data-duration da raiz e quem tem a duração do efeito é a caixa)
    assert re.search(rf"""__timelines\[\s*["']{re.escape(nome)}["']\s*\]\s*=""", texto)
    assert re.search(r"""root\.closest\(\s*["']\[data-duration\]["']\s*\)""", texto)
    assert "dataset.duration" in texto
    assert not any("clip" in a.get("class", "").split() for _, a in tags), \
        "sem clipe interno: a janela de tempo dele esconderia o bloco antes do fim da duração"


# cada mutação de um bloco bom tem de ser pega pelo contrato (senão a regra nunca dispara)
MUTACOES = {
    "texto fixo no template": ('<div class="hs-stage">', '<div class="hs-stage"><div>Episode 47</div>'),
    "variável number": ('"id": "destaque", "type": "string"', '"id": "destaque", "type": "number"'),
    "variável que sobrou": ('{ "id": "destaque"', '{ "id": "accent", "type": "string", "label": "x", "default": "" },\n'
                            '    { "id": "destaque"'),
    "padrão em inglês": ('"default": "SEU TÍTULO AQUI"', '"default": "Ship it today"'),
    "cor com nome": ("color: var(--fg);\n            font-size", "color: gold;\n            font-size"),
    "cor com nome no js": ('headline.setAttribute("aria-label", text);',
                           'headline.setAttribute("aria-label", text); headline.style.color = "tomato";'),
    "oklch": (".hs-word-accent {\n            color: var(--brand);",
              ".hs-word-accent {\n            color: oklch(0.7 0.1 90);"),
    "hsl": (".hs-word-accent {\n            color: var(--brand);", ".hs-word-accent {\n            color: hsl(50 100% 50%);"),
    "token de fora": (".hs-word-accent {\n            color: var(--brand);",
                      ".hs-word-accent {\n            color: var(--accent);"),
    "endereço sem protocolo": ('"use strict";', '"use strict"; var u = "//cdn.exemplo.com/x.js";'),
    "fetch": ('"use strict";', '"use strict"; fetch("assets/x.json");'),
    "import dinâmico": ('"use strict";', '"use strict"; import("assets/x.js");'),
    "XMLHttpRequest": ('"use strict";', '"use strict"; new XMLHttpRequest();'),
}


@pytest.mark.parametrize("mutacao", sorted(MUTACOES))
def test_contrato_pega_problemas(mutacao):
    bom = (blocos.PASTA_BLOCOS / "headline-slam" / "headline-slam.html").read_text(encoding="utf-8")
    _conferir_contrato("headline-slam", bom)  # o original passa
    de, para = MUTACOES[mutacao]
    assert bom.count(de) == 1, f"a mutação '{mutacao}' não acha o trecho"
    with pytest.raises(AssertionError):
        _conferir_contrato("headline-slam", bom.replace(de, para))


# ---------------- números (count-up e mk-progress-stat) ----------------

def _regiao_numeros(nome: str) -> str:
    texto = (blocos.PASTA_BLOCOS / nome / f"{nome}.html").read_text(encoding="utf-8")
    m = re.search(r"// <numeros>\n(.*?)// </numeros>", texto, re.S)
    assert m, f"{nome}: faltam as marcas // <numeros> e // </numeros>"
    return m.group(1)


def test_numeros_iguais_nos_dois_blocos():
    assert _regiao_numeros("count-up") == _regiao_numeros("mk-progress-stat"), "lerNumero/formatar saíram do acerto"


@pytest.mark.parametrize("nome", ["count-up", "mk-progress-stat"])
def test_numeros_lidos_e_escritos_no_formato_brasileiro(nome):
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("precisa do node no PATH")
    casos = ["12.500", "4,5", "1.000.000", "-3", "1,234.5", "mil", "0", "3.14", ""]
    codigo = _regiao_numeros(nome) + (
        f"console.log(JSON.stringify({{lidos: {json.dumps(casos)}.map(lerNumero), "
        "escritos: [formatar(12500, 0), formatar(4.5, 1), formatar(1000000, 0), formatar(-3, 0), formatar(0, 0), "
        "formatar(1234.5, 2)]}));")
    r = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    saida = json.loads(r.stdout)
    assert saida["lidos"] == [
        {"valor": 12500, "casas": 0}, {"valor": 4.5, "casas": 1}, {"valor": 1000000, "casas": 0},
        {"valor": -3, "casas": 0}, None, None, {"valor": 0, "casas": 0}, {"valor": 3.14, "casas": 2}, None,
    ]
    assert saida["escritos"] == ["12.500", "4,5", "1.000.000", "-3", "0", "1.234,50"]
