import html
import json
import os
import re
import subprocess
import sys
import time
from fractions import Fraction
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
import pytest

from bora_lib import blocos, estilo, hyperframes
from bora_lib.caminhos import ErroBora
from bora_lib.hyperframes import Tokens

RAIZ = Path(__file__).resolve().parent.parent
EDGE86 = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


class Resultado:
    def __init__(self, saida="", codigo=0):
        self.stdout, self.stderr, self.returncode = saida, "", codigo


def test_pasta_hf_respeita_variavel(monkeypatch, tmp_path):
    monkeypatch.setenv("BORA_HYPERFRAMES", str(tmp_path / "hf"))
    assert hyperframes.pasta_hf() == tmp_path / "hf"
    monkeypatch.delenv("BORA_HYPERFRAMES")
    monkeypatch.setenv("BORA_HOME", str(tmp_path / "casa"))
    assert hyperframes.pasta_hf() == tmp_path / "casa" / "hyperframes"


def test_ambiente_sem_telemetria(monkeypatch, tmp_path):
    monkeypatch.setenv("BORA_HYPERFRAMES", str(tmp_path))
    monkeypatch.setattr(hyperframes, "navegador", lambda: EDGE86)
    env = hyperframes.ambiente()
    for chave in ("HYPERFRAMES_NO_TELEMETRY", "DO_NOT_TRACK", "HYPERFRAMES_NO_UPDATE_CHECK",
                  "HYPERFRAMES_NO_AUTO_INSTALL", "HYPERFRAMES_SKIP_SKILLS", "PRODUCER_RESTRICT_PAGE_NETWORK"):
        assert env[chave] == "1"
    assert env["HYPERFRAMES_BROWSER_PATH"] == EDGE86
    assert env["HYPERFRAMES_GSAP_VENDOR_DIR"].replace("\\", "/").endswith("gsap@3.14.2/dist")
    # com o Edge, mais de uma aba de conferência dos quadros parados travava a captura (4 de 5 renders)
    assert env["HF_STATIC_DEDUP_VERIFY_PAGES"] == "1"


def test_ambiente_sem_navegador_nao_define_caminho(monkeypatch, tmp_path):
    monkeypatch.setenv("BORA_HYPERFRAMES", str(tmp_path))
    monkeypatch.setenv("HYPERFRAMES_BROWSER_PATH", "velho")
    monkeypatch.setattr(hyperframes, "navegador", lambda: None)
    assert "HYPERFRAMES_BROWSER_PATH" not in hyperframes.ambiente()


def test_navegador_prefere_edge(monkeypatch):
    monkeypatch.setenv("ProgramFiles(x86)", r"C:\Program Files (x86)")
    monkeypatch.setenv("ProgramFiles", r"C:\Program Files")
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\x\AppData\Local")
    existentes = {EDGE86, CHROME}
    monkeypatch.setattr(Path, "exists", lambda self: str(self) in existentes)
    assert hyperframes.navegador() == EDGE86
    existentes.discard(EDGE86)
    assert hyperframes.navegador() == CHROME
    existentes.clear()
    assert hyperframes.navegador() is None


def _pasta_instalada(tmp_path, monkeypatch, versao="0.10.38"):
    pasta = tmp_path / "hf"
    cli = pasta / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"
    cli.parent.mkdir(parents=True)
    cli.write_text("", encoding="utf-8")
    (pasta / "node_modules" / "hyperframes" / "package.json").write_text(
        json.dumps({"version": versao}), encoding="utf-8")
    monkeypatch.setenv("BORA_HYPERFRAMES", str(pasta))
    return pasta


def test_localizar_tudo_certo(monkeypatch, tmp_path):
    _pasta_instalada(tmp_path, monkeypatch)
    monkeypatch.setattr(hyperframes, "_ler_node", lambda: "24.1.0")
    monkeypatch.setattr(hyperframes, "navegador", lambda: EDGE86)
    r = hyperframes.localizar()
    assert r["ok"] and r["instalado"] and r["versao"] == "0.10.38" and r["falta"] == []
    assert r["node_versao"] == "24.1.0" and r["node_ok"] and r["navegador"] == EDGE86


def test_localizar_sem_node(monkeypatch, tmp_path):
    monkeypatch.setenv("BORA_HYPERFRAMES", str(tmp_path / "vazio"))
    monkeypatch.setattr(hyperframes, "rodar", lambda cmd, **kw: Resultado("", 1))
    monkeypatch.setattr(hyperframes, "navegador", lambda: EDGE86)
    r = hyperframes.localizar()
    assert r["ok"] is False and "node" in r["falta"] and "hyperframes" in r["falta"]
    assert r["node_versao"] is None and r["node_ok"] is False


def test_localizar_node_velho(monkeypatch, tmp_path):
    _pasta_instalada(tmp_path, monkeypatch)
    monkeypatch.setattr(hyperframes, "rodar", lambda cmd, **kw: Resultado("v20.11.0\n"))
    monkeypatch.setattr(hyperframes, "navegador", lambda: EDGE86)
    r = hyperframes.localizar()
    assert r["node_versao"] == "20.11.0" and r["node_ok"] is False and r["ok"] is False
    assert "node" in r["falta"]


def test_localizar_sem_navegador_e_versao_errada(monkeypatch, tmp_path):
    _pasta_instalada(tmp_path, monkeypatch, versao="0.9.0")
    monkeypatch.setattr(hyperframes, "_ler_node", lambda: "22.19.0")
    monkeypatch.setattr(hyperframes, "navegador", lambda: None)
    r = hyperframes.localizar()
    assert r["node_ok"] and "navegador" in r["falta"] and "hyperframes" in r["falta"]
    assert r["ok"] is False


def test_package_lock_travado():
    pasta = RAIZ / "blocos" / "hyperframes"
    pacote = json.loads((pasta / "package.json").read_text(encoding="utf-8"))
    assert pacote["dependencies"]["hyperframes"] == "0.10.38"
    trava = json.loads((pasta / "package-lock.json").read_text(encoding="utf-8"))
    assert trava["packages"]["node_modules/hyperframes"]["version"] == "0.10.38"


