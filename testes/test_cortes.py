import json
import shutil
import wave

import numpy as np
import pytest

from bora_lib import cortes, estilo, revisao_html
from bora_lib.caminhos import pasta_projeto, rodar
from bora_lib.cortes import normalizar, pausas, propor_muletas, propor_repeticoes
from bora_lib.projeto import Fonte, Projeto


def palavras_de(texto, inicio=0.0, passo=0.3, vao=0.05, fonte="f1"):
    """Uma palavra a cada `passo` segundos; cada palavra dura `passo - vao` (então o silêncio entre elas é `vao`)."""
    out = []
    for k, w in enumerate(texto.split()):
        ini = round(inicio + k * passo, 3)
        out.append({"fonte": fonte, "palavra": w, "ini": ini, "fim": round(ini + passo - vao, 3), "prob": 0.9})
    return out


def _cobre(c, palavras_cortadas, palavra_seguinte):
    """O corte pega as palavras inteiras e não encosta na palavra que fica."""
    assert c.ini <= palavras_cortadas[0]["ini"] + 1e-9
    assert c.fim >= palavras_cortadas[-1]["fim"] - 1e-9
    assert c.fim <= palavra_seguinte["ini"] + 1e-9


def test_normalizar():
    assert normalizar("Você!") == "voce"
    assert normalizar("É,") == "e"
    assert normalizar("AÇÃO...") == "acao"
    assert normalizar("—") == ""


def test_gaguejo():
    pal = palavras_de("eu fui no no mercado")
    cs = propor_repeticoes(pal)
    assert len(cs) == 1
    c = cs[0]
    assert c.tipo == "gaguejo" and c.padrao == "cortar" and c.fonte == "f1"
    _cobre(c, [pal[2]], pal[3])
    assert c.ini >= pal[1]["fim"] - 1e-9


def test_gaguejo_enfatico_so_marca():
    cs = propor_repeticoes(palavras_de("isso é muito muito bom"))
    assert len(cs) == 1 and cs[0].tipo == "gaguejo" and cs[0].padrao == "marcar"


def test_retake_fica_ultimo():
    pal = palavras_de("a gente vai a gente vai fazer isso")
    cs = propor_repeticoes(pal)
    assert len(cs) == 1
    c = cs[0]
    assert c.padrao == "cortar"
    _cobre(c, pal[0:3], pal[3])

    # frase inteira dita de novo depois de uma pausa: sai a primeira, fica a última
    t1 = palavras_de("o segredo é deixar a massa descansar uma hora")
    t2 = palavras_de("o segredo é deixar a massa descansar uma hora", inicio=t1[-1]["fim"] + 1.5)
    t3 = palavras_de("o segredo é deixar a massa descansar uma hora inteira", inicio=t2[-1]["fim"] + 1.5)
    cs = propor_repeticoes(t1 + t2 + t3)
    assert len(cs) == 1
    c = cs[0]
    assert c.tipo == "repeticao" and c.padrao == "cortar"
    assert c.ini == pytest.approx(t1[0]["ini"]) and c.fim == pytest.approx(t3[0]["ini"] - 0.05)


def test_comeco_falso():
    pal = palavras_de("hoje eu hoje eu vou mostrar")
    cs = propor_repeticoes(pal)
    assert len(cs) == 1
    c = cs[0]
    assert c.tipo == "comeco_falso" and c.padrao == "cortar"
    _cobre(c, pal[0:2], pal[2])

    # começo falso separado por pausa: a primeira tentativa é mais curta
    t1 = palavras_de("hoje eu vou mostrar como")
    t2 = palavras_de("hoje eu vou mostrar como fazer pão em casa", inicio=t1[-1]["fim"] + 1.2)
    cs = propor_repeticoes(t1 + t2)
    assert len(cs) == 1
    assert cs[0].tipo == "comeco_falso" and cs[0].padrao == "cortar"
    assert cs[0].ini == pytest.approx(t1[0]["ini"]) and cs[0].fim == pytest.approx(t2[0]["ini"] - 0.05)


