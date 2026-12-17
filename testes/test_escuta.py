"""Escuta da fala: bordas de cada palavra pelo som, plano dos cortes e conferência depois do corte."""
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from bora_lib import cortes, escuta


def perfil(trechos, dur=3.0, fundo=-70.0):
    """Perfil de mentira, quadro a quadro (10 ms): (ini, fim, dB, vozeado, agudo) por trecho; o resto é o fundo."""
    n = int(round(dur * 100))
    db, voz, agudo = np.full(n, fundo), np.zeros(n, dtype=bool), np.zeros(n)
    for a, b, nivel, *resto in trechos:
        i0, i1 = int(round(a * 100)), int(round(b * 100))
        db[i0:i1] = nivel
        voz[i0:i1] = resto[0] if resto else True
        agudo[i0:i1] = resto[1] if len(resto) > 1 else 0.0
    return escuta.Perfil(db=db, voz=voz, agudo=agudo)


def palavra(ini, fim, texto="palavra"):
    return {"fonte": "f1", "palavra": texto, "ini": ini, "fim": fim, "prob": 0.9}


def _wav(caminho, x, sr=16000):
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return caminho


# ---------------- perfil ----------------

def test_perfil_le_aos_poucos_e_bate_com_a_energia(tmp_path):
    # 23,37 s (mais de dois blocos de 10 s): o volume é o mesmo da energia antiga e o tom de 150 Hz é vozeado
    sr = 16000
    t = np.arange(int(23.37 * sr)) / sr
    x = 0.3 * np.sin(2 * np.pi * 150 * t) * ((t % 2) < 1) + np.random.default_rng(3).normal(0, 0.0005, len(t))
    wav = _wav(tmp_path / "fala.wav", x)
    pf = escuta.perfil_da_fala(wav)
    en = cortes.energia_da_fala(wav)
    assert len(pf.db) == len(en.db) == 2337
    np.testing.assert_allclose(pf.db, np.array(en.db), atol=1e-9)
    assert pf.voz[20:80].all() and not pf.voz[120:180].any()  # tom vozeado; ruído, não
    assert pf.fala[20:80].all() and not pf.fala[120:180].any()


def test_voz_grave_e_vozeada_e_ruido_nao(tmp_path):
    # voz grave (90 Hz): a janela encolhe a autocorrelação no atraso longo, e mesmo assim tem que dar vozeado
    sr = 16000
    t = np.arange(sr) / sr
    serra = 0.3 * ((t * 90) % 1 - 0.5)
    pf = escuta.perfil_da_fala(_wav(tmp_path / "grave.wav", serra))
    assert pf.voz[3:-3].mean() > 0.95
    chiado = np.random.default_rng(0).normal(0, 0.1, sr)
    pf = escuta.perfil_da_fala(_wav(tmp_path / "s.wav", chiado))
    assert not pf.voz[3:-3].any() and pf.agudo[3:-3].mean() > 0.4


def test_piso_de_ruido_em_fala_corrida_e_sala_barulhenta():
    # fala corrida: 90% dos quadros com voz, pausas curtas a -62 dB em todo meio segundo. O percentil 10 de tudo
    # dava a voz (-25); o piso tem que ser o das pausas
    db = np.full(6000, -25.0)
    for k in range(0, 6000, 50):
        db[k:k + 6] = -62.0
    assert escuta.piso_de_ruido(db) == pytest.approx(-62.0, abs=0.5)
    pf = escuta.Perfil(db=db, voz=np.ones(6000, dtype=bool), agudo=np.zeros(6000))
    assert pf.desloc == 0.0
    # sala com ruído (-45 dB em toda parte): o piso sobe e os limiares sobem junto
    barulho = np.where(db < -30, -45.0, db)
    pf = escuta.Perfil(db=barulho, voz=np.zeros(6000, dtype=bool), agudo=np.zeros(6000))
    assert pf.desloc == pytest.approx(12.0, abs=0.5)
    # respiração a -44 dB (sem voz) nessa sala não é fala; num quarto quieto, som a -35 dB seria
    assert not escuta.Perfil(db=np.where(db < -30, -45.0, -44.0), voz=np.zeros(6000, dtype=bool),
                             agudo=np.zeros(6000)).fala.any()


# ---------------- fim e começo da palavra ----------------

