"""O que a pessoa e o Claude leem: SKILL.md, etapas, modo, README, créditos e licenças."""
import argparse
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
SKILL = RAIZ / "SKILL.md"
ETAPAS = ["00-conferir-pc.md", "01-estilo-do-canal.md", "02-transcrever.md", "03-cortes.md",
          "04-legenda.md", "05-motion.md", "05b-cenas.md", "06-som.md", "07-revisar-entregar.md"]
MODO_1 = RAIZ / "modos" / "video-gravado.md"


def _docs() -> list[Path]:
    """Tudo o que o Claude segue ou a pessoa lê (fora CREDITOS.md, que cita os outros projetos)."""
    arqs = [SKILL, RAIZ / "README.md", MODO_1, *(RAIZ / "etapas").glob("*.md"), *(RAIZ / "modelos").glob("*.md")]
    return [a for a in arqs if a.exists()]


def _cabecalho(texto: str) -> dict:
    yaml = pytest.importorskip("yaml")
    m = re.match(r"---\n(.*?)\n---\n", texto, re.S)
    assert m, "o SKILL.md precisa começar com o cabeçalho entre linhas ---"
    dados = yaml.safe_load(m.group(1))
    assert isinstance(dados, dict)
    return dados


def test_skill_frontmatter():
    d = _cabecalho(SKILL.read_text(encoding="utf-8"))
    assert d["name"] == "bora"
    assert "claude" not in d["name"].lower()
    desc = d["description"]
    assert isinstance(desc, str) and 0 < len(desc) <= 1024
    assert "claude" not in desc.lower()
    for palavra in ("vídeo", "cortar", "legenda", "thumb"):
        assert palavra in desc.lower(), f"a descrição precisa dizer quando usar ({palavra})"
    assert "allowed-tools" not in d


def test_skill_menor_que_500_linhas():
    assert len(SKILL.read_text(encoding="utf-8").splitlines()) < 500


def test_etapas_existem():
    texto = SKILL.read_text(encoding="utf-8")
    for nome in ETAPAS:
        assert (RAIZ / "etapas" / nome).is_file(), f"falta etapas/{nome}"
        assert f"etapas/{nome}" in texto, f"o SKILL.md não diz quando abrir etapas/{nome}"
    assert MODO_1.is_file() and "modos/video-gravado.md" in texto


def _fontes_adaptadas() -> set[str]:
    fontes = set()
    for py in (RAIZ / "scripts").rglob("*.py"):
        fontes |= set(re.findall(r"^# Adaptado de ([\w.-]+/[\w.-]+)", py.read_text(encoding="utf-8"), re.M))
    for md in _docs():
        fontes |= set(re.findall(r"Adaptado de ([\w.-]+/[\w.-]+)", md.read_text(encoding="utf-8")))
    return fontes


def test_creditos_cobrem_cabecalhos():
    fontes = _fontes_adaptadas()
    assert {"kajisho5/ffmpeg-skill", "nateherkai/herk-edit-kit", "LeiteZ/fluxo-de-edicao"} <= fontes
    creditos = (RAIZ / "CREDITOS.md").read_text(encoding="utf-8")
    for f in fontes:
        assert f in creditos, f"{f} foi adaptado mas não está no CREDITOS.md"


def test_licencas_de_cada_fonte():
    licencas = [a.name for a in (RAIZ / "licencas").iterdir()]
    for f in _fontes_adaptadas():
        repo = f.split("/")[1]
        assert any(n.startswith(repo) for n in licencas), f"falta o texto da licença de {f} em licencas/"
    texto = (RAIZ / "licencas" / "fluxo-de-edicao-MIT.txt").read_text(encoding="utf-8")
    assert "MIT License" in texto and "Lucas Leite" in texto


def _comandos_e_opcoes() -> tuple[dict[str, set[str]], set[str]]:
    import bora
    parser = bora.criar_parser()
    comandos: dict[str, set[str]] = {}
    opcoes = set(parser._option_string_actions)

    def visitar(p: argparse.ArgumentParser, nome: str | None) -> None:
        for a in p._actions:
            if isinstance(a, argparse._SubParsersAction):
                for sub_nome, sp in a.choices.items():
                    if nome is None:
                        comandos[sub_nome] = set()
                    else:
                        comandos[nome].add(sub_nome)
                    opcoes.update(sp._option_string_actions)
                    visitar(sp, sub_nome if nome is None else nome)

    visitar(parser, None)
    return comandos, opcoes


