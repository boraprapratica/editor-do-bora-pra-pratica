"""Shorts de um vídeo longo: trechos, pausas, tempos das palavras e enquadramento."""
import json
import re
import shutil
import subprocess

import pytest

from bora_lib import cenas, cortes, shorts
from bora_lib.caminhos import ErroBora
from bora_lib.midia import Info

INFO = Info(arquivo="x.mp4", dur=100.0, w=1920, h=1080, fps_num=30, fps_den=1, vfr=False, hdr=False, transfer="", faixas_audio=1, sr=48000)


def _ws(*tempos, fonte="f1"):
    return [{"palavra": f"p{i}", "ini": t, "fim": t + .3, "fonte": fonte} for i, t in enumerate(tempos)]


def test_trechos_saem_na_ordem_escrita():
    ws = _ws(1, 1.4, 1.8, 10, 10.4, 10.8)
    t = shorts.ler_trechos("10-10.7, 0:01-1.8", ws)
    assert [[w["palavra"] for w in x[1]] for x in t] == [["p3", "p4"], ["p0", "p1"]]
    for ruim, erro in (("abc", "Não entendi"), ("50-60", "nenhuma fala"), ("", "Diga os trechos")):
        with pytest.raises(ErroBora, match=erro):
            shorts.ler_trechos(ruim, ws)


def test_pausa_sai_e_a_palavra_fica_no_tempo_certo():
    ws = _ws(1, 1.4, 5, 5.4)  # 3,3 s de silêncio no meio
    tr = [("f1", ws)]
    segs = shorts.segmentos(tr, {"f1": INFO}, "enxuto", {}, shorts.limites(tr, ws, {})[0])
    assert len(segs) == 2
    ps = shorts._palavras_no_short(tr, segs, {"f1": INFO})
    assert [p["p"] for p in ps] == ["p0", "p1", "p2", "p3"]
    d0 = (segs[0].q_fim - segs[0].q_ini) / 30
    assert ps[0]["t"] == pytest.approx(shorts.FOLGA_ANTES_S, abs=.04) and ps[2]["t"] == pytest.approx(d0 + 5 - segs[1].q_ini / 30, abs=.01) and ps[2]["t"] - ps[1]["f"] < .6


def test_mesmo_trecho_pode_abrir_e_voltar():
    ws = _ws(1, 1.4, 1.8, 2.2)
    tr = shorts.ler_trechos("1.8-2.5, 1-2.5", ws)
    segs = shorts.segmentos(tr, {"f1": INFO}, "medio", {}, shorts.limites(tr, ws, {})[0])
    assert [p["p"] for p in shorts._palavras_no_short(tr, segs, {"f1": INFO})] == ["p2", "p3", "p0", "p1", "p2", "p3"]


@pytest.mark.parametrize("layout, prop", [("caixa", 1000 / 960), ("cheia", 1080 / 1920)])
@pytest.mark.parametrize("rosto", [(.5, .4), (.02, .05), (.98, .95)])
def test_recorte_nunca_sai_do_video(layout, prop, rosto):
    for w, h in ((1920, 1080), (1080, 1920), (1440, 1080)):
        i = Info(**{**INFO.__dict__, "w": w, "h": h})
        for z in shorts.ZOOMS:
            l, a, x, y = (float(v) for v in re.search(r"crop=iw\*([\d.]+):ih\*([\d.]+):iw\*([\d.]+):ih\*([\d.]+)", shorts.recorte(i, rosto, layout, z)).groups())
            assert 0 <= x <= x + l <= 1.0001 and 0 <= y <= y + a <= 1.0001 and (l * w) / (a * h) == pytest.approx(prop, rel=.01)


@pytest.mark.skipif(not shutil.which("node"), reason="sem Node")
def test_titulo_e_painel_do_short(tmp_path):
    base = {"w": 1080, "h": 1920, "dur": 10.0, "video": True, "short": True, "rosto": [.5, .4], "fps": [30, 1], "eu0": shorts.CAIXA, "palavras": [{"p": "oi", "t": 1.0, "f": 1.2}]}

    def ensaia(corpo, **muda):
        (tmp_path / "cena.json").write_text(json.dumps({**base, **muda}), encoding="utf-8")
        (tmp_path / "cena.js").write_text("function desenhar(B, W, H) {" + corpo + "}", encoding="utf-8")
        return cenas.ensaiar(tmp_path, {**base, **muda})
    r = ensaia('B.titulo("A", "B"); var g = B.painel(B.em("oi"), 5); B.surge(B.moeda(500, 400, 90, { em: g }), 2);')
    assert r["parados"] == [] and len(r["sons"]) == 1
    with pytest.raises(ErroBora, match="layout caixa"):
        ensaia("B.painel(1, 2);", eu0=None)


