"""HyperFrames (os efeitos animados): acha e instala na versão travada, monta a composição de um efeito e gera o
clipe transparente dele (WebM VP9 com alfa), com um vigia pro navegador que trava."""
from __future__ import annotations

import collections
import dataclasses
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from bora_lib import estilo, fontes as pack_de_fontes
from bora_lib.blocos import PASTA_BLOCOS, Ficha
from bora_lib.caminhos import ErroBora, ao_lado, bora_home, escrever_texto, rodar, trocar

VERSAO_HF = "0.10.38"
NODE_MINIMO = (22, 19, 0)
TAMANHO_MB = 111
NODE = "node"  # programa que roda o HyperFrames
GSAP_CDN = "https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"  # o render usa a cópia local (vendor)
MOLDE = "2"  # muda quando o index.html gerado muda: entra na chave do cache dos clipes

_VARIAVEIS_FIXAS = (
    "HYPERFRAMES_NO_TELEMETRY", "DO_NOT_TRACK", "HYPERFRAMES_NO_UPDATE_CHECK",
    "HYPERFRAMES_NO_AUTO_INSTALL", "HYPERFRAMES_SKIP_SKILLS", "PRODUCER_RESTRICT_PAGE_NETWORK",
)


def pasta_hf() -> Path:
    env = os.environ.get("BORA_HYPERFRAMES")
    return Path(env) if env else bora_home() / "hyperframes"


def cli_hf() -> Path:
    return pasta_hf() / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"


def _pasta_dos_arquivos_travados() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "blocos" / "hyperframes"


