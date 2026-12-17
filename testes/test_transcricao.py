import json
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from bora_lib import transcricao
from bora_lib.caminhos import ErroBora

SR = 16000


def _wav(caminho, x, sr=SR):
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.rint(np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return caminho


def _palavra(txt, ini, fim):
    return SimpleNamespace(word=txt, start=ini, end=fim, probability=0.9)


class ModeloFalso:
    chamadas: list = []

    def __init__(self, nome, **kw):
        ModeloFalso.kw_init = dict(kw, nome=nome)

    def transcribe(self, audio, **kw):
        ModeloFalso.chamadas.append((len(audio), kw))
        seg = SimpleNamespace(words=[_palavra(" oi", 0.5, 0.8), _palavra(" gente", 1.0, 1.4)])
        return iter([seg]), SimpleNamespace()


@pytest.fixture
def falso(bora_home_tmp, monkeypatch):
    ModeloFalso.chamadas = []
    monkeypatch.setattr(transcricao, "WhisperModel", ModeloFalso)
    (bora_home_tmp / "modelos" / "models--Systran--faster-whisper-small").mkdir(parents=True)
    return ModeloFalso


def test_pedacos_somam_offset(falso, tmp_path):
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 5))
    pal = transcricao.transcrever_fonte(wav, tmp_path / "t" / "p.json", pedaco_s=2, nomes=["Zé"])
    assert len(falso.chamadas) == 3
    assert [round(p["ini"], 2) for p in pal] == [0.5, 1.0, 2.5, 3.0, 4.5, 5.0]
    assert pal[0]["palavra"] == "oi" and pal[0]["prob"] == 0.9
    kw = falso.chamadas[0][1]
    assert kw["language"] == "pt" and kw["word_timestamps"] and kw["vad_filter"]
    assert kw["condition_on_previous_text"] is False
    assert kw["initial_prompt"] == transcricao.PROMPT_BASE + "Zé"
    assert falso.kw_init["compute_type"] == "int8" and falso.kw_init["device"] == "cpu"
    assert (tmp_path / "t" / "pedacos-fala" / "002.json").exists()


def test_retoma_sem_refazer(falso, tmp_path):
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 4))
    ped = tmp_path / "t" / "pedacos-fala"
    transcricao.transcrever_fonte(wav, tmp_path / "t" / "p.json", pedaco_s=2)
    falso.chamadas.clear()
    # parou no meio: o pedaço 0 está salvo, o 1 não
    (ped / "000.json").write_text(json.dumps([{"palavra": "salvo", "ini": 0.1, "fim": 0.3, "prob": 1.0}]), encoding="utf-8")
    (ped / "001.json").unlink()
    (ped / "buracos-3.json").unlink()
    pal = transcricao.transcrever_fonte(wav, tmp_path / "t" / "p.json", pedaco_s=2)
    assert len(falso.chamadas) == 1
    assert pal[0]["palavra"] == "salvo"


def test_pedacos_salvos_nao_valem_com_outro_modelo_nomes_pedaco_ou_audio(falso, bora_home_tmp, tmp_path):
    # I6: os pedaços salvos eram reaproveitados com outro --modelo, outros --nomes ou outro tamanho de pedaço
    (bora_home_tmp / "modelos" / "models--Systran--faster-whisper-medium").mkdir(parents=True)
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 4))
    saida = tmp_path / "t" / "p.json"
    ped = tmp_path / "t" / "pedacos-fala"

    def rodou(**kw) -> int:
        antes = len(falso.chamadas)
        transcricao.transcrever_fonte(wav, saida, **kw)
        return len(falso.chamadas) - antes

    assert rodou(pedaco_s=2) == 2
    assert rodou(pedaco_s=2) == 0  # nada mudou: reaproveita
    assert rodou(pedaco_s=2, nomes=["Zé"]) == 2
    assert falso.chamadas[-1][1]["initial_prompt"].endswith("Zé")
    assert rodou(pedaco_s=2, nomes=["Zé"], modelo="medium") == 2
    assert falso.kw_init["nome"] == "medium"
    assert rodou(pedaco_s=4, nomes=["Zé"], modelo="medium") == 1
    assert sorted(a.name for a in ped.glob("0*.json")) == ["000.json"]  # sem pedaço velho do tamanho anterior
    _wav(wav, np.zeros(SR * 4) + 0.001)  # o áudio mudou (outro atraso na sincronia, por exemplo)
    assert rodou(pedaco_s=4, nomes=["Zé"], modelo="medium") == 1


