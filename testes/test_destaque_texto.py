"""Texto grande ao lado de quem fala: na linha dos olhos, do lado livre, com o zoom leve por baixo."""
import json
import re

import numpy as np
import pytest

from bora_lib import destaque, rosto, zoom
from bora_lib.caminhos import ErroBora


def _trilha(cx=0.47, y0=0.22, y1=0.69):
    ts = [k / 2 for k in range(40)]
    return rosto.suavizar(ts, [(cx - 0.13, y0, cx + 0.13, y1, None)] * 40)


def _eventos(arq):
    return [l for l in arq.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue:")]


def _pos(linha):
    m = re.search(r"\\an(\d)\\pos\((\d+),(\d+)\)", linha)
    return int(m[1]), int(m[2]), int(m[3])


def test_texto_na_linha_dos_olhos_do_lado_livre(tmp_path):
    r = _trilha()
    ts = destaque.lados([{"entra": 2.0, "ate": 4.5, "texto": "nunca *mais*"}], r)
    assert ts[0]["lado"] == "direita"  # o rosto está no meio-esquerda: o lado livre é a direita
    plano = [{"ini": 0.0, "fim": 20.0, "z": 1.12}]
    arq = destaque.ass_textos(ts, 1920, 1080, 60, "Arial", "#F23A9A", tmp_path / "t.ass", r, plano)
    (linha,) = _eventos(arq)
    an, x, y = _pos(linha)
    assert an == 4 and x == round(0.60 * 1920)
    # o topo do texto fica 1% acima de onde os olhos aparecem, já com o zoom daquele momento
    t = 2.0 + zoom.TEXTO_SOBE_S
    z, _, cima = zoom.enquadramento(plano, t, rosto.pontos(r), ts)
    olhos_tela = (rosto.em(r, t)["olhos"] - cima) * z
    tam = int(re.search(r"\\fs(\d+)", linha)[1])
    assert y == pytest.approx((olhos_tela - destaque.OLHOS_MENOS) * 1080 + tam * 1.05 / 2, abs=2)
    assert "NUNCA" in linha and "\\c&H009A3AF2&}MAIS" in linha  # *mais* na cor do canal
    assert "Dialogue: 2,0:00:02.00,0:00:04.50" in linha


def test_rosto_na_direita_texto_na_esquerda_e_linhas_em_escada(tmp_path):
    ts = destaque.lados([{"entra": 1.0, "ate": 3.0, "texto": "três|vezes"}], _trilha(cx=0.7))
    assert ts[0]["lado"] == "esquerda"
    a, b = _eventos(destaque.ass_textos(ts, 1920, 1080, 60, "Arial", "#FFD400", tmp_path / "t.ass", _trilha(cx=0.7), []))
    assert _pos(a)[0] == 6 and _pos(a)[1] == round(0.40 * 1920)
    assert "0:00:01.00" in a and "0:00:01.07" in b  # a 2ª linha entra 4 quadros depois
    assert _pos(b)[2] > _pos(a)[2]


def test_texto_comprido_quebra_e_cabe_na_coluna(tmp_path):
    ts = destaque.lados([{"entra": 1.0, "ate": 3.0, "texto": "isso muda absolutamente tudo"}], None)
    linhas = _eventos(destaque.ass_textos(ts, 1920, 1080, 60, "Arial", "#FFD400", tmp_path / "t.ass"))
    assert len(linhas) == 2
    col = (destaque.COLUNAS["direita"][1] - destaque.COLUNAS["direita"][0]) * 1920
    for l in linhas:
        tam = int(re.search(r"\\fs(\d+)", l)[1])
        texto = l.rsplit("}", 1)[1]
        assert len(texto) * tam * destaque.LETRA <= col + 1
    assert _pos(linhas[0])[2] > 0.08 * 1080  # sem rosto: na altura de 30% da tela


def _projeto(bora_home_tmp, tmp_path):
    from bora_lib import projeto
    from conftest import gerar_clipe
    clipe = gerar_clipe(tmp_path / "c.mp4", fps="30/1", dur=6)
    p = projeto.criar("meu", "canal", [clipe])
    p.caminho("trabalho").mkdir(exist_ok=True)
    p.caminho("trabalho/edl.json").write_text(json.dumps({"segmentos": [{"fonte": p.fontes[0].id, "q_ini": 0, "q_fim": 180}]}),
                                              encoding="utf-8")
    return p


def test_cli_texto_entra_dois_quadros_antes(bora_home_tmp, tmp_path):
    import bora
    p = _projeto(bora_home_tmp, tmp_path)
    assert bora.main(["destaque", "--projeto", "meu", "--de", "2.0", "--texto", "NUNCA MAIS"]) == 0
    (d,) = destaque.ler(p)
    assert d["entra"] == pytest.approx(2.0 - 2 / 30, abs=1e-3) and d["texto"] == "NUNCA MAIS"
    assert d["ate"] == pytest.approx(2.0 + destaque._dur_texto("NUNCA MAIS"))
    assert destaque.areas(destaque.ler(p)) == [] and destaque.filtros(destaque.ler(p), "a", "b", 320, 180) == ([], "b", [])
    assert bora.main(["destaque", "--projeto", "meu", "--de", "1", "--texto", "x" * 80]) == 2
    with pytest.raises(ErroBora):
        destaque.adicionar_texto(p, 1.0, 1.5, "OI")  # menos de 1 s na tela


def test_previa_com_texto_grande(bora_home_tmp, tmp_path):
    """De ponta a ponta: o texto entra no vídeo (a imagem muda à direita) e o zoom sob o texto é aplicado."""
    import shutil
    from bora_lib import edl, estilo, legenda, midia, render
    from bora_lib.midia import Info
    p = _projeto(bora_home_tmp, tmp_path)
    fontes = {f.id: Info(**f.info) for f in p.fontes}
    segs = edl.carregar_segmentos(p)
    wav = midia.extrair_wav(p.fontes[0].arquivo, p.caminho("trabalho/audio-f1.wav"))
    edl.cortar_audio(segs, {"f1": wav}, fontes, p.caminho("trabalho/voz.wav"))
    legenda.gerar_ass([], estilo.carregar_preset("bora"), 1280, 720, p.caminho("trabalho/legenda.ass"))
    p.caminho("trabalho/zoom.json").write_text(json.dumps({"plano": [], "formato": "rosto"}), encoding="utf-8")
    destaque.adicionar_texto(p, 2.0, 4.5, "OLHA ISSO")
    saida = render.renderizar(p, previa=True)
    filtro = p.caminho("trabalho/filtro-previa.txt").read_text(encoding="utf-8")
    assert "textos.ass" in filtro and "zoompan=" in filtro
    assert p.caminho("trabalho/textos.ass").exists()
    shutil.rmtree(p.caminho("trabalho/fontes"), ignore_errors=True)
    assert saida.exists()
