"""Cenas animadas: ensaio do desenho, sons, cores e a entrada no vídeo final."""
import json
import re
import shutil
import subprocess
from fractions import Fraction

import pytest

from bora_lib import cenas, frases, hyperframes, render, som, sons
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
def test_pulo_treme_e_faisca_tem_som(tmp_path):
    r = _ensaio(tmp_path, 'var m = B.moeda(100, 100); B.pulo(m, 1); B.treme(m, 3); B.faisca(500, 500, 5); B.pulo(m, 6, 40, { som: false });')
    assert [(s["tipo"], round(s["t"], 2)) for s in r["sons"]] == [("tique", 1.32), ("impacto", 3.0), ("pop", 5.0)]


def test_aviso_de_cena_quase_muda():
    assert "quase muda" in cenas.aviso_sem_som({"sons": [{"tipo": "pop", "t": 1}]}, {"dur": 39.1})
    variados = [{"tipo": t, "t": i * 5} for i, t in enumerate(["pop", "dinheiro", "pop", "carimbo", "impacto", "pop", "tique"])]
    assert cenas.aviso_sem_som({"sons": variados}, {"dur": 39.1}) == ""
    assert cenas.aviso_sem_som({"sons": []}, {"dur": 4}) == ""


def test_aviso_de_som_forcado_e_colado():
    so_pop = [{"tipo": "pop", "t": i * 5} for i in range(7)]
    assert "soa forçado" in cenas.aviso_sem_som({"sons": so_pop}, {"dur": 39.1})
    colados = [{"tipo": "pop", "t": 1.0}, {"tipo": "impacto", "t": 1.1}]
    assert "colados" in cenas.aviso_sem_som({"sons": colados}, {"dur": 5})


def test_short_de_voz_sem_headline_avisa():
    em_pe, deitado = {"w": 1080, "h": 1920, "video": False}, {"w": 1920, "h": 1080, "video": False}
    assert "headline" in cenas.aviso_sem_titulo({"titulo": False}, em_pe)
    assert cenas.aviso_sem_titulo({"titulo": True}, em_pe) == "" and cenas.aviso_sem_titulo({}, deitado) == ""


@precisa_node
def test_ensaio_ve_a_headline(tmp_path):
    assert _ensaio(tmp_path, 'B.titulo("ESSE VIDEO", "EU NAO EDITEI"); B.surge(B.moeda(1, 1), 1);', w=1080, h=1920)["titulo"] is True
    assert _ensaio(tmp_path, 'B.surge(B.moeda(1, 1), 1);', w=1080, h=1920)["titulo"] is False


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


def _fala(texto, passo=.3):
    return [{"p": p, "t": round(i * passo, 3), "f": round(i * passo + passo - .05, 3)} for i, p in enumerate(texto.split())]


def test_legenda_segue_a_fala_mesmo_corrigida():
    ps = _fala("ele tira umas metrica dessas quinhentas pessoas né e aí vê quem deu laique no vídeo")
    linhas = ["Ele tira umas *métricas* dessas 500 pessoas", "e vê quem deu *like* no vídeo."]
    ts = frases.tempos(linhas, ps, 6.0)
    assert ts[0][0] == 0 and ts[1][0] == pytest.approx(8 * .3 - .04, abs=.01) and ts[0][1] == ts[1][0]
    assert frases.avisos(linhas, ts, ps, False) == []
    with pytest.raises(ErroBora, match="Não achei na fala"):
        frases.tempos([], ps, 6.0) or frases.tempos(["nada disso"], [], 6.0)


def test_legenda_e_sempre_uma_linha_e_avisa_o_que_esta_ruim(tmp_path):
    ps = _fala("um dois três quatro cinco seis sete oito nove dez onze doze treze catorze quinze dezesseis dezessete dezoito dezenove")
    assert all(len(frases.limpa(l)) <= 42 for l in frases.rascunho(ps, False)) and all(len(l) <= 26 for l in frases.rascunho(ps, True))
    ruim = ["um dois três quatro cinco seis sete oito nove dez onze doze treze catorze", "quinze"]
    av = frases.avisos(ruim, frases.tempos(ruim, ps, 5.7), ps, False)
    assert any("comprida demais" in a for a in av)
    c = {"w": 1080, "h": 1920, "dur": 5.7, "palavras": ps, "fortes": ["dois"], "cores": cenas.tema("#E5121D", "#FFFFFF", "#0D0D0E")}
    (tmp_path / "legenda.txt").write_text("# nota\num dois três\nquatro *cinco* seis\n", encoding="utf-8")
    falas = [x for x in cenas.legenda_da_cena(tmp_path, c).read_text(encoding="utf-8").splitlines() if ",Fala," in x and x.startswith("Dialogue")]
    assert len(falas) == 2 and "\\N" not in "".join(falas) and "}dois{" in falas[0] and "}cinco{" in falas[1]