def test_instalar_usa_npm_ci(monkeypatch, tmp_path):
    destino = tmp_path / "hf"
    monkeypatch.setenv("BORA_HYPERFRAMES", str(destino))
    monkeypatch.setattr(hyperframes, "_ler_node", lambda: "24.0.0")
    monkeypatch.setattr(hyperframes, "navegador", lambda: EDGE86)
    chamadas = []
    monkeypatch.setattr(hyperframes, "rodar", lambda cmd, **kw: chamadas.append((list(cmd), kw)) or Resultado())
    msg = hyperframes.instalar()
    npm = "npm.cmd" if os.name == "nt" else "npm"
    assert chamadas[0][0] == [npm, "ci", "--no-fund", "--no-audit"]
    assert Path(chamadas[0][1]["cwd"]) == destino
    assert (destino / "package.json").is_file() and (destino / "package-lock.json").is_file()
    assert len(chamadas) == 1 and "111" in msg


def test_instalar_sem_navegador_baixa_o_do_hyperframes(monkeypatch, tmp_path):
    destino = tmp_path / "hf"
    monkeypatch.setenv("BORA_HYPERFRAMES", str(destino))
    monkeypatch.setattr(hyperframes, "_ler_node", lambda: "24.0.0")
    monkeypatch.setattr(hyperframes, "navegador", lambda: None)
    chamadas = []
    monkeypatch.setattr(hyperframes, "rodar", lambda cmd, **kw: chamadas.append((list(cmd), kw)) or Resultado())
    msg = hyperframes.instalar()
    cmd, kw = chamadas[1]
    assert cmd[0] == "node" and Path(cmd[1]) == hyperframes.cli_hf() and cmd[2:] == ["browser", "ensure"]
    assert "HYPERFRAMES_BROWSER_PATH" not in kw["env"]
    assert "Edge" in msg and "Chrome" in msg


@pytest.mark.parametrize("versao", [None, "20.11.0"])
def test_instalar_sem_node_decente_recusa(monkeypatch, tmp_path, versao):
    monkeypatch.setenv("BORA_HYPERFRAMES", str(tmp_path / "hf"))
    monkeypatch.setattr(hyperframes, "_ler_node", lambda: versao)
    monkeypatch.setattr(hyperframes, "rodar", lambda *a, **k: pytest.fail("não devia rodar"))
    with pytest.raises(ErroBora, match="instalar node"):
        hyperframes.instalar()


# ---------------- composição de um efeito ----------------

class _Tags(HTMLParser):
    """Tags de abertura com atributos, lidas como o navegador lê (entidades já desfeitas)."""

    def __init__(self):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def _tags(texto: str) -> list[tuple[str, dict]]:
    p = _Tags()
    p.feed(texto)
    return p.tags


def _tokens(**kw) -> Tokens:
    base = dict(fg="#FFFFFF", destaque="#FFD400", fundo="transparent", fonte_titulo="Fonte Teste",
                fonte_texto="Fonte Teste")
    base.update(kw)
    return Tokens(**base)


def _fonte(tmp_path, nome="Fonte Teste.ttf", conteudo=b"fonte-falsa") -> Path:
    pasta = tmp_path / "fontes do windows"
    pasta.mkdir(exist_ok=True)
    arq = pasta / nome
    arq.write_bytes(conteudo)
    return arq


def _compor(tmp_path, variaveis=None, tokens=None, fontes=None, nome="headline-slam", **kw):
    ficha = blocos.carregar_catalogo()[nome]
    args = dict(caixa=(60, 330, 960, 420), w=1920, h=1080, fps=Fraction(60), dur=2.5, pasta=tmp_path / "comp")
    args.update(kw)
    return hyperframes.compor(ficha, variaveis or {"texto": "ME COPIE!", "destaque": "1"}, tokens or _tokens(),
                              [_fonte(tmp_path)] if fontes is None else fontes, **args)


def _montagem(texto: str) -> dict:
    montagens = [a for _, a in _tags(texto) if "data-composition-src" in a]
    assert len(montagens) == 1
    return montagens[0]


def test_compor_escapa_texto(tmp_path):
    texto = 'Zé "o cara" d\'água <script>alert(1)</script> 🚀'
    variaveis = {"texto": texto, "destaque": "0"}
    indice = _compor(tmp_path, variaveis)
    bruto = indice.read_text(encoding="utf-8")
    assert "<script>alert" not in bruto
    attrs = re.findall(r"""data-variable-values=(["'])(.*?)\1""", bruto, re.S)
    assert len(attrs) == 1
    assert json.loads(html.unescape(attrs[0][1])) == variaveis
    # lido como o navegador lê: o atributo não quebrou e o texto volta igual
    assert json.loads(_montagem(bruto)["data-variable-values"]) == variaveis