def test_repeticao_de_palavras_comuns_tambem_conta():
    pal = palavras_de("a gente a gente vai")
    cs = propor_repeticoes(pal)
    assert len(cs) == 1 and cs[0].padrao == "cortar"
    _cobre(cs[0], pal[0:2], pal[2])
    # com vírgula no fim da primeira vez parece de propósito: só marca
    cs = propor_repeticoes(palavras_de("e aí, e aí galera"))
    assert len(cs) == 1 and cs[0].padrao == "marcar"


def test_e_acentuado_nao_e_gaguejo():
    assert propor_repeticoes(palavras_de("isso é e não é")) == []


def test_muleta_no_comeco_nao_atrapalha_comeco_falso():
    t1 = palavras_de("ééé hoje eu vou mostrar")
    t2 = palavras_de("hoje eu vou mostrar como fazer pão em casa", inicio=t1[-1]["fim"] + 1.2)
    cs = propor_repeticoes(t1 + t2)
    assert [(c.tipo, c.padrao) for c in cs] == [("comeco_falso", "cortar")]
    assert cs[0].ini == pytest.approx(t1[0]["ini"]) and cs[0].fim == pytest.approx(t2[0]["ini"] - 0.05)


def test_tempo_igual_nao_vira_corte_vazio():
    pal = palavras_de("eu fui no no mercado")
    pal[3]["ini"] = pal[2]["ini"]
    assert all(c.fim - c.ini > 0.01 for c in propor_repeticoes(pal))


def test_frases_parecidas_nao_sao_retake():
    t1 = palavras_de("hoje eu vou mostrar como fazer pão em casa")
    t2 = palavras_de("depois eu vou mostrar como fazer bolo de cenoura", inicio=t1[-1]["fim"] + 1.5)
    assert propor_repeticoes(t1 + t2) == []
    assert propor_repeticoes(palavras_de("eu acho que isso é bom e eu acho que isso é rápido")) == []
    # só as palavras comuns batem: sem a lista em português isso viraria "repetição"
    t1 = palavras_de("isso é uma coisa que você faz com a sua mão")
    t2 = palavras_de("isso é uma ideia que você tem com a sua equipe", inicio=t1[-1]["fim"] + 1.5)
    assert propor_repeticoes(t1 + t2) == []


def _frases(*textos, pausa=1.0):
    out, ini = [], 0.0
    for t in textos:
        ws = palavras_de(t, inicio=ini)
        out += ws
        ini = ws[-1]["fim"] + pausa
    return out


def test_enumeracao_nao_e_cortada():
    # passo a passo de tutorial: frases de estrutura igual, só troca o número; no máximo marca
    casos = [
        ("O primeiro passo é misturar a farinha.", "O segundo passo é misturar a farinha."),
        ("No primeiro dia eu gravei.", "No segundo dia eu editei."),
        ("O primeiro passo é misturar bem a farinha com o açúcar.",
         "O segundo passo é misturar bem a farinha com o açúcar."),
    ]
    for frases in casos:
        cs = propor_repeticoes(_frases(*frases))
        assert all(c.padrao != "cortar" for c in cs), (frases, cs)


def test_quebra_forcada_no_meio_da_frase_so_marca():
    # 53 palavras sem pausa (> 16 s): o trecho é quebrado à força no meio da fala
    enchimento = " ".join(f"p{k}" for k in range(53))
    fala = palavras_de(enchimento + " hoje eu vou mostrar como fazer pão em casa")
    de_novo = palavras_de("hoje eu vou mostrar como fazer pão em casa", inicio=fala[-1]["fim"] + 1.2)
    cs = propor_repeticoes(fala + de_novo)
    assert len(cs) == 1 and cs[0].padrao == "marcar"
    assert cs[0].ini > fala[52]["fim"] and cs[0].ini < fala[53]["ini"]
    # com pausa de verdade antes da 1ª vez, corta
    fala = palavras_de(enchimento) + palavras_de("hoje eu vou mostrar como fazer pão em casa", inicio=17.0)
    de_novo = palavras_de("hoje eu vou mostrar como fazer pão em casa", inicio=fala[-1]["fim"] + 1.2)
    cs = propor_repeticoes(fala + de_novo)
    assert len(cs) == 1 and cs[0].padrao == "cortar"