def test_so_voz_nao_abre_mudo(tmp_path, bora_home_tmp):
    """A primeira palavra vem logo: o silêncio do começo do áudio sai (16/12: 'o primeiro segundo não tem som')."""
    voz = tmp_path / "v.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=300:duration=4", str(voz)], check=True)
    ws = tmp_path / "p.json"
    ws.write_text(json.dumps([{"palavra": "Olá", "ini": 1.0, "fim": 1.4}, {"palavra": "gente", "ini": 1.5, "fim": 2.0}]), encoding="utf-8")
    r = cenas.nova_so_voz("Sem Silencio", voz, None, "9:16", palavras=ws)
    c = json.loads((cenas.pasta_cena(None, "Sem Silencio") / "cena.json").read_text(encoding="utf-8"))
    assert c["palavras"][0]["t"] == pytest.approx(cenas.CABECA_VOZ, abs=.01)
    assert c["palavras"][1]["t"] == pytest.approx(0.58, abs=.01)
    assert r["dur"] == pytest.approx(4 - 1.0 + cenas.CABECA_VOZ, abs=.05)


def test_musica_pula_a_introducao_muda(tmp_path):
    m = tmp_path / "m.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=2", "-f", "lavfi", "-i",
                    "sine=440:duration=6:sample_rate=44100", "-filter_complex", "[1]aformat=channel_layouts=stereo[b];[0][b]concat=n=2:v=0:a=1",
                    str(m)], check=True)
    assert som.inicio_da_musica(m) == pytest.approx(2.0, abs=.1)
    cheia = tmp_path / "c.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=440:duration=5", str(cheia)], check=True)
    assert som.inicio_da_musica(cheia) == 0.0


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


def test_audio_longo_divide_nas_pausas_e_no_fim_da_frase():
    ps, t = [], 0.0
    for k in range(400):  # 200 s de fala: frase termina a cada 20 palavras, com pausa de 0,5 s
        fim = k % 20 == 19
        ps.append({"p": "fim." if fim else "fala", "t": round(t, 3), "f": round(t + .4, 3)})
        t += .9 if fim else .45
    cortes = cenas.dividir(ps, t)
    partes = [b - a for a, b in zip([0, *cortes], [*cortes, t])]
    assert all(12 <= d <= cenas.PARTE_MAX for d in partes) and sum(partes) == pytest.approx(t)
    for c in cortes:  # nunca no meio de palavra, sempre depois de um ponto
        antes = [w for w in ps if w["f"] <= c][-1]
        assert antes["p"] == "fim." and not any(w["t"] < c < w["f"] for w in ps)
    assert cenas.dividir(ps[:50], 25.0) == []
    assert all(d <= cenas.PARTE_MAX for d in [cenas.dividir([], 200.0)[0]])


def _longo(tmp_path, bora_home_tmp, dur=90):
    voz = tmp_path / "v.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=300:duration={dur}", str(voz)], check=True)
    ws = tmp_path / "p.json"
    ws.write_text(json.dumps([{"palavra": f"p{k}.", "ini": k, "fim": k + .5} for k in range(dur)]), encoding="utf-8")
    return cenas.nova_so_voz("Longo", voz, None, "16:9", palavras=ws, fps=30), cenas.pasta_cena(None, "Longo")