@pytest.mark.lento
def test_short_de_verdade_tem_som_e_imagem_iguais(bora_home_tmp, tmp_path):
    from bora_lib.projeto import Fonte, Projeto
    import dataclasses
    from bora_lib import midia
    v = tmp_path / "longo.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=40", "-f", "lavfi", "-i", "sine=400:d=40", "-shortest", str(v)], check=True)
    p = Projeto(nome="p", pasta=tmp_path / "p", canal="c", fontes=[Fonte(id="f1", arquivo=str(v), info=dataclasses.asdict(midia.sondar(v)))])
    (p.pasta / "trabalho").mkdir(parents=True)
    (p.pasta / "trabalho" / "palavras.json").write_text(json.dumps(_ws(*[k * .4 for k in range(95)])), encoding="utf-8")
    midia.extrair_wav(v, p.pasta / "trabalho" / "audio-f1.wav", sr=48000, canais=2)
    r = shorts.novo(p, "um", "30-36, 2-8", cores=("#E5121D", "#FFFFFF", "#0D0D0E"))
    pasta = shorts.pasta_short(p, "um")
    n = int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(pasta / "eu.mp4")], capture_output=True, text=True).stdout)
    assert n == round(r["dur"] * 30) and cenas._dur(pasta / "voz.wav") == pytest.approx(r["dur"], abs=.02)


def _energia(*sons, dur=6.0):
    """Som a -20 dB nos intervalos dados, silêncio a -70 no resto."""
    db = [-70.0] * round(dur * 100)
    for a, b, nivel in sons:
        db[round(a * 100):round(b * 100)] = [nivel] * (round(b * 100) - round(a * 100))
    return cortes.Energia(db=db, limiar=-45.0)


def test_corte_vai_pro_silencio_mesmo_com_o_tempo_errado():
    # o Whisper diz que a palavra começa em 2,0, mas o som dela começa em 1,85
    en = _energia((.5, 1.5, -20), (1.85, 2.6, -20))
    ws = [{"palavra": "antes", "ini": .5, "fim": 1.5, "fonte": "f1"}, {"palavra": "Aí", "ini": 2.0, "fim": 2.5, "fonte": "f1"}]
    (a, b), = shorts.limites([("f1", ws[1:])], ws, {"f1": en})[0]
    assert 1.75 <= a <= 1.85 and 2.6 <= b <= 2.8


def test_fala_corrida_emenda_no_ponto_mais_baixo_e_avisa_quando_cola():
    ws = [{"palavra": "conteúdo", "ini": 1.0, "fim": 1.6, "fonte": "f1"}, {"palavra": "profissional", "ini": 1.6, "fim": 2.4, "fonte": "f1"}]
    boca = _energia((0, 1.68, -20), (1.68, 1.72, -42), (1.72, 6, -20))  # fecha a boca no "p"
    (_, b), = shorts.limites([("f1", ws[:1])], ws, {"f1": boca})[0]
    assert b == pytest.approx(1.7, abs=.02) and not [x for x in shorts.limites([("f1", ws[:1])], ws, {"f1": boca})[1] if "o fim" in x]
    av = shorts.limites([("f1", ws[:1])], ws, {"f1": _energia((0, 6, -20))})[1]
    assert any("colado na palavra de depois" in x for x in av)


def test_trechos_seguidos_viram_um_so():
    ws = _ws(1, 1.4, 1.8, 2.2)
    tr = shorts.juntar_vizinhos(shorts.ler_trechos("1-1.75, 1.8-2.5", ws), ws)
    assert len(tr) == 1 and len(tr[0][1]) == 4
    assert len(shorts.juntar_vizinhos(shorts.ler_trechos("1.8-2.5, 1-1.75", ws), ws)) == 2


def test_lista_do_lote():
    itens = shorts.ler_lote("# comentário\num | 1-9 | por que o youtube / não entrega?\ndois | 2:00-2:30\n")
    assert itens[0] == {"nome": "um", "trechos": "1-9", "titulo": ["POR QUE O YOUTUBE", "NÃO ENTREGA?"]}
    assert itens[1]["titulo"] == ["", ""]
    for ruim in ("so o nome", "a | 1-9\nA | 2-9", ""):
        with pytest.raises(ErroBora):
            shorts.ler_lote(ruim)