def test_sem_modelo_sem_permissao(bora_home_tmp, monkeypatch, tmp_path):
    monkeypatch.setattr(transcricao, "WhisperModel", ModeloFalso)
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 2))
    with pytest.raises(ErroBora, match="permissão") as e:
        transcricao.transcrever_fonte(wav, tmp_path / "p.json")
    assert "460" in str(e.value)


def test_buracos_com_voz(tmp_path):
    t = np.arange(SR * 4) / SR
    x = np.where((t >= 1.0) & (t < 2.0), 0.3 * np.sin(2 * np.pi * 300 * t), 0.0)
    wav = _wav(tmp_path / "f.wav", x)
    palavras = [{"palavra": "a", "ini": 0.2, "fim": 0.9, "prob": 1.0}]
    b = transcricao.buracos_com_voz(palavras, wav)
    assert len(b) == 1
    assert b[0][0] == pytest.approx(1.0, abs=0.1) and b[0][1] == pytest.approx(2.0, abs=0.1)
    cobertas = palavras + [{"palavra": "b", "ini": 1.0, "fim": 2.0, "prob": 1.0}]
    assert transcricao.buracos_com_voz(cobertas, wav) == []


def test_respiracao_e_ruido_nao_sao_buraco_com_voz(tmp_path):
    # sala barulhenta (ruído a -45 dB em toda parte) e uma respiração forte (ruído grave, sem voz, a -30 dB) sem
    # palavra: não é fala, não volta pro Whisper. A fala de verdade (tom de 150 Hz) sem palavra é buraco
    rng = np.random.default_rng(4)
    t = np.arange(SR * 6) / SR
    x = rng.normal(0, 10 ** (-45 / 20), len(t))
    resp = (t >= 1.0) & (t < 1.8)
    grave = np.convolve(rng.normal(0, 1, len(t)), np.ones(40) / 40, mode="same")
    x[resp] += grave[resp] / np.std(grave[resp]) * 10 ** (-30 / 20)
    voz = (t >= 3.0) & (t < 4.0)
    x[voz] += 0.3 * np.sin(2 * np.pi * 150 * t[voz])
    wav = _wav(tmp_path / "f.wav", x)
    b = transcricao.buracos_com_voz([], wav)
    assert len(b) == 1 and b[0][0] == pytest.approx(3.0, abs=0.1) and b[0][1] == pytest.approx(4.0, abs=0.1)


def test_buraco_e_retranscrito(falso, tmp_path):
    t = np.arange(SR * 4) / SR
    x = np.where((t >= 2.0) & (t < 3.0), 0.3 * np.sin(2 * np.pi * 300 * t), 0.0)
    wav = _wav(tmp_path / "fala.wav", x)
    pal = transcricao.transcrever_fonte(wav, tmp_path / "p.json", pedaco_s=300)
    # 1 pedaço + 1 re-transcrição do buraco (1,5 a 3,5 s), palavras somadas a 1,5 s
    assert len(falso.chamadas) == 2
    assert any(p["ini"] == pytest.approx(2.0) for p in pal)


def test_medir_ritmo_enxuto():
    pal = [{"palavra": "x", "ini": i * 0.5, "fim": i * 0.5 + 0.3, "prob": 1.0} for i in range(20)]
    r = transcricao.medir_ritmo(pal)
    assert r["ritmo_sugerido"] == "enxuto"
    assert r["pausa_mediana_s"] == pytest.approx(0.2, abs=0.01)
    assert r["palavras_por_min"] > 100