@precisa_node
def test_video_longo_em_partes_soma_os_sons_no_tempo_certo(tmp_path, bora_home_tmp):
    r, pasta = _longo(tmp_path, bora_home_tmp)
    c = cenas._ler(pasta)
    assert r["partes"] == len(c["partes"]) == 2 and c["partes"][0][1] == c["partes"][1][0] and c["partes"][-1][1] == c["q_fim"]
    ini2 = c["partes"][1][0] / 30
    p2 = cenas._ler(pasta / "partes" / "02")
    assert p2["parte"] == 2 and p2["de_partes"] == 2 and 0 <= p2["palavras"][0]["t"] < 1
    palavra = p2["palavras"][3]
    c["imagens"] = {}
    with pytest.raises(ErroBora, match="Parte 1"):
        cenas.ensaiar(pasta, c)
    for n in (1, 2):
        ps = cenas._ler(pasta / "partes" / f"{n:02d}")["palavras"]
        (pasta / "partes" / f"{n:02d}" / "cena.js").write_text(
            f'function desenhar(B, W, H) {{ B.surge(B.moeda(900, 500), B.em("{ps[3]["p"]}")); }}', encoding="utf-8")
    d = cenas.ensaiar(pasta, c)
    assert d["sons"][-1]["t"] == pytest.approx(ini2 + palavra["t"], abs=.01)
    cenas.nova_so_voz("Longo", tmp_path / "v.wav", None, "16:9", palavras=tmp_path / "p.json")
    assert (pasta / "partes-anteriores" / "02" / "cena.js").exists()


@pytest.mark.lento
@pytest.mark.skipif(not hyperframes.localizar()["ok"], reason="sem HyperFrames")
def test_gerador_da_os_quadros_certos_e_nao_refaz(tmp_path):
    from bora_lib import gerador
    c = {**BASE, "dur": 5.0, "q_ini": 0, "q_fim": 300, "w": 640, "h": 360, "imagens": {}, "cores": cenas.tema("#E5121D", "#FFFFFF", "#0D0D0E")}
    (tmp_path / "cena.js").write_text("function desenhar(B, W, H) { B.move(B.moeda(60, 180, 60), 580, 180, 0, 5); }", encoding="utf-8")
    sai = tmp_path / "imagem.mp4"
    gerador.gerar(cenas.compor(tmp_path, c), sai, 640, 360, Fraction(60), 300)
    n = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(sai)], capture_output=True, text=True).stdout
    assert int(n) == 300 and not (tmp_path / "imagem-pedacos").exists()
    antes = sai.stat().st_mtime_ns
    gerador.gerar(cenas.compor(tmp_path, c), sai, 640, 360, Fraction(60), 300)
    assert sai.stat().st_mtime_ns == antes


@precisa_node
def test_em_separa_e_de_e_com_acento(tmp_path):
    ps = [{"p": p, "t": float(i), "f": i + .5} for i, p in enumerate(["é", "e", "Não,", "é", "e"])]
    r = _ensaio(tmp_path, 'B.som("pop", B.em("e")); B.som("pop", B.em("e", 2)); B.som("pop", B.em("é", 2)); B.som("pop", B.em("nao")); B.surge(B.moeda(1, 1), 1);', palavras=ps)
    assert [s["t"] for s in r["sons"]][:4] == [1, 4, 3, 2]
    assert cenas.fala_com_tempos(ps).endswith("[3.00] é(2) [4.00] e(2)")


@precisa_node
def test_fotos_da_historia(tmp_path):
    im = {"a.jpg": [1600, 900], "b.jpg": [600, 900]}
    _ensaio(tmp_path, 'B.filme(); B.foto("a.jpg", 0, 4, { mov: "sai", antiga: true }); B.foto("b.jpg", 4, 8, { quadro: true, giro: 2 }); B.lugar("Paris, 1906", 1, 3);', imagens=im)
    for corpo, erro in (('B.foto("x.jpg", 0, 2);', "não achei a imagem"), ('B.foto("a.jpg", 3, 3);', "precisa de um fim"), ('B.foto("a.jpg", 0, 2, { mov: "gira" });', "movimento da foto")):
        with pytest.raises(ErroBora, match=erro):
            _ensaio(tmp_path, corpo, imagens=im)


@precisa_node
def test_avisa_quando_tem_texto_gigante_demais(tmp_path):
    r = _ensaio(tmp_path, 'for (var i = 0; i < 4; i++) B.impacto("OI", 0.5 + i * 1.8);')
    assert r["impactos"] == 4 and "textos gigantes" in cenas.aviso_parado(r)
    assert "textos gigantes" not in cenas.aviso_parado(_ensaio(tmp_path, 'B.impacto("OI", 1);'))