def navegador() -> str | None:
    """Edge (já vem no Windows) primeiro, depois Chrome."""
    x86 = os.environ.get("ProgramFiles(x86)")
    pf = os.environ.get("ProgramFiles")
    local = os.environ.get("LOCALAPPDATA")
    candidatos: list[Path] = []
    if x86:
        candidatos.append(Path(x86) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    if pf:
        candidatos.append(Path(pf) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
        candidatos.append(Path(pf) / "Google" / "Chrome" / "Application" / "chrome.exe")
    if x86:
        candidatos.append(Path(x86) / "Google" / "Chrome" / "Application" / "chrome.exe")
    if local:
        candidatos.append(Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe")
    for c in candidatos:
        if c.exists():
            return str(c)
    return None


def ambiente() -> dict[str, str]:
    """Variáveis de todo programa do HyperFrames: sem telemetria, sem checar versão nova, sem baixar nada sozinho."""
    env = dict(os.environ)
    for chave in _VARIAVEIS_FIXAS:
        env[chave] = "1"
    nav = navegador()
    if nav:
        env["HYPERFRAMES_BROWSER_PATH"] = nav
    else:
        env.pop("HYPERFRAMES_BROWSER_PATH", None)
    env["HYPERFRAMES_GSAP_VENDOR_DIR"] = str(
        pasta_hf() / "node_modules" / "hyperframes" / "dist" / "vendor" / "npm" / "gsap@3.14.2" / "dist")
    # Pra reaproveitar quadros parados, o HyperFrames confere alguns em abas extras (até 4, se o navegador não
    # se apresenta como "Chrome/"). No Edge as abas de fundo ficam lentas e a captura travava no quadro 0
    # (medido: 4 de 5 renders da tarja). Uma aba só: 5 de 5 sem travar.
    env["HF_STATIC_DEDUP_VERIFY_PAGES"] = "1"
    return env


def _ler_node() -> str | None:
    """Versão do Node (ex.: '24.1.0') ou None se não achou."""
    try:
        r = rodar(["node", "--version"], checar=False)
    except ErroBora:
        return None
    if r.returncode != 0:
        return None
    m = re.search(r"(\d+\.\d+\.\d+)", r.stdout or "")
    return m.group(1) if m else None


def _node_serve(versao: str | None) -> bool:
    if not versao:
        return False
    return tuple(int(x) for x in versao.split(".")) >= NODE_MINIMO


def _versao_instalada() -> str | None:
    pacote = pasta_hf() / "node_modules" / "hyperframes" / "package.json"
    if not pacote.is_file() or not cli_hf().is_file():
        return None
    try:
        import json
        return json.loads(pacote.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return None


def localizar() -> dict:
    """Confere o que já tem pra fazer efeitos. Rápido e sem internet."""
    node_versao = _ler_node()
    node_ok = _node_serve(node_versao)
    versao = _versao_instalada()
    instalado = versao == VERSAO_HF
    nav = navegador()
    falta: list[str] = []
    if not node_ok:
        falta.append("node")
    if not instalado:
        falta.append("hyperframes")
    if nav is None:
        falta.append("navegador")
    return {"ok": not falta, "node_versao": node_versao, "node_ok": node_ok, "instalado": instalado,
            "versao": versao, "navegador": nav, "falta": falta}


def instalar() -> str:
    """Instala o HyperFrames travado (npm ci) na pasta dele. Quem chama já tem o sim da pessoa."""
    versao_node = _ler_node()
    if not versao_node:
        raise ErroBora("Pra fazer efeitos eu preciso do Node, e não achei no seu computador. "
                       "Rode 'instalar node' e depois tente de novo.")
    if not _node_serve(versao_node):
        raise ErroBora(f"Seu Node é o {versao_node}, e pra fazer efeitos eu preciso do 22.19 ou mais novo. "
                       "Rode 'instalar node' pra atualizar e tente de novo.")
    destino = pasta_hf()
    destino.mkdir(parents=True, exist_ok=True)
    origem = _pasta_dos_arquivos_travados()
    for nome in ("package.json", "package-lock.json"):
        shutil.copy2(origem / nome, destino / nome)
    npm = "npm.cmd" if os.name == "nt" else "npm"
    rodar([npm, "ci", "--no-fund", "--no-audit"], cwd=destino, env=ambiente())
    msg = f"Pronto, os efeitos estão instalados (HyperFrames {VERSAO_HF}, uns {TAMANHO_MB} MB)."
    if navegador() is None:
        rodar(["node", str(cli_hf()), "browser", "ensure"], cwd=destino, env=ambiente())
        msg += (" Não achei o Edge nem o Chrome, então baixei o navegador do próprio HyperFrames. "
                "No Windows 10 ele pode travar: se der problema, instale o Chrome ou o Edge, que é melhor.")
    return msg


# ---------------- composição de um efeito ----------------

@dataclass
class Tokens:
    """Cores e fontes do estilo que o bloco usa (var(--fg), var(--brand), var(--bg), var(--font-*))."""
    fg: str
    destaque: str
    fundo: str  # "transparent", salvo nos efeitos de tela cheia (cor de fundo do estilo)
    fonte_titulo: str
    fonte_texto: str


_COR = re.compile(r"#[0-9A-Fa-f]{6}")
_NOME_DE_FONTE = re.compile(r"\w[\w .-]*")
_FORMATOS_DE_FONTE = {".ttf": "truetype", ".otf": "opentype", ".woff": "woff", ".woff2": "woff2"}


def _tokens_conferidos(ficha: Ficha, tokens: Tokens) -> Tokens:
    """Confere os tokens (vão crus pro CSS) e põe o fundo transparente fora da tela cheia."""
    fundo = tokens.fundo if ficha.tipo == "tela_cheia" else "transparent"
    for rotulo, cor in (("do texto", tokens.fg), ("de destaque", tokens.destaque), ("de fundo", fundo)):
        if not (_COR.fullmatch(cor) or (rotulo == "de fundo" and cor == "transparent")):
            raise ErroBora(f"A cor {rotulo} dos efeitos ('{cor}') não está no formato #RRGGBB. "
                           "Confira o estilo do canal.")
    for fonte in (tokens.fonte_titulo, tokens.fonte_texto):
        if not _NOME_DE_FONTE.fullmatch(fonte.strip()):
            raise ErroBora(f"O nome da fonte dos efeitos ('{fonte}') está vazio ou tem caractere estranho. "
                           "Use só letras, números, espaço e hífen.")
    return dataclasses.replace(tokens, fundo=fundo, fonte_titulo=tokens.fonte_titulo.strip(),
                               fonte_texto=tokens.fonte_texto.strip())


def _luminancia(cor: str) -> float:
    """Luminância relativa (WCAG 2) de uma cor #RRGGBB."""
    canais = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def texto_sobre(cor: str) -> str:
    """Preto ou branco, o que contrasta mais com 'cor' (texto em cima da cor de destaque: --on-brand)."""
    lum = _luminancia(cor)
    contraste_preto = (lum + 0.05) / 0.05
    contraste_branco = 1.05 / (lum + 0.05)
    return "#000000" if contraste_preto >= contraste_branco else "#FFFFFF"


def _num(x: float) -> str:
    """Segundos pro HTML: 2.5 → "2.5", 3.0 → "3" (6 casas: o HyperFrames conta quadros com folga de 0,001)."""
    return f"{float(x):.6f}".rstrip("0").rstrip(".")


def _fps_attr(fps: Fraction) -> str:
    """data-fps: inteiro, ou num/den (o HyperFrames recusa decimal como 29.97, por ser ambíguo)."""
    return str(fps.numerator) if fps.denominator == 1 else f"{fps.numerator}/{fps.denominator}"


def _da_familia(arquivo: Path, familia: str) -> bool:
    """O arquivo é dessa fonte? Mesma regra do estilo.arquivos_da_fonte (tabela ou nome do arquivo)."""
    do_pack = pack_de_fontes.achar(familia)
    if do_pack:
        return arquivo.name == do_pack[1]["texto"]
    conhecidos = [n.lower() for n in estilo.FONTES_CONHECIDAS.get(familia.lower(), [])]
    base = estilo._sem_espaco(familia)
    return arquivo.name.lower() in conhecidos or estilo._sem_espaco(arquivo.stem) in {
        base, base + "b", base + "bd", base + "bold"}


def _negrito(arquivo: Path, familia: str) -> bool:
    base = estilo._sem_espaco(familia)
    return estilo._sem_espaco(arquivo.stem) in {base + "b", base + "bd", base + "bold"} or any(
        p in arquivo.stem.lower() for p in ("bold", "black", "heavy"))


def _familias_e_pesos(fontes: list[Path], tokens: Tokens) -> list[tuple[str, str]]:
    """Pra cada arquivo: a família (a do título ou a do texto) e os pesos que ele cobre no @font-face.

    Um arquivo só na família: 100 900 (a Bahnschrift é variável). Vários: o negrito fica com 600 900 e o
    normal com 100 500, senão o navegador usaria um só pra tudo. Arquivo que não é de nenhuma vai pro título.
    """
    titulo, texto = tokens.fonte_titulo, tokens.fonte_texto
    if titulo.lower() == texto.lower():
        familias = [titulo] * len(fontes)
    else:
        familias = [texto if _da_familia(a, texto) and not _da_familia(a, titulo) else titulo for a in fontes]
    pesos = []
    for arquivo, familia in zip(fontes, familias):
        if familias.count(familia) == 1:
            pesos.append("100 900")
        else:
            pesos.append("600 900" if _negrito(arquivo, familia) else "100 500")
    return list(zip(familias, pesos))


def _nome_seguro(arquivo: Path, usados: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", arquivo.stem.lower()).strip("-") or "fonte"
    nome = base + arquivo.suffix.lower()
    i = 2
    while nome in usados:
        nome = f"{base}-{i}{arquivo.suffix.lower()}"
        i += 1
    usados.add(nome)
    return nome


def _texto_css(texto: str) -> str:
    return '"' + texto.replace("\\", "\\\\").replace('"', '\\"') + '"'


def compor(ficha: Ficha, variaveis: dict, tokens: Tokens, fontes: list[Path], caixa: tuple[int, int, int, int],
           w: int, h: int, fps: Fraction, dur: float, pasta: Path) -> Path:
    """Escreve a pasta do HyperFrames de um efeito: index.html (raiz w×h transparente com o bloco montado na
    caixa x, y, largura, altura em px), compositions/<bloco>.html e assets/ (as fontes do estilo e os arquivos
    do próprio bloco, que ele cita como assets/...). Devolve o index.html.

    O texto do efeito é dado: vai em JSON e escapado no atributo data-variable-values; o bloco lê com
    getVariables() e escreve com textContent.
    """
    tokens = _tokens_conferidos(ficha, tokens)
    fps = Fraction(fps)
    pasta = Path(pasta)
    origem = PASTA_BLOCOS / ficha.arquivo
    if not origem.is_file():
        raise ErroBora(f"Não achei o arquivo do efeito '{ficha.nome}' ({origem}).")

    # pasta limpa (só o que esta função cria; o resto, como o .hyperframes/ do próprio HyperFrames, fica)
    for velho in ("compositions", "assets"):
        if (pasta / velho).is_dir():
            shutil.rmtree(pasta / velho)
    (pasta / "compositions").mkdir(parents=True)
    shutil.copyfile(origem, pasta / "compositions" / f"{ficha.nome}.html")
    if (origem.parent / "assets").is_dir():
        shutil.copytree(origem.parent / "assets", pasta / "assets", dirs_exist_ok=True)

    faces = []
    usados: set[str] = set()
    fontes = [Path(f) for f in fontes]
    for arquivo, (familia, peso) in zip(fontes, _familias_e_pesos(fontes, tokens)):
        if not arquivo.is_file():
            raise ErroBora(f"Não achei o arquivo da fonte {arquivo}. Confira a fonte no estilo do canal.")
        nome = _nome_seguro(arquivo, usados)
        (pasta / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(arquivo, pasta / "assets" / "fonts" / nome)
        formato = _FORMATOS_DE_FONTE.get(arquivo.suffix.lower())
        src = f'url("assets/fonts/{nome}")' + (f' format("{formato}")' if formato else "")
        faces.append(f"      @font-face {{ font-family: {_texto_css(familia)}; src: {src}; "
                     f"font-weight: {peso}; }}")

    x, y, cw, ch = (int(v) for v in caixa)
    w, h = int(w), int(h)
    valores = html.escape(json.dumps(variaveis, ensure_ascii=False), quote=True)
    d = tokens.destaque
    texto = f"""<!doctype html>
<html lang="pt-BR">
  <head>
    <meta charset="UTF-8" />
    <link rel="icon" href="data:," />
    <meta name="viewport" content="width={w}, height={h}" />
    <style>
{chr(10).join(faces)}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: {w}px; height: {h}px; overflow: hidden; background: transparent; }}
      #root {{
        --fg: {tokens.fg}; --brand: {d}; --accent: {d}; --accent-2: {d}; --bg: {tokens.fundo};
        --on-brand: {texto_sobre(d)};
        --font-display: {_texto_css(tokens.fonte_titulo)}, sans-serif;
        --font-body: {_texto_css(tokens.fonte_texto)}, sans-serif;
        position: relative; width: {w}px; height: {h}px; overflow: hidden; background: transparent;
      }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="efeito" data-start="0" data-width="{w}" data-height="{h}"
      data-duration="{_num(dur)}" data-fps="{_fps_attr(fps)}">
      <div id="efeito-caixa" class="clip" data-composition-id="{ficha.nome}"
        data-composition-src="compositions/{ficha.nome}.html"
        style="position: absolute; left: {x}px; top: {y}px; width: {cw}px; height: {ch}px; container-type: size; overflow: hidden;"
        data-start="0" data-duration="{_num(dur)}" data-track-index="0" data-width="{cw}" data-height="{ch}"
        data-variable-values='{valores}'></div>
    </div>
    <script src="{GSAP_CDN}"></script>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["efeito"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""
    return escrever_texto(pasta / "index.html", texto)


def chave_clipe(ficha: Ficha, variaveis: dict, tokens: Tokens, fontes: list[Path], caixa: tuple[int, int, int, int],
                w: int, h: int, fps: Fraction, dur: float) -> str:
    """Chave do cache do clipe: os bytes do bloco e das fontes, mais tudo o que muda o desenho."""
    soma = hashlib.sha256()
    origem = PASTA_BLOCOS / ficha.arquivo
    if not origem.is_file():
        raise ErroBora(f"Não achei o arquivo do efeito '{ficha.nome}' ({origem}).")
    pasta_bloco = origem.parent
    for arq in sorted(p for p in pasta_bloco.rglob("*") if p.is_file()):
        soma.update(arq.relative_to(pasta_bloco).as_posix().encode("utf-8") + b"\0")
        soma.update(arq.read_bytes() + b"\0")
    for arq in map(Path, fontes):
        if not arq.is_file():
            raise ErroBora(f"Não achei o arquivo da fonte {arq}. Confira a fonte no estilo do canal.")
        soma.update(arq.name.lower().encode("utf-8") + b"\0")
        soma.update(arq.read_bytes() + b"\0")
    fps = Fraction(fps)
    resto = {"bloco": ficha.nome, "variaveis": variaveis, "tokens": dataclasses.asdict(_tokens_conferidos(ficha, tokens)),
             "caixa": [int(v) for v in caixa], "w": int(w), "h": int(h), "fps": f"{fps.numerator}/{fps.denominator}",
             "dur": _num(dur), "hyperframes": VERSAO_HF, "molde": MOLDE}
    soma.update(json.dumps(resto, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return soma.hexdigest()


# ---------------- render de um clipe ----------------

PROGRESSO = "@hf-progress"


def _comando(*args: str) -> list[str]:
    return [NODE, str(cli_hf()), *args]


def _conferir_composicao(pasta: Path) -> None:
    """lint --json: o HyperFrames lê a composição sem navegador e diz o que está errado."""
    r = rodar(_comando("lint", "--json"), cwd=pasta, env=ambiente(), checar=False)
    saida = r.stdout or ""
    try:
        dados, _ = json.JSONDecoder().raw_decode(saida, saida.index("{"))
    except ValueError:
        fim = "\n".join(((r.stderr or "").strip() or saida.strip()).splitlines()[-10:])
        raise ErroBora(f"Não consegui conferir o efeito antes de gerar (o HyperFrames respondeu outra coisa):\n{fim}") from None
    if dados.get("ok") is not True:
        achados = dados.get("findings") or []
        erros = [a for a in achados if a.get("severity") == "error"] or achados
        linhas = "\n".join(f"- {a.get('code', '?')}: {a.get('message', '')}" for a in erros[:10])
        raise ErroBora(f"O HyperFrames achou problema na composição do efeito ({pasta}):\n{linhas}")


def _matar_arvore(proc: subprocess.Popen) -> None:
    """Mata o programa e os filhos dele (o navegador). No Windows, taskkill /T."""
    if proc.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           stdin=subprocess.DEVNULL)
        else:
            proc.kill()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)


def _uma_tentativa(pasta: Path, parcial: Path, fps: Fraction, vigia_s: float) -> tuple[str, list[str]]:
    """Roda o render uma vez, lendo a saída numa thread. Devolve ("ok" | "travou" | "erro", últimas linhas)."""
    cmd = _comando("render", "--format", "webm", "--fps", f"{fps.numerator}/{fps.denominator}",
                   "--workers", "1", "--output", str(parcial))
    try:
        proc = subprocess.Popen(cmd, cwd=pasta, env=ambiente(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise ErroBora(f"Não encontrei o programa '{NODE}'. Rode 'conferir' pra ver o que falta.") from None
    ultimas: collections.deque[str] = collections.deque(maxlen=15)
    ultimo_progresso = [time.monotonic()]

    def ler() -> None:
        for linha in proc.stdout:
            if PROGRESSO in linha:
                ultimo_progresso[0] = time.monotonic()
            elif linha.strip():
                ultimas.append(linha.rstrip())

    leitor = threading.Thread(target=ler, daemon=True)
    leitor.start()
    try:
        while True:
            try:
                codigo = proc.wait(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() - ultimo_progresso[0] > vigia_s:
                    _matar_arvore(proc)
                    leitor.join(timeout=5)
                    return "travou", list(ultimas)
    finally:
        if proc.poll() is None:  # Ctrl+C ou erro aqui: não deixa navegador aberto
            _matar_arvore(proc)
    leitor.join(timeout=5)
    if codigo == 0 and parcial.is_file() and parcial.stat().st_size > 0:
        return "ok", list(ultimas)
    if codigo == 0:
        ultimas.append("(o HyperFrames terminou sem gravar o arquivo do efeito)")
    return "erro", list(ultimas)


def renderizar_clipe(pasta: Path, saida: Path, fps: Fraction, *, vigia_s: float = 45.0, tentativas: int = 2) -> Path:
    """Confere (lint) e gera o clipe transparente do efeito montado em 'pasta'.

    Vigia: sem linha de progresso por 'vigia_s' segundos, mata o programa e o navegador e tenta de novo
    (o próprio HyperFrames só desiste depois de 5 minutos). Grava num .parcial.webm e troca no fim.
    """
    pasta = Path(pasta)
    saida = Path(saida)
    destino = saida.resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = ao_lado(destino)
    fps = Fraction(fps)
    _conferir_composicao(pasta)
    resultado, ultimas = "erro", []
    for _ in range(max(1, tentativas)):
        parcial.unlink(missing_ok=True)
        resultado, ultimas = _uma_tentativa(pasta, parcial, fps, vigia_s)
        if resultado == "ok":
            trocar(parcial, destino)
            return saida
    parcial.unlink(missing_ok=True)
    vezes = f"{tentativas} vezes seguidas" if tentativas > 1 else "e eu não tentei de novo"
    fim = "\n".join(ultimas[-10:])
    if resultado == "travou":
        msg = (f"O HyperFrames travou ao gerar o efeito (ficou {vigia_s:.0f} s sem avançar), {vezes}. "
               "Feche programas pesados e tente de novo. Se continuar, reinicie o computador.")
        if "another render" in fim:
            msg += " Parece que outro efeito estava sendo gerado ao mesmo tempo: espere ele terminar."
        raise ErroBora(msg + (f"\nÚltimas linhas:\n{fim}" if fim else ""))
    raise ErroBora(f"O HyperFrames deu erro ao gerar o efeito ({vezes}):\n{fim}")
