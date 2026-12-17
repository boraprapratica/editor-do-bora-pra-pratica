import json
import subprocess

import numpy as np
import pytest

from bora_lib import zoom
from bora_lib.midia import args_script_filtro
from conftest import gerar_clipe


def test_plano_leve_alterna():
    p = zoom.plano(10.0, [3.0, 6.0], "leve")
    assert [(i["ini"], i["fim"], i["z"]) for i in p] == [(0.0, 3.0, 1.0), (3.0, 6.0, 1.12), (6.0, 10.0, 1.0)]
    p = zoom.plano(10.0, [3.0, 6.0, 8.0], "dinamico")
    assert [i["z"] for i in p] == [1.0, 1.18, 1.0, 1.18]


def test_plano_trecho_curto_nao_pisca():
    # caso real (teste de ponta a ponta): pausas encurtadas deixaram trechos de 0,22 s e 0,40 s entre duas emendas;
    # alternar ali dava 1,12 -> 1,00 -> 1,12 em 13 quadros, uma piscada de zoom. Trecho curto não troca o zoom.
    p = zoom.plano(20.0, [4.0, 4.22, 10.0, 10.4, 19.7], "leve")
    assert [(i["ini"], i["fim"], i["z"]) for i in p] == [(0.0, 4.0, 1.0), (4.0, 10.0, 1.12), (10.0, 20.0, 1.0)]
    for i in p:
        assert i["fim"] - i["ini"] >= zoom.ZOOM_MIN_S


def test_cli_zoom_json_curto(bora_home_tmp, tmp_path, capsys):
    # o --json não despeja o plano inteiro (vídeo longo tem centenas de trechos e gasta o limite da pessoa)
    import dataclasses
    import bora
    from bora_lib import estilo, projeto
    clipe = tmp_path / "c.mp4"
    gerar_clipe(clipe, dur=4)
    estilo.salvar("canal", dataclasses.replace(estilo.carregar_preset("bora"), zoom="leve", formato="rosto"))
    p = projeto.criar("meu", "canal", [clipe])
    p.caminho("trabalho").mkdir(exist_ok=True)
    fid = p.fontes[0].id
    edl = {"segmentos": [{"fonte": fid, "q_ini": 0, "q_fim": 60}, {"fonte": fid, "q_ini": 120, "q_fim": 180}]}
    p.caminho("trabalho/edl.json").write_text(json.dumps(edl), encoding="utf-8")
    capsys.readouterr()
    assert bora.main(["--json", "zoom", "--projeto", "meu"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert "plano" not in r
    assert r["trechos_com_zoom"] == 1 and r["zoom"] == "leve" and r["arquivo"].endswith("zoom.json")


def test_plano_tela_sem_zoom():
    assert zoom.plano(10.0, [3.0], "leve", formato="tela") == []
    assert zoom.plano(10.0, [3.0], "nenhum") == []
    assert zoom.filtro_zoompan([], 1280, 720, 30, 1) == ""


def test_plano_enfase_so_no_dinamico():
    assert zoom.plano(10.0, [], "leve", [2.0]) == zoom.plano(10.0, [], "leve")
    p = zoom.plano(10.0, [5.0], "dinamico", [2.0, 4.8])
    assert (2.0, 2.6, 1.25) in [(i["ini"], i["fim"], i["z"]) for i in p]
    for a, b in zip(p, p[1:]):
        assert a["fim"] == pytest.approx(b["ini"])  # sem buraco e sem sobreposição
    assert p[0]["ini"] == 0.0 and p[-1]["fim"] == 10.0


def _quadros(arq):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_frames,width,height", "-of", "json", str(arq)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)["streams"][0]


def test_filtro_zoompan_roda(tmp_path):
    entrada = gerar_clipe(tmp_path / "ent ré.mp4", fps="30/1", dur=3, faixas_audio=0)
    p = zoom.plano(3.0, [1.0, 2.0], "leve")
    f = zoom.filtro_zoompan(p, 1280, 720, 30, 1)
    script = tmp_path / "filtro.txt"
    script.write_text(f"[0:v]{f}[v]", encoding="utf-8")
    saida = tmp_path / "saída.mp4"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(entrada), *args_script_filtro(script),
                        "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", str(saida)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    info = _quadros(saida)
    assert (info["width"], info["height"]) == (1280, 720)
    assert int(info["nb_read_frames"]) == 90


def test_filtro_zoompan_com_centenas_de_trechos_roda(tmp_path):
    """Vídeo longo com zoom leve: ~300 trechos com zoom. A soma em fila passava de ~100 termos e o ffmpeg 9 recusava
    ("Failed to configure output pad on Parsed_zoompan_0"): a soma vai em árvore, como no select (C1)."""
    p = zoom.plano(602.0, [1.0 + k for k in range(600)], "leve")
    assert sum(1 for i in p if i["z"] > 1) >= 300
    f = zoom.filtro_zoompan(p, 160, 90, 30, 1)
    script = tmp_path / "filtro zé.txt"
    script.write_text(f"[0:v]{f}[v]", encoding="utf-8")
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=30:d=1",
                        *args_script_filtro(script), "-map", "[v]", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stderr[-500:]


def _quadro_bruto(arq, n, filtro=None):
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(arq), "-vf", f"select=eq(n\\,{n})", "-frames:v", "1",
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def test_zoom_realmente_aplicado(tmp_path):
    entrada = gerar_clipe(tmp_path / "e.mp4", fps="30/1", dur=3, faixas_audio=0)
    f = zoom.filtro_zoompan(zoom.plano(3.0, [1.0, 2.0], "leve"), 1280, 720, 30, 1)
    script = tmp_path / "f.txt"
    script.write_text(f"[0:v]{f}[v]", encoding="utf-8")
    saida = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(entrada), *args_script_filtro(script), "-map", "[v]",
                    "-c:v", "libx264", "-crf", "0", "-preset", "ultrafast", str(saida)], check=True)
    # intervalo 0 (z=1.00): igual à fonte; intervalo 1 (z=1.12, quadros 30..59): diferente; quadro 30 já é zoom
    assert _quadro_bruto(saida, 10) != b""
    dif = lambda n: sum(a != b for a, b in zip(_quadro_bruto(saida, n), _quadro_bruto(entrada, n)))
    assert dif(30) > 0.2 * 1280 * 720   # primeiro quadro do intervalo com zoom
    assert dif(29) < dif(30) / 5        # o anterior (sem zoom) quase igual à fonte
    assert dif(60) < dif(30) / 5        # volta a 1.00 no quadro exato da junção


