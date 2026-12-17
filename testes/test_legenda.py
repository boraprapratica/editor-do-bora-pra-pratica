import json
import subprocess

from bora_lib import legenda, midia
from bora_lib.caminhos import escapar_caminho_filtro
from bora_lib.estilo import carregar_preset


def P(txt, ini, fim):
    return {"fonte": "A", "palavra": txt, "ini": ini, "fim": fim, "prob": 0.9}


def test_cor_ass():
    assert legenda.cor_ass("#FFD400") == "&H0000D4FF"
    assert legenda.cor_ass("#ffffff") == "&H00FFFFFF"


def test_grupos_quebra_na_pausa():
    ps = [P("um", 0, .2), P("dois", .25, .5), P("tres", 1.5, 1.8), P("quatro", 1.85, 2.0)]
    g = legenda.grupos(ps, 3)
    assert [[w["palavra"] for w in x] for x in g] == [["um", "dois"], ["tres", "quatro"]]


def test_grupos_quebra_na_pontuacao_e_limite():
    ps = [P("Oi.", 0, .2), P("tudo", .25, .5), P("bem", .55, .8), P("hoje", .85, 1.0)]
    g = legenda.grupos(ps, 2)
    assert [[w["palavra"] for w in x] for x in g] == [["Oi."], ["tudo", "bem"], ["hoje"]]


def test_grupos_ignora_pontuacao_solta():
    ps = [P("oi", 0, .2), P("...", .2, .25), P("tudo", .3, .5)]
    g = legenda.grupos(ps, 3)
    assert [[w["palavra"] for w in x] for x in g] == [["oi", "tudo"]]


def _estilo(**kw):
    e = carregar_preset("bora")
    import dataclasses
    return dataclasses.replace(e, legenda=dataclasses.replace(e.legenda, **kw))


def test_ass_utf8_acentos(tmp_path):
    saida = legenda.gerar_ass([P("ação", 1.2, 1.6)], _estilo(maiusculas=False), 1920, 1080, tmp_path / "l.ass")
    b = saida.read_bytes()
    assert "ação".encode("utf-8") in b
    assert "Dialogue: 0,0:00:01.20," in b.decode("utf-8")
    assert "PlayResX: 1920" in b.decode("utf-8")


