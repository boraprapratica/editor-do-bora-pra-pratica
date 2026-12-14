import wave

import numpy as np
import pytest

from bora_lib import sincronia
from bora_lib.caminhos import ErroBora

SR = 8000


def _sinal(dur_s, semente=1):
    """Rajadas de ruído de volumes variados, como fala."""
    rng = np.random.default_rng(semente)
    n = int(dur_s * SR)
    x = np.zeros(n, dtype=np.float32)
    pos = 0
    while pos < n:
        dur = int(rng.uniform(0.05, 0.6) * SR)
        amp = rng.uniform(0.05, 0.9)
        x[pos:pos + dur] = rng.standard_normal(min(dur, n - pos)) * amp
        pos += dur + int(rng.uniform(0.05, 0.5) * SR)
    return x


def _externo(ref, offset, deriva, dur_s):
    """t_externo = offset + t_video * (1 + deriva): amostra do externo no tempo te vem de ref em (te-offset)/(1+deriva)."""
    te = np.arange(int(dur_s * SR)) / SR
    tv = (te - offset) / (1 + deriva)
    return np.interp(tv * SR, np.arange(len(ref)), ref, left=0.0, right=0.0).astype(np.float32)


@pytest.mark.parametrize("offset", [0.537, -0.8])
def test_medir_offset_e_deriva(offset):
    ref = _sinal(120)
    ext = _externo(ref, offset, 233e-6, 122)
    o, d = sincronia.medir(ref, ext, SR)
    assert abs(o - offset) < 0.002
    assert abs(d - 233e-6) < 20e-6


def test_medir_sem_correlacao_da_erro_em_portugues():
    with pytest.raises(ErroBora, match="palma"):
        sincronia.medir(_sinal(60, 1), _sinal(60, 2), SR)


def _escrever_wav(caminho, x, sr, canais=1):
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(canais)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def test_alinhar_duracao(tmp_path):
    ext = tmp_path / "ext.wav"
    _escrever_wav(ext, _sinal(25), SR)
    saida = sincronia.alinhar(ext, tmp_path / "sai.wav", 0.5, 100e-6, 30.0)
    with wave.open(str(saida), "rb") as w:
        assert w.getnframes() == round(30.0 * 48000)
        assert w.getframerate() == 48000 and w.getnchannels() == 2 and w.getsampwidth() == 2


def test_alinhar_poe_o_som_no_tempo_do_video(tmp_path):
    ext = tmp_path / "ext.wav"
    x = np.zeros(10 * SR, dtype=np.float32)
    x[3 * SR:3 * SR + 800] = 0.5  # pulso em t_externo = 3 s
    _escrever_wav(ext, x, SR)
    saida = sincronia.alinhar(ext, tmp_path / "sai.wav", 1.0, 0.0, 5.0)  # no vídeo: 2 s
    with wave.open(str(saida), "rb") as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2)[:, 0]
    ativo = np.nonzero(np.abs(a) > 1000)[0]
    assert abs(ativo[0] / 48000 - 2.0) < 0.002
    assert np.all(a[int(4.5 * 48000):] == 0)  # fora da cobertura: silêncio


def test_cli_sincronizar_grava_no_projeto(bora_home_tmp, tmp_path, capsys):
    import subprocess

    import bora
    from bora_lib import projeto

    x = _sinal(30)
    _escrever_wav(tmp_path / "voz.wav", x, SR)
    _escrever_wav(tmp_path / "mic.wav", np.concatenate([np.zeros(int(0.5 * SR), np.float32), x]), SR)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=30",
                    "-i", str(tmp_path / "voz.wav"), "-c:v", "libx264", "-c:a", "aac", "-shortest",
                    str(tmp_path / "cel ç.mp4")], check=True)
    p = projeto.criar("sinc", "c", [tmp_path / "cel ç.mp4"], tmp_path / "mic.wav")
    assert bora.main(["sincronizar", "--projeto", "sinc"]) == 0
    saida = capsys.readouterr().out
    assert "atraso" in saida and "ppm" in saida
    ext = projeto.carregar(p.pasta).fontes[0].audio_externo
    assert abs(ext["offset_s"] - 0.5) < 0.005
    assert projeto.carregar(p.pasta).etapas["sincronia"] == "feito"
    assert not list((p.pasta / "trabalho").glob("*_sinc_*"))  # os WAVs da medida não ficam ocupando o disco


def test_video_sem_som_com_audio_a_parte(bora_home_tmp, tmp_path, capsys):
    # I4: vídeo mudo + áudio à parte era beco sem saída: o 'novo' pedia --audio, o 'sincronizar' recusava (não tem
    # som para comparar) e o 'transcrever' exigia a sincronia. Agora: atraso 0 com aviso, ou o que a pessoa disser.
    import json

    import bora
    from bora_lib import projeto, transcricao
    from conftest import gerar_clipe
    video = gerar_clipe(tmp_path / "mudo é.mp4", fps="30/1", dur=3, faixas_audio=0)
    _escrever_wav(tmp_path / "mic.wav", _sinal(4), SR)
    p = projeto.criar("mudo", "c", [video], tmp_path / "mic.wav")
    assert bora.main(["sincronizar", "--projeto", "mudo"]) == 0
    out = capsys.readouterr().out
    assert "sem som" in out and "--atraso-ms" in out
    p = projeto.carregar(p.pasta)
    assert p.fontes[0].audio_externo["offset_s"] == 0.0 and p.etapas["sincronia"] == "feito"
    assert bora.main(["--json", "sincronizar", "--projeto", "mudo", "--atraso-ms", "250"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["fontes"][0]["atraso_ms"] == 250 and r["fontes"][0]["medido"] is False and r["avisos"]
    p = projeto.carregar(p.pasta)
    assert p.fontes[0].audio_externo["offset_s"] == pytest.approx(0.25)
    audio = transcricao.preparar_audio(p)["audio-f1"]
    with wave.open(str(audio), "rb") as w:
        assert abs(w.getnframes() - round(p.fontes[0].info["dur"] * 48000)) <= 1


def test_consenso_aceita_som_diferente_e_recusa_atraso_errado():
    """Celular longe e microfone perto: cada trecho sozinho é fraco, mas todos concordam."""
    ref = _sinal(150, 3)
    ext = _externo(ref, 3.0, 50e-6, 156)
    rng = np.random.default_rng(5)
    ext = ext + rng.normal(0, np.abs(ext).mean() * 1.5, len(ext)).astype(np.float32)
    a, fs = sincronia._envelope(ref, SR)
    b, _ = sincronia._envelope(ext, SR)
    o, d = sincronia._por_consenso(a, b, fs, 3.0, 1.0, 148.0)
    assert abs(o - 3.0) < .01 and abs(d - 50e-6) < 60e-6
    with pytest.raises(sincronia.ErroBora):
        sincronia._por_consenso(a, b, fs, 20.0, 1.0, 130.0)
