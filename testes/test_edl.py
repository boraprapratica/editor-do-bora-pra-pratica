import json
import wave
from pathlib import Path

import numpy as np
import pytest

from bora_lib import edl
from bora_lib.caminhos import ErroBora
from bora_lib.edl import MapaTempo, Segmento, construir, cortar_audio, retemporizar
from bora_lib.midia import Info


def info(fps_num=60, fps_den=1, dur=10.0):
    return Info(arquivo="x.mp4", dur=dur, w=1280, h=720, fps_num=fps_num, fps_den=fps_den, vfr=False, hdr=False,
                transfer="", faixas_audio=1, sr=48000)


def palavra(ini, fim, texto="oi", fonte="f1"):
    return {"fonte": fonte, "palavra": texto, "ini": ini, "fim": fim, "prob": 0.9}


def test_quadros_inteiros():
    segs = construir({"f1": info()}, [("f1", 1.005, 2.0)], [])
    assert segs == [Segmento("f1", 0, 61), Segmento("f1", 120, 600)]


def test_corte_nunca_invade_palavra_mantida():
    # a palavra mantida começa em 5,0; o corte entraria 0,03 s nela
    segs = construir({"f1": info()}, [("f1", 4.0, 5.03)], [palavra(5.0, 5.5)])
    assert [s.q_ini for s in segs] == [0, 297]
    assert segs[0].q_fim == 240  # 4,0 s
    assert segs[1].q_ini / 60 <= 5.0 - 0.04 + 1e-9
    # nenhum quadro de [ini-folga, fim+folga] some
    mantidos = set()
    for s in segs:
        mantidos.update(range(s.q_ini, s.q_fim))
    assert all(q in mantidos for q in range(298, 332))


def test_remocao_curta_e_pedaco_curto():
    # remoção de 1 quadro some; pedaço mantido de 2 quadros entre duas remoções é absorvido
    assert construir({"f1": info()}, [("f1", 1.0, 1.0 + 1 / 60)], []) == [Segmento("f1", 0, 600)]
    segs = construir({"f1": info()}, [("f1", 1.0, 2.0), ("f1", 2.0 + 2 / 60, 3.0)], [])
    assert segs == [Segmento("f1", 0, 60), Segmento("f1", 180, 600)]


def test_remocoes_sobrepostas_juntam():
    segs = construir({"f1": info()}, [("f1", 1.0, 2.0), ("f1", 1.5, 3.0)], [])
    assert segs == [Segmento("f1", 0, 60), Segmento("f1", 180, 600)]


def test_mapa_tempo():
    segs = [Segmento("f1", 0, 60), Segmento("f1", 120, 600)]
    m = MapaTempo(segs, {"f1": info()})
    assert m.para_saida("f1", 0.5) == pytest.approx(0.5)
    assert m.para_saida("f1", 1.5) is None
    assert m.para_saida("f1", 2.0) == pytest.approx(1.0)
    assert m.para_saida("f1", 3.0) == pytest.approx(2.0)
    assert m.juncoes() == [pytest.approx(1.0)]
    assert m.duracao() == pytest.approx(9.0)
    assert m.para_saida("f9", 1.0) is None


def test_mapa_para_fonte():
    # a thumb tira o quadro da fonte: o tempo do vídeo cortado volta para (arquivo, quadro do arquivo original)
    segs = [Segmento("f1", 0, 60), Segmento("f1", 120, 600), Segmento("f2", 30, 90)]
    m = MapaTempo(segs, {"f1": info(), "f2": info(30, 1)})
    assert m.para_fonte(0.5) == ("f1", 30)
    assert m.para_fonte(1.0) == ("f1", 120)
    assert m.para_fonte(2.5) == ("f1", 210)
    assert m.para_fonte(9.0) == ("f2", 30)
    assert m.para_fonte(10.0) == ("f2", 60)
    assert m.para_fonte(99.0) == ("f2", 89)  # depois do fim: o último quadro
    assert m.para_fonte(-1.0) == ("f1", 0)


