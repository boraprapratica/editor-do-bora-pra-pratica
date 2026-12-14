import json
import subprocess
from pathlib import Path

import pytest

from bora_lib import thumb
from bora_lib.caminhos import ErroBora


def _clipe(caminho, dur=10):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=25:duration={dur}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(caminho)], check=True, capture_output=True)
    return Path(caminho)


def _tamanho(img) -> tuple[int, int]:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "json", str(img)],
                       capture_output=True, text=True, check=True)
    s = json.loads(r.stdout)["streams"][0]
    return s["width"], s["height"]


def test_folhas_quantidade(tmp_path):
    mp4 = _clipe(tmp_path / "v ídeo.mp4")
    folhas = thumb.folhas(mp4, tmp_path / "folhas", n=40)
    assert len(folhas) == 2 and all(f.exists() and f.suffix == ".jpg" for f in folhas)
    assert len(thumb.folhas(mp4, tmp_path / "f2", n=20)) == 1
    assert len(thumb.folhas(mp4, tmp_path / "f3", n=21)) == 2


def test_exportar_quadro_1280x720(tmp_path):
    mp4 = _clipe(tmp_path / "v.mp4")
    saida = thumb.exportar_quadro(mp4, 4.5, tmp_path / "saida" / "thumb.jpg")
    assert saida.exists() and _tamanho(saida) == (1280, 720)


def test_tempo_escrito_na_folha_e_o_do_quadro():
    # caso real (teste de ponta a ponta): a folha escrevia "0:24" num quadro tirado em 24,18 s; com --tempo 0:24 a
    # thumb saía outro quadro (até 1 s antes, 60 quadros num vídeo a 60 fps). O tempo escrito tem de ser o exato.
    for dur in (175.883333, 10.0, 3.7):
        tempos = thumb.tempos_folha(dur, 40)
        assert len(tempos) == 40
        for t in tempos:
            assert 0 <= t <= dur - 0.05
            assert thumb.ler_tempo(thumb.rotulo_tempo(t)) == pytest.approx(t, abs=1e-9)
    assert thumb.rotulo_tempo(24.1) == "0:24.1" and thumb.rotulo_tempo(65.0) == "1:05.0"


def _cor_do_meio(img) -> tuple[int, int, int]:
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(img), "-vf", "crop=64:64,scale=1:1",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)
    return tuple(r.stdout[:3])


def test_thumb_sai_da_fonte_sem_legenda(bora_home_tmp, tmp_path):
    # caso real (teste de ponta a ponta): a thumb saía do MP4 final, com a legenda queimada ("AS PESSOAS").
    # O quadro puro vem do arquivo original, pelo mesmo caminho dos cortes, da cor e do zoom, sem legenda.
    from bora_lib import projeto
    fonte = tmp_path / "fonte ç.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=c=red:s=640x360:r=30:d=2[a];color=c=blue:s=640x360:r=30:d=2[b];[a][b]concat=n=2:v=1:a=0",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(fonte)],
                   check=True, capture_output=True)
    p = projeto.criar("Meu Vídeo", "canal", [fonte])
    (p.pasta / "trabalho").mkdir(exist_ok=True)
    fid = p.fontes[0].id
    edl = {"segmentos": [{"fonte": fid, "q_ini": 0, "q_fim": 30}, {"fonte": fid, "q_ini": 75, "q_fim": 120}]}
    p.caminho("trabalho/edl.json").write_text(json.dumps(edl), encoding="utf-8")
    plano = [{"ini": 0.0, "fim": 1.0, "z": 1.0}, {"ini": 1.0, "fim": 2.5, "z": 1.12}]
    p.caminho("trabalho/zoom.json").write_text(json.dumps({"plano": plano}), encoding="utf-8")
    final = p.caminho("entrega/meu-video.mp4")  # o "vídeo final" é todo verde (como se fosse só legenda)
    final.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=green:s=640x360:r=30:d=2.5",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(final)],
                   check=True, capture_output=True)
    saida = thumb.exportar_do_projeto(p, 1.5, p.caminho("entrega/thumb.jpg"))  # 1,5 s -> fonte em 2,5 s
    assert _tamanho(saida) == (1280, 720)
    r, g, b = _cor_do_meio(saida)
    assert b > 180 and r < 80 and g < 80
    saida = thumb.exportar_do_projeto(p, 0.5, p.caminho("entrega/thumb.jpg"))
    r, g, b = _cor_do_meio(saida)
    assert r > 180 and g < 80 and b < 80
    # sem o arquivo original (pendrive desligado): nada de quadro do vídeo final com a legenda queimada (a thumb
    # é o quadro puro); para e diz onde o original tem de estar
    fonte.unlink()
    with pytest.raises(ErroBora) as erro:
        thumb.exportar_do_projeto(p, 1.5, p.caminho("entrega/thumb.jpg"))
    assert str(fonte) in str(erro.value) and "conect" in str(erro.value).lower()


def test_tempo_formatos():
    assert thumb.ler_tempo("4:37.5") == 277.5
    assert thumb.ler_tempo("277.5") == 277.5
    assert thumb.ler_tempo("0:04:37.5") == 277.5
