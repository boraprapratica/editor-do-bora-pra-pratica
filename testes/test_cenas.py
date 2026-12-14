"""Cenas animadas: ensaio do desenho, sons, cores e a entrada no vídeo final."""
import json
import re
import shutil
import subprocess
from fractions import Fraction

import pytest

from bora_lib import cenas, hyperframes, render, sons
from bora_lib.caminhos import ErroBora

precisa_node = pytest.mark.skipif(not shutil.which("node"), reason="sem Node")
BASE = {"w": 1920, "h": 1080, "dur": 8.0, "video": False, "rosto": [.5, .4], "fps": [60, 1],
        "palavras": [{"p": "O", "t": 0.0, "f": .1}, {"p": "ganho,", "t": 1.0, "f": 1.4}, {"p": "ganho", "t": 3.0, "f": 3.3},
                     {"p": "Mês.", "t": 5.0, "f": 5.4}]}


def _ensaio(tmp_path, corpo, **muda):
    c = {**BASE, **muda}
    (tmp_path / "cena.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "cena.js").write_text("function desenhar(B, W, H) {\n" + corpo + "\n}\n", encoding="utf-8")
    return cenas.ensaiar(tmp_path, c)


@precisa_node
def test_ensaio_anota_sons_no_tempo_da_palavra(tmp_path):
    r = _ensaio(tmp_path, 'var m = B.moeda(100, 100); B.surge(m, B.em("ganho", 2)); B.bate(B.cadeado(5, 5, 90), B.em("mes"));')
    assert [(s["tipo"], round(s["t"], 2)) for s in r["sons"]] == [("pop", 3.0), ("impacto", 5.14)]


@precisa_node
@pytest.mark.parametrize("corpo, trecho", [
    ('B.surge(B.moeda(1, 1), B.em("inexistente"));', "não existe na fala"),
    ('\nB.naoExiste(1);', "linha 3"),
    ('B.icone("unicornio", 1, 1, 10);', "não existe o ícone"),
    ('B.surge(undefined, 1);', "peça que não existe"),
    ('B.surge(B.moeda(1, 1), undefined);', "sem tempo certo"),
    ('var x = ;', "problema"),
    ('B.som("trombone", 1);', "Não existe o som"),
    ('B.encolhe(1);', "só voz"),
    ('', "vazio"),
])
def test_ensaio_explica_o_erro(tmp_path, corpo, trecho):
    with pytest.raises(ErroBora) as e:
        _ensaio(tmp_path, corpo)
    assert trecho in str(e.value)


@precisa_node
def test_cena_com_pessoa_tem_que_encolher_e_voltar_a_tempo(tmp_path):
    with pytest.raises(ErroBora, match="encolher"):
        _ensaio(tmp_path, "B.surge(B.moeda(1, 1), 1);", video=True)
    with pytest.raises(ErroBora, match="depois do fim"):
        _ensaio(tmp_path, "B.encolhe(1); B.cresce(7.8);", video=True)
    _ensaio(tmp_path, "B.encolhe(1); B.cresce(6);", video=True)


@precisa_node
def test_todas_as_pecas_e_movimentos_do_guia_existem(tmp_path):
    guia = (cenas.RAIZ.parent / "etapas" / "05b-cenas.md").read_text(encoding="utf-8")
    lib = (cenas.RAIZ / "bora.js").read_text(encoding="utf-8")
    citados = set(re.findall(r"\bB\.([a-zA-Z]+)", guia))
    assert len(citados) > 30
    faltam = {n for n in citados if not re.search(rf"\bB\.{n}\s*=|[{{,]\s*{n}:", lib)}
    assert not faltam
    lista = re.search(r"Ícones: (.*?)\.\n", guia, re.S).group(1).replace("\n", " ")
    chamadas = "".join(f'B.icone("{n.strip()}", 9, 9, 50);' for n in lista.split(","))
    _ensaio(tmp_path, chamadas + "B.surge(B.moeda(1, 1), 1);")


@precisa_node
def test_exemplo_do_guia_passa_no_ensaio(tmp_path):
    guia = (cenas.RAIZ.parent / "etapas" / "05b-cenas.md").read_text(encoding="utf-8")
    js = re.search(r"```js\n(.*?)```", guia, re.S).group(1)
    ws = [{"p": p, "t": t, "f": t + .2} for p, t in (("ganho", 3.8), ("saldo", 5.3), ("7", 6.4), ("exatamente", 11.1))]
    c = {**BASE, "dur": 12.5, "video": True, "palavras": ws}
    (tmp_path / "cena.json").write_text(json.dumps(c), encoding="utf-8")
    (tmp_path / "cena.js").write_text(js, encoding="utf-8")
    r = cenas.ensaiar(tmp_path, c)
    assert sum(s["tipo"] == "moeda" for s in r["sons"]) == 6


@precisa_node
@pytest.mark.parametrize("nome", ["com-a-pessoa", "so-voz"])
def test_exemplos_prontos_passam_no_ensaio(tmp_path, nome):
    dados = json.loads((cenas.RAIZ / "exemplos" / f"{nome}.json").read_text(encoding="utf-8"))
    c = {**BASE, **dados}
    (tmp_path / "cena.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    shutil.copyfile(cenas.RAIZ / "exemplos" / f"{nome}.js", tmp_path / "cena.js")
    assert len(cenas.ensaiar(tmp_path, c)["sons"]) > 5


def test_tema_confere_cor_e_contraste():
    t = cenas.tema("#FFD400", "#1A237E", "#0D0D0E")
    assert (t["sobre-destaque"], t["sobre-segunda"]) == ("#000000", "#FFFFFF")
    with pytest.raises(ErroBora, match="#RRGGBB"):
        cenas.tema("vermelho", "#FFFFFF", "#000000")


def test_faixa_de_sons_poe_no_tempo(tmp_path):
    import wave
    import numpy as np
    with wave.open(str(sons.faixa([{"tipo": "impacto", "t": .5, "vol": 1}, {"tipo": "pop", "t": 9, "vol": 1}], 48000, tmp_path / "s.wav"))) as w:
        x = np.frombuffer(w.readframes(48000), dtype="<i2")
    assert x.size == 48000 and not x[:24000].any() and np.abs(x[24000:30000]).max() > 5000


def test_filtro_poe_a_cena_entre_o_zoom_e_a_legenda(tmp_path):
    from bora_lib.edl import Segmento
    from bora_lib.projeto import Fonte, Projeto
    info = {"fps_num": 60, "fps_den": 1, "w": 1920, "h": 1080, "hdr": False, "transfer": "bt709"}
    p = Projeto("x", tmp_path, "c", [Fonte("f1", "a.mp4", info)])
    try:
        segs = [Segmento("f1", 0, 600)]
    except TypeError:
        pytest.skip("formato do Segmento mudou")
    com = render.montar_filtro(p, segs, zoom="ZOOM", ass=None, saida_wh=(1920, 1080), previa=False, cenas=[(2, 60, 180), (3, 300, 420)])
    assert "[junto]ZOOM[m0]" in com and "[2:v:0]format=yuv420p,setpts=PTS-STARTPTS+1/1/TB[c0]" in com
    assert "between(n,60,179)" in com and "between(n,300,419)" in com and com.index("[m1][c1]") < com.index("[vout]")
    sem = render.montar_filtro(p, segs, zoom="ZOOM", ass=None, saida_wh=(1920, 1080), previa=False)
    assert "overlay" not in sem and "[junto]ZOOM," in sem


def test_legenda_da_voz_quebra_curto_e_pinta_so_as_fortes(tmp_path):
    ps = [{"p": p, "t": i * .3, "f": i * .3 + .25} for i, p in enumerate("Você tem vários vídeos da hora, porque é novo.".split())]
    frases = [" ".join(w["p"] for w in g) for g in cenas.frases_legenda(ps)]
    assert frases == ["Você tem vários", "vídeos da hora,", "porque é novo."]
    c = {"w": 1080, "h": 1920, "dur": 4.0, "palavras": ps, "fortes": ["novo"], "cores": cenas.tema("#E5121D", "#FFFFFF", "#0D0D0E")}
    ass = cenas.legenda_da_cena(c, tmp_path / "l.ass").read_text(encoding="utf-8")
    falas = [x for x in ass.splitlines() if x.startswith("Dialogue")]
    assert len(falas) == 3 and "0:00:00.00,0:00:00.90" in falas[0] and "\\pos(540,1498)" in falas[0]
    assert "{\\c&" in falas[2] and "}novo{" in falas[2] and "{\\c" not in falas[0] and "hora," not in falas[1]


@pytest.mark.lento
@pytest.mark.skipif(not hyperframes.localizar()["ok"], reason="sem HyperFrames")
def test_cena_so_de_voz_de_verdade(tmp_path, bora_home_tmp):
    voz = tmp_path / "voz do Zé.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=300:duration=2.5", str(voz)], check=True)
    ws = tmp_path / "p.json"
    ws.write_text(json.dumps([{"palavra": "Olá", "ini": .5, "fim": .9}]), encoding="utf-8")
    r = cenas.nova_so_voz("Teste de Voz", voz, None, "9:16", palavras=ws)
    pasta = cenas.pasta_cena(None, "Teste de Voz")
    (pasta / "cena.js").write_text('function desenhar(B, W, H) { var p = B.personagem(540, 900, 420); B.bate(B.selo("NOVO", 700, 620), B.em("ola")); B.pulo(p, 1.2); }', encoding="utf-8")
    m = cenas.montar(pasta)
    saida = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,codec_type,nb_frames", "-of", "json", m["video"]],
                                      capture_output=True, text=True).stdout)["streams"]
    v = next(s for s in saida if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920) and abs(int(v["nb_frames"]) - r["dur"] * Fraction(60)) <= 1


@precisa_node
def test_ensaio_acusa_trecho_parado(tmp_path):
    r = _ensaio(tmp_path, 'var m = B.moeda(100, 100); B.surge(m, 0.2); B.flutua(m, 0.7, 3); B.pulsa(m, B.dur - 0.5);')
    assert len(r["parados"]) == 1 and r["parados"][0][0] < 1 and "nada se mexe" in cenas.aviso_parado(r)
    assert cenas.aviso_parado({"parados": []}) == ""