def test_retemporizar():
    m = MapaTempo([Segmento("f1", 0, 60), Segmento("f1", 120, 600)], {"f1": info()})
    ws = [palavra(0.2, 0.5, "a"), palavra(1.2, 1.4, "b"), palavra(2.5, 2.9, "c")]
    out = retemporizar(ws, m)
    assert [w["palavra"] for w in out] == ["a", "c"]
    assert out[1]["ini"] == pytest.approx(1.5) and out[1]["fim"] == pytest.approx(1.9)


def _gravar_wav(caminho: Path, segundos: float, sr=48000):
    n = int(segundos * sr)
    t = np.arange(n) / sr
    dados = (np.sin(2 * np.pi * 440 * t) * 8000).astype("<i2")
    est = np.repeat(dados[:, None], 2, axis=1)
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(est.tobytes())


def _amostras(caminho):
    with wave.open(str(caminho), "rb") as w:
        return w.getnframes()


def test_sincronia_apos_20_cortes(tmp_path):
    fonte = info(60000, 1001, dur=60.0)
    wav = tmp_path / "a.wav"
    _gravar_wav(wav, 60.0)
    rem = [("f1", 2.0 * k + 0.37, 2.0 * k + 0.37 + 0.613) for k in range(1, 21)]
    segs = construir({"f1": fonte}, rem, [])
    total_q = sum(s.q_fim - s.q_ini for s in segs)
    saida = cortar_audio(segs, {"f1": wav}, {"f1": fonte}, tmp_path / "voz.wav")
    esperado = round(total_q * 1001 * 48000 / 60000)
    assert abs(_amostras(saida) - esperado) < 48000 * 1001 / 60000
    assert abs(_amostras(saida) - esperado) <= 21


def test_cortar_audio_streaming_nao_carrega_tudo(tmp_path, monkeypatch):
    wav = tmp_path / "longo.wav"
    _gravar_wav(wav, 60.0)
    original = wave.Wave_read.readframes
    pedidos = []

    def vigia(self, n):
        pedidos.append(n)
        if n > 15 * 48000:
            raise AssertionError("leu mais de 15 s de uma vez")
        return original(self, n)

    monkeypatch.setattr(wave.Wave_read, "readframes", vigia)
    fonte = info(60, 1, dur=60.0)
    segs = construir({"f1": fonte}, [("f1", 20.0, 21.0)], [])
    saida = cortar_audio(segs, {"f1": wav}, {"f1": fonte}, tmp_path / "voz.wav")
    assert _amostras(saida) == 59 * 48000
    assert len(pedidos) >= 6


def test_fade_nas_pontas(tmp_path):
    wav = tmp_path / "a.wav"
    _gravar_wav(wav, 4.0)
    fonte = info(60, 1, dur=4.0)
    segs = [Segmento("f1", 0, 60), Segmento("f1", 120, 180)]
    saida = cortar_audio(segs, {"f1": wav}, {"f1": fonte}, tmp_path / "v.wav", fade_ms=12.0)
    with wave.open(str(saida), "rb") as w:
        d = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2)
    assert abs(int(d[47999, 0])) < 200 and abs(int(d[48000, 0])) < 200  # junção
    assert np.abs(d[2000:4000]).max() > 5000


def test_wav_faltando(tmp_path):
    with pytest.raises(ErroBora):
        cortar_audio([Segmento("f1", 0, 60)], {}, {"f1": info()}, tmp_path / "v.wav")