def test_recorte_da_thumb_igual_ao_zoompan(tmp_path):
    # a thumb tira o quadro da fonte com crop: tem de ficar com o mesmo enquadramento do zoompan do vídeo final
    entrada = gerar_clipe(tmp_path / "e.mp4", fps="30/1", dur=1, faixas_audio=0)
    plano = [{"ini": 0.0, "fim": 1.0, "z": 1.12}]
    assert zoom.zoom_em(plano, 0.5) == 1.12 and zoom.zoom_em(plano, 1.5) == 1.0

    def quadro(vf):
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(entrada), "-vf", f"{vf},select=eq(n\\,10)",
                            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True)
        return np.frombuffer(r.stdout, dtype=np.uint8).astype(int)

    a = quadro(zoom.filtro_zoompan(plano, 1280, 720, 30, 1))
    b = quadro(",".join(zoom.recorte_zoom(1.12, 1280, 720)))
    sem_zoom = quadro("null")
    assert np.abs(a - b).mean() < np.abs(a - sem_zoom).mean() / 4


def test_cli_zoom(bora_home_tmp, tmp_path):
    import dataclasses
    import bora
    from bora_lib import estilo, projeto
    clipe = tmp_path / "c.mp4"
    gerar_clipe(clipe, dur=4)
    estilo.salvar("canal", dataclasses.replace(estilo.carregar_preset("bora"), zoom="dinamico", formato="rosto"))
    p = projeto.criar("meu", "canal", [clipe])
    p.caminho("trabalho").mkdir(exist_ok=True)
    fid = p.fontes[0].id
    edl = {"segmentos": [{"fonte": fid, "q_ini": 0, "q_fim": 60}, {"fonte": fid, "q_ini": 120, "q_fim": 180}]}
    p.caminho("trabalho/edl.json").write_text(json.dumps(edl), encoding="utf-8")
    assert bora.main(["zoom", "--projeto", "meu", "--enfase", "0.5"]) == 0
    z = json.loads(p.caminho("trabalho/zoom.json").read_text(encoding="utf-8"))
    assert (z["w"], z["h"]) == (1280, 720) and z["fps"] == [60, 1]
    assert [i["z"] for i in z["plano"]] == [1.0, 1.25, 1.18]
    assert bora.main(["zoom", "--projeto", "meu", "--enfase", "abc"]) == 2