def test_medir_ritmo_respirado_ignora_pausa_longa():
    pal, t = [], 0.0
    for i in range(30):
        pal.append({"palavra": "x", "ini": t, "fim": t + 0.3, "prob": 1.0})
        t += 0.3 + (3.0 if i == 5 else 0.6)
    r = transcricao.medir_ritmo(pal)
    assert r["ritmo_sugerido"] == "respirado"
    assert r["pausa_p90_s"] == pytest.approx(0.6, abs=0.01)


def test_preparar_audio_externo_sem_sincronizar(bora_home_tmp, tmp_path):
    from bora_lib import projeto
    from conftest import gerar_clipe
    clipe = gerar_clipe(tmp_path / "v.mp4", dur=3)
    ext = gerar_clipe(tmp_path / "e.mp4", dur=3)
    p = projeto.criar("teste", "canal", [clipe], audio_externo=ext)
    with pytest.raises(ErroBora, match="sincronizar"):
        transcricao.preparar_audio(p)


def test_preparar_audio_gera_arquivos(bora_home_tmp, tmp_path):
    from bora_lib import projeto
    from conftest import gerar_clipe
    p = projeto.criar("teste", "canal", [gerar_clipe(tmp_path / "v.mp4", dur=3)])
    r = transcricao.preparar_audio(p)
    with wave.open(str(r["audio-f1"])) as w:
        assert (w.getframerate(), w.getnchannels()) == (48000, 2)
    with wave.open(str(r["fala-f1"])) as w:
        assert (w.getframerate(), w.getnchannels()) == (16000, 1)


def test_emenda_palavra_nao_some_nem_duplica(bora_home_tmp, monkeypatch, tmp_path):
    (bora_home_tmp / "modelos" / "models--Systran--faster-whisper-small").mkdir(parents=True)
    chamadas = []

    class Emenda:
        def __init__(self, nome, **kw):
            pass

        def transcribe(self, audio, **kw):
            chamadas.append(len(audio))
            if len(chamadas) == 1:  # pedaço 0 (vai até 303 s): palavra na emenda + palavra na sobreposição
                ws = [_palavra(" emenda", 299.6, 300.4), _palavra(" repetida", 301.0, 301.4)]
            else:  # pedaço 1 começa em 300 s: vê a mesma palavra da sobreposição em 1,0 s
                ws = [_palavra(" repetida", 1.0, 1.4), _palavra(" fim", 3.0, 3.3)]
            return iter([SimpleNamespace(words=ws)]), SimpleNamespace()

    monkeypatch.setattr(transcricao, "WhisperModel", Emenda)
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 305))
    pal = transcricao.transcrever_fonte(wav, tmp_path / "p.json", pedaco_s=300)
    assert chamadas[0] == SR * 303 and chamadas[1] == SR * 5
    assert [(w["palavra"], round(w["ini"], 1)) for w in pal] == [("emenda", 299.6), ("repetida", 301.0), ("fim", 303.0)]


def test_sem_permissao_passa_local_files_only(falso, tmp_path):
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 2))
    transcricao.transcrever_fonte(wav, tmp_path / "p.json")
    assert falso.kw_init["local_files_only"] is True
    wav2 = _wav(tmp_path / "outra.wav", np.zeros(SR * 2))
    transcricao.transcrever_fonte(wav2, tmp_path / "q.json", permitir_download=True)
    assert falso.kw_init["local_files_only"] is False


def test_cache_incompleto_vira_erro_em_portugues(bora_home_tmp, monkeypatch, tmp_path):
    (bora_home_tmp / "modelos" / "models--Systran--faster-whisper-small").mkdir(parents=True)

    def quebra(*a, **kw):
        raise OSError("arquivo faltando")

    monkeypatch.setattr(transcricao, "WhisperModel", quebra)
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 2))
    with pytest.raises(ErroBora, match="--permitir-download"):
        transcricao.transcrever_fonte(wav, tmp_path / "p.json")


