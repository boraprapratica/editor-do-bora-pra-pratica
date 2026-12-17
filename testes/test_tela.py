import subprocess

import numpy as np
import pytest

from bora_lib import destaque, tela
from bora_lib.caminhos import ErroBora
from bora_lib.midia import args_script_filtro

GH, GW = tela.LH // tela.GRADE, tela.LW // tela.GRADE


def _atividade(dur, acesas):
    """acesas(t) -> lista de (linha, coluna) que mudaram no quadro do tempo t."""
    tempos = [k / tela.FPS for k in range(1, int(dur * tela.FPS))]
    grades = np.zeros((len(tempos), GH, GW), np.float32)
    for i, t in enumerate(tempos):
        for y, x in acesas(t):
            grades[i, y, x] = 1
    return tempos, grades


def _valor(chaves, t, campo):
    v = chaves[0][campo]
    for a, b in zip(chaves, chaves[1:]):
        s = min(1, max(0, (t - a["t"]) / max(b["t"] - a["t"], 1e-3)))
        v += (b[campo] - a[campo]) * s * s * (3 - 2 * s)
    return v


def test_aproxima_onde_o_texto_aparece():
    # texto aparecendo no canto de baixo à direita, de 3 s a 12 s
    def acesas(t):
        return [(y, x) for y in range(11, 15) for x in range(20, 28)] if 3 <= t < 12 else []
    tempos, grades = _atividade(15, acesas)
    ch = tela.planejar(tempos, grades, [], 15, 16 / 9)
    assert _valor(ch, 1.0, "z") == 1.0
    z, cx, cy = _valor(ch, 8, "z"), _valor(ch, 8, "cx"), _valor(ch, 8, "cy")
    assert z > 1.3
    assert 0.6 < cx < 0.9 and 0.55 < cy < 0.9


def test_mouse_passando_nao_aproxima():
    # uma célula diferente acesa a cada quadro: é o mouse andando
    def acesas(t):
        k = int(t * tela.FPS)
        return [(k % GH, (k * 3) % GW)]
    tempos, grades = _atividade(12, acesas)
    ch = tela.planejar(tempos, grades, [], 12, 16 / 9)
    assert all(c["z"] == 1.0 for c in ch)


def test_troca_de_janela_e_cena_voltam_pra_tela_inteira():
    def acesas(t):
        return [(y, x) for y in range(2, 6) for x in range(2, 10)] if t < 20 else []
    tempos, grades = _atividade(20, acesas)
    ch = tela.planejar(tempos, grades, [10.0], 20, 16 / 9, cenas=[(15.0, 18.0)])
    assert _valor(ch, 6, "z") > 1.3
    assert _valor(ch, 11.5, "z") == pytest.approx(1.0)
    assert _valor(ch, 16, "z") == pytest.approx(1.0)


def test_filtro_roda_no_ffmpeg(tmp_path):
    ch = [{"t": 0, "z": 1.0, "cx": .5, "cy": .5}, {"t": 0.5, "z": 1.0, "cx": .5, "cy": .5},
          {"t": 1.1, "z": 1.8, "cx": .8, "cy": .7}]
    f = tela.filtro(ch, 320, 180, 30, 1)
    assert f.startswith("zoompan=")
    assert tela.filtro([{"t": 0, "z": 1.0, "cx": .5, "cy": .5}], 320, 180, 30, 1) == ""
    script = tmp_path / "f.txt"
    script.write_text(f"[0:v]{f}[v]", encoding="utf-8")
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=2",
                        *[str(a) for a in args_script_filtro(script)], "-map", "[v]", "-f", "null", "-"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_destaque_area_e_validacao():
    assert destaque._area_texto("0.3,0.4,0.7,0.6") == (0.3, 0.4, 0.7, 0.6)
    with pytest.raises(ErroBora):
        destaque._area_texto("0.7,0.4,0.3,0.6")
    with pytest.raises(ErroBora):
        destaque._area_texto("metade")


def test_destaque_filtro_roda_no_ffmpeg(tmp_path):
    ds = [{"de": 0.5, "ate": 1.8, "area": [0.2, 0.2, 0.6, 0.5]}]
    linhas, final, precisa = destaque.filtros(ds, "junto", "base", 320, 180, cor="0xE5121D")
    g = [f"[0:v]split={1 + len(precisa)}[base]" + "".join(f"[{r}]" for r in precisa)] + linhas
    script = tmp_path / "f.txt"
    script.write_text(";\n".join(g) + f";\n[{final}]null[v]", encoding="utf-8")
    saida = tmp_path / "s.mp4"
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=2.5",
                        *[str(a) for a in args_script_filtro(script)], "-map", "[v]", "-pix_fmt", "yuv420p", str(saida)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    n = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_frames", "-of", "csv=p=0", str(saida)], capture_output=True, text=True)
    assert int(n.stdout.strip()) == 75  # o destaque não come nem duplica quadro


