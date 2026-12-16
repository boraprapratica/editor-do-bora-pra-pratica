import json
import subprocess
from pathlib import Path

import pytest

import bora
from bora_lib import sistema
from bora_lib.caminhos import ErroBora, rodar

FILTROS_TEXTO = "\n".join(f" ... {f:<20} V->V  teste" for f in sistema.FILTROS_NECESSARIOS)


@pytest.fixture
def pc_normal(monkeypatch, bora_home_tmp):
    monkeypatch.setattr(sistema, "_ler_ram_gb", lambda: 16.0)
    monkeypatch.setattr(sistema, "_ler_gpus", lambda: ["GPU de teste"])
    monkeypatch.setattr(sistema, "_ler_python", lambda: {"ok": True, "versao": "3.12.1", "caminho": r"C:\Python312\python.exe"})
    monkeypatch.setattr(sistema, "_ler_ffmpeg_versao_maior", lambda: 9)
    monkeypatch.setattr(sistema, "_ler_ffmpeg_filtros", lambda: FILTROS_TEXTO)
    monkeypatch.setattr(sistema, "_ler_node", lambda: {"ok": True, "versao": "24.0.0"})
    monkeypatch.setattr(sistema, "_programa_existe", lambda nome: True)
    monkeypatch.setattr(sistema, "_disco_livre_gb", lambda pasta: 100.0)


def test_e_atalho_da_store():
    assert sistema.e_atalho_da_store(r"C:\Users\Zé\AppData\Local\Microsoft\WindowsApps\python.exe")
    assert sistema.e_atalho_da_store(r"C:\Users\Zé\AppData\Local\Microsoft\WindowsApps\python3.exe")
    assert not sistema.e_atalho_da_store(r"C:\Python312\python.exe")


def test_comando_instalar_ffmpeg():
    assert sistema.comando_instalar("ffmpeg") == [
        "winget", "install", "-e", "--id", "Gyan.FFmpeg",
        "--accept-source-agreements", "--accept-package-agreements",
    ]


def test_comando_instalar_ids():
    ids = {i: sistema.comando_instalar(i)[4] for i in ("python", "ffmpeg", "node", "git")}
    assert ids == {"python": "Python.Python.3.12", "ffmpeg": "Gyan.FFmpeg", "node": "OpenJS.NodeJS.LTS", "git": "Git.Git"}


def test_comando_instalar_item_invalido():
    with pytest.raises(ErroBora):
        sistema.comando_instalar("banana")


def test_conferir_pc_normal_sem_avisos(pc_normal):
    r = sistema.conferir()
    assert r["avisos"] == []
    assert r["ffmpeg"] == {"ok": True, "versao_maior": 9, "filtros_faltando": []}
    assert r["ram_gb"] == 16.0 and r["gpus"] == ["GPU de teste"] and r["disco_livre_gb"] == 100.0


def test_conferir_avisa_ram_baixa(pc_normal, monkeypatch):
    monkeypatch.setattr(sistema, "_ler_ram_gb", lambda: 4.0)
    assert any("devagar" in a for a in sistema.conferir()["avisos"])


def test_conferir_filtros_faltando(pc_normal, monkeypatch):
    monkeypatch.setattr(sistema, "_ler_ffmpeg_filtros", lambda: FILTROS_TEXTO.replace("zscale", "outro"))
    r = sistema.conferir()
    assert r["ffmpeg"]["filtros_faltando"] == ["zscale"]
    assert any("zscale" in a for a in r["avisos"])


def test_conferir_avisa_disco_python_e_ffmpeg_velhos(pc_normal, monkeypatch):
    monkeypatch.setattr(sistema, "_disco_livre_gb", lambda pasta: 5.0)
    monkeypatch.setattr(sistema, "_ler_python", lambda: {"ok": True, "versao": "3.9.0", "caminho": "x"})
    monkeypatch.setattr(sistema, "_ler_ffmpeg_versao_maior", lambda: 5)
    avisos = " ".join(sistema.conferir()["avisos"])
    assert "20 GB" in avisos and "3.12" in avisos and "ffmpeg" in avisos


def test_conferir_sem_ffmpeg(pc_normal, monkeypatch):
    monkeypatch.setattr(sistema, "_ler_ffmpeg_versao_maior", lambda: None)
    r = sistema.conferir()
    assert r["ffmpeg"]["ok"] is False


def test_preparar_ambiente(bora_home_tmp, monkeypatch):
    chamadas = []
    monkeypatch.setattr(sistema, "rodar", lambda cmd, **kw: chamadas.append([str(c) for c in cmd]))
    py = sistema.preparar_ambiente()
    assert py == bora_home_tmp / "venv" / "Scripts" / "python.exe"
    assert chamadas[0][1:4] == ["-m", "venv", str(bora_home_tmp / "venv")]
    assert chamadas[1][1:5] == ["-m", "pip", "install", "-r"]
    # R20.14: as dependências das dependências ficam nas versões testadas (constraints.txt)
    assert chamadas[1][6] == "-c" and chamadas[1][7].endswith("constraints.txt")