def test_compor_monta_caixa_e_tokens(tmp_path):
    fonte = _fonte(tmp_path)
    indice = _compor(tmp_path, tokens=_tokens(fundo="#111111"), fontes=[fonte])
    pasta = indice.parent
    assert indice == pasta / "index.html"
    texto = indice.read_text(encoding="utf-8")

    # o bloco copiado do jeito que está
    copia = pasta / "compositions" / "headline-slam.html"
    assert copia.read_bytes() == (blocos.PASTA_BLOCOS / "headline-slam" / "headline-slam.html").read_bytes()

    # raiz do efeito
    raiz = [a for _, a in _tags(texto) if a.get("id") == "root"]
    assert len(raiz) == 1
    raiz = raiz[0]
    assert raiz["data-composition-id"] == "efeito"
    assert (raiz["data-width"], raiz["data-height"]) == ("1920", "1080")
    assert raiz["data-duration"] == "2.5" and raiz["data-fps"] == "60" and raiz["data-start"] == "0"

    # tokens como variáveis CSS na raiz (fundo transparente fora da tela cheia)
    for linha in ("--fg: #FFFFFF;", "--brand: #FFD400;", "--accent: #FFD400;", "--accent-2: #FFD400;",
                  "--bg: transparent;", "--on-brand: #000000;", "--font-display: \"Fonte Teste\", sans-serif;",
                  "--font-body: \"Fonte Teste\", sans-serif;"):
        assert linha in texto, linha
    assert re.search(r"html,\s*body\s*\{[^}]*background:\s*transparent", texto)
    assert re.search(r"#root\s*\{[^}]*background:\s*transparent", texto)

    # a caixa
    m = _montagem(texto)
    assert "clip" in m["class"].split()
    assert m["data-composition-src"] == "compositions/headline-slam.html"
    assert m["data-composition-id"] == "headline-slam"
    assert (m["data-start"], m["data-duration"], m["data-track-index"]) == ("0", "2.5", "0")
    assert (m["data-width"], m["data-height"]) == ("960", "420")
    estilo_caixa = m["style"].replace(" ", "")
    for parte in ("left:60px", "top:330px", "width:960px", "height:420px", "position:absolute",
                  "container-type:size"):
        assert parte in estilo_caixa, parte

    # a fonte copiada, com @font-face no nome da família
    copiadas = list((pasta / "assets" / "fonts").iterdir())
    assert len(copiadas) == 1 and copiadas[0].read_bytes() == b"fonte-falsa"
    faces = re.findall(r"@font-face\s*\{([^}]*)\}", texto)
    assert len(faces) == 1
    assert 'font-family: "Fonte Teste"' in faces[0] and "font-weight: 100 900" in faces[0]
    assert f'url("assets/fonts/{copiadas[0].name}")' in faces[0]

    # ícone vazio: sem ele o navegador pede /favicon.ico e o log do render ganha um "404" que confunde
    assert '<link rel="icon" href="data:," />' in texto

    # linha do tempo vazia da raiz, com o GSAP
    assert '<script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>' in texto
    assert 'window.__timelines["efeito"] = gsap.timeline({ paused: true });' in texto


@pytest.mark.parametrize("destaque, texto", [("#FFD400", "#000000"), ("#1A237E", "#FFFFFF"), ("#FFFFFF", "#000000"),
                                             ("#000000", "#FFFFFF"), ("#E53935", "#000000"), ("#6A1B9A", "#FFFFFF")])
def test_texto_sobre_o_destaque_contrasta(destaque, texto):
    # preto ou branco, o que der mais contraste (luminância relativa do WCAG)
    assert hyperframes.texto_sobre(destaque) == texto


def test_compor_texto_sobre_destaque_escuro(tmp_path):
    indice = _compor(tmp_path, tokens=_tokens(destaque="#1A237E"))
    assert "--on-brand: #FFFFFF;" in indice.read_text(encoding="utf-8")


def test_compor_fundo_da_tela_cheia(tmp_path):
    import dataclasses
    tela = dataclasses.replace(blocos.carregar_catalogo()["headline-slam"], tipo="tela_cheia")
    indice = hyperframes.compor(tela, {"texto": "OI"}, _tokens(fundo="#111111"), [], (0, 0, 1920, 1080),
                                1920, 1080, Fraction(60), 3.0, tmp_path / "comp")
    assert "--bg: #111111;" in indice.read_text(encoding="utf-8")
    with pytest.raises(ErroBora, match="fundo"):
        hyperframes.compor(tela, {"texto": "OI"}, _tokens(fundo="url(x)"), [], (0, 0, 1920, 1080),
                           1920, 1080, Fraction(60), 3.0, tmp_path / "comp")


def test_compor_fps_fracionario_e_sem_fonte(tmp_path):
    indice = _compor(tmp_path, fontes=[], fps=Fraction(30000, 1001), dur=3.0)
    texto = indice.read_text(encoding="utf-8")
    raiz = [a for _, a in _tags(texto) if a.get("id") == "root"][0]
    assert raiz["data-fps"] == "30000/1001"  # o HyperFrames recusa decimal ("ambiguous-decimal")
    assert raiz["data-duration"] == "3"
    assert "@font-face" not in texto
    assert not (indice.parent / "assets" / "fonts").exists() or not any((indice.parent / "assets" / "fonts").iterdir())


def test_compor_fontes_de_duas_familias(tmp_path):
    titulo = _fonte(tmp_path, "impactox.ttf", b"a")
    texto_n = _fonte(tmp_path, "textoy.ttf", b"b")
    texto_b = _fonte(tmp_path, "textoyb.ttf", b"c")
    indice = _compor(tmp_path, tokens=_tokens(fonte_titulo="Impacto X", fonte_texto="Texto Y"),
                     fontes=[titulo, texto_n, texto_b])
    faces = re.findall(r"@font-face\s*\{([^}]*)\}", indice.read_text(encoding="utf-8"))
    por_arquivo = {re.search(r'url\("assets/fonts/([^"]+)"\)', f).group(1): f for f in faces}
    assert len(por_arquivo) == 3
    assert 'font-family: "Impacto X"' in por_arquivo["impactox.ttf"] and "100 900" in por_arquivo["impactox.ttf"]
    assert 'font-family: "Texto Y"' in por_arquivo["textoy.ttf"] and "100 500" in por_arquivo["textoy.ttf"]
    assert 'font-family: "Texto Y"' in por_arquivo["textoyb.ttf"] and "600 900" in por_arquivo["textoyb.ttf"]


@pytest.mark.parametrize("campo, valor", [("fg", "red; } body { background: red"), ("destaque", "#FFD4"),
                                          ("fonte_titulo", 'Fonte"</style>'), ("fonte_texto", "")])
def test_compor_recusa_token_estranho(tmp_path, campo, valor):
    with pytest.raises(ErroBora):
        _compor(tmp_path, tokens=_tokens(**{campo: valor}))


def test_compor_refaz_a_pasta(tmp_path):
    indice = _compor(tmp_path)
    (indice.parent / "assets" / "fonts" / "velha.ttf").write_bytes(b"x")
    indice = _compor(tmp_path)
    assert not (indice.parent / "assets" / "fonts" / "velha.ttf").exists()