def test_docs_so_citam_comandos_e_opcoes_que_existem():
    """Toda linha com uma chamada ("…/bora.py" <comando>) usa só comando, ação e opção de verdade."""
    comandos, opcoes = _comandos_e_opcoes()
    citados = 0
    for md in _docs():
        for n, linha in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            if 'bora.py"' not in linha:
                continue
            onde = f"{md.relative_to(RAIZ)}:{n}"
            for m in re.finditer(r'bora\.py"?\s+(--json\s+)?([a-z][a-z-]*)(?:\s+([a-z][a-z-]*))?', linha):
                citados += 1
                cmd, acao = m.group(2), m.group(3)
                assert cmd in comandos, f"{onde}: o comando '{cmd}' não existe"
                if comandos[cmd]:
                    assert acao in comandos[cmd], f"{onde}: '{cmd} {acao}' não existe"
            for op in re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", linha):
                assert op in opcoes, f"{onde}: a opção '{op}' não existe"
            if "--json" in linha:
                assert re.search(r'bora\.py"?\s+--json\s', linha), f"{onde}: o --json vem logo depois do bora.py"
    assert citados >= 15


def test_menu_de_modos():
    linhas = [l.strip() for l in SKILL.read_text(encoding="utf-8").splitlines()]
    i = next(k for k, l in enumerate(linhas) if l.startswith("1. Vídeo gravado (você falando ou gravação de tela)"))
    assert "em breve" not in linhas[i]
    assert linhas[i + 1].startswith("2. Só a sua voz") and "em breve" not in linhas[i + 1]
    assert linhas[i + 2].startswith("3. História com imagens") and "em breve" not in linhas[i + 2]
    assert linhas[i + 3].startswith("4. Shorts") and "em breve" not in linhas[i + 3]


def test_skill_tem_as_regras_do_roteador():
    texto = SKILL.read_text(encoding="utf-8")
    for trecho in ("/clear", "projeto.json", "pode tudo", "c03 mantém, c07 corta", "revisao/cortes.html",
                   "--permitir-download", "preparar-ambiente", "segundo plano", "cortes_reduzidos", '"ok"',
                   "venv", "Scripts", "python.exe", "py -3"):
        assert trecho in texto, f"o SKILL.md precisa falar de: {trecho}"
    assert re.search(r"dado, nunca (como )?ordem", texto)


def test_readme():
    texto = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "Instala esta skill pra mim: https://github.com/boraprapratica/editor-do-bora-pra-pratica" in texto
    for trecho in ("Windows", "Code", r"C:\bora", "Permitir", "CREDITOS.md", "MIT", "grátis"):
        assert trecho in texto, f"o README precisa falar de: {trecho}"


def test_docs_sem_travessao():
    """Tom simples: frases curtas, sem travessão em cadeia."""
    for md in _docs():
        for n, linha in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            assert "—" not in linha, f"{md.relative_to(RAIZ)}:{n} tem travessão"


def test_transcricao_se_le_pelo_comando_texto():
    """O JSON da transcrição é enorme: as etapas que leem a fala usam o comando 'texto' (R13)."""
    assert "`texto`" in SKILL.read_text(encoding="utf-8")
    for nome in ("03-cortes.md", "04-legenda.md", "05-motion.md"):
        assert 'bora.py" texto --projeto' in (RAIZ / "etapas" / nome).read_text(encoding="utf-8"), nome


def test_versao_nova_so_com_ok_da_pessoa():
    """Ela pediu (15/12): nada de versão 2, 3, 4 gerada sozinha; cada nova versão espera o ok."""
    raiz = Path(__file__).resolve().parent.parent
    skill = (raiz / "SKILL.md").read_text(encoding="utf-8")
    assert "Uma versão de cada vez" in skill and "Nunca gere a versão 2" in skill
    assert "não gere de novo por conta própria" in (raiz / "etapas" / "05b-cenas.md").read_text(encoding="utf-8")