def test_fim_pega_a_silaba_dita_baixinho():
    # o Whisper acaba a palavra em 1,30; a última sílaba sai sussurrada (-45 dB, sem voz) até 1,42
    pf = perfil([(1.0, 1.3, -20), (1.3, 1.42, -45, False)])
    fim, colada = escuta.fim_da_palavra(pf, palavra(1.0, 1.3), limite=2.0)
    assert fim == pytest.approx(1.43, abs=0.011) and not colada


def test_fim_para_antes_da_respiracao():
    # a fala acaba em 1,30, fica 0,1 s quase no piso (abaixo de piso +12) e sobe uma respiração (-52 dB): acabou em 1,30
    pf = perfil([(1.0, 1.3, -20), (1.3, 1.4, -61, False), (1.4, 1.8, -52, False)])
    fim, _ = escuta.fim_da_palavra(pf, palavra(1.0, 1.6), limite=2.5)
    assert fim == pytest.approx(1.31, abs=0.011)


def test_fechamento_de_oclusiva_nao_e_fim():
    # "Claude": o "d" fecha 50 ms (silêncio) e solta um "-de" fraco antes do fim da palavra no Whisper (+40 ms)
    pf = perfil([(1.0, 1.25, -20), (1.30, 1.36, -48, False)])
    fim, _ = escuta.fim_da_palavra(pf, palavra(1.0, 1.30, "Claude"), limite=2.0)
    assert fim >= 1.36
    # sem a soltura, acaba no fechamento
    fim, _ = escuta.fim_da_palavra(perfil([(1.0, 1.25, -20)]), palavra(1.0, 1.30, "Claude"), limite=2.0)
    assert fim == pytest.approx(1.26, abs=0.011)


def test_fim_nunca_passa_da_proxima_palavra_nem_de_0_6_s():
    pf = perfil([(1.0, 2.5, -20)])
    fim, colada = escuta.fim_da_palavra(pf, palavra(1.0, 1.3), limite=1.5)
    assert fim == pytest.approx(1.5) and colada
    fim, _ = escuta.fim_da_palavra(pf, palavra(1.0, 1.3), limite=3.0)
    assert fim == pytest.approx(1.9)


def test_comeco_sem_respiracao_e_chiado_so_com_a_letra():
    # respiração (sem voz, grave, -52 dB) de 0,70 a 0,88; chiado (sem voz, agudo) de 0,88 a 1,0; voz a partir de 1,0
    pf = perfil([(0.70, 0.88, -52, False, 0.1), (0.88, 1.0, -38, False, 0.8), (1.0, 1.4, -20)])
    ini, _ = escuta.inicio_da_palavra(pf, palavra(0.8, 1.4, "sapo"), anterior_fim=0.0)
    assert ini == pytest.approx(0.88, abs=0.011)  # o "s" entra, a respiração não
    ini, _ = escuta.inicio_da_palavra(pf, palavra(0.8, 1.4, "pato"), anterior_fim=0.0)
    assert ini == pytest.approx(1.0, abs=0.011)  # "pato" não começa com chiado: o chiado é outra coisa
    assert escuta.comeca_com_chiado("Ça") and escuta.comeca_com_chiado("cinema") and not escuta.comeca_com_chiado("casa")


def test_fronteira_acha_o_silencio_que_o_whisper_errou():
    # "por que que": o Whisper diz que o "que" (que sai) começa em 1,20, mas o "por" vai até 1,33 e o "que" só
    # começa em 1,50. A borda fica no silêncio de verdade, sem morder o "por"
    pf = perfil([(1.0, 1.33, -25), (1.50, 1.60, -25)])
    fim, ini, colada = escuta.fronteira(pf, palavra(1.0, 1.2, "por"), palavra(1.2, 1.6, "que"), fica_esq=True)
    assert not colada and fim == pytest.approx(1.34, abs=0.011) and ini == pytest.approx(1.50, abs=0.011)


def test_fronteira_colada_vai_pro_vale_perto_do_whisper():
    # sem silêncio: o vale raso perto da fronteira (1,22) ganha do vale mais fundo longe dela (1,45, outra sílaba)
    pf = perfil([(1.0, 1.7, -22), (1.21, 1.24, -34), (1.44, 1.47, -40)])
    fim, ini, colada = escuta.fronteira(pf, palavra(1.0, 1.2, "tem"), palavra(1.2, 1.7, "milhões"), fica_esq=True)
    assert colada and fim == ini and 1.20 <= fim <= 1.24


# ---------------- plano dos cortes ----------------