def _projeto_cli(bora_home_tmp, aprovar=True):
    from bora_lib.caminhos import pasta_projeto
    from bora_lib.projeto import Fonte, Projeto
    import dataclasses
    p = Projeto(nome="Cortar Zé", pasta=pasta_projeto("Cortar Zé"), canal="sem-estilo",
                fontes=[Fonte(id="f1", arquivo="C:/x/a.mp4", info=dataclasses.asdict(info(dur=20.0)))])
    for sub in ("trabalho", "revisao"):
        (p.pasta / sub).mkdir(parents=True)
    p.salvar()
    _gravar_wav(p.pasta / "trabalho" / "audio-f1.wav", 20.0)
    palavras = [palavra(1.0, 1.5, "oi"), palavra(1.6, 2.0, "gente"), palavra(10.0, 10.5, "tchau")]
    (p.pasta / "trabalho" / "palavras.json").write_text(json.dumps(palavras), encoding="utf-8")
    if aprovar:
        corte = {"id": "c001", "tipo": "gaguejo", "fonte": "f1", "ini": 1.55, "fim": 2.0, "texto": "gente",
                 "motivo": "x", "padrao": "cortar"}
        (p.pasta / "revisao" / "cortes-aprovados.json").write_text(
            json.dumps({"resposta": "pode tudo", "ids": ["c001"], "cortes": [corte]}), encoding="utf-8")
    return p


def test_cli_cortar(bora_home_tmp, capsys):
    import bora
    p = _projeto_cli(bora_home_tmp)
    assert bora.main(["cortar", "--projeto", "Cortar Zé"]) == 0
    assert "de 0:20 para" in capsys.readouterr().out
    pal = json.loads((p.pasta / "trabalho" / "palavras-saida.json").read_text(encoding="utf-8"))
    assert [w["palavra"] for w in pal] == ["oi", "tchau"]
    assert (p.pasta / "trabalho" / "voz.wav").exists() and (p.pasta / "trabalho" / "edl.json").exists()
    assert json.loads((p.pasta / "trabalho" / "edl.json").read_text(encoding="utf-8"))["versao"] == 1


def test_cli_cortar_sem_aprovacao(bora_home_tmp, capsys):
    import bora
    _projeto_cli(bora_home_tmp, aprovar=False)
    assert bora.main(["cortar", "--projeto", "Cortar Zé"]) == 2
    assert "aprov" in capsys.readouterr().out


def test_cli_cortar_regra_de_metade_e_corte_reduzido(bora_home_tmp, capsys):
    import bora
    p = _projeto_cli(bora_home_tmp)
    palavras = [palavra(1.0, 1.5, "oi"), palavra(1.6, 2.0, "gente"), palavra(2.1, 2.5, "bem"),
                palavra(2.55, 2.95, "tchau")]
    (p.pasta / "trabalho" / "palavras.json").write_text(json.dumps(palavras), encoding="utf-8")
    base = {"tipo": "gaguejo", "fonte": "f1", "texto": "x", "motivo": "x", "padrao": "cortar"}
    cortes = [{**base, "id": "c001", "ini": 1.55, "fim": 1.85},   # 62% de "gente": a palavra sai
              {**base, "id": "c002", "ini": 2.40, "fim": 2.60}]   # 25% de "bem" e 10% de "tchau": ficam, o corte encolhe
    (p.pasta / "revisao" / "cortes-aprovados.json").write_text(
        json.dumps({"resposta": "pode tudo", "ids": ["c001", "c002"], "cortes": cortes}), encoding="utf-8")
    assert bora.main(["--json", "cortar", "--projeto", "Cortar Zé"]) == 0
    cap = capsys.readouterr()
    r = json.loads(cap.out)
    assert r["cortes_reduzidos"] == ["c002"]
    assert "c002" in cap.err and "c001" not in cap.err
    pal = json.loads((p.pasta / "trabalho" / "palavras-saida.json").read_text(encoding="utf-8"))
    assert [w["palavra"] for w in pal] == ["oi", "bem", "tchau"]
    edl_json = json.loads((p.pasta / "trabalho" / "edl.json").read_text(encoding="utf-8"))
    assert edl_json["cortes_reduzidos"] == ["c002"]


