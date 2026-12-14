"""Primeira vez no PC: o bora.py roda conferir, instalar, preparar-ambiente e atualizar num Python sem numpy
e sem faster-whisper (antes de o preparar-ambiente criar o venv com eles)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from bora_lib import transcricao
from bora_lib.caminhos import ErroBora

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
BORA_PY = SCRIPTS / "bora.py"
PESADOS = ("numpy", "faster_whisper")


def _ambiente_sem_pesados(tmp_path: Path) -> dict:
    """PYTHONPATH com numpy.py e faster_whisper.py falsos que dão ImportError, como num Python recém-instalado."""
    bloqueio = tmp_path / "python limpo é"
    bloqueio.mkdir()
    for nome in PESADOS:
        (bloqueio / f"{nome}.py").write_text(f"raise ImportError('{nome} não está instalado (teste)')\n", encoding="utf-8")
    env = dict(os.environ, PYTHONUTF8="1", BORA_HOME=str(tmp_path / "bora home"))
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(bloqueio), os.environ.get("PYTHONPATH", "")) if p)
    return env


def _rodar(args: list[str], env: dict) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding="utf-8", env=env, timeout=180)


def test_bloqueio_funciona(tmp_path):
    r = _rodar(["-c", "import numpy"], _ambiente_sem_pesados(tmp_path))
    assert r.returncode != 0 and "ImportError" in r.stderr


def test_conferir_roda_sem_numpy_nem_faster_whisper(tmp_path):
    r = _rodar([str(BORA_PY), "--json", "conferir"], _ambiente_sem_pesados(tmp_path))
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert {"python", "ffmpeg", "disco_livre_gb", "avisos"} <= d.keys()


@pytest.mark.parametrize("comando", ["instalar", "preparar-ambiente", "atualizar"])
def test_comandos_de_instalacao_abrem_sem_numpy(tmp_path, comando):
    r = _rodar([str(BORA_PY), comando, "--help"], _ambiente_sem_pesados(tmp_path))
    assert r.returncode == 0, r.stderr
    assert comando in r.stdout


def test_abrir_o_bora_nao_carrega_bibliotecas_pesadas(tmp_path):
    """Mesmo com tudo instalado, só carrega numpy e faster-whisper quando o comando precisa (abre mais rápido)."""
    codigo = ("import sys; sys.path.insert(0, sys.argv[1]); import bora; bora.criar_parser(); "
              "print(','.join(m for m in sys.argv[2:] if m in sys.modules) or 'nenhum')")
    r = _rodar(["-c", codigo, str(SCRIPTS), *PESADOS], dict(os.environ, PYTHONUTF8="1"))
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "nenhum"


def test_sem_faster_whisper_pede_preparar_ambiente(bora_home_tmp, monkeypatch):
    monkeypatch.setattr(transcricao, "WhisperModel", None)
    monkeypatch.setitem(sys.modules, "faster_whisper", None)  # import faster_whisper dá ImportError
    with pytest.raises(ErroBora) as e:
        transcricao.carregar_modelo("small", permitir_download=True)
    assert "preparar-ambiente" in str(e.value)