def _plano(trechos, ws, ritmo="enxuto", dur=6.0, sai=None, aprovados=None):
    pf = perfil(trechos, dur=dur)
    return cortes.plano_pelo_som(ws, pf, ritmo, dur, sai or [False] * len(ws), aprovados)


def test_pausa_fica_com_o_respiro_do_ritmo():
    # enxuto: 0,20 s por corte (0,15 depois da fala e 0,05 antes da próxima), medido no som e não no Whisper
    ws = [palavra(0.5, 1.6, "oi."), palavra(2.4, 3.0, "tudo")]  # o Whisper esticou o "oi." até 1,6
    rem, wb = _plano([(0.5, 1.2, -20), (2.5, 3.0, -20)], ws)
    pausa = [(a, b) for a, b, t in rem if t == "pausa"]
    assert pausa == [(pytest.approx(1.36, abs=0.011), pytest.approx(2.45, abs=0.011))]
    assert wb[0]["fim_som"] == pytest.approx(1.21, abs=0.011)
    assert cortes.respiro_do_ritmo("enxuto") == (pytest.approx(0.15), pytest.approx(0.05))
    assert sum(cortes.respiro_do_ritmo("respirado")) == pytest.approx(8 / 24)  # nunca mais de 8 quadros


def test_pausa_no_meio_da_frase_so_sai_com_0_40():
    trechos = [(0.5, 2.0, -20), (2.35, 3.5, -20)]  # trechos longos (curtos seriam juntados: picotado)
    meio = [palavra(0.5, 2.0, "então"), palavra(2.35, 3.5, "vamos")]
    fim = [palavra(0.5, 2.0, "então."), palavra(2.35, 3.5, "Vamos")]
    assert not [r for r in _plano(trechos, meio)[0] if r[2] == "pausa"]
    assert [r for r in _plano(trechos, fim)[0] if r[2] == "pausa"]


def test_pausa_antes_de_numero_fica():
    trechos = [(0.5, 1.0, -20), (1.6, 2.0, -20)]
    rem, _ = _plano(trechos, [palavra(0.5, 1.0, "custa."), palavra(1.6, 2.0, "500")])
    assert not [r for r in rem if r[2] == "pausa"]
    rem, _ = _plano(trechos, [palavra(0.5, 1.0, "custa."), palavra(1.6, 2.0, "pouco")])
    assert [r for r in rem if r[2] == "pausa"]


def test_trecho_picotado_nao_vira_sequencia_de_emendas():
    # "Sim." de 0,3 s entre duas pausas de 0,33 s: cortar as duas deixaria um pedacinho solto; ficam
    trechos = [(0.5, 2.0, -20), (2.33, 2.6, -20), (2.93, 4.5, -20)]
    ws = [palavra(0.5, 2.0, "pronto."), palavra(2.33, 2.6, "Sim."), palavra(2.93, 4.5, "Vamos")]
    rem, _ = _plano(trechos, ws)
    assert len([r for r in rem if r[2] == "pausa"]) == 1  # junta com um vizinho; a outra pausa ainda sai
    fica, pos = [], 0.0
    for a, b, _t in sorted(rem):
        fica.append(a - pos)
        pos = b
    assert min(fica[1:]) >= cortes.TRECHO_CURTO_S  # nenhum pedacinho solto entre duas emendas
    # sem a regra, seriam duas emendas com 0,3 s de fala no meio
    assert len([r for r in _plano(trechos, [palavra(0.5, 2.0, "pronto."), palavra(2.33, 4.5, "Vamos")])[0]
                if r[2] == "pausa"]) == 1


def test_fim_do_video_segura_meio_segundo():
    rem, _ = _plano([(0.5, 2.0, -20)], [palavra(0.5, 2.0, "tchau.")])
    assert (pytest.approx(2.51, abs=0.011), 6.0, "rabo") in [(a, b, t) for a, b, t in rem]


def test_emenda_colada_de_um_lado_o_outro_compensa():
    # "tem" (fica) grudado em "milhões" (sai), depois 0,5 s de silêncio e "Milhões" (fica): o respiro todo vai antes
    trechos = [(0.5, 1.3, -22), (1.21, 1.24, -34), (1.8, 2.4, -22)]
    ws = [palavra(0.5, 1.2, "tem"), palavra(1.2, 1.3, "milhões"), palavra(1.8, 2.4, "Milhões")]
    rem, _ = _plano(trechos, ws, sai=[False, True, False], aprovados=[(1.2, 1.75)])
    a, b, tipo = [r for r in rem if r[2] == "corte"][0]
    assert 1.20 <= a <= 1.24 and b == pytest.approx(1.8 - 0.20, abs=0.011)