def test_borda_do_corte_fica_no_silencio():
    intro = palavras_de("bom dia pessoal.")
    t1 = palavras_de("hoje eu vou mostrar como", inicio=intro[-1]["fim"] + 1.0)
    t2 = palavras_de("hoje eu vou mostrar como fazer pão em casa", inicio=t1[-1]["fim"] + 1.2)
    cs = propor_repeticoes(intro + t1 + t2)
    assert len(cs) == 1
    c = cs[0]
    assert c.ini == pytest.approx((intro[-1]["fim"] + t1[0]["ini"]) / 2)  # meio do silêncio antes
    assert c.fim == pytest.approx(t2[0]["ini"] - 0.05)  # 50 ms antes da palavra que fica
    assert c.fim > t1[-1]["fim"]
    # gaguejo: vão curto (0,05 s) -> metade dele de cada lado
    pal = palavras_de("eu fui no no mercado")
    c = propor_repeticoes(pal)[0]
    assert c.ini == pytest.approx((pal[1]["fim"] + pal[2]["ini"]) / 2)
    assert c.fim == pytest.approx(pal[3]["ini"] - 0.025)


def test_acento_nao_atrapalha():
    cs = propor_repeticoes(palavras_de("você Você viu"))
    assert len(cs) == 1 and cs[0].tipo == "gaguejo"


def test_fontes_nao_se_misturam():
    pal = palavras_de("eu fui no", fonte="f1") + palavras_de("no mercado", inicio=0.0, fonte="f2")
    assert propor_repeticoes(pal) == []


def test_e_verbo_nao_e_muleta():
    assert propor_muletas(palavras_de("isso é bom", passo=0.5, vao=0.2)) == []
    assert propor_muletas(palavras_de("isso é bom", passo=0.5, vao=0.2), opcionais=True) == []


def test_muleta_isolada():
    pal = palavras_de("então ééé vamos", passo=0.5, vao=0.2)
    cs = propor_muletas(pal)
    assert len(cs) == 1
    c = cs[0]
    assert c.tipo == "muleta" and c.padrao == "cortar" and c.texto == "ééé"
    _cobre(c, [pal[1]], pal[2])
    assert c.ini >= pal[0]["fim"] - 1e-9
    # com as opcionais, "então" (no começo, sem nada antes) também entra
    assert [c.texto for c in propor_muletas(pal, opcionais=True)] == ["então", "ééé"]


def test_muleta_colada_nao_corta():
    assert propor_muletas(palavras_de("então ééé vamos", passo=0.5, vao=0.02)) == []
    assert propor_muletas(palavras_de("então Hum, vamos", passo=0.5, vao=0.02)) == []


def test_muleta_com_pontuacao_e_maiuscula():
    cs = propor_muletas(palavras_de("bom Hum, vamos", passo=0.5, vao=0.2))
    assert [c.texto for c in cs] == ["Hum,"]


def test_pausas_enxuto():
    pal = [{"fonte": "f1", "palavra": "oi", "ini": 0.1, "fim": 1.0, "prob": 0.9},
           {"fonte": "f1", "palavra": "gente", "ini": 2.0, "fim": 2.5, "prob": 0.9}]
    r = pausas(pal, "enxuto", {"f1": 2.9})
    assert len(r) == 1
    f, a, b = r[0]
    assert f == "f1" and a == pytest.approx(1.10) and b == pytest.approx(1.90)