def test_cli_json_stdout_so_json(falso, bora_home_tmp, tmp_path, capsys):
    import bora
    from bora_lib import projeto
    from conftest import gerar_clipe
    projeto.criar("cli", "canal", [gerar_clipe(tmp_path / "v.mp4", dur=3)])
    assert bora.main(["--json", "transcrever", "--projeto", "cli"]) == 0
    saida = capsys.readouterr()
    assert json.loads(saida.out)["palavras"] >= 1
    assert "pedaço 1 de" in saida.err
    assert projeto.carregar(projeto.pasta_projeto("cli")).modelo_transcricao == "small"  # a revisão usa o mesmo (I5)


def test_emenda_fragmento_da_mesma_palavra_nao_duplica(falso, tmp_path, monkeypatch):
    class Frag(ModeloFalso):
        def transcribe(self, audio, **kw):
            ModeloFalso.chamadas.append(1)
            n = len(ModeloFalso.chamadas)
            ws = [_palavra(" inteira", 1.6, 2.4)] if n == 1 else [_palavra(" teira", 0.1, 0.4), _palavra(" outra", 1.0, 1.3)]
            return iter([SimpleNamespace(words=ws)]), SimpleNamespace()

    monkeypatch.setattr(transcricao, "WhisperModel", Frag)
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 4))
    pal = transcricao.transcrever_fonte(wav, tmp_path / "p.json", pedaco_s=2)
    assert [w["palavra"] for w in pal] == ["inteira", "outra"]


def _clipe_deslocado(tmp_path, nome, atraso_audio=0.0, atraso_video=0.0):
    """Vídeo de 5 s (30 fps) e áudio com um bipe em 1,0 s do relógio do próprio áudio, juntados com -itsoffset."""
    import subprocess
    a, v = tmp_path / f"{nome}-a.m4a", tmp_path / f"{nome}-v.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "aevalsrc='0.5*sin(2*PI*1000*t)*between(t,1.0,1.1)':s=48000:d=5", "-c:a", "aac", str(a)],
                   check=True, capture_output=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=5",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(v)], check=True, capture_output=True)
    saida = tmp_path / f"{nome} é.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-itsoffset", str(atraso_video), "-i", str(v),
                    "-itsoffset", str(atraso_audio), "-i", str(a), "-map", "0:v", "-map", "1:a", "-c", "copy", str(saida)],
                   check=True, capture_output=True)
    return saida


def _bipe(wav) -> float:
    with wave.open(str(wav), "rb") as w:
        sr, ch = w.getframerate(), w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, ch)[:, 0]
    return int(np.nonzero(np.abs(x.astype(int)) > 3000)[0][0]) / sr


@pytest.mark.parametrize("atraso_audio, atraso_video, bipe", [(0.48, 0.0, 1.48), (0.0, 0.3, 0.7)])
def test_audio_que_comeca_fora_do_video_fica_no_lugar(bora_home_tmp, tmp_path, atraso_audio, atraso_video, bipe):
    # I2: o áudio que começa 0,48 s depois do vídeo virava um WAV 0,48 s adiantado (a voz saía antes da boca no
    # vídeo final e a revisão não via). O WAV de trabalho começa no 1º quadro do vídeo, com o buraco preenchido.
    from bora_lib import edl, projeto
    from bora_lib.edl import Segmento
    from bora_lib.midia import Info
    clipe = _clipe_deslocado(tmp_path, "c", atraso_audio, atraso_video)
    p = projeto.criar("deslocado", "canal", [clipe])
    info = p.fontes[0].info
    assert info["ini_video"] == pytest.approx(atraso_video, abs=0.01)
    assert info["ini_audio"][0] >= atraso_audio - 0.03
    r = transcricao.preparar_audio(p)
    assert _bipe(r["audio-f1"]) == pytest.approx(bipe, abs=0.01)
    assert _bipe(r["fala-f1"]) == pytest.approx(bipe, abs=0.01)
    # a voz cortada (quadros 15 a 120 = 0,5 s a 4,0 s) fica alinhada com a imagem
    voz = edl.cortar_audio([Segmento("f1", 15, 120)], {"f1": r["audio-f1"]}, {"f1": Info.de_dict(info)},
                           tmp_path / "voz.wav")
    assert _bipe(voz) == pytest.approx(bipe - 0.5, abs=0.01)