def test_cli_cortar_pausa_respeita_o_som_da_fala(bora_home_tmp, capsys):
    # caso real (teste de ponta a ponta): o vão entre duas palavras "parecia" pausa pelo Whisper, mas tinha som.
    # O cortar mede o som em trabalho/fala-f1.wav e não corta pausa em cima dele.
    import bora
    p = _projeto_cli(bora_home_tmp)
    sr = 16000
    t = np.arange(int(20.0 * sr)) / sr
    x = np.where((t >= 0.5) & (t < 12.0), 0.3 * np.sin(2 * np.pi * 220 * t), 0.0) + 0.001 * np.sin(2 * np.pi * 50 * t)
    with wave.open(str(p.pasta / "trabalho" / "fala-f1.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    assert bora.main(["cortar", "--projeto", "Cortar Zé"]) == 0
    segs = json.loads((p.pasta / "trabalho" / "edl.json").read_text(encoding="utf-8"))["segmentos"]
    mantidos = set()
    for s in segs:
        mantidos.update(range(s["q_ini"], s["q_fim"]))
    # 0,5–1,55 s e 2,4–12,0 s (o c001 aprovado tira 1,55–2,0; o som colado logo depois da palavra que sai, até
    # 0,35 s, conta como dela: o Whisper erra o fim da palavra)
    com_som = set(range(30, 93)) | set(range(144, 720))
    assert com_som <= mantidos
    assert 0 not in mantidos and 19 * 60 not in mantidos  # o silêncio do começo e do fim continua saindo


def test_retemporizar_rapido():
    import time
    segs = [Segmento("f1", 3 * k, 3 * k + 2) for k in range(400)]  # nunca absorve: usado direto no mapa
    m = MapaTempo(segs, {"f1": info(dur=40.0)})
    ws = [palavra(k * 0.002, k * 0.002 + 0.0005) for k in range(6000)]
    t0 = time.perf_counter()
    out = retemporizar(ws, m)
    assert time.perf_counter() - t0 < 2.0
    assert 0 < len(out) < 6000


def test_varias_fontes(tmp_path):
    f1, f2 = info(60, 1, dur=4.0), info(30000, 1001, dur=4.0)
    fontes = {"f1": f1, "f2": f2}
    segs = construir(fontes, [("f1", 1.0, 2.0), ("f2", 0.5, 1.5)], [])
    assert [s.fonte for s in segs] == ["f1", "f1", "f2", "f2"]
    m = MapaTempo(segs, fontes)
    assert m.para_saida("f1", 3.0) == pytest.approx(2.0)
    assert m.para_saida("f2", 0.0) == pytest.approx(3.0)
    assert m.para_saida("f2", 0.6) is None
    dur_f2 = (sum(s.q_fim - s.q_ini for s in segs if s.fonte == "f2")) * 1001 / 30000
    assert m.duracao() == pytest.approx(3.0 + dur_f2)
    assert len(m.juncoes()) == 3
    a1, a2 = tmp_path / "a1.wav", tmp_path / "a2.wav"
    _gravar_wav(a1, 4.0); _gravar_wav(a2, 4.0)
    saida = cortar_audio(segs, {"f1": a1, "f2": a2}, fontes, tmp_path / "v.wav")
    assert abs(_amostras(saida) - round(m.duracao() * 48000)) <= 1


def test_audio_com_comprimento_exato(tmp_path):
    fonte = info(60000, 1001, dur=60.0)
    wav = tmp_path / "a.wav"
    _gravar_wav(wav, 60.0)
    rem = [("f1", 2.0 * k + 0.37, 2.0 * k + 0.37 + 0.613) for k in range(1, 21)]
    segs = construir({"f1": fonte}, rem, [])
    q = sum(s.q_fim - s.q_ini for s in segs)
    saida = cortar_audio(segs, {"f1": wav}, {"f1": fonte}, tmp_path / "v.wav")
    assert _amostras(saida) == round(q * 1001 * 48000 / 60000)


def test_pedaco_curto_com_palavra_nao_e_absorvido():
    # pedaço de 2 quadros entre duas remoções, com palavra que fica dentro
    segs = construir({"f1": info()}, [("f1", 1.0, 2.0), ("f1", 2.0 + 2 / 60, 3.0)], [palavra(2.0, 2.0 + 1 / 60)])
    assert any(s.q_ini <= 120 and s.q_fim >= 122 for s in segs)


def _planos_feitos(p) -> None:
    """Como se legendar, zoom, som, prévia e finalizar já tivessem rodado com o corte anterior."""
    for rel in ("trabalho/legenda.ass", "trabalho/zoom.json", "trabalho/mix.wav", "revisao/previa.mp4",
                "revisao/relatorio.md"):
        p.caminho(rel).write_bytes(b"velho")
    for etapa in ("legenda", "zoom", "som", "previa", "final"):
        p.etapas[etapa] = "feito"
    p.salvar()


def test_cortar_de_novo_apaga_os_planos_do_corte_anterior(bora_home_tmp):
    # I3: depois de aprovar + cortar de novo, o render usava a legenda, o zoom e o som do corte anterior
    import bora
    from bora_lib import projeto
    p = _projeto_cli(bora_home_tmp)
    _planos_feitos(p)
    assert bora.main(["cortar", "--projeto", "Cortar Zé"]) == 0
    # o relatório da revisão também era do vídeo anterior (o status mandaria pular o 'revisar')
    for rel in ("trabalho/legenda.ass", "trabalho/zoom.json", "trabalho/mix.wav", "revisao/previa.mp4",
                "revisao/relatorio.md"):
        assert not p.caminho(rel).exists(), rel
    etapas = projeto.carregar(p.pasta).etapas
    assert etapas.get("cortes_aplicados") == "feito"
    assert not {"legenda", "zoom", "som", "previa", "final"} & set(etapas)


def _fala_wav(caminho, dur, sons, sr=16000):
    t = np.arange(int(dur * sr)) / sr
    x = 0.001 * np.sin(2 * np.pi * 50 * t)
    for a, b in sons:
        x = np.where((t >= a) & (t < b), 0.3 * np.sin(2 * np.pi * 220 * t), x)
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def test_corte_aprovado_termina_no_silencio_de_verdade(bora_home_tmp):
    # R20.18: a borda do corte de gaguejo/repetição/muleta vinha só do tempo do Whisper. Com o "no" que fica
    # começando 0,15 s antes do que o Whisper disse, o corte comia o começo dele (como no corte de pausa, já corrigido).
    import bora
    p = _projeto_cli(bora_home_tmp)
    palavras = [palavra(0.5, 0.9, "eu"), palavra(1.0, 1.4, "fui"), palavra(1.5, 1.7, "no"),
                palavra(2.0, 2.2, "no"), palavra(2.3, 2.9, "mercado")]
    (p.pasta / "trabalho" / "palavras.json").write_text(json.dumps(palavras), encoding="utf-8")
    corte = {"id": "c001", "tipo": "gaguejo", "fonte": "f1", "ini": 1.45, "fim": 1.95, "texto": "no",
             "motivo": "x", "padrao": "cortar"}
    (p.pasta / "revisao" / "cortes-aprovados.json").write_text(
        json.dumps({"resposta": "pode tudo", "ids": ["c001"], "cortes": [corte]}), encoding="utf-8")
    sons = [(0.5, 0.9), (1.0, 1.4), (1.5, 1.7), (1.85, 2.2), (2.3, 2.9)]  # o "no" que fica começa em 1,85
    _fala_wav(p.pasta / "trabalho" / "fala-f1.wav", 20.0, sons)
    assert bora.main(["cortar", "--projeto", "Cortar Zé"]) == 0
    segs = json.loads((p.pasta / "trabalho" / "edl.json").read_text(encoding="utf-8"))["segmentos"]
    mantidos = set()
    for s in segs:
        mantidos.update(range(s["q_ini"], s["q_fim"]))
    for a, b in [(0.5, 0.9), (1.0, 1.4), (1.85, 2.2), (2.3, 2.9)]:  # todo o som das palavras que ficam
        assert set(range(round(a * 60), round(b * 60))) <= mantidos, (a, b)
    assert not set(range(91, 102)) & mantidos  # o "no" repetido sai


def test_borda_no_silencio_sem_entrar_na_palavra_que_fica():
    from bora_lib import cortes
    # "fui" (fica) termina de verdade em 1,55, não em 1,4 como o Whisper disse; "no" (sai) de 1,7 a 1,9
    passo = cortes.PASSO_ENERGIA_S
    db = [-80.0] * 300
    for a, b in [(1.0, 1.55), (1.7, 1.9), (2.3, 2.6)]:
        for i in range(round(a / passo), round(b / passo)):
            db[i] = -10.0
    en = cortes.Energia(db=db, limiar=-40.0)
    ws = [palavra(1.0, 1.4, "fui"), palavra(1.7, 1.9, "no"), palavra(2.3, 2.6, "mercado")]
    c = {"fonte": "f1", "ini": 1.5, "fim": 2.25}  # muleta "no": metade do vão antes e depois (pelo Whisper)
    ini, fim = cortes.bordas_no_silencio(c, ws, en)
    assert 1.55 < ini < 1.7  # andou para o silêncio de verdade, depois do fim real do "fui"
    assert fim == pytest.approx(2.25)  # já estava no silêncio, longe do "mercado": fica
    assert cortes.bordas_no_silencio(c, ws, None) == (1.5, 2.25)  # sem a energia da fala: só as palavras


def test_cortar_confere_o_corte_e_avisa_sem_o_modelo(bora_home_tmp, capsys):
    # depois de cortar, a conferência roda sempre: números no resultado e, sem o modelo de transcrição no
    # computador, o aviso de que as emendas dos cortes aprovados não foram ouvidas de novo
    import bora
    p = _projeto_cli(bora_home_tmp)
    _fala_wav(p.pasta / "trabalho" / "fala-f1.wav", 20.0, [(1.0, 1.5), (1.6, 2.0), (10.0, 10.5)])
    assert bora.main(["--json", "cortar", "--projeto", "Cortar Zé"]) == 0
    r = json.loads(capsys.readouterr().out)
    conf = r["conferencia"]
    assert conf["palavras_perdidas"] == 0 and conf["inicios_com_respiracao"] == 0
    assert conf["respiro_mediana_ms"] > 0 and conf["respiros_acima_de_8_quadros_24fps"] == 0
    assert any("Não ouvi de novo" in a for a in r["avisos"])
    edl_json = json.loads((p.pasta / "trabalho" / "edl.json").read_text(encoding="utf-8"))
    assert edl_json["conferencia"] == conf
    # o vídeo acaba meio segundo depois da última palavra
    segs = edl_json["segmentos"]
    assert segs[-1]["q_fim"] == pytest.approx(11.0 * 60, abs=2)


def _perfil(db):
    from bora_lib import escuta
    return escuta.Perfil(db=np.array(db, dtype=float), voz=np.ones(len(db), dtype=bool), agudo=np.zeros(len(db)))


def test_emenda_em_cima_da_voz_vai_pro_vale():
    # voz de 0 a 1,0 s, silêncio de 1,0 a 1,2 s, voz de 1,2 a 3 s; o trecho começa em 1,3 s (em cima da voz)
    db = [-20.0] * 100 + [-80.0] * 20 + [-20.0] * 180
    segs = [Segmento("f1", 0, 40), Segmento("f1", 78, 180)]
    novos = edl.emendas_no_vale(segs, {"f1": info(dur=3.0)}, {"f1": _perfil(db)})
    assert 60 <= novos[1].q_ini <= 72  # recuou pro silêncio entre 1,0 e 1,2 s
    assert novos[0].q_fim == 60  # o trecho de antes acabava em cima da voz: foi até o silêncio, sem passar do vizinho


def test_respiro_longo_dentro_do_trecho_sai():
    # fala, 1 s de respiração (sem fala), fala: no ritmo enxuto o buraco vira 0,18 s (a régua do som, 17/12)
    db = [-20.0] * 100 + [-60.0] * 100 + [-20.0] * 100
    pf = _perfil(db)
    pf.fala[100:200] = False
    pf.chiado[100:200] = False
    novos = edl.sem_respiro_longo([Segmento("f1", 0, 180)], {"f1": info(dur=3.0)}, {"f1": pf}, "enxuto")
    assert len(novos) == 2
    buraco = (novos[1].q_ini - novos[0].q_fim) / 60
    assert buraco == pytest.approx(0.82, abs=0.05)  # tirou 0,82 s dos 1,0 s