def test_pausas_comeco_fim_e_limite():
    pal = [{"fonte": "f1", "palavra": "oi", "ini": 1.0, "fim": 1.5, "prob": 0.9},
           {"fonte": "f1", "palavra": "tudo", "ini": 1.8, "fim": 2.2, "prob": 0.9},   # vão 0,3 = máximo: fica
           {"fonte": "f2", "palavra": "bem", "ini": 0.1, "fim": 0.6, "prob": 0.9}]
    r = pausas(pal, "enxuto", {"f1": 5.0, "f2": 0.9, "f3": 4.0})
    assert [(f, round(a, 3), round(b, 3)) for f, a, b in r] == [("f1", 0.0, 0.92), ("f1", 2.7, 5.0)]
    r = pausas(pal, "respirado", {"f1": 5.0, "f2": 0.9})
    assert [(f, round(a, 3), round(b, 3)) for f, a, b in r] == [("f1", 0.0, 0.92), ("f1", 2.7, 5.0)]
    # médio: vão de 0,5 s passa do máximo (0,40) e fica com 0,24 s
    pal2 = [{"fonte": "f1", "palavra": "a", "ini": 0.0, "fim": 0.5, "prob": 0.9},
            {"fonte": "f1", "palavra": "b", "ini": 1.0, "fim": 1.5, "prob": 0.9}]
    r = pausas(pal2, "medio", {"f1": 1.5})
    assert [(f, round(a, 3), round(b, 3)) for f, a, b in r] == [("f1", 0.62, 0.88)]


def _wav_fala(caminho, dur, trechos, sr=16000, ruido=0.001):
    """fala-<id>.wav de mentira (16 kHz mono): ruído baixo e um tom forte em cada trecho (a, b) com som."""
    rng = np.random.default_rng(1)
    x = rng.normal(0, ruido, int(dur * sr))
    t = np.arange(len(x)) / sr
    for a, b in trechos:
        m = (t >= a) & (t < b)
        x[m] += 0.3 * np.sin(2 * np.pi * 220 * t[m])
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return caminho


def test_pausa_nao_corta_som_que_o_whisper_nao_marcou(tmp_path):
    # caso real (teste de ponta a ponta): o Whisper deu à palavra "trava" duração zero e começo 0,2 s atrasado;
    # o corte da pausa antes dela comeu o "tr". A ponta de todo corte de pausa tem de cair em silêncio de verdade.
    som = [(0.6, 1.0), (1.6, 2.0), (2.6, 3.5)]
    wav = _wav_fala(tmp_path / "fala-f1.wav", 5.0, som)
    pal = [{"fonte": "f1", "palavra": "câmera,", "ini": 0.6, "fim": 1.0, "prob": 0.9},
           {"fonte": "f1", "palavra": "trava,", "ini": 1.8, "fim": 1.8, "prob": 0.7},
           {"fonte": "f1", "palavra": "então", "ini": 2.6, "fim": 3.5, "prob": 0.9}]
    sem_audio = pausas(pal, "enxuto", {"f1": 5.0})
    assert any(a < 1.7 and b > 1.6 for _, a, b in sem_audio)  # só pelas palavras, o corte entra no som (o erro)
    com = pausas(pal, "enxuto", {"f1": 5.0}, {"f1": cortes.energia_da_fala(wav)})
    for _, a, b in com:
        assert all(b <= sa or a >= sb for sa, sb in som), (a, b)  # nenhum corte toca o som
    meio = [(a, b) for _, a, b in com if 0.5 < a < 4.0 and b < 4.5]
    assert len(meio) == 2 and all(b - a >= 0.3 for a, b in meio)  # as pausas continuam encurtando
    assert com[0][1] == 0.0 and com[-1][2] == 5.0  # começo e fim do arquivo continuam saindo (fim: 1 s depois da fala)


def test_pausa_conta_o_silencio_de_verdade(tmp_path):
    # vão de 0,9 s pelo Whisper, mas o som vai até 1,05 e volta em 1,45: o silêncio de verdade é 0,4 s.
    # Encurta esse silêncio no ritmo (fica 0,1 s de cada lado, enxuto); com só 0,25 s de silêncio, não corta.
    pal = [{"fonte": "f1", "palavra": "a", "ini": 0.0, "fim": 0.8, "prob": 0.9},
           {"fonte": "f1", "palavra": "b", "ini": 1.7, "fim": 3.0, "prob": 0.9}]
    wav = _wav_fala(tmp_path / "fala-f1.wav", 3.0, [(0.0, 1.05), (1.45, 3.0)])
    r = pausas(pal, "enxuto", {"f1": 3.0}, {"f1": cortes.energia_da_fala(wav)})
    assert len(r) == 1 and r[0][1] == pytest.approx(1.15, abs=0.03) and r[0][2] == pytest.approx(1.35, abs=0.03)
    wav2 = _wav_fala(tmp_path / "fala2.wav", 3.0, [(0.0, 1.2), (1.45, 3.0)])
    assert pausas(pal, "enxuto", {"f1": 3.0}, {"f1": cortes.energia_da_fala(wav2)}) == []


