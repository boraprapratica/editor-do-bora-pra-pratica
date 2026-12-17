import json
from pathlib import Path

import numpy as np
import pytest

from bora_lib import rosto, zoom
from conftest import gerar_clipe

VIDEO_REAL = Path("E:/bora-teste/entrada/teste-3min.mp4")


def _caixa(cx, cy, alt=0.4, olhos=True):
    y0 = cy - alt / 2
    return (cx - alt * 0.3, y0, cx + alt * 0.3, y0 + alt, (y0 + 0.4 * alt) if olhos else None)


def test_suavizar_tira_o_erro_solto_e_tapa_buraco():
    ts = [k / 2 for k in range(40)]
    cx = [0.5 + 0.004 * ((-1) ** k) for k in range(40)]  # o detector treme um pouco
    caixas = [_caixa(c, 0.45) for c in cx]
    caixas[10] = _caixa(0.9, 0.2)  # um quadro em que ele achou outra coisa
    caixas[20] = caixas[21] = None  # e dois em que não achou nada
    r = rosto.suavizar(ts, caixas)
    meio = (r["x0"] + r["x1"]) / 2
    assert np.abs(meio - 0.5).max() < 0.01
    assert np.abs(np.diff(meio)).max() < 0.004  # liso, sem tremer
    v = rosto.em(r, 5.0)
    assert v["olhos"] == pytest.approx(v["y0"] + r["razao_olhos"] * (v["y1"] - v["y0"]))
    assert r["razao_olhos"] == pytest.approx(0.4, abs=0.01)


def test_suavizar_nao_mistura_dois_enquadramentos():
    # corte: a pessoa estava à esquerda e passa a estar à direita. Não pode atravessar a tela devagar.
    ts = [k / 2 for k in range(20)]
    caixas = [_caixa(0.3 if t < 5 else 0.7, 0.45) for t in ts]
    r = rosto.suavizar(ts, caixas)
    assert rosto.em(r, 4.5)["cx"] == pytest.approx(0.3, abs=0.01)
    assert rosto.em(r, 5.0)["cx"] == pytest.approx(0.7, abs=0.01)


def test_pouco_rosto_e_sem_rosto():
    ts = [k / 2 for k in range(20)]
    assert rosto.suavizar(ts, [None] * 20) is None
    assert rosto.suavizar(ts, [_caixa(0.5, 0.5)] * 4 + [None] * 16) is None
    assert rosto.suavizar([], []) is None


def test_sem_olhos_usa_a_razao_medida():
    ts = [k / 2 for k in range(20)]
    r = rosto.suavizar(ts, [_caixa(0.5, 0.45, olhos=False)] * 20)
    assert r["razao_olhos"] == rosto.RAZAO_OLHOS


def test_topo_da_cabeca_com_folga():
    # rosto de 0,2 a 0,6: o cabelo vai até 0,2 - 0,45*0,4 = 0,02; com a folga, o ponto fixo fica no alto da tela
    assert float(rosto.topo_cabeca(0.2, 0.6)) == 0.0
    assert float(rosto.topo_cabeca(0.4, 0.6)) == pytest.approx(0.4 - 0.09 - rosto.FOLGA_TOPO)


def test_simplificar_guarda_so_o_que_precisa():
    t = np.linspace(0, 60, 121)
    assert len(rosto.simplificar(t, np.full(121, 0.47))) == 2
    v = 0.5 + 0.05 * np.sin(t / 5)
    pts = rosto.simplificar(t, v)
    assert len(pts) < 60
    tt, vv = zip(*pts)
    assert np.abs(np.interp(t, tt, vv) - v).max() <= rosto.TOLERANCIA + 1e-4


def test_amostrar_no_tempo_do_video_cortado(bora_home_tmp, tmp_path):
    from bora_lib import projeto
    clipe = gerar_clipe(tmp_path / "c.mp4", dur=4)
    p = projeto.criar("meu", "canal", [clipe])
    p.caminho("trabalho").mkdir(exist_ok=True)
    fid = p.fontes[0].id
    edl = {"segmentos": [{"fonte": fid, "q_ini": 0, "q_fim": 60}, {"fonte": fid, "q_ini": 120, "q_fim": 180}]}
    p.caminho("trabalho/edl.json").write_text(json.dumps(edl), encoding="utf-8")
    ts, qs = rosto.amostrar(p)
    assert ts == pytest.approx([0.0, 0.5, 1.0, 1.5], abs=0.02)  # 2 por segundo, só dos trechos que ficaram
    assert qs.shape == (4, rosto.LH, rosto.LW)


def test_sem_opencv_segue_sem_rosto(bora_home_tmp, tmp_path, monkeypatch):
    from bora_lib import projeto
    clipe = gerar_clipe(tmp_path / "c.mp4", dur=2)
    p = projeto.criar("meu", "canal", [clipe])
    p.caminho("trabalho").mkdir(exist_ok=True)
    p.caminho("trabalho/edl.json").write_text(json.dumps({"segmentos": [{"fonte": p.fontes[0].id, "q_ini": 0, "q_fim": 60}]}), encoding="utf-8")
    monkeypatch.setattr(rosto, "disponivel", lambda: False)
    assert rosto.garantir(p) is None
    assert not p.caminho("trabalho/rosto.json").exists()
    monkeypatch.undo()
    assert rosto.garantir(p) is None  # o quadro de teste não tem rosto: grava que não tem, pra não procurar de novo
    assert json.loads(p.caminho("trabalho/rosto.json").read_text(encoding="utf-8"))["rosto"] is False


@pytest.mark.skipif(not VIDEO_REAL.exists() or not rosto.disponivel(), reason="precisa do vídeo de teste real e do opencv")
def test_acha_o_rosto_no_video_real():
    import subprocess
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "30", "-i", str(VIDEO_REAL), "-frames:v", "1", "-vf",
                        f"scale={rosto.LW}:{rosto.LH}:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True)
    q = np.frombuffer(r.stdout, np.uint8).reshape(1, rosto.LH, rosto.LW)
    c = rosto.detectar(q)[0]
    assert c is not None
    assert 0.4 < (c[0] + c[2]) / 2 < 0.55 and 0.3 < c[3] - c[1] < 0.6


def test_zoom_no_rosto_nao_corta_a_cabeca():
    # rosto no alto (o caso do teste-3min): o ponto fixo fica no topo da cabeça e o zoom cresce pra baixo
    ts = [k / 2 for k in range(20)]
    r = rosto.suavizar(ts, [(0.34, 0.22, 0.60, 0.69, None)] * 20)
    pts = rosto.pontos(r)
    plano = [{"ini": 0.0, "fim": 10.0, "z": 1.12}]
    z, x, y = zoom.enquadramento(plano, 5.0, pts)
    topo = float(rosto.topo_cabeca(0.22, 0.69))
    assert (topo - y) * z >= -1e-6  # o topo da cabeça continua dentro da tela
    assert (0.47 - x) * z == pytest.approx(0.47, abs=0.01)  # o meio do rosto fica onde estava
    # sem rosto, como antes: meio da largura e 1/3 da altura
    z, x, y = zoom.enquadramento(plano, 5.0)
    assert x == pytest.approx(0.5 * (1 - 1 / 1.12)) and y == pytest.approx((1 - 1 / 1.12) / 3)