def test_som_que_a_transcricao_nao_pegou_nao_e_cortado():
    # pausa longa pelo Whisper, mas no meio tem fala firme sem palavra (a transcrição não pegou): ela fica
    trechos = [(0.5, 1.0, -20), (2.0, 2.4, -20), (3.5, 4.0, -20)]
    ws = [palavra(0.5, 1.0, "isso."), palavra(3.5, 4.0, "Depois")]
    rem, _ = _plano(trechos, ws)
    for a, b, _t in rem:
        assert b <= 2.0 or a >= 2.4, (a, b)
    assert len([r for r in rem if r[2] == "pausa"]) == 2  # o silêncio dos dois lados sai


# ---------------- conferência depois do corte ----------------

def _com_som(pf, ws, sai=None):
    wb = escuta.bordas_das_palavras(pf, ws, len(pf.db) / 100)
    for k, w in enumerate(wb):
        w["sai"] = bool(sai and sai[k])
    return wb


def test_conferencia_estica_a_ponta_que_morde_a_palavra():
    pf = perfil([(1.0, 1.5, -20), (2.5, 3.0, -20)], dur=4.0)
    wb = _com_som(pf, [palavra(1.0, 1.5), palavra(2.5, 3.0)])
    iv, conf = escuta.conferir_fonte(pf, wb, [[0.9, 1.4], [2.4, 3.2]], 30.0)
    assert iv[0][1] >= 1.5 and len(conf.mordidas_corrigidas) == 1 and not conf.perdidas
    _, conf = escuta.conferir_fonte(pf, wb, [[0.9, 1.4], [2.4, 3.2]], 30.0, corrigir=False)
    assert not conf.mordidas_corrigidas


def test_conferencia_acha_palavra_perdida_e_palavra_que_vazou():
    pf = perfil([(1.0, 1.5, -20), (2.0, 2.4, -20), (2.5, 3.0, -20)], dur=4.0)
    wb = _com_som(pf, [palavra(1.0, 1.5, "fica"), palavra(2.0, 2.4, "sai"), palavra(2.5, 3.0, "fica2")],
                  sai=[False, True, False])
    _, conf = escuta.conferir_fonte(pf, wb, [[0.9, 1.7], [1.95, 3.2]], 30.0, corrigir=False)
    assert [x["palavra"] for x in conf.vazadas] == ["sai"]
    wb = _com_som(pf, [palavra(1.0, 1.5, "fica"), palavra(2.0, 2.4, "sumiu"), palavra(2.5, 3.0, "fica2")])
    _, conf = escuta.conferir_fonte(pf, wb, [[0.9, 1.7], [2.45, 3.2]], 30.0)
    assert [x["palavra"] for x in conf.perdidas] == ["sumiu"]


def test_conferencia_tira_a_respiracao_do_comeco_do_trecho():
    pf = perfil([(0.5, 1.0, -20), (1.5, 1.85, -50, False), (2.0, 2.5, -20)], dur=3.0)
    wb = _com_som(pf, [palavra(0.5, 1.0, "oi."), palavra(2.0, 2.5, "Tudo")])
    iv, conf = escuta.conferir_fonte(pf, wb, [[0.4, 1.2], [1.5, 2.7]], 30.0)
    assert len(conf.respiracao) == 1 and conf.respiracao_corrigida == 1
    assert iv[1][0] == pytest.approx(1.95, abs=0.011)
    assert conf.respiros and conf.numeros(30.0)["inicios_com_respiracao"] == 1


class _ModeloFalso:
    def __init__(self, texto):
        self.texto = texto.split()

    def transcribe(self, x, **kw):
        assert kw["temperature"] == 0.0 and kw["vad_filter"] is False
        palavras = [SimpleNamespace(word=" " + p, start=0.5 * k, end=0.5 * k + 0.25) for k, p in enumerate(self.texto)]
        return [SimpleNamespace(words=palavras)], None