# ---------------- curva de câmera e ponto fixo ----------------

def test_curva_de_camera_no_ffmpeg_igual_a_do_python():
    c = tela.CURVA_CAMERA
    assert tela.bezier(c, 0) == 0 and tela.bezier(c, 1) == pytest.approx(1)
    vals = [tela.bezier(c, k / 100) for k in range(101)]
    assert all(b >= a - 1e-9 for a, b in zip(vals, vals[1:]))
    assert vals[25] < 0.1 and vals[75] > 0.9  # arranca forte no meio e chega macio
    # a mesma conta dentro do ffmpeg (aevalsrc avalia a expressão 1000 vezes, t de 0 a 1)
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc=exprs='{tela._expr_bezier('t')}':s=1000:d=1",
                        "-f", "f64le", "-"], capture_output=True, check=True)
    ff = np.frombuffer(r.stdout, np.float64)
    py = np.array([tela.bezier(c, k / 1000) for k in range(len(ff))])
    assert np.abs(ff - py).max() < 1e-4


def test_zoom_em_ponto_fixo_nao_escorrega():
    ch = [{"t": 0, "z": 1.0, "cx": .5, "cy": .5}, {"t": 1.0, "z": 1.0, "cx": .5, "cy": .5},
          {"t": 1.6, "z": 1.8, "cx": .7, "cy": .64}]
    fixo_x = (.7 * 1.8 - .5) / 0.8
    fixo_y = (.64 * 1.8 - .5) / 0.8
    for t in (1.0, 1.1, 1.3, 1.45, 1.6):
        z, cx, cy = tela.camera_em(ch, t)
        assert (fixo_x - cx) * z + .5 == pytest.approx((fixo_x - .5) + .5, abs=1e-6)  # o ponto fica no mesmo lugar da tela
        assert (fixo_y - cy) * z + .5 == pytest.approx((fixo_y - .5) + .5, abs=1e-6)
        assert cx - .5 / z >= -1e-9 and cx + .5 / z <= 1 + 1e-9  # nunca mostra fora da tela no meio do caminho
    assert tela.camera_em(ch, 1.6) == pytest.approx((1.8, .7, .64))
    assert tela.camera_em(ch, 5) == pytest.approx((1.8, .7, .64))
    # o zoom anda em escala de log: na metade da curva, a média geométrica
    z_meio = tela.camera_em(ch, 1.0 + 0.6 * 0.5)[0]
    assert z_meio == pytest.approx(1.8 ** tela.bezier(tela.CURVA_CAMERA, 0.5))


def test_filtro_de_tela_igual_a_camera(tmp_path):
    from conftest import gerar_clipe
    entrada = gerar_clipe(tmp_path / "e.mp4", fps="30/1", dur=3, faixas_audio=0)
    ch = [{"t": 0, "z": 1.0, "cx": .5, "cy": .5}, {"t": 0.5, "z": 1.0, "cx": .5, "cy": .5},
          {"t": 1.1, "z": 1.6, "cx": .66, "cy": .6}, {"t": 2.0, "z": 1.6, "cx": .66, "cy": .6},
          {"t": 2.6, "z": 1.3, "cx": .4, "cy": .45}]
    f = tela.filtro(ch, 1280, 720, 30, 1)

    def quadro(vf, n):
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(entrada), "-vf", f"{vf},select=eq(n\\,{n})",
                            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True)
        return np.frombuffer(r.stdout, dtype=np.uint8).astype(int)

    for n in (20, 27, 45, 70, 85):
        z, cx, cy = tela.camera_em(ch, n / 30)
        cw, chh = round(1280 / z), round(720 / z)
        x, y = round(cx * 1280 - cw / 2), round(cy * 720 - chh / 2)
        a = quadro(f, n)
        b = quadro(f"crop={cw}:{chh}:{x}:{y},scale=1280:720", n)
        sem = quadro("null", n)
        assert np.abs(a - b).mean() < max(2.0, np.abs(a - sem).mean() / 4), n