def test_preparar_ambiente_de_dentro_do_venv_nao_recria(bora_home_tmp, monkeypatch):
    # R20.13: rodando com o próprio Python do venv, recriar o venv dava "Unable to copy" (o python.exe em uso)
    chamadas = []
    monkeypatch.setattr(sistema, "rodar", lambda cmd, **kw: chamadas.append([str(c) for c in cmd]))
    monkeypatch.setattr(sistema.sys, "prefix", str(bora_home_tmp / "venv"))
    sistema.preparar_ambiente()
    assert len(chamadas) == 1 and chamadas[0][1:4] == ["-m", "pip", "install"]


def test_preparar_ambiente_com_limpeza_ia(bora_home_tmp, monkeypatch):
    chamadas = []
    monkeypatch.setattr(sistema, "rodar", lambda cmd, **kw: chamadas.append([str(c) for c in cmd]))
    monkeypatch.setattr(sistema.sys, "prefix", str(bora_home_tmp / "venv"))
    sistema.preparar_ambiente(limpeza_ia=True)
    assert chamadas[-1][1:4] == ["-m", "pip", "install"] and any(c.startswith("demucs==") for c in chamadas[-1])


def test_constraints_trava_as_dependencias_testadas():
    import re
    raiz = Path(sistema.__file__).resolve().parent.parent.parent
    linhas = [l.strip() for l in (raiz / "constraints.txt").read_text(encoding="utf-8").splitlines()
              if l.strip() and not l.startswith("#")]
    travas = dict(l.split("==") for l in linhas)
    assert all(re.fullmatch(r"[A-Za-z0-9._-]+==[0-9][\w.]*", l) for l in linhas), linhas
    for pacote in ("ctranslate2", "onnxruntime", "av", "tokenizers", "huggingface-hub", "numpy", "faster-whisper"):
        assert pacote in travas, pacote
    assert "pytest" not in travas  # só o que o venv da skill instala
    req = (raiz / "requirements.txt").read_text(encoding="utf-8")
    assert f"faster-whisper=={travas['faster-whisper']}" in req


def test_atualizar_sem_git(tmp_path, monkeypatch):
    monkeypatch.setattr(sistema, "_pasta_da_skill", lambda: tmp_path)
    msg = sistema.atualizar()
    # o mesmo caminho do SKILL.md: pasta temporária nova, extrai, troca a pasta da skill
    assert "ZIP" in msg and "pasta temporária nova" in msg and "Atualizar a skill" in msg
    assert "não são tocados" in msg


def test_atualizar_com_git(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(sistema, "_pasta_da_skill", lambda: tmp_path)
    chamadas = []
    monkeypatch.setattr(sistema, "rodar", lambda cmd, **kw: chamadas.append(cmd) or subprocess.CompletedProcess(cmd, 0, "Already up to date.", ""))
    sistema.atualizar()
    assert chamadas == [["git", "-C", str(tmp_path), "pull", "--ff-only"]]


def test_main_em_processo_json_erro(capsys, monkeypatch):
    monkeypatch.setattr(bora.sistema, "conferir", lambda: (_ for _ in ()).throw(ErroBora("deu ruim")))
    assert bora.main(["--json", "conferir"]) == 2
    assert json.loads(capsys.readouterr().out) == {"erro": "deu ruim"}


def test_main_em_processo_erro_texto(capsys, monkeypatch):
    monkeypatch.setattr(bora.sistema, "conferir", lambda: (_ for _ in ()).throw(ErroBora("deu ruim")))
    assert bora.main(["conferir"]) == 2
    assert "deu ruim" in capsys.readouterr().out


def test_rodar_oserror_vira_erro_bora(monkeypatch):
    def nega(*a, **k):
        raise PermissionError("negado")
    monkeypatch.setattr(subprocess, "run", nega)
    with pytest.raises(ErroBora):
        rodar(["qualquer"])


def test_rodar_erro_usa_stdout_quando_stderr_vazio(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 1, "falha do winget aqui", ""))
    with pytest.raises(ErroBora, match="falha do winget aqui"):
        rodar(["winget", "x"])


def test_ram_ilegivel_nao_avisa(pc_normal, monkeypatch):
    monkeypatch.setattr(sistema, "_ler_ram_gb", lambda: None)
    r = sistema.conferir()
    assert r["ram_gb"] is None and not any("devagar" in a for a in r["avisos"])
    assert "não consegui ler" in sistema.resumo(r)


def test_gpus_wmic_com_erro_cai_pro_powershell(monkeypatch):
    monkeypatch.setattr(sistema.shutil, "which", lambda n: "x")

    def falso(cmd, **kw):
        if cmd[0] == "wmic":
            raise ErroBora("wmic quebrou")
        return subprocess.CompletedProcess(cmd, 0, "Placa X\n", "")
    monkeypatch.setattr(sistema, "rodar", falso)
    assert sistema._ler_gpus() == ["Placa X"]