def test_chave_muda_com_texto(tmp_path):
    ficha = blocos.carregar_catalogo()["headline-slam"]
    fonte = _fonte(tmp_path)

    def chave(variaveis, fps=Fraction(60), dur=2.5, caixa=(0, 0, 960, 420)):
        return hyperframes.chave_clipe(ficha, variaveis, _tokens(), [fonte], caixa, 960, 420, fps, dur)

    k1 = chave({"texto": "ME COPIE!", "destaque": "1"})
    assert re.fullmatch(r"[0-9a-f]{64}", k1)
    assert chave({"texto": "ME COPIE!", "destaque": "1"}) == k1
    assert chave({"destaque": "1", "texto": "ME COPIE!"}) == k1  # ordem das chaves não importa
    assert chave({"texto": "ME COPIA!", "destaque": "1"}) != k1
    assert chave({"texto": "ME COPIE!", "destaque": "1"}, fps=Fraction(30)) != k1
    assert chave({"texto": "ME COPIE!", "destaque": "1"}, dur=3.0) != k1
    assert chave({"texto": "ME COPIE!", "destaque": "1"}, caixa=(10, 0, 960, 420)) != k1


def test_chave_sem_fonte_ou_sem_bloco_explica(tmp_path):
    import dataclasses
    ficha = blocos.carregar_catalogo()["headline-slam"]
    args = ({"texto": "OI"}, _tokens(), [], (0, 0, 960, 420), 960, 420, Fraction(60), 2.5)
    with pytest.raises(ErroBora, match="Não achei o arquivo da fonte"):
        hyperframes.chave_clipe(ficha, args[0], args[1], [tmp_path / "sumiu.ttf"], *args[3:])
    sem_bloco = dataclasses.replace(ficha, nome="nao-existe", arquivo="nao-existe/nao-existe.html")
    with pytest.raises(ErroBora, match="Não achei o arquivo do efeito 'nao-existe'"):
        hyperframes.chave_clipe(sem_bloco, *args)


# ---------------- render de um clipe (programa falso no lugar do HyperFrames) ----------------

FALSO = r'''
import json, os, subprocess, sys, time
from pathlib import Path
aqui = Path(__file__).parent
modo = os.environ.get("HF_FALSO", "trava")
with (aqui / "chamadas.txt").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd()}) + "\n")
if sys.argv[1] == "lint":
    if modo == "lint_ruim":
        print(json.dumps({"ok": False, "errorCount": 1, "findings": [
            {"code": "font_family_without_font_face", "severity": "error", "message": "Fonte sem @font-face"}]}))
    elif modo == "lint_lixo":
        print("Error: Cannot find module 'algo'")
        sys.exit(1)
    else:
        print(json.dumps({"ok": True, "errorCount": 0, "warningCount": 0, "findings": []}))
    sys.exit(0)
saida = Path(sys.argv[sys.argv.index("--output") + 1])
if modo == "trava":
    filho = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    with (aqui / "pids.txt").open("a", encoding="utf-8") as f:
        f.write(f"{os.getpid()} {filho.pid}\n")
    print('@hf-progress {"code":"capture","done":1,"total":180,"pct":25}', flush=True)
    time.sleep(600)
elif modo == "avanca":
    for i in range(8):
        print(f'@hf-progress {{"code":"capture","done":{i},"total":8,"pct":50}}', flush=True)
        time.sleep(0.3)
    saida.write_bytes(b"webm-falso")
elif modo == "erro":
    print("Error: navegador fechou", flush=True)
    sys.exit(3)
'''


@pytest.fixture
def hf_falso(tmp_path, monkeypatch):
    pasta = tmp_path / "hf falso"
    pasta.mkdir()
    script = pasta / "hyperframes_falso.py"
    script.write_text(FALSO, encoding="utf-8")
    monkeypatch.setattr(hyperframes, "cli_hf", lambda: script)
    monkeypatch.setattr(hyperframes, "NODE", sys.executable)
    comp = tmp_path / "comp"
    comp.mkdir()
    (comp / "index.html").write_text("<html></html>", encoding="utf-8")
    yield pasta, comp
    pids = (pasta / "pids.txt").read_text().split() if (pasta / "pids.txt").exists() else []
    for pid in pids:  # se o teste falhou, não deixa processo dormindo 10 min (só python: o PID pode ter sido reusado)
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/FI", f"PID eq {pid}", "/FI",
                            f"IMAGENAME eq {Path(sys.executable).name}"], capture_output=True)
        else:
            try:
                os.kill(int(pid), 9)
            except OSError:
                pass


def _vivo(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        codigo = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(codigo))
        return codigo.value == 259  # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def test_vigia_mata_processo_parado(hf_falso, tmp_path, monkeypatch):
    pasta, comp = hf_falso
    monkeypatch.setenv("HF_FALSO", "trava")
    saida = tmp_path / "saída.webm"
    t0 = time.monotonic()
    with pytest.raises(ErroBora, match="travou") as erro:
        hyperframes.renderizar_clipe(comp, saida, Fraction(60), vigia_s=1, tentativas=2)
    assert time.monotonic() - t0 < 15
    assert "2 vezes" in str(erro.value)
    pids = [int(x) for x in (pasta / "pids.txt").read_text().split()]
    assert len(pids) == 4  # 2 tentativas, cada uma com o programa e um filho (o navegador)
    limite = time.monotonic() + 5
    while any(_vivo(p) for p in pids) and time.monotonic() < limite:
        time.sleep(0.1)
    assert not any(_vivo(p) for p in pids), "o vigia deixou processo vivo"
    assert not saida.exists() and not saida.with_name("saída.parcial.webm").exists()