def test_reouvir_emendas_acusa_palavra_mordida_e_palavra_que_vazou(tmp_path):
    wav = _wav(tmp_path / "fala-f1.wav", 0.1 * np.sin(2 * np.pi * 150 * np.arange(16000 * 6) / 16000))
    trechos = [("f1", 0.0, 2.0), ("f1", 3.0, 6.0)]
    emenda = {"t": 2.0, "antes": "mercado", "depois": "amanhã", "saiu_antes": "views", "saiu_depois": "views",
              "esperadas": ["fui", "no", "mercado", "amanhã", "cedo"]}
    ok = escuta.reouvir_emendas([emenda], trechos, {"f1": wav}, _ModeloFalso("eu fui no mercado amanhã cedo"))
    assert ok == []
    mordida = escuta.reouvir_emendas([emenda], trechos, {"f1": wav}, _ModeloFalso("eu fui no amanhã cedo"))
    assert len(mordida) == 1 and "mercado" in mordida[0]["motivos"][0]
    vazou = escuta.reouvir_emendas([emenda], trechos, {"f1": wav}, _ModeloFalso("fui no mercado views amanhã cedo"))
    assert len(vazou) == 1 and "views" in vazou[0]["motivos"][0]
    # o Whisper escreve "por que" grudado ("porque"): não é palavra mordida
    junto = dict(emenda, antes="por", depois="que", esperadas=["por", "que"])
    assert escuta.reouvir_emendas([junto], trechos, {"f1": wav}, _ModeloFalso("assistir porque o")) == []


def test_consertar_emenda_muda_de_lugar_desfaz_ou_so_avisa():
    pf = perfil([(0.5, 1.2, -20), (1.3, 1.5, -20), (1.6, 2.5, -20)])
    iv = [[0.4, 1.25], [1.55, 2.6]]  # o corte tirou 1,25 a 1,55
    e = {"mordida": True}
    # nem o áudio sem o corte tem a palavra: é a transcrição que errou, nada muda
    assert escuta.consertar_emenda(pf, iv, 0, e, lambda c, palavra_cortada: False) == (iv, "engano")
    # um corte do mesmo tamanho 0,1 s depois passa: fica ele, com as pontas no vale de volume
    def ouvir(c, palavra_cortada):
        return not palavra_cortada or c[0][1] > 1.3
    novo, como = escuta.consertar_emenda(pf, iv, 0, e, ouvir)
    assert como == "movida" and novo[0][1] > 1.3 and novo[1][0] - novo[0][1] >= 0.15
    # nenhum lugar passa: desfaz (a repetição fica, nenhuma palavra some)
    novo, como = escuta.consertar_emenda(pf, iv, 0, e, lambda c, palavra_cortada: not palavra_cortada)
    assert como == "desfeita" and novo == [[0.4, 2.6]]
    # corte longo (retake inteiro) não muda sozinho: só avisa
    longo = [[0.4, 1.0], [2.2, 2.6]]
    assert escuta.consertar_emenda(pf, longo, 0, e, lambda c, palavra_cortada: True) == (longo, "aviso")


def test_gaguejo_de_palavra_curta_que_ficou_e_acusado(tmp_path):
    wav = _wav(tmp_path / "fala-f1.wav", 0.1 * np.sin(2 * np.pi * 150 * np.arange(16000 * 6) / 16000))
    trechos = [("f1", 0.0, 2.0), ("f1", 3.0, 6.0)]
    e = {"t": 2.0, "antes": "por", "depois": "que", "saiu_antes": "que", "saiu_depois": "que",
         "esperadas": ["assistir", "por", "que", "o", "YouTube"]}
    r = escuta.reouvir_emendas([e], trechos, {"f1": wav}, _ModeloFalso("assistir por que que o"))
    assert len(r) == 1 and not r[0]["mordida"] and "que" in r[0]["motivos"][0]
    assert escuta.reouvir_emendas([e], trechos, {"f1": wav}, _ModeloFalso("assistir por que o")) == []


def test_gravacao_baixa_desce_os_limiares():
    # voz 10 dB abaixo do normal (p95 em -26, fundo em -80): a vogal fraca a -50 dB tem que contar como fala
    db = np.full(6000, -80.0)
    for k in range(0, 6000, 100):
        db[k:k + 60] = -26.0
        db[k + 60:k + 66] = -50.0
    pf = escuta.Perfil(db=db, voz=np.ones(6000, dtype=bool), agudo=np.zeros(6000))
    assert pf.baixa == pytest.approx(-10.0, abs=0.6) and pf.desloc == 0.0
    assert pf.fala[60] and not pf.fala[80]
    # voz no volume normal não muda nada
    normal = np.where(db > -60, db + 10, db)
    assert escuta.Perfil(db=normal, voz=np.ones(6000, dtype=bool), agudo=np.zeros(6000)).baixa == 0.0