def test_pedacos_gravados_de_uma_vez_e_pedaco_estragado_e_refeito(falso, tmp_path, monkeypatch):
    # R20.2: pedaço gravado pela metade (PC desligou) quebrava a retomada com erro de JSON; agora é refeito
    import os
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 4))
    ped = tmp_path / "t" / "pedacos-fala"
    feitos, original = [], os.replace
    monkeypatch.setattr(os, "replace", lambda a, b, *r, **k: feitos.append(os.path.basename(str(b))) or original(a, b, *r, **k))
    transcricao.transcrever_fonte(wav, tmp_path / "t" / "p.json", pedaco_s=2)
    assert {"000.json", "001.json", "buracos-3.json", "p.json"} <= set(feitos)
    (ped / "001.json").write_text('[{"palavra": "pela met', encoding="utf-8")
    falso.chamadas.clear()
    pal = transcricao.transcrever_fonte(wav, tmp_path / "t" / "p.json", pedaco_s=2)
    assert len(falso.chamadas) == 1 and len(pal) == 4


def test_modelo_usa_cache_do_hf_na_pasta_bora_sem_telemetria(falso, bora_home_tmp, tmp_path, monkeypatch):
    # R20.15: o cache do Hugging Face ia para a pasta do usuário e a telemetria ficava ligada
    import os
    monkeypatch.delenv("HF_HOME", raising=False)
    monkeypatch.delenv("HF_HUB_DISABLE_TELEMETRY", raising=False)
    wav = _wav(tmp_path / "fala.wav", np.zeros(SR * 2))
    transcricao.transcrever_fonte(wav, tmp_path / "p.json")
    assert os.environ["HF_HOME"] == str(bora_home_tmp / "modelos" / "hf-cache")
    assert os.environ["HF_HUB_DISABLE_TELEMETRY"] == "1"
    assert falso.kw_init["download_root"] == str(bora_home_tmp / "modelos") and falso.kw_init["local_files_only"]


def test_palavra_esticada_so_encolhe_se_escondia_fala():
    base = [{"palavra": "live", "ini": 1.0, "fim": 4.7}, {"palavra": "dentro", "ini": 4.7, "fim": 5.0}]
    ps, antes = transcricao._encolher_esticadas(base)
    assert ps[0]["fim"] == 1.8 and antes == {0: 4.7} and base[0]["fim"] == 4.7
    fala = [{"palavra": "no", "ini": 2.2, "fim": 2.4}, {"palavra": "domingo", "ini": 2.4, "fim": 2.9}]
    assert transcricao._desfazer_esticadas(ps, antes, fala) == fala and ps[0]["fim"] == 1.8
    eco = [{"palavra": "Live.", "ini": 2.2, "fim": 2.4}]
    assert transcricao._desfazer_esticadas(ps, antes, eco) == [] and ps[0]["fim"] == 4.7


def test_silencio_dentro_de_palavra_esticada_sai(tmp_path):
    sr = 16000
    x = np.random.default_rng(1).normal(0, .0005, sr * 6)
    for a, b in ((1.0, 1.5), (4.0, 4.4), (4.5, 5.5)):
        x[int(a * sr):int(b * sr)] = .3 * np.sin(np.arange(int(b * sr) - int(a * sr)) * .2)
    wav = tmp_path / "f.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    ps = [{"palavra": "Bernardo,", "ini": 1.0, "fim": 3.2}, {"palavra": "em", "ini": 3.2, "fim": 4.4}, {"palavra": "loooongo", "ini": 4.5, "fim": 5.5}]
    r = transcricao._tirar_silencio_de_dentro(ps, wav)
    assert abs(r[0]["fim"] - 1.53) < .03 and abs(r[1]["ini"] - 3.97) < .03 and r[2] == ps[2] and ps[0]["fim"] == 3.2