# ---------------- rosto e zoom sob o texto ----------------

def test_zoom_sob_o_texto_sobe_deriva_e_volta():
    a, b = 2.0, 5.0
    assert zoom.zoom_texto_em(a, b, 1.9) == 0.0 and zoom.zoom_texto_em(a, b, 5.0) == 0.0
    assert zoom.zoom_texto_em(a, b, a + zoom.TEXTO_SOBE_S) == pytest.approx(0.15, abs=0.002)  # chegou em 1,15
    assert zoom.zoom_texto_em(a, b, 0.5 * a + 0.1) == 0.0
    meio_subida = zoom.zoom_texto_em(a, b, a + zoom.TEXTO_SOBE_S / 2)
    assert meio_subida > 0.15 * 0.8  # saída cúbica: arranca rápido e chega macio
    antes_de_descer = zoom.zoom_texto_em(a, b, b - zoom.TEXTO_DESCE_S)
    assert antes_de_descer == pytest.approx(0.17, abs=0.002)  # deriva devagar até 1,17
    assert zoom.zoom_texto_em(a, b, b - 0.01) < 0.005  # e volta a 1
    # janela curta: subida e descida com no máximo 1/3 dela cada
    assert zoom.zoom_texto_em(0, 1.2, 0.4) == pytest.approx(0.15, abs=0.002)


def test_textos_perto_viram_uma_janela():
    ts = [{"entra": 1.0, "ate": 3.0}, {"entra": 3.5, "ate": 5.0}, {"entra": 9.0, "ate": 11.0, "lado": "esquerda"}]
    assert zoom.janelas_texto(ts) == [(1.0, 5.0, 1), (9.0, 11.0, -1)]


def test_texto_empurra_a_pessoa_pro_outro_lado():
    pts = {"px": [(0.0, 0.47)], "py": [(0.0, 0.0)]}
    z0, x0, _ = zoom.enquadramento([], 3.0, pts, [])
    assert z0 == 1.0
    z, x, y = zoom.enquadramento([], 3.0, pts, [{"entra": 2.0, "ate": 6.0, "lado": "direita"}])
    assert z == pytest.approx(1.15 + 0.02 * zoom._suave((3.0 - 2.75) / (4 - 0.75 - 0.58)), abs=1e-6)
    tela_rosto = (0.47 - x) * z  # onde o meio do rosto aparece na tela
    assert tela_rosto == pytest.approx(0.47 - zoom.DESLOCA * (z - 1), abs=1e-6)  # foi pra esquerda, longe do texto
    z, x, _ = zoom.enquadramento([], 3.0, pts, [{"entra": 2.0, "ate": 6.0, "lado": "esquerda"}])
    assert (0.47 - x) * z > 0.47


def test_filtro_com_rosto_e_texto_igual_ao_enquadramento(tmp_path):
    entrada = gerar_clipe(tmp_path / "e.mp4", fps="30/1", dur=4, faixas_audio=0)
    plano = [{"ini": 0.0, "fim": 1.0, "z": 1.0}, {"ini": 1.0, "fim": 4.0, "z": 1.12}]
    pts = {"px": [(0.0, 0.3), (4.0, 0.36)], "py": [(0.0, 0.1)]}
    textos = [{"entra": 1.5, "ate": 3.8, "lado": "direita"}]
    f = zoom.filtro_zoompan(plano, 1280, 720, 30, 1, pts, textos)
    assert zoom.filtro_zoompan([], 1280, 720, 30, 1, pts, []) == ""
    assert zoom.filtro_zoompan([], 1280, 720, 30, 1, None, textos) != ""  # o texto sozinho já dá zoom

    def quadro(vf, n):
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(entrada), "-vf", f"{vf},select=eq(n\\,{n})",
                            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True)
        return np.frombuffer(r.stdout, dtype=np.uint8).astype(int)

    for n in (45, 75, 100):  # subindo, no alto, quase no fim
        z, x, y = zoom.enquadramento(plano, n / 30, pts, textos)
        a = quadro(f, n)
        b = quadro(",".join(zoom.recorte_zoom(z, 1280, 720, x, y)), n)
        errado = quadro(",".join(zoom.recorte_zoom(z, 1280, 720)), n)
        assert np.abs(a - b).mean() < np.abs(a - errado).mean() / 3, n