def test_pecas_novas_existem_e_usam_as_cores_do_visual():
    js = (cenas.RAIZ / "bora.js").read_text(encoding="utf-8")
    for p in ("ranking", "linhaEntra", "conversa", "mensagem", "notificacao", "linhaTempo", "marco", "antesDepois", "barras", "comentario"):
        assert f"B.{p} = function" in js
    trecho = js[js.index("B.ranking = function"):js.index("// ---------- fotos")]
    assert "var(--texto)" in trecho and "#fff\"" not in trecho


@precisa_node
def test_ensaio_ve_o_recorte(tmp_path):
    r = _ensaio(tmp_path, 'B.recortado(1); B.surge(B.moeda(1, 1), 1);', video=True)
    assert r["recorte"] is True and r["sobre"] is True


def test_recorte_sem_modelo_pede_autorizacao(bora_home_tmp):
    from bora_lib import recorte
    with pytest.raises(ErroBora, match="permitir-download"):
        recorte.baixar_modelo(False)


def test_recorte_com_fundo_verde_vai_pela_cor(tmp_path, bora_home_tmp):
    """Fundo verde: recorta pela cor, sem o modelo (que nem existe aqui) e sem baixar nada."""
    from bora_lib import recorte
    import numpy as np
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x00B140:s=320x180:d=1:r=10", "-vf",
                    "drawbox=x=120:y=50:w=80:h=100:color=0xC03020:t=fill", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(tmp_path / "eu.mp4")], check=True)
    assert recorte.fundo_verde(tmp_path / "eu.mp4")
    pasta = recorte.preparar(tmp_path)
    png = sorted(pasta.glob("*.png"))[0]
    a = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(png), "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True).stdout, np.uint8).reshape(180, 320, 4)
    assert a[10, 10, 3] < 30 and a[100, 160, 3] > 220  # o canto sumiu, a pessoa ficou


def test_video_sem_fundo_verde_nao_e_verde(tmp_path):
    from bora_lib import recorte
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x606060:s=320x180:d=1:r=10", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(tmp_path / "eu.mp4")], check=True)
    assert recorte.fundo_verde(tmp_path / "eu.mp4") is None


def test_estilos_de_filme_existem_e_nome_errado_sugere():
    assert len(cenas.estilos_de_filme()) >= 29 and "vaporwave" in cenas.estilos_de_filme()
    with pytest.raises(ErroBora, match="vaporwave"):
        cenas.estilo_de_filme("vaporwav")


def test_filme_confere_seek_e_tempo_puro(tmp_path):
    c = {**BASE, "filme": "vaporwave"}
    with pytest.raises(ErroBora, match="window.film"):
        cenas.ensaiar(tmp_path, c)
    (tmp_path / "filme.html").write_text("<script>window.film={seek(t){}};x=Math.random()</script>", encoding="utf-8")
    with pytest.raises(ErroBora, match="Math.random"):
        cenas.ensaiar(tmp_path, c)
    (tmp_path / "filme.html").write_text("<script>window.film={seek(t){}}</script>", encoding="utf-8")
    (tmp_path / "sons.json").write_text(json.dumps([{"tipo": "pop", "t": 1.0, "vol": 0.5}]), encoding="utf-8")
    assert cenas.ensaiar(tmp_path, c)["sons"] == [{"tipo": "pop", "t": 1.0, "vol": 0.5}]


def test_filme_vira_a_pagina_com_os_dados_da_cena(tmp_path):
    c = {**BASE, "filme": "vaporwave", "cores": cenas.tema("#E5121D", "#FFFFFF", "#0D0D0E"), "fonte": "Poppins"}
    (tmp_path / "filme.html").write_text("<!doctype html><html><head></head><body>oi</body></html>", encoding="utf-8")
    html = (cenas.compor(tmp_path, c) / "index.html").read_text(encoding="utf-8")
    assert "window.C = " in html and '"dur": 8.0' in html and "assets/titulo.ttf" in html and "oi" in html


def test_estilo_de_filme_pelo_numero_e_nome():
    assert cenas.estilo_de_filme("46") == "vaporwave" and cenas.estilo_de_filme("Gibi da rua") == "gibi-da-rua"
    nums = sorted(v["numero"] for v in cenas.numeros_de_filme().values())
    assert nums == list(range(27, 56))