def test_vigia_deixa_render_que_avanca(hf_falso, tmp_path, monkeypatch):
    pasta, comp = hf_falso
    monkeypatch.setenv("HF_FALSO", "avanca")
    saida = tmp_path / "pronto.webm"
    assert hyperframes.renderizar_clipe(comp, saida, Fraction(60), vigia_s=1) == saida  # 2,4 s no total
    assert saida.read_bytes() == b"webm-falso"
    assert not saida.with_name("pronto.parcial.webm").exists()
    chamadas = [json.loads(l) for l in (pasta / "chamadas.txt").read_text(encoding="utf-8").splitlines()]
    assert [c["argv"][:2] for c in chamadas] == [["lint", "--json"], ["render", "--format"]]
    assert chamadas[1]["argv"] == ["render", "--format", "webm", "--fps", "60/1", "--workers", "1",
                                   "--output", str(saida.with_name("pronto.parcial.webm").resolve())]
    assert all(Path(c["cwd"]) == comp for c in chamadas)


def test_renderizar_lint_ruim_para(hf_falso, tmp_path, monkeypatch):
    pasta, comp = hf_falso
    monkeypatch.setenv("HF_FALSO", "lint_ruim")
    with pytest.raises(ErroBora, match="Fonte sem @font-face"):
        hyperframes.renderizar_clipe(comp, tmp_path / "x.webm", Fraction(60))
    chamadas = (pasta / "chamadas.txt").read_text(encoding="utf-8").splitlines()
    assert len(chamadas) == 1  # não chegou a renderizar
    monkeypatch.setenv("HF_FALSO", "lint_lixo")
    with pytest.raises(ErroBora, match="Cannot find module"):
        hyperframes.renderizar_clipe(comp, tmp_path / "x.webm", Fraction(60))


def test_renderizar_erro_tenta_de_novo_e_explica(hf_falso, tmp_path, monkeypatch):
    pasta, comp = hf_falso
    monkeypatch.setenv("HF_FALSO", "erro")
    with pytest.raises(ErroBora, match="navegador fechou"):
        hyperframes.renderizar_clipe(comp, tmp_path / "x.webm", Fraction(30000, 1001), tentativas=2)
    renders = [json.loads(l) for l in (pasta / "chamadas.txt").read_text(encoding="utf-8").splitlines()
               if json.loads(l)["argv"][0] == "render"]
    assert len(renders) == 2 and renders[0]["argv"][4] == "30000/1001"


# ---------------- render de verdade (lento) ----------------

def _fichas_com_exemplo() -> list[str]:
    # bloco sem campo nenhum (as transições) também tem render de teste, com exemplo vazio
    return [n for n, f in sorted(blocos.carregar_catalogo().items()) if f.exemplo or not f.campos]


