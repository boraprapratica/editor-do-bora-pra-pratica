import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))


@pytest.fixture(autouse=True)
def sem_limpeza_ia(monkeypatch, request):
    """A limpeza de voz com IA (Demucs) leva o tempo do áudio: os testes só usam quando pedem (marca 'limpeza_ia')."""
    if request.node.get_closest_marker("limpeza_ia") is None:
        from bora_lib import som
        monkeypatch.setattr(som, "tem_limpeza_ia", lambda: False)


@pytest.fixture
def bora_home_tmp(tmp_path, monkeypatch):
    """BORA_HOME temporário, com espaço e acento de propósito."""
    pasta = tmp_path / "bora home Zé"
    pasta.mkdir()
    monkeypatch.setenv("BORA_HOME", str(pasta))
    return pasta


def gerar_clipe(caminho, fps="60/1", dur=10, hdr=False, vfr=False, faixas_audio=1):
    """Gera um clipe de teste com ffmpeg (testsrc2 1280x720 + senoides 48 kHz estéreo)."""
    import subprocess
    caminho = Path(caminho)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate={fps}:duration={dur}"]
    for i in range(faixas_audio):
        cmd += ["-f", "lavfi", "-i", f"sine=frequency={440 + 110 * i}:sample_rate=48000:duration={dur}"]
    cmd += ["-map", "0:v"]
    for i in range(faixas_audio):
        cmd += ["-map", f"{i + 1}:a"]
    if faixas_audio:
        cmd += ["-ac", "2", "-c:a", "aac"]
    filtros = []
    if vfr:
        # descarta quadros mantendo o relógio: sobra um vídeo de quadros por segundo variável
        filtros.append("select='lt(mod(n,5),3)'")
        cmd += ["-fps_mode", "vfr", "-video_track_timescale", "90000"]
    if hdr:
        filtros.append("setparams=color_trc=arib-std-b67:color_primaries=bt2020:colorspace=bt2020nc")
    if filtros:
        cmd += ["-vf", ",".join(filtros)]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(caminho)]
    subprocess.run(cmd, check=True, capture_output=True)
    return caminho


@pytest.fixture
def clipe_sintetico(tmp_path):
    return gerar_clipe(tmp_path / "clipe áudio.mp4")