def test_energia_sala_com_ruido(tmp_path):
    # sala com ruído de fundo (-40 dB): o ruído conta como silêncio, a fala não
    wav = _wav_fala(tmp_path / "f.wav", 4.0, [(0.5, 1.5), (2.5, 3.5)], ruido=0.01)
    en = cortes.energia_da_fala(wav)
    assert en.silencio(2.0) and not en.silencio(1.0) and not en.silencio(3.0)


def _energia_com_tudo_na_memoria(wav):
    """Conta de referência (a da primeira versão): o áudio inteiro na memória de uma vez."""
    with wave.open(str(wav), "rb") as r:
        sr, canais = r.getframerate(), r.getnchannels()
        x = np.frombuffer(r.readframes(r.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    if canais > 1:
        x = x.reshape(-1, canais).mean(axis=1)
    passo = max(1, int(round(sr * cortes.PASSO_ENERGIA_S)))
    n = len(x) // passo
    db = 20 * np.log10(np.sqrt((x[: n * passo].reshape(n, passo).astype(np.float64) ** 2).mean(axis=1)) + 1e-9)
    p5, p95 = np.percentile(db, [5, 95])
    return db, max(p95 - cortes.SILENCIO_ABAIXO_DA_FALA_DB, p5 + cortes.SILENCIO_ACIMA_DO_RUIDO_DB)


def test_energia_le_aos_poucos_e_da_o_mesmo(tmp_path, monkeypatch):
    # lê no máximo ~10 s por vez e o resultado é igual ao da conta com o áudio todo na memória
    # (44,1 kHz estéreo e duração quebrada: a sobra de cada bloco passa pro seguinte)
    sr, dur = 44100, 23.37
    rng = np.random.default_rng(2)
    t = np.arange(int(sr * dur)) / sr
    x = 0.3 * np.sin(2 * np.pi * 220 * t) * (np.sin(2 * np.pi * 0.4 * t) > 0) + rng.normal(0, 0.002, len(t))
    est = np.stack([x, 0.5 * x], axis=1)
    wav = tmp_path / "fala estéreo.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(est, -1, 1) * 32767).astype("<i2").tobytes())
    pedidos = []
    ler = wave.Wave_read.readframes

    def espiao(self, n):
        pedidos.append(n)
        return ler(self, n)

    monkeypatch.setattr(wave.Wave_read, "readframes", espiao)
    en = cortes.energia_da_fala(wav)
    monkeypatch.undo()
    db, limiar = _energia_com_tudo_na_memoria(wav)
    assert len(pedidos) >= 3 and max(pedidos) <= 10 * sr + sr // 100
    np.testing.assert_allclose(np.array(en.db), db, rtol=0, atol=1e-9)
    assert en.limiar == pytest.approx(limiar, abs=1e-9)


def test_energia_nao_guarda_o_audio_inteiro(tmp_path):
    # 30 min de fala viravam ~230 MB na memória (todos os blocos guardados, depois juntos e em float64).
    # Agora cada bloco vira dB na hora: o pico de memória não chega ao tamanho do áudio inteiro em float32.
    import tracemalloc
    sr, dur = 16000, 300.0
    n = int(sr * dur)
    x = (0.3 * np.sin(2 * np.pi * 220 * np.arange(n) / sr) * 32767).astype("<i2")
    wav = tmp_path / "fala-f1.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(x.tobytes())
    del x
    tracemalloc.start()
    try:
        en = cortes.energia_da_fala(wav)
        _, pico = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(en.db) == int(dur * 100)
    assert pico < n * 4  # o áudio inteiro em float32 (19 MB); a versão antiga passava de 100 MB


def test_sem_fala_wav_avisa_que_usou_so_as_palavras(bora_home_tmp, capsys):
    p = _projeto(bora_home_tmp, palavras_de("oi gente"))
    assert cortes.energias_do_projeto(p) == {}
    err = capsys.readouterr().err
    assert "fala-f1.wav" in err and "tempo das palavras" in err and "transcrever" in err
    _wav_fala(p.caminho("trabalho/fala-f1.wav"), 2.0, [(0.2, 1.0)])
    assert set(cortes.energias_do_projeto(p)) == {"f1"}
    assert capsys.readouterr().err == ""


# ---------- propor(): arquivos de revisão ----------

def _wav_estereo(caminho, dur, sr=48000):
    t = np.arange(int(dur * sr)) / sr
    x = 0.3 * np.sin(2 * np.pi * 440 * t)
    est = np.repeat(x[:, None], 2, axis=1)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.rint(est * 32767).astype("<i2").tobytes())
    return caminho


def _projeto(bora_home_tmp, palavras, dur=8.0, com_estilo=True):
    p = Projeto(nome="Teste Zé", pasta=pasta_projeto("Teste Zé"), canal="Canal do Zé",
                fontes=[Fonte(id="f1", arquivo="C:/x/vídeo.mp4", info={"dur": dur})])
    for sub in ("trabalho", "revisao"):
        (p.pasta / sub).mkdir(parents=True, exist_ok=True)
    p.salvar()
    (p.pasta / "trabalho" / "palavras.json").write_text(json.dumps(palavras, ensure_ascii=False), encoding="utf-8")
    if com_estilo:
        estilo.salvar(p.canal, estilo.carregar_preset("bora"))  # ritmo enxuto
    return p


def _duracao(arq):
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", arq])
    return float(r.stdout.strip())


def test_propor_escreve_md_json_e_html(bora_home_tmp, monkeypatch):
    pedidos = []

    def recorte_falso(wav, saida, partes):
        pedidos.append((wav.name, saida.name, partes))
        saida.write_bytes(b"mp3")
    monkeypatch.setattr(revisao_html, "recortar_trecho", recorte_falso)
    pal = palavras_de("eu fui no no mercado", inicio=1.0) + palavras_de("e comprei pão", inicio=4.0)
    p = _projeto(bora_home_tmp, pal)
    (p.pasta / "trabalho" / "audio-f1.wav").write_bytes(b"x")
    cs = cortes.propor(p)
    assert [c.id for c in cs] == ["c001"]
    c = cs[0]
    assert pedidos == [("audio-f1.wav", "c001.mp3", [(pytest.approx(c.ini - 1.0), pytest.approx(c.fim + 1.0))]),
                       ("audio-f1.wav", "c001-sem.mp3", [(pytest.approx(c.ini - 1.0), pytest.approx(c.ini)),
                                                         (pytest.approx(c.fim), pytest.approx(c.fim + 1.0))])]
    rev = p.pasta / "revisao"
    dados = json.loads((rev / "cortes-propostos.json").read_text(encoding="utf-8"))
    assert dados["ritmo"] == "enxuto" and dados["cortes"][0]["id"] == "c001"
    assert dados["pausas"]["quantidade"] >= 1 and dados["pausas"]["segundos"] > 0
    md = (rev / "cortes-propostos.md").read_text(encoding="utf-8")
    assert "c001" in md and "**no**" in md and "eu fui" in md and "mercado" in md
    assert "gaguejo" in md and "cortar" in md
    assert "pausa" in md.splitlines()[2].lower()  # resumo das pausas logo no topo
    html = (rev / "cortes.html").read_text(encoding="utf-8")
    assert 'charset="utf-8"' in html and html.count("<audio") == 2
    assert 'src="trechos/c001.mp3"' in html and 'src="trechos/c001-sem.mp3"' in html
    assert "http://" not in html and "https://" not in html
    assert p.etapas.get("cortes_propostos") == "feito"


def test_html_sem_audio_avisa(bora_home_tmp):
    p = _projeto(bora_home_tmp, palavras_de("eu fui no no mercado", inicio=1.0))
    cortes.propor(p)
    html = (p.pasta / "revisao" / "cortes.html").read_text(encoding="utf-8")
    assert "<audio" not in html and "não achei o áudio" in html.lower()
    assert "<strong>no</strong>" in html


def test_trecho_no_comeco_do_arquivo(bora_home_tmp, monkeypatch):
    pedidos = []
    monkeypatch.setattr(revisao_html, "recortar_trecho", lambda wav, saida, partes: pedidos.append(partes))
    p = _projeto(bora_home_tmp, palavras_de("no no mercado", inicio=0.0))
    (p.pasta / "trabalho" / "audio-f1.wav").write_bytes(b"x")
    c = cortes.propor(p)[0]
    assert pedidos[0] == [(0.0, pytest.approx(c.fim + 1.0))]
    assert pedidos[1] == [(pytest.approx(c.fim), pytest.approx(c.fim + 1.0))]  # nada antes do corte


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg")
def test_trechos_de_audio_de_verdade(bora_home_tmp):
    pal = palavras_de("eu fui no no mercado", inicio=2.0) + palavras_de("e comprei pão", inicio=5.0)
    p = _projeto(bora_home_tmp, pal)
    _wav_estereo(p.pasta / "trabalho" / "audio-f1.wav", 8.0)
    c = cortes.propor(p)[0]
    com = p.pasta / "revisao" / "trechos" / "c001.mp3"
    sem = p.pasta / "revisao" / "trechos" / "c001-sem.mp3"
    assert com.exists() and sem.exists()
    assert _duracao(com) == pytest.approx(c.fim - c.ini + 2.0, abs=0.08)
    assert _duracao(sem) == pytest.approx(2.0, abs=0.08)


def test_propor_sem_estilo_usa_medio(bora_home_tmp):
    p = _projeto(bora_home_tmp, palavras_de("oi gente tudo bem"), com_estilo=False)
    assert cortes.propor(p) == []
    dados = json.loads((p.pasta / "revisao" / "cortes-propostos.json").read_text(encoding="utf-8"))
    assert dados["ritmo"] == "medio" and dados["cortes"] == []


def test_cli_propor_cortes_json(bora_home_tmp, capsys):
    import bora
    _projeto(bora_home_tmp, palavras_de("então ééé vamos no no mercado", passo=0.5, vao=0.2))
    assert bora.main(["--json", "propor-cortes", "--projeto", "Teste Zé"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["cortes"] == 2 and r["cortar"] == 2 and r["marcar"] == 0
    assert bora.main(["--json", "propor-cortes", "--projeto", "Teste Zé", "--muletas-opcionais"]) == 0
    assert json.loads(capsys.readouterr().out)["cortes"] == 3


def test_propor_de_novo_invalida_o_corte_e_os_planos(bora_home_tmp):
    from bora_lib import projeto
    p = _projeto(bora_home_tmp, palavras_de("eu fui no no mercado"))
    for rel in ("trabalho/edl.json", "trabalho/voz.wav", "trabalho/legenda.ass", "trabalho/zoom.json", "trabalho/mix.wav"):
        p.caminho(rel).write_bytes(b"velho")
    p.etapas.update({"cortes_aplicados": "feito", "legenda": "feito", "zoom": "feito", "som": "feito", "final": "feito"})
    p.salvar()
    cortes.propor(p)
    for rel in ("trabalho/edl.json", "trabalho/voz.wav", "trabalho/legenda.ass", "trabalho/zoom.json", "trabalho/mix.wav"):
        assert not p.caminho(rel).exists(), rel
    assert not {"cortes_aplicados", "legenda", "zoom", "som", "final"} & set(projeto.carregar(p.pasta).etapas)


def test_leitura_vira_corte_e_recado_sem_corte_avisa():
    pal = palavras_de("então se você assistiu vou fazer de novo se você tava na live comenta")
    r = cortes.recados(pal)
    assert [(x["ini"], x["texto"]) for x in r] == [(1.2, "vou fazer de novo")]
    cs = cortes.ler_leitura("# meus\n0 > 2.4 : errou e refez\n3.9 > fim : sobra\n", pal)
    assert [c.tipo for c in cs] == ["leitura"] * 2 and cs[0].texto.endswith("de novo") and cs[0].motivo == "errou e refez"
    _cobre(cs[0], pal[:8], pal[8])
    assert cs[1].fim == pal[-1]["fim"] and cs[1].padrao == "cortar"


@pytest.mark.parametrize("linha,trecho", [("0 2.4 errou", "linha 1"), ("0 > 2.55 : x", "A mais perto"), ("2.4 > 0 : x", "antes do começo"), ("f9 0 > 2.4 : x", "f9")])
def test_leitura_errada_explica(linha, trecho):
    with pytest.raises(cortes.ErroBora, match=trecho):
        cortes.ler_leitura(linha, palavras_de("um dois três quatro cinco seis sete oito nove dez"))


def test_leitura_aceita_cortar_desde_o_comeco():
    from bora_lib.cortes import ler_leitura
    pal = [{"fonte": "f1", "palavra": w, "ini": i * 0.5 + 1.0, "fim": i * 0.5 + 1.3, "prob": 0.9} for i, w in enumerate("um dois testando esse video".split())]
    for comeco in ("0", "inicio", "0.0"):
        c = ler_leitura(f"{comeco} > 2.5 : teste de microfone", pal)[0]
        assert c.texto.startswith("um") and c.fim <= 2.5


def _perfil_de(trechos, dur=4.0):
    """Perfil de mentira (escuta): fundo -70 dB e voz a -20 dB em cada trecho (a, b)."""
    from bora_lib import escuta
    db, voz = np.full(int(dur * 100), -70.0), np.zeros(int(dur * 100), dtype=bool)
    for a, b in trechos:
        db[round(a * 100):round(b * 100)] = -20.0
        voz[round(a * 100):round(b * 100)] = True
    return escuta.Perfil(db=db, voz=voz, agudo=np.zeros(len(db)))


def test_gaguejo_grudado_dos_dois_lados_so_marca():
    # "fui no no mercado" sem pausa nenhuma no som: cortar o 1º "no" deixaria meia palavra. Só marca (certeza baixa)
    pal = palavras_de("eu fui no no mercado")
    colado = _perfil_de([(0.0, 1.5)])
    c = propor_repeticoes(pal, {"f1": colado})[0]
    assert c.tipo == "gaguejo" and c.padrao == "marcar" and c.certeza == "baixa" and "meia palavra" in c.motivo
    # com silêncio de verdade dos dois lados, corta (certeza alta)
    solto = _perfil_de([(w["ini"], w["fim"]) for w in pal])
    c = propor_repeticoes(pal, {"f1": solto})[0]
    assert c.padrao == "cortar" and c.certeza == "alta"
    # grudado só de um lado: corta e pede pra conferir (certeza média)
    meio = _perfil_de([(0.0, 0.25), (0.3, 0.85), (0.9, 1.5)])
    c = propor_repeticoes(pal, {"f1": meio})[0]
    assert c.padrao == "cortar" and c.certeza == "media" and "confira" in c.motivo
    # sem o som (sem fala-f1.wav), fica como antes
    assert propor_repeticoes(pal)[0].padrao == "cortar"


def test_repeticao_regular_e_enfase():
    # "olha, olha, olha" com vãos iguais é ênfase (só marca); "olha olha olha" atropelado é gaguejo (corta)
    regular = palavras_de("então olha olha olha aqui", passo=0.45, vao=0.15)
    c = propor_repeticoes(regular)[0]
    assert c.padrao == "marcar" and c.certeza == "baixa"
    atropelado = palavras_de("então olha olha", passo=0.3, vao=0.02) + palavras_de("olha aqui", inicio=1.1, passo=0.3, vao=0.02)
    c = propor_repeticoes(atropelado)[0]
    assert c.tipo == "gaguejo" and c.padrao == "cortar"


def test_leitura_com_interrogacao_e_certeza_media():
    pal = palavras_de("um dois três quatro cinco seis")
    c = cortes.ler_leitura("0.3 > 0.9 ? parece retake", pal)[0]
    assert c.padrao == "cortar" and c.certeza == "media" and "confira" in c.motivo
    assert cortes.ler_leitura("0.3 > 0.9 : retake", pal)[0].certeza == "alta"