def test_destaque_palavra_ativa(tmp_path):
    ps = [P("vamos", 0, .3), P("lá", .35, .7)]
    saida = legenda.gerar_ass(ps, _estilo(palavras_por_vez=2), 1920, 1080, tmp_path / "l.ass")
    linhas = [l for l in saida.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue:")]
    assert len(linhas) == 2
    for l in linhas:
        assert l.count("\\c&H0000D4FF") == 1
    assert "VAMOS" in linhas[0] and "LÁ" in linhas[0]
    # sem piscar: a 1ª linha vai até o início da 2ª palavra
    assert linhas[0].split(",")[2] == "0:00:00.35"


def test_sem_injecao_de_tags(tmp_path):
    saida = legenda.gerar_ass([P("{\\fs200}oi", 0, .3)], _estilo(), 1920, 1080, tmp_path / "l.ass")
    texto = saida.read_text(encoding="utf-8")
    assert "\\fs200" not in texto


def test_estilos_caixa_meio_tela(tmp_path):
    e = _estilo(borda="caixa", posicao="meio")
    t = legenda.gerar_ass([P("a", 0, .3)], e, 1920, 1080, tmp_path / "l.ass").read_text(encoding="utf-8")
    estilo = [l for l in t.splitlines() if l.startswith("Style:")][0].split(",")
    assert estilo[15] == "3" and estilo[3 + 0] and "&H80000000" in estilo[6]
    assert estilo[18] == "5"
    e2 = _estilo()
    import dataclasses
    e2 = dataclasses.replace(e2, formato="tela")
    t2 = legenda.gerar_ass([P("a", 0, .3)], e2, 1920, 1080, tmp_path / "m.ass").read_text(encoding="utf-8")
    est2 = [l for l in t2.splitlines() if l.startswith("Style:")][0].split(",")
    assert est2[15] == "1" and est2[16] == "5" and est2[17] == "0" and est2[18] == "2" and est2[21] == "65"


def test_lista_vazia_gera_ass_valido(tmp_path):
    t = legenda.gerar_ass([], _estilo(), 1280, 720, tmp_path / "l.ass").read_text(encoding="utf-8")
    assert "[Events]" in t and "Dialogue:" not in t


def test_tamanho_saida():
    assert midia.tamanho_saida({"w": 1280, "h": 720}) == (1280, 720)
    assert midia.tamanho_saida({"w": 3840, "h": 2160}) == (1920, 1080)
    assert midia.tamanho_saida({"w": 2560, "h": 1080}) == (1920, 810)
    assert midia.tamanho_saida({"w": 2160, "h": 3840}) == (1080, 1920)


def _vf_legenda(ass, pasta_fontes) -> str:
    """subtitles= como na montagem: fontsdir só com a fonte do estilo (preparar_fontes), nunca a pasta inteira de
    fontes do Windows (que faz o libass carregar centenas de arquivos)."""
    from bora_lib import render
    fontes = render.preparar_fontes(ass, pasta_fontes)
    vf = f"subtitles={escapar_caminho_filtro(ass)}"
    return vf + (f":fontsdir={escapar_caminho_filtro(fontes)}" if fontes else "")


def test_render_real_com_caminho_acentuado(tmp_path):
    pasta = tmp_path / "pasta com Zé"
    pasta.mkdir()
    ass = legenda.gerar_ass([P("ação", 0.2, 0.8), P("agora", 0.9, 1.5)], _estilo(), 1280, 720, pasta / "legenda.ass")
    vf = _vf_legenda(ass, pasta / "fontes")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=1280x720:r=30:d=2",
                        "-vf", vf, str(pasta / "o.mp4")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert (pasta / "o.mp4").stat().st_size > 0


def test_cli_legendar(bora_home_tmp, tmp_path):
    from conftest import gerar_clipe
    import bora
    from bora_lib import estilo, projeto
    clipe = tmp_path / "c.mp4"
    gerar_clipe(clipe, dur=2)
    estilo.salvar("canal", carregar_preset("bora"))
    p = projeto.criar("meu", "canal", [clipe])
    p.caminho("trabalho").mkdir(exist_ok=True)
    p.caminho("trabalho/palavras-saida.json").write_text(
        json.dumps([P("oi", 0.1, 0.4), P("tudo", 0.5, 0.9)], ensure_ascii=False), encoding="utf-8")
    assert bora.main(["legendar", "--projeto", "meu"]) == 0
    t = p.caminho("trabalho/legenda.ass").read_text(encoding="utf-8")
    assert "PlayResX: 1280" in t and t.count("Dialogue:") == 2


def test_caixa_semitransparente_com_folga(tmp_path):
    import numpy as np
    e = carregar_preset("limpo")  # borda "caixa"
    ass = legenda.gerar_ass([P("MMMM", 0, 1)], e, 1280, 720, tmp_path / "l.ass")
    vf = _vf_legenda(ass, tmp_path / "fontes")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=white:s=1280x720:r=30:d=1",
                        "-vf", vf, "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True)
    assert r.returncode == 0, r.stderr
    a = np.frombuffer(r.stdout, np.uint8).reshape(720, 1280)
    ys, xs = np.where(a < 250)
    assert ys.size, "a caixa não apareceu"
    # canto da caixa (longe das letras): escurece o fundo branco, mas não é preto puro
    canto = int(a[ys.min() + 2, xs.min() + 2])
    assert 60 < canto < 200, canto
    # a caixa tem folga em volta das letras: sem folga ela tinha só ~22 px de altura (altura da letra M)
    assert ys.max() - ys.min() > 40


def test_falas_sobrepostas_nao_se_sobrepoem(tmp_path):
    ps = [P("um", 0, 1.0), P("dois", 0.5, 1.2)]
    t = legenda.gerar_ass(ps, _estilo(palavras_por_vez=1), 1920, 1080, tmp_path / "l.ass").read_text(encoding="utf-8")
    d = [l.split(",") for l in t.splitlines() if l.startswith("Dialogue:")]
    assert len(d) == 2
    assert d[0][2] == d[1][1] == "0:00:00.50"


def test_legenda_longa_sem_busca_quadratica(tmp_path):
    # R20.1: cada grupo procurava a própria última palavra varrendo a lista inteira (tempo cresce com o quadrado)
    import time
    ps = [P(f"p{k}", k * 0.3, k * 0.3 + 0.25) for k in range(20000)]
    t0 = time.perf_counter()
    t = legenda.gerar_ass(ps, _estilo(palavras_por_vez=2), 1920, 1080, tmp_path / "l.ass").read_text(encoding="utf-8")
    assert time.perf_counter() - t0 < 2.0
    assert t.count("Dialogue:") == 20000


def test_legendar_recusa_cor_fora_do_formato(bora_home_tmp, tmp_path, capsys):
    # R20.11: estilo.json mexido à mão com cor errada gerava uma legenda com cor de lixo, calado
    import dataclasses

    from conftest import gerar_clipe
    import bora
    from bora_lib import estilo, projeto
    e = carregar_preset("bora")
    estilo.salvar("canal", dataclasses.replace(e, legenda=dataclasses.replace(e.legenda, cor_destaque="#12")))
    p = projeto.criar("cor", "canal", [gerar_clipe(tmp_path / "c.mp4", dur=1)])
    p.caminho("trabalho/palavras-saida.json").write_text(json.dumps([P("oi", 0.1, 0.4)]), encoding="utf-8")
    assert bora.main(["legendar", "--projeto", "cor"]) == 2
    assert "#RRGGBB" in capsys.readouterr().out
    assert not p.caminho("trabalho/legenda.ass").exists()


def _estilo_linha(t):
    return [l for l in t.splitlines() if l.startswith("Style:")][0].split(",")


def test_legenda_do_video_gravado_maior(tmp_path):
    # o dono achou a legenda pequena (16/12): 20% maior que o tamanho do estilo
    t = legenda.gerar_ass([P("a", 0, .3)], _estilo(), 1920, 1080, tmp_path / "l.ass").read_text(encoding="utf-8")
    assert int(_estilo_linha(t)[2]) == round(carregar_preset("bora").legenda.tamanho * 1.2)


def test_linha_comprida_diminui_e_nao_encosta_na_borda(tmp_path):
    ps = [P("inconstitucionalissimamente", 0, .5), P("extraordinariamente", .5, 1.0)]
    t = legenda.gerar_ass(ps, _estilo(palavras_por_vez=2), 1920, 1080, tmp_path / "l.ass").read_text(encoding="utf-8")
    tam = int(_estilo_linha(t)[2])
    d = [l for l in t.splitlines() if l.startswith("Dialogue:")]
    menor = [int(x) for x in __import__("re").findall(r"\\fs(\d+)", d[0])]
    assert menor and menor[0] < tam
    texto = "INCONSTITUCIONALISSIMAMENTE EXTRAORDINARIAMENTE"
    assert len(texto) * menor[0] * legenda.LETRA[0] <= 1920 * (1 - 2 * legenda.MARGEM_LADO)
    curta = legenda.gerar_ass([P("oi", 0, .3)], _estilo(), 1920, 1080, tmp_path / "m.ass").read_text(encoding="utf-8")
    assert "\\fs" not in curta  # a que cabe fica no tamanho do estilo


def test_short_em_pe_fica_na_area_segura(tmp_path):
    t = legenda.gerar_ass([P("a", 0, .3)], _estilo(), 1080, 1920, tmp_path / "l.ass").read_text(encoding="utf-8")
    e = _estilo_linha(t)
    assert int(e[21]) >= 0.2 * 1920  # acima do título e do nome do canal que o YouTube põe embaixo
    assert int(e[20]) >= 0.12 * 1080  # longe dos botões da direita


def test_legenda_entra_com_o_som(tmp_path):
    # voz: silêncio até 1,0 s, fala de 1,0 a 2,0 s; o reconhecimento marcou a palavra em 0,7 s
    import numpy as np
    import wave
    sr = 16000
    a = np.zeros(int(2.5 * sr), np.float32)
    tt = np.arange(int(1.0 * sr)) / sr
    a[sr:2 * sr] = 0.5 * np.sin(2 * np.pi * 220 * tt)
    voz = tmp_path / "voz.wav"
    with wave.open(str(voz), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes((a * 32767).astype("<i2").tobytes())
    t = legenda.gerar_ass([P("agora", 0.7, 1.6)], _estilo(), 1920, 1080, tmp_path / "l.ass", voz).read_text(encoding="utf-8")
    ini = [l for l in t.splitlines() if l.startswith("Dialogue:")][0].split(",")[1]
    assert ini in ("0:00:00.98", "0:00:00.99", "0:00:01.00")
    sem = legenda.gerar_ass([P("agora", 0.7, 1.6)], _estilo(), 1920, 1080, tmp_path / "m.ass").read_text(encoding="utf-8")
    assert "Dialogue: 0,0:00:00.70," in sem
