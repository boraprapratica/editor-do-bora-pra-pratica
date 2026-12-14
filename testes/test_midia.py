import subprocess

from bora_lib import midia
from conftest import gerar_clipe


def test_sondar_clipe(clipe_sintetico):
    i = midia.sondar(clipe_sintetico)
    assert (i.fps_num, i.fps_den) == (60, 1) and i.w == 1280 and i.h == 720
    assert not i.hdr and not i.vfr and i.faixas_audio == 1 and i.sr == 48000
    assert 9.5 < i.dur < 10.5 and i.fps == 60


def test_sondar_detecta_hdr(tmp_path):
    i = midia.sondar(gerar_clipe(tmp_path / "h.mp4", hdr=True, dur=2))
    assert i.hdr and i.transfer == "arib-std-b67"


def test_sondar_detecta_vfr(tmp_path):
    arq = gerar_clipe(tmp_path / "v.mp4", vfr=True, dur=6)
    i = midia.sondar(arq)
    assert i.vfr
    assert (i.fps_num, i.fps_den) in {(24, 1), (25, 1), (30000, 1001), (30, 1), (50, 1), (60000, 1001), (60, 1)}


def test_extrair_wav(clipe_sintetico, tmp_path):
    w = midia.extrair_wav(clipe_sintetico, tmp_path / "a" / "x.wav")
    assert w.exists() and w.stat().st_size > 1000


def test_ffmpeg_maior_e_script():
    assert midia.ffmpeg_maior() >= 6
    assert midia.args_script_filtro("x.txt")[1] == "x.txt"


def test_sondar_video_girado_troca_lados(tmp_path):
    deitado = gerar_clipe(tmp_path / "d.mp4", fps="30/1", dur=1)
    for rot in ("90", "-90", "180"):
        girado = tmp_path / f"g{rot}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-display_rotation", rot, "-i", str(deitado), "-c", "copy",
                        str(girado)], check=True, capture_output=True)
        i = midia.sondar(girado)
        assert (i.w, i.h) == ((1280, 720) if rot == "180" else (720, 1280))


def test_sondar_dur_e_do_video_nao_do_arquivo(tmp_path):
    """Áudio mais longo que o vídeo: a duração (que conta os quadros da lista de cortes) é a do vídeo."""
    arq = tmp_path / "a.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3", "-ac", "2", "-c:a", "aac",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(arq)], check=True, capture_output=True)
    assert abs(midia.sondar(arq).dur - 2.0) < 0.01
    mkv = tmp_path / "a.mkv"  # MKV (OBS) não tem duração no stream, só na etiqueta DURATION
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(arq), "-c", "copy", str(mkv)], check=True, capture_output=True)
    assert abs(midia.sondar(mkv).dur - 2.0) < 0.02
    vfr = gerar_clipe(tmp_path / "v.mp4", vfr=True, dur=4)  # vídeo termina em 3,967 s; o áudio vai até 4,0 s
    assert midia.sondar(vfr).dur < 3.99