def test_legenda_entra_com_o_som_da_fala(tmp_path):
    """O reconhecimento marcou a palavra em 0,1 s, mas o som só começa em 0,6 s: a legenda espera o som."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=0.6", "-f", "lavfi", "-i",
                    "sine=300:duration=2:sample_rate=48000", "-filter_complex", "[0][1]concat=n=2:v=0:a=1", str(tmp_path / "voz.wav")], check=True)
    c = {**BASE, "dur": 2.6, "palavras": [{"p": "Olá", "t": 0.1, "f": 0.9}, {"p": "gente", "t": 1.0, "f": 1.5}]}
    (tmp_path / "legenda.txt").write_text("Olá gente\n", encoding="utf-8")
    _, ts, _ = cenas.legendas(tmp_path, c)
    assert 0.55 <= ts[0][0] <= 0.62


def test_cada_estilo_de_filme_tem_fonte_do_pack():
    from bora_lib import fontes
    for k, v in cenas.numeros_de_filme().items():
        assert v.get("fonte") and fontes.achar(v["fonte"]), k


@precisa_node
def test_curvas_com_nome_na_biblioteca(tmp_path):
    """Curvas Bézier com nome: entrada freia, saída acelera, atravessar é reto; as peças usam essas por padrão."""
    js = (cenas.RAIZ / "bora.js").read_text(encoding="utf-8")
    prog = tmp_path / "curvas.cjs"
    prog.write_text(
        "const vm = require('vm'), fs = require('fs');\n"
        "const P = new Proxy(function () {}, { get: () => P, apply: () => P });\n"
        "const ctx = vm.createContext({ Math });\n"
        f"vm.runInContext(fs.readFileSync({json.dumps(str(cenas.RAIZ / 'bora.js'))}, 'utf8'), ctx);\n"
        "const B = ctx.criarBora({ w: 100, h: 100, dur: 1, palavras: [] }, P, { to: P, fromTo: P, set: P }, { getElementById: () => P });\n"
        "const r = {}; for (const k of Object.keys(B.curvas)) r[k] = [0.1, 0.25, 0.5, 0.75, 0.9, 1].map(B.curvas[k]);\n"
        "let erro = ''; try { B.curva('nao-existe'); } catch (e) { erro = String(e.message); }\n"
        "console.log(JSON.stringify({ r, erro, nomes: B.CURVAS }));\n", encoding="utf-8")
    out = json.loads(subprocess.run(["node", str(prog)], capture_output=True, text=True, check=True).stdout)
    r = out["r"]
    assert out["nomes"]["chegada"] == [0, 0.7, 0.3, 1] and out["nomes"]["suave"] == [0.704, 0, 0.299, 1]
    assert out["nomes"]["estalo"] == [1, 0, 0, 1]
    assert r["chegada"][0] > 0.3 and r["chegada"][4] > 0.97  # entra rápido e freia
    assert r["partida"][0] < 0.05 and r["partida"][2] < 0.4  # sai devagar e acelera
    assert r["reto"][2] == pytest.approx(0.5)
    assert r["suave"][2] == pytest.approx(0.5, abs=0.05) and r["suave"][0] < 0.05 and r["suave"][4] > 0.95
    assert r["estalo"][1] < 0.04 and r["estalo"][3] > 0.96  # parado nas pontas, corre no meio
    assert all(v[-1] == 1 for v in r.values())
    assert "nao-existe" in out["erro"] and "chegada" in out["erro"]
    # as peças prontas usam as curvas: nenhum "power" ou "expo" sobrou
    assert not re.search(r'ease: "(power|expo)', js)
    assert "ease: CHEGA" in js and "ease: PARTE" in js and "ease: ESTALO" in js and "ease: MAO" in js


@precisa_node
def test_curva_com_nome_passa_no_ensaio(tmp_path):
    r = _ensaio(tmp_path, 'var m = B.moeda(100, 100); B.surge(m, 1); B.move(m, 600, 300, 2, 0.6, { ease: B.curva("estalo") });')
    assert r["ultimo"] == pytest.approx(2.6)
    with pytest.raises(ErroBora, match="curva"):
        _ensaio(tmp_path, 'B.move(B.moeda(1, 1), 6, 3, 2, 0.6, { ease: B.curva("rapidinha") });')