def _quadros_rgba(clipe: Path, w: int, h: int) -> np.ndarray:
    """Todos os quadros do clipe em RGBA (o decodificador libvpx-vp9 antes do -i, senão o alfa some)."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-c:v", "libvpx-vp9", "-i", str(clipe),
                        "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, h, w, 4)


def _folha(clipe: Path, quadros: list[int], saida: Path, w: int, h: int) -> None:
    """Folha 2x2 dos quadros sobre um xadrez (o transparente aparece como xadrez)."""
    sel = "+".join(f"eq(n\\,{q})" for q in quadros)
    filtro = (f"[0:v]select='{sel}',format=rgba,setpts=N/TB[f];"
              f"color=c=gray:s={w}x{h}:r=1:d={len(quadros)},format=gray,"
              f"geq=lum='if(mod(floor(X/24)+floor(Y/24)\\,2)\\,70\\,140)',format=rgba[x];"
              f"[x][f]overlay=format=auto:shortest=1,tile=2x2")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-c:v", "libvpx-vp9", "-i", str(clipe),
                    "-filter_complex", filtro, "-frames:v", "1", str(saida)], check=True, capture_output=True)


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
@pytest.mark.parametrize("nome", _fichas_com_exemplo())
def test_render_real(nome, tmp_path):
    ficha = blocos.carregar_catalogo()[nome]
    fontes = estilo.arquivos_da_fonte("Bahnschrift")
    if not fontes:
        pytest.skip("precisa da fonte Bahnschrift (Windows)")
    w, h, fps = 960, 420, Fraction(60)
    tokens = Tokens(fg="#FFFFFF", destaque="#FFD400", fundo="#111111" if ficha.tipo == "tela_cheia" else "transparent",
                    fonte_titulo="Bahnschrift", fonte_texto="Bahnschrift")
    pasta = hyperframes.compor(ficha, ficha.exemplo, tokens, fontes, (0, 0, w, h), w, h, fps, ficha.dur_padrao,
                               tmp_path / "comp").parent
    t0 = time.monotonic()
    clipe = hyperframes.renderizar_clipe(pasta, tmp_path / f"{nome}.webm", fps)
    print(f"{nome}: render em {time.monotonic() - t0:.1f} s")
    assert clipe.is_file()

    quadros = _quadros_rgba(clipe, w, h)
    total = round(ficha.dur_padrao * fps)
    assert len(quadros) == total
    batida = round((ficha.batida_s + 0.1) * fps)
    if os.environ.get("BORA_FOLHAS"):  # pra olhar: BORA_FOLHAS=<pasta> grava uma folha por bloco
        fim = total - round(0.7 * fps)  # o fim da parte parada; em efeito curto, perto do último quadro
        if fim <= max(batida, total // 2):
            fim = total - round(0.15 * fps)
        _folha(clipe, [0, batida, total // 2, fim], Path(os.environ["BORA_FOLHAS"]) / f"{nome}.png", w, h)

    alfa = quadros[..., 3]
    cantos = [alfa[0, 0, 0], alfa[0, 0, -1], alfa[0, -1, 0], alfa[0, -1, -1]]
    # transição e holofote cobrem o quadro todo (inclusive os cantos) e nem sempre com alfa 255
    cobre_quadro = ficha.tipo == "transicao" or ficha.nome == "yt-feather-highlight"
    if ficha.tipo == "tela_cheia":
        assert all(c == 255 for c in cantos), "tela cheia cobre o quadro todo"
    elif not cobre_quadro:
        assert all(c == 0 for c in cantos), "fundo transparente"
    assert (alfa[0] > 0).any(), "algo aparece já no quadro 0 (o efeito cai na palavra)"
    if cobre_quadro:
        assert (alfa[batida] > 0).mean() > 0.3, "na batida o efeito cobre boa parte do quadro"
    else:
        assert (alfa[batida] == 255).mean() > 0.005, "na batida o efeito está na tela"
    if ficha.tipo != "tela_cheia":
        assert (alfa[-1] > 16).mean() < 0.0005, "a saída termina dentro da duração"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_per_word_rise_palavra_nunca_antes_da_cue(tmp_path):
    """R11: a cue é o início da palavra falada; a 2ª palavra não aparece um quadro antes dela."""
    ficha = blocos.carregar_catalogo()["per-word-rise"]
    fontes = estilo.arquivos_da_fonte("Bahnschrift")
    if not fontes:
        pytest.skip("precisa da fonte Bahnschrift (Windows)")
    w, h, fps = 960, 420, Fraction(60)
    tokens = Tokens(fg="#FFFFFF", destaque="#FFD400", fundo="transparent",
                    fonte_titulo="Bahnschrift", fonte_texto="Bahnschrift")
    pasta = hyperframes.compor(ficha, {"texto": "ISSO MUDA", "cues": "0, 1.0"}, tokens, fontes, (0, 0, w, h),
                               w, h, fps, 3.0, tmp_path / "comp").parent
    clipe = hyperframes.renderizar_clipe(pasta, tmp_path / "pwr.webm", fps)
    alfa = _quadros_rgba(clipe, w, h)[..., 3]
    conta = lambda t: int((alfa[round(t * 60)] > 0).sum())  # noqa: E731
    assert conta(0.70) == conta(0.95) == conta(0.98), "a 2ª palavra apareceu antes da cue"
    assert conta(0.98) > 0
    assert conta(1.10) > conta(0.98) * 1.3, "a 2ª palavra não apareceu na cue"


def _render_pequeno(nome: str, variaveis: dict, tmp_path: Path, dur: float = 3.0, w: int = 960, h: int = 420):
    """Compõe e renderiza um bloco com as variáveis dadas (60 fps, Bahnschrift); devolve todos os quadros em RGBA."""
    ficha = blocos.carregar_catalogo()[nome]
    fontes = estilo.arquivos_da_fonte("Bahnschrift")
    if not fontes:
        pytest.skip("precisa da fonte Bahnschrift (Windows)")
    fps = Fraction(60)
    tokens = Tokens(fg="#FFFFFF", destaque="#FFD400", fundo="transparent",
                    fonte_titulo="Bahnschrift", fonte_texto="Bahnschrift")
    pasta = hyperframes.compor(ficha, variaveis, tokens, fontes, (0, 0, w, h), w, h, fps, dur,
                               tmp_path / "comp").parent
    clipe = hyperframes.renderizar_clipe(pasta, tmp_path / f"{nome}.webm", fps)
    return _quadros_rgba(clipe, w, h)


def _diferenca(a: np.ndarray, b: np.ndarray) -> float:
    """Diferença média por canal entre dois quadros (o ruído do VP9 num quadro parado fica abaixo de 0,001;
    uma linha nova aparecendo passa de 0,5)."""
    return float(np.abs(a.astype(int) - b.astype(int)).mean())


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
@pytest.mark.parametrize("nome", ["marker-highlight", "vox-annotate", "mk-callout-highlight"])
def test_frase_com_destaque_palavra_nunca_antes_da_cue(nome, tmp_path):
    """R11: a cue é o início da palavra falada; a 2ª palavra não aparece um quadro antes dela."""
    quadros = _render_pequeno(nome, {"texto": "ISSO MUDA", "destaque": "MUDA", "cues": "0, 1.0"}, tmp_path)
    q = lambda t: quadros[round(t * 60)]  # noqa: E731
    assert (q(0.98)[..., 3] > 0).any()
    assert _diferenca(q(0.70), q(0.98)) < 0.05, "a 2ª palavra apareceu antes da cue"
    assert _diferenca(q(1.20), q(0.98)) > 0.2, "a 2ª palavra não apareceu na cue"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
@pytest.mark.parametrize("nome", ["marker-checklist-card", "mk-specs-list"])
def test_lista_item_nunca_antes_do_t(nome, tmp_path):
    """R11: cada item aparece no seu t, nunca antes (o 1º, em 0, já está na tela)."""
    itens = '[{"texto": "Um: a", "t": "0"}, {"texto": "Dois: b", "t": "1.0"}]'
    quadros = _render_pequeno(nome, {"titulo": "LISTA", "itens": itens}, tmp_path, dur=4.0)
    q = lambda t: quadros[round(t * 60)]  # noqa: E731
    assert (q(0.98)[..., 3] > 0).any()
    assert _diferenca(q(0.70), q(0.98)) < 0.05, "o 2º item apareceu antes do t"
    assert _diferenca(q(1.30), q(0.98)) > 0.2, "o 2º item não apareceu no t"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
@pytest.mark.parametrize("nome", ["marker-checklist-card", "mk-specs-list"])
def test_lista_com_json_ruim_nao_quebra(nome, tmp_path):
    """JSON quebrado: o efeito sai só com o título, sem erro."""
    quadros = _render_pequeno(nome, {"titulo": "LISTA", "itens": "isso não é JSON ["}, tmp_path, dur=2.0)
    assert (quadros[0][..., 3] > 0).any()


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_frase_com_cue_tardia_na_duracao_minima(tmp_path):
    """R13: no dur_min, uma palavra com cue tardio aparece no cue (nunca antes) e tudo acaba na duração;
    uma cue depois de duração - 0,15 s não aparece."""
    q = lambda quadros, t: quadros[round(t * 60)]  # noqa: E731
    quadros = _render_pequeno("marker-highlight", {"texto": "ISSO MUDA", "destaque": "MUDA", "cues": "0, 1.7"},
                              tmp_path / "a", dur=2.0)
    assert _diferenca(q(quadros, 0.5), q(quadros, 1.65)) < 0.05, "a palavra apareceu antes do cue"
    assert _diferenca(q(quadros, 1.79), q(quadros, 1.65)) > 0.2, "a palavra tardia não apareceu no cue"
    assert (quadros[-1][..., 3] > 16).mean() < 0.0005, "a saída não terminou na duração"
    quadros = _render_pequeno("marker-highlight", {"texto": "ISSO MUDA", "destaque": "MUDA", "cues": "0, 1.95"},
                              tmp_path / "b", dur=2.0)
    assert _diferenca(q(quadros, 0.5), q(quadros, 1.55)) < 0.05, "cue sem tempo de assentar não deveria aparecer"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
@pytest.mark.parametrize("nome, dur, t", [("mk-specs-list", 3.5, 3.3), ("marker-checklist-card", 4.0, 3.8)])
def test_lista_com_t_tardio_na_duracao_minima(nome, dur, t, tmp_path):
    """R13: no dur_min, um item com t tardio aparece no t (nunca antes) e tudo acaba na duração."""
    itens = json.dumps([{"texto": "Um: a", "t": "0"}, {"texto": "Dois: b", "t": str(t)}])
    quadros = _render_pequeno(nome, {"titulo": "LISTA", "itens": itens}, tmp_path, dur=dur)
    q = lambda s: quadros[round(s * 60)]  # noqa: E731
    assert _diferenca(q(0.8), q(t - 0.05)) < 0.2, "o item tardio apareceu antes do t"  # ruído do VP9 no cartão: < 0,1
    assert _diferenca(q(t - 0.05), q(t + 0.09)) > 0.3, "o item tardio não apareceu no t"
    assert (quadros[-1][..., 3] > 16).mean() < 0.0005, "a saída não terminou na duração"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_count_up_valor_final_fica_parado_e_legivel(tmp_path):
    """R15: a contagem acaba em min(1,2; dur - 1,0) s e o valor final fica parado, em opacidade cheia, até a saída."""
    ficha = blocos.carregar_catalogo()["count-up"]
    quadros = _render_pequeno("count-up", ficha.exemplo, tmp_path, dur=3.0)
    q = lambda s: quadros[round(s * 60)]  # noqa: E731
    assert _diferenca(q(0.5), q(1.6)) > 0.2, "o número não contou"
    assert _diferenca(q(1.6), q(2.0)) < 0.2 and _diferenca(q(2.0), q(2.5)) < 0.2, "o valor final não ficou parado"
    assert _diferenca(q(0.5), q(0.9)) > 0.3, "a contagem não andou"
    assert (q(2.5)[..., 3] == 255).mean() > 0.005, "o valor final não está em opacidade cheia"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
@pytest.mark.parametrize("nome, dur", [("mk-specs-list", 3.5), ("marker-checklist-card", 4.0)])
def test_lista_item_depois_do_limite_nunca_aparece(nome, dur, tmp_path):
    """R13: item com t > duração - 0,15 s não aparece em quadro nenhum (nem no 0, nem no meio, nem no fim)."""
    def itens(t2):
        return json.dumps([{"texto": "Um: a", "t": "0"}, {"texto": "Dois: b", "t": str(t2)}])
    tarde = _render_pequeno(nome, {"titulo": "LISTA", "itens": itens(dur - 0.1)}, tmp_path / "a", dur=dur)
    controle = _render_pequeno(nome, {"titulo": "LISTA", "itens": itens(1.5)}, tmp_path / "b", dur=dur)
    for s in (0.0, 0.5, 1.0):  # mesmo desenho do controle antes de o 2º item entrar (t = 1,5)
        assert _diferenca(tarde[round(s * 60)], controle[round(s * 60)]) < 0.2, f"o item tardio apareceu em {s} s"
    assert _diferenca(tarde[round(0.8 * 60)], tarde[round((dur - 0.45) * 60)]) < 0.2, "o item tardio apareceu no meio"
    assert (tarde[-1][..., 3] > 16).mean() < 0.0005


# ---------------- Task 6: avisos, apontadores e transições ----------------

@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_notification_stack_aviso_nunca_antes_do_t(tmp_path):
    """R11: cada aviso aparece no seu t, nunca antes (o 1º, em 0, já está na tela)."""
    itens = '[{"texto": "Um aviso", "t": "0"}, {"texto": "Outro aviso", "t": "1.0"}]'
    quadros = _render_pequeno("notification-stack", {"titulo": "AVISO", "itens": itens}, tmp_path, dur=3.0)
    q = lambda t: quadros[round(t * 60)]  # noqa: E731
    assert (q(0.98)[..., 3] > 0).any()
    assert _diferenca(q(0.70), q(0.98)) < 0.05, "o 2º aviso apareceu antes do t"
    assert _diferenca(q(1.30), q(0.98)) > 0.2, "o 2º aviso não apareceu no t"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_notification_stack_com_json_ruim_nao_quebra(tmp_path):
    """JSON quebrado: o efeito sai sem avisos e sem erro; o último quadro é vazio."""
    quadros = _render_pequeno("notification-stack", {"titulo": "AVISO", "itens": "isso não é JSON ["}, tmp_path, dur=2.0)
    assert len(quadros) == 120
    assert (quadros[-1][..., 3] > 16).mean() < 0.0005


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_notification_stack_t_tardio_na_duracao_minima(tmp_path):
    """R13: no dur_min (3,0 s), um aviso com t tardio aparece no t (nunca antes) e tudo acaba na duração;
    com t depois de duração - 0,15 s ele não aparece em quadro nenhum."""
    def itens(t2):
        return json.dumps([{"texto": "Um aviso", "t": "0"}, {"texto": "Outro aviso", "t": str(t2)}])
    q = lambda quadros, s: quadros[round(s * 60)]  # noqa: E731
    quadros = _render_pequeno("notification-stack", {"itens": itens(2.8)}, tmp_path / "a", dur=3.0)
    assert _diferenca(q(quadros, 0.8), q(quadros, 2.75)) < 0.2, "o aviso tardio apareceu antes do t"
    assert _diferenca(q(quadros, 2.75), q(quadros, 2.95)) > 0.3, "o aviso tardio não apareceu no t"
    assert (quadros[-1][..., 3] > 16).mean() < 0.0005, "a saída não terminou na duração"
    tarde = _render_pequeno("notification-stack", {"itens": itens(2.9)}, tmp_path / "b", dur=3.0)
    controle = _render_pequeno("notification-stack", {"itens": itens(1.5)}, tmp_path / "c", dur=3.0)
    for s in (0.0, 0.5, 1.0):
        assert _diferenca(q(tarde, s), q(controle, s)) < 0.2, f"o aviso tardio apareceu em {s} s"
    assert _diferenca(q(tarde, 0.8), q(tarde, 2.5)) < 0.2, "o aviso tardio apareceu no meio"


def _opacos(quadro: np.ndarray, minimo: int = 128):
    ys, xs = np.nonzero(quadro[..., 3] >= minimo)
    return xs, ys


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_hw_arrow_ponta_no_ponto_e_rabo_no_canto_mais_longe(tmp_path):
    quadros = _render_pequeno("hw-arrow", {"ponto": "700,150"}, tmp_path, dur=2.0)
    xs, ys = _opacos(quadros[60])
    dist = np.hypot(xs - 700, ys - 150)
    assert dist.min() <= 24, "a ponta da seta não caiu no ponto"
    assert ((xs < 200) & (ys > 300)).any(), "o rabo não saiu do canto mais longe do ponto (embaixo à esquerda)"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_hw_callout_circle_centrado_no_ponto(tmp_path):
    quadros = _render_pequeno("hw-callout-circle", {"ponto": "300,150"}, tmp_path, dur=2.0)
    xs, ys = _opacos(quadros[60])
    assert abs((xs.min() + xs.max()) / 2 - 300) <= 20 and abs((ys.min() + ys.max()) / 2 - 150) <= 20
    assert xs.min() >= 0 and ys.min() >= 0 and xs.max() <= 959 and ys.max() <= 419


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_hw_underline_centrado_no_ponto(tmp_path):
    quadros = _render_pequeno("hw-underline", {"ponto": "700,300"}, tmp_path, dur=2.0)
    xs, ys = _opacos(quadros[60])
    assert abs((xs.min() + xs.max()) / 2 - 700) <= 20 and abs(ys.mean() - 300) <= 30
    assert xs.max() <= 959, "o sublinhado passou da caixa"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
@pytest.mark.parametrize("nome, dur", [("hw-arrow", 2.0), ("hw-callout-circle", 2.0), ("hw-underline", 2.0),
                                        ("yt-feather-highlight", 3.0)])
def test_apontador_sem_ponto_valido_igual_ao_centro(nome, dur, tmp_path):
    """Ponto inválido (ou vazio) cai no centro da caixa: o render é o mesmo de um ponto explícito 480,210."""
    centro = _render_pequeno(nome, {"ponto": "480,210"}, tmp_path / "a", dur=dur)
    for i, ruim in enumerate(("lixo", "", "10")):
        quadros = _render_pequeno(nome, {"ponto": ruim}, tmp_path / f"b{i}", dur=dur)
        q = round(1.0 * 60)
        assert _diferenca(quadros[q], centro[q]) < 0.05, f"ponto {ruim!r} não caiu no centro"
    xs, ys = _opacos(centro[60])
    assert xs.size > 0


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_holofote_oval_no_ponto_e_escuro_no_maximo_60(tmp_path):
    quadros = _render_pequeno("yt-feather-highlight", {"ponto": "700,150"}, tmp_path, dur=3.0)
    alfa = quadros[90][..., 3]
    assert alfa.max() <= round(0.6 * 255) + 2, "o escurecimento passou de 60%"
    ys, xs = np.nonzero(alfa <= 20)  # o oval claro
    assert abs(xs.mean() - 700) <= 30 and abs(ys.mean() - 150) <= 30
    assert alfa[0, 0] > 100, "fora do oval escurece"
    assert (quadros[-1][..., 3] > 16).mean() < 0.0005


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_clarao_nunca_passa_de_60_nem_deixa_a_tela_branca(tmp_path):
    quadros = _render_pequeno("editorial-flash-overlay", {}, tmp_path, dur=0.9)
    alfa = quadros[..., 3]
    assert alfa.max() <= round(0.6 * 255) + 3, "o clarão passou de 60%"
    cobertos = quadros[alfa > 0][..., :3]
    assert cobertos.size and cobertos.mean(axis=0).max() < 255 and (cobertos[:, 2] < 80).mean() > 0.95, \
        "o clarão tem que ser na cor de destaque (amarelo), não branco"
    assert (alfa[-1] > 16).mean() < 0.0005


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
@pytest.mark.parametrize("nome", ["hw-scribble-transition", "torn-paper-rip"])
def test_transicao_cobre_tudo_na_batida_e_termina_vazia(nome, tmp_path):
    ficha = blocos.carregar_catalogo()[nome]
    quadros = _render_pequeno(nome, {}, tmp_path, dur=ficha.dur_padrao)
    alfa = quadros[..., 3]
    assert (alfa[0] > 0).any(), "a transição começa já no quadro 0"
    assert (alfa[round(ficha.batida_s * 60)] >= 250).all(), "na batida a tela está toda coberta"  # VP9: 252 no lugar de 255
    assert (alfa[-1] > 16).mean() < 0.0005, "a transição termina vazia"


@pytest.mark.lento
@pytest.mark.skipif(not os.environ.get("BORA_HYPERFRAMES"), reason="precisa do HyperFrames instalado (BORA_HYPERFRAMES)")
def test_notification_stack_t_pequeno_nao_aparece_antes(tmp_path):
    """R11: só o item com t = 0 aparece no quadro 0; um item com 0 < t < 0,05 nasce escondido."""
    itens = json.dumps([{"texto": "Um aviso", "t": "0.03"}])
    quadros = _render_pequeno("notification-stack", {"itens": itens}, tmp_path, dur=3.0)
    assert not (quadros[0][..., 3] > 0).any() and not (quadros[1][..., 3] > 0).any(), "apareceu antes do t"
    assert (quadros[round(0.3 * 60)][..., 3] == 255).mean() > 0.005
