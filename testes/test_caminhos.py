import subprocess
import sys
from pathlib import Path

import pytest

from bora_lib.caminhos import (
    ErroBora,
    bora_home,
    escapar_caminho_filtro,
    pasta_canal,
    pasta_projeto,
    rodar,
    slug,
)

BORA_PY = Path(__file__).resolve().parent.parent / "scripts" / "bora.py"


def test_slug():
    assert slug("Vídeo do Zé: Ação 2!") == "video-do-ze-acao-2"


def test_escapar_caminho_filtro():
    assert escapar_caminho_filtro(r"C:\bora\projetos\vídeo do Zé\leg.ass") == r"'C\:/bora/projetos/vídeo do Zé/leg.ass'"
    assert escapar_caminho_filtro(r"C:\a\it's.ass") == r"'C\:/a/it'\\\''s.ass'"


def test_bora_home_env(bora_home_tmp):
    assert bora_home() == bora_home_tmp
    assert pasta_projeto("Meu Vídeo") == bora_home_tmp / "projetos" / "meu-video"
    assert pasta_canal("Bora Pra Prática") == bora_home_tmp / "canais" / "bora-pra-pratica"


def test_bora_home_padrao(monkeypatch, tmp_path):
    monkeypatch.delenv("BORA_HOME", raising=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert bora_home() == Path(r"C:\bora")


def test_bora_home_na_pasta_aberta(monkeypatch, tmp_path):
    """Codex e Antigravity: a skill dentro de <pasta>/.agents/skills/bora faz da pasta aberta a pasta bora."""
    from bora_lib import caminhos
    monkeypatch.delenv("BORA_HOME", raising=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "eu"))
    monkeypatch.setenv("HOME", str(tmp_path / "eu"))
    projeto = tmp_path / "Teste CODEX" / "Bora pra prática"
    monkeypatch.setattr(caminhos, "SKILL", projeto / ".agents" / "skills" / "bora")
    assert caminhos.dentro_de_projeto()
    assert bora_home() == projeto


def test_casa_escolhida(monkeypatch, tmp_path):
    from bora_lib import caminhos, sistema
    monkeypatch.delenv("BORA_HOME", raising=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "eu"))
    monkeypatch.setenv("HOME", str(tmp_path / "eu"))
    monkeypatch.setattr(caminhos, "SKILL", tmp_path / "eu" / ".claude" / "skills" / "bora")
    nova = tmp_path / "disco F" / "bora"
    r = sistema.casa(str(nova))
    assert r["pasta"] == str(nova) and r["origem"] == "escolhida por você" and nova.is_dir()
    assert bora_home() == nova
    assert r["python_do_venv"].endswith(r"venv\Scripts\python.exe") and not r["venv_pronto"]
    with pytest.raises(ErroBora):
        sistema.casa("pasta-sem-caminho")


def test_casa_nao_troca_dentro_do_projeto(monkeypatch, tmp_path):
    from bora_lib import caminhos, sistema
    monkeypatch.delenv("BORA_HOME", raising=False)
    monkeypatch.setattr(caminhos, "SKILL", tmp_path / "p" / ".agents" / "skills" / "bora")
    with pytest.raises(ErroBora, match="instalada dentro"):
        sistema.casa(str(tmp_path / "outra"))


def test_rodar_ok_e_erro():
    r = rodar([sys.executable, "-c", "print('olá')"])
    assert r.stdout.strip() == "olá"
    with pytest.raises(ErroBora) as e:
        rodar([sys.executable, "-c", "import sys; sys.stderr.write('deu ruim'); sys.exit(3)"])
    assert "deu ruim" in str(e.value)
    assert rodar([sys.executable, "-c", "import sys; sys.exit(3)"], checar=False).returncode == 3


def test_cli_sem_comando_mostra_ajuda():
    r = subprocess.run([sys.executable, str(BORA_PY)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode in (0, 2)
    assert "comandos" in (r.stdout + r.stderr)


def test_escape_funciona_no_ffmpeg_real(tmp_path):
    pasta = tmp_path / "pasta it's Zé"
    pasta.mkdir()
    leg = pasta / "leg's é.srt"
    leg.write_text("1\n00:00:00,000 --> 00:00:01,000\nola\n", encoding="utf-8")
    r = rodar(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x240:d=1",
               "-vf", "subtitles=filename=" + escapar_caminho_filtro(leg), "-f", "null", "-"], checar=False)
    assert r.returncode == 0, r.stderr


def test_slug_sem_letra_nem_numero_pede_outro_nome(bora_home_tmp):
    # R20.3: "!!!" virava "" e o projeto caía na própria pasta projetos
    import bora
    with pytest.raises(ErroBora, match="letras"):
        slug("!!! ???")
    with pytest.raises(ErroBora):
        pasta_projeto("—")
    assert bora.main(["novo", "--nome", "???", "--canal", "c", "--arquivos", "x.mp4"]) == 2
    assert not (bora_home_tmp / "projetos" / "projeto.json").exists()


def test_rodar_sem_entrada_e_ffmpeg_com_nostdin(monkeypatch):
    # R20.4: um ffmpeg esperando o teclado travava o comando em segundo plano
    vistos = []

    def falso(cmd, **kw):
        vistos.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", falso)
    rodar(["ffmpeg", "-y", "-i", "x.mp4", "y.wav"])
    rodar(["ffprobe", "-v", "error", "x.mp4"])
    rodar(["ffmpeg", "-nostdin", "-i", "x.mp4", "y.wav"])
    assert all(kw.get("stdin") is subprocess.DEVNULL for _, kw in vistos)
    assert vistos[0][0][:2] == ["ffmpeg", "-nostdin"] and "-nostdin" not in vistos[1][0]
    assert vistos[2][0].count("-nostdin") == 1


@pytest.mark.parametrize("erro, trecho", [
    (PermissionError(13, "Acesso negado", r"C:\bora\projetos\x\trabalho\mix.wav"), "mix.wav"),
    (OSError(28, "No space left on device"), "disco"),
])
def test_erro_de_arquivo_vira_mensagem_sem_traceback(monkeypatch, capsys, erro, trecho):
    # R20.5: disco cheio ou arquivo travado saíam como traceback em inglês
    import json

    import bora

    def quebra():
        raise erro

    monkeypatch.setattr(bora.sistema, "conferir", quebra)
    assert bora.main(["conferir"]) == 2
    out = capsys.readouterr()
    assert trecho in out.out and "Traceback" not in out.out + out.err
    assert bora.main(["--json", "conferir"]) == 2
    assert trecho in json.loads(capsys.readouterr().out)["erro"]


def test_skill_dentro_do_projeto_no_claude_code_e_nao_na_pasta_do_usuario(tmp_path, monkeypatch):
    from bora_lib import caminhos
    monkeypatch.delenv("BORA_HOME", raising=False)
    monkeypatch.setattr(caminhos, "SKILL", tmp_path / "meu-video" / ".claude" / "skills" / "bora")
    assert caminhos.dentro_de_projeto() and caminhos.bora_home() == tmp_path / "meu-video"
    monkeypatch.setattr(caminhos.Path, "home", classmethod(lambda cls: tmp_path / "usuario"))
    monkeypatch.setattr(caminhos, "SKILL", tmp_path / "usuario" / ".claude" / "skills" / "bora")
    assert not caminhos.dentro_de_projeto()