def test_ffmpeg_versao_ilegivel_nao_acusa_velho(pc_normal, monkeypatch):
    monkeypatch.setattr(sistema, "_ler_ffmpeg_versao_maior", lambda: -1)
    r = sistema.conferir()
    assert r["avisos"] == [] and r["ffmpeg"]["ok"]


def test_ler_python_acha_instalacao_nova_sem_reiniciar(tmp_path, monkeypatch):
    """Logo depois do winget, o py e o where ainda não enxergam o Python novo: o conferir olha as pastas padrão."""
    novo = tmp_path / "Local Zé" / "Programs" / "Python" / "Python312" / "python.exe"
    gerenciador = tmp_path / "Local Zé" / "Python" / "pythoncore-3.14-64" / "python.exe"
    for arq in (novo, gerenciador):
        arq.parent.mkdir(parents=True)
        arq.write_bytes(b"")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local Zé"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "sem programas"))
    monkeypatch.setattr(sistema, "_tenta_rodar", lambda cmd: None)  # py -0p e where python não acham nada
    versoes = {str(novo): "3.12.8", str(gerenciador): "3.14.5"}
    monkeypatch.setattr(sistema, "_versao_do_python", lambda c: versoes.get(c))
    r = sistema._ler_python()
    assert r["ok"] is True and r["caminho"] in versoes and r["versao"] == versoes[r["caminho"]]
    assert sorted(sistema._pythons_em_pastas_padrao()) == sorted(versoes)


def test_ler_python_sem_nada(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "vazio"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "vazio2"))
    monkeypatch.setattr(sistema, "_tenta_rodar", lambda cmd: None)
    assert sistema._ler_python() == {"ok": False, "versao": None, "caminho": None}


@pytest.mark.parametrize("texto, maior", [
    ("ffmpeg version 9.0.2-full_build-www.gyan.dev Copyright", 9),
    ("ffmpeg version n7.1.1 Copyright", 7),
    # build de teste: o conferir e a montagem concordam que a versão é desconhecida (não é a "2025" nem velha)
    ("ffmpeg version 2025-01-01-git-abcdef1234-full_build-www.gyan.dev Copyright", -1),
    ("ffmpeg version N-110000-g1234abcd56-20250101 Copyright", -1),
])
def test_conferir_le_a_versao_do_ffmpeg_igual_a_montagem(monkeypatch, texto, maior):
    monkeypatch.setattr(sistema, "_tenta_rodar", lambda cmd: subprocess.CompletedProcess(cmd, 0, texto, ""))
    assert sistema._ler_ffmpeg_versao_maior() == maior


def test_conferir_rejeita_python_311_com_aviso(pc_normal, monkeypatch):
    """R21: as versões travadas (numpy, av) pedem Python 3.12 ou mais novo."""
    monkeypatch.setattr(sistema, "_ler_python", lambda: {"ok": True, "versao": "3.11.9", "caminho": "x"})
    avisos = " ".join(sistema.conferir()["avisos"])
    assert "3.11.9" in avisos and "3.12 ou mais novo" in avisos


def test_ler_python_prefere_312_a_311(tmp_path, monkeypatch):
    velho = tmp_path / "Local" / "Programs" / "Python" / "Python311" / "python.exe"
    novo = tmp_path / "Local" / "Programs" / "Python" / "Python312" / "python.exe"
    for arq in (velho, novo):
        arq.parent.mkdir(parents=True)
        arq.write_bytes(b"")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "sem programas"))
    monkeypatch.setattr(sistema, "_tenta_rodar", lambda cmd: None)
    versoes = {str(velho): "3.11.9", str(novo): "3.12.8"}
    monkeypatch.setattr(sistema, "_versao_do_python", lambda c: versoes.get(c))
    r = sistema._ler_python()
    assert r["caminho"] == str(novo) and r["versao"] == "3.12.8"


def test_conferir_traz_efeitos(pc_normal, monkeypatch):
    monkeypatch.setattr(sistema.hyperframes, "localizar", lambda: {"ok": False, "falta": ["navegador"]})
    r = sistema.conferir()
    assert r["efeitos"]["falta"] == ["navegador"]
    assert not any("efeito" in a.lower() for a in r["avisos"])
    assert "efeitos" in sistema.resumo(r).lower()


def test_resumo_efeitos_ok(pc_normal, monkeypatch):
    monkeypatch.setattr(sistema.hyperframes, "localizar", lambda: {"ok": True, "falta": []})
    assert "Efeitos" in sistema.resumo(sistema.conferir())


def test_instalar_hyperframes_chama_o_modulo(monkeypatch):
    monkeypatch.setattr(sistema.hyperframes, "instalar", lambda: "feito")
    assert sistema.instalar("hyperframes") == "feito"
    assert "hyperframes" in sistema.ITENS_INSTALAVEIS
