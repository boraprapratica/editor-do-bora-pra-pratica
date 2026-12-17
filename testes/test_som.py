import json
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

from bora_lib import som
from bora_lib.caminhos import ErroBora


def _ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True, capture_output=True)


def _amostras(arq: Path) -> int:
    with wave.open(str(arq), "rb") as w:
        return w.getnframes()


def _ler(arq: Path) -> np.ndarray:
    """Canal esquerdo como float, 48 kHz."""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(arq), "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype="<f4")


def _nivel_db(sinal: np.ndarray, ini: float, fim: float, freq: float) -> float:
    trecho = sinal[int(ini * 48000):int(fim * 48000)]
    trecho = trecho * np.hanning(len(trecho))
    espectro = np.abs(np.fft.rfft(trecho))
    freqs = np.fft.rfftfreq(len(trecho), 1 / 48000)
    banda = espectro[np.abs(freqs - freq) < 15]
    return 20 * np.log10(banda.max() + 1e-12)


def _wav(arq: Path, lavfi: str, dur: float) -> Path:
    _ff("-f", "lavfi", "-i", lavfi, "-t", str(dur), "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(arq))
    return arq


@pytest.fixture
def voz_ruido(tmp_path):
    return _wav(tmp_path / "voz ruído.wav", "anoisesrc=color=pink:amplitude=0.05:sample_rate=48000,tremolo=f=3:d=0.5", 6)


def test_normalizar_alvo(tmp_path, voz_ruido):
    saida = som.normalizar(voz_ruido, tmp_path / "norm.wav")
    lufs, pico = som.medir_lufs(saida)
    assert -15.0 <= lufs <= -13.0
    assert pico <= -1.3
    assert _amostras(saida) == _amostras(voz_ruido)


def test_ducking(tmp_path):
    voz = _wav(tmp_path / "voz.wav", "sine=f=1000:sample_rate=48000,volume='if(lt(t,5),2.4,0)':eval=frame", 10)
    musica = _wav(tmp_path / "música.wav", "sine=f=200:sample_rate=48000,volume=2.4", 10)
    saida = som.mixar(voz, musica, tmp_path / "mix.wav", musica_db=-14, fim_ultima_palavra=9.9)
    mix = _ler(saida)
    com_voz = _nivel_db(mix, 2.0, 3.5, 200)
    sem_voz = _nivel_db(mix, 6.0, 7.5, 200)
    assert sem_voz - com_voz >= 6.0
    assert len(mix) == _amostras(voz)


def test_musica_curta_repete_e_some_no_fim(tmp_path):
    voz = _wav(tmp_path / "voz.wav", "sine=f=1000:sample_rate=48000,volume=1.6", 14)
    musica = _wav(tmp_path / "curta.wav", "sine=f=200:sample_rate=48000,volume=2.4", 5)
    saida = som.mixar(voz, musica, tmp_path / "mix.wav", musica_db=-14, fim_ultima_palavra=13.5)
    mix = _ler(saida)
    assert len(mix) == _amostras(voz)
    meio = _nivel_db(mix, 2.0, 3.5, 200)
    # a música repete sem buraco: mais adiante (depois da emenda em ~5 s) o nível é parecido
    assert abs(_nivel_db(mix, 8.0, 9.5, 200) - meio) < 3
    # o fade de 2 s termina no fim do arquivo (12 s a 14 s): a janela final é bem mais baixa
    assert _nivel_db(mix, 12.5, 14.0, 200) < meio - 6


def test_sem_musica_so_voz(tmp_path, voz_ruido):
    saida = som.mixar(voz_ruido, None, tmp_path / "mix.wav", musica_db=-14, fim_ultima_palavra=5.0)
    a, b = _ler(voz_ruido), _ler(saida)
    assert len(a) == len(b)
    assert np.max(np.abs(a - b)) < 1e-3


def test_limpar_voz_tira_grave(tmp_path):
    # ronco grave (40 Hz) junto da "voz" (1 kHz): o ronco cai bem mais que a voz (o volume geral muda com o compressor)
    entrada = _wav(tmp_path / "grave.wav", "aevalsrc='0.4*sin(2*PI*40*t)+0.2*sin(2*PI*1000*t)':s=48000", 3)
    saida = som.limpar_voz(entrada, tmp_path / "limpa.wav")
    antes, depois = _ler(entrada), _ler(saida)
    queda_ronco = _nivel_db(antes, 0.5, 2.5, 40) - _nivel_db(depois, 0.5, 2.5, 40)
    queda_voz = _nivel_db(antes, 0.5, 2.5, 1000) - _nivel_db(depois, 0.5, 2.5, 1000)
    assert queda_ronco > queda_voz + 6
    assert _amostras(saida) == _amostras(entrada)


def test_medir_lufs_silencio(tmp_path):
    arq = _wav(tmp_path / "mudo.wav", "anullsrc=r=48000:cl=stereo", 2)
    lufs, _ = som.medir_lufs(arq)
    assert lufs <= -60


def _projeto(bora_home_tmp, musica_flag=True):
    from bora_lib import estilo as est
    from bora_lib.projeto import Projeto
    from bora_lib.caminhos import pasta_projeto, pasta_canal
    e = est.carregar_preset("bora")
    e.musica = musica_flag
    e.musica_db = -14
    canal = pasta_canal("canal teste")
    canal.mkdir(parents=True)
    (canal / "estilo.json").write_text(json.dumps(__import__("dataclasses").asdict(e)), encoding="utf-8")
    pasta = pasta_projeto("meu vídeo")
    (pasta / "trabalho").mkdir(parents=True)
    (pasta / "musica").mkdir()
    p = Projeto(nome="meu vídeo", pasta=pasta, canal="canal teste")
    p.salvar()
    _wav(pasta / "trabalho" / "voz.wav", "anoisesrc=color=pink:amplitude=0.05:sample_rate=48000,tremolo=f=3:d=0.5", 4)
    (pasta / "trabalho" / "palavras-saida.json").write_text(
        json.dumps([{"texto": "oi", "ini": 0.1, "fim": 3.0}], ensure_ascii=False), encoding="utf-8")
    return p


def test_pipeline_sem_musica_na_pasta_avisa_e_segue(bora_home_tmp, capsys):
    p = _projeto(bora_home_tmp)
    r = som.processar(p)
    err = capsys.readouterr().err
    assert "musica ouvir" in err
    assert r["musica"] is None
    assert _amostras(p.caminho("trabalho/mix.wav")) == _amostras(p.caminho("trabalho/voz.wav"))
    lufs, pico = som.medir_lufs(p.caminho("trabalho/mix.wav"))
    assert -15 <= lufs <= -13 and pico <= -1.3


def test_pipeline_com_musica(bora_home_tmp):
    p = _projeto(bora_home_tmp)
    _wav(p.caminho("musica/faixa.wav"), "sine=f=300:sample_rate=48000,volume=0.3", 2)
    r = som.processar(p)
    assert r["musica"].endswith("faixa.wav")
    assert _amostras(p.caminho("trabalho/mix.wav")) == _amostras(p.caminho("trabalho/voz.wav"))
    assert not p.caminho("trabalho/mix-bruto.wav").exists()
    assert not p.caminho("trabalho/voz-limpa.wav").exists()  # R20.9: temporário grande apagado depois de usar
    # R20.6: o som anota se a música entrou mesmo na mistura (os créditos do vídeo final dependem disso)
    assert json.loads(p.caminho("trabalho/som.json").read_text(encoding="utf-8"))["musica"] == "faixa.wav"
    lufs, pico = som.medir_lufs(p.caminho("trabalho/mix.wav"))
    assert -15 <= lufs <= -13 and pico <= -1.3


def test_medir_como_aac_ve_o_pico_do_video_final(tmp_path):
    # o AAC passa do pico do WAV (dente de serra: -1,5 dBTP no WAV, perto de 0 no AAC); a medida é a do AAC
    v = _wav(tmp_path / "dente serra.wav",
             "aevalsrc='0.6*(2*mod(220*t,1)-1)*gt(sin(2*PI*2*t),0.9)+0.02*sin(2*PI*300*t)':s=48000", 6)
    n = som.normalizar(v, tmp_path / "norm.wav")
    _, pico_wav = som.medir_lufs(n)
    lufs, pico = som.medir_como_aac(n)
    assert pico > pico_wav + 0.5
    assert -15 <= lufs <= -13
    assert sorted(x.name for x in tmp_path.iterdir()) == ["dente serra.wav", "norm.wav"]  # não deixa sobra


def test_pico_confere_depois_do_aac(bora_home_tmp, monkeypatch):
    # caso real (teste de ponta a ponta): mix.wav em -1,5 dBTP virou -0,8 dBTP no MP4, porque o AAC passa do pico.
    # Aqui o "AAC" é simulado com +0,7 dB de pico: o som tem de baixar o teto até o vídeo final ficar no limite,
    # sem perder o volume (-14 LUFS), e contar o pico do vídeo final.
    p = _projeto(bora_home_tmp, musica_flag=False)
    monkeypatch.setattr(som, "medir_como_aac", lambda arq: (lambda l, pk: (l, pk + 0.7))(*som.medir_lufs(arq)))
    r = som.processar(p)
    lufs_wav, pico_wav = som.medir_lufs(p.caminho("trabalho/mix.wav"))
    assert r["pico_dbtp"] <= som.PICO_DBTP + 0.2
    assert pico_wav <= som.PICO_DBTP - 0.5
    assert -14.5 <= lufs_wav <= -13.5 and -14.5 <= r["lufs"] <= -13.5
    assert r["avisos"] == []
    assert _amostras(p.caminho("trabalho/mix.wav")) == _amostras(p.caminho("trabalho/voz.wav"))
    assert not p.caminho("trabalho/mix-bruto.wav").exists()


def test_ducking_voz_baixa(tmp_path):
    # voz a ~-36 dBFS: sem igualar a chave, o limiar 0.03 nunca dispararia
    voz = _wav(tmp_path / "voz.wav", "sine=f=1000:sample_rate=48000,volume='if(lt(t,5),0.15,0)':eval=frame", 10)
    musica = _wav(tmp_path / "m.wav", "sine=f=200:sample_rate=48000,volume=2.4", 10)
    mix = _ler(som.mixar(voz, musica, tmp_path / "mix.wav", musica_db=-14, fim_ultima_palavra=9.9))
    assert _nivel_db(mix, 6.0, 7.5, 200) - _nivel_db(mix, 2.0, 3.5, 200) >= 6.0


def test_creditos(bora_home_tmp):
    p = _projeto(bora_home_tmp)
    assert "créditos" in som.creditos_musica(p).lower() or "credito" in som.creditos_musica(p).lower()
    p.caminho("musica/creditos.txt").write_text("Música: Fulano - Canção\n", encoding="utf-8")
    assert "Fulano" in som.creditos_musica(p)


def _f32(arq: Path) -> np.ndarray:
    """Canal esquerdo cru (sem reamostrar)."""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(arq), "-map_channel", "0.0.0", "-f", "f32le", "-"],
                       capture_output=True)
    if r.returncode:
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(arq), "-af", "pan=mono|c0=c0", "-f", "f32le", "-"],
                           capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype="<f4").astype(float)


def test_musica_curta_repete_sem_cadeia_de_copias(tmp_path, monkeypatch):
    # R20.8: a repetição era asplit + acrossfade em cadeia, que guardava a música inteira de saída na memória.
    # Agora: um laço (a música com o fim já misturado no começo) repetido com -stream_loop; mesmo som, mesmo tamanho.
    musica = _wav(tmp_path / "curta.wav", "aevalsrc='0.3*sin(2*PI*220*t)*(1+t)/3':s=48000", 2)
    comandos = []
    original = som.rodar

    def espia(cmd, **kw):
        texto = " ".join(str(c) for c in cmd)
        for c in cmd:
            if str(c).endswith(".txt") and Path(str(c)).exists():
                texto += " " + Path(str(c)).read_text(encoding="utf-8")
        comandos.append(texto)
        return original(cmd, **kw)

    monkeypatch.setattr(som, "rodar", espia)
    saida = tmp_path / "m.wav"
    assert som._preparar_musica(musica, 30.0, saida)["modo"] == "repete"  # curta demais pra achar um salto
    assert not any("asplit" in c for c in comandos)
    y = _f32(saida)
    assert len(y) == 30 * 48000
    # referência: começo + (meio + fim misturado no começo) repetido; crossfade de min(3 s, d/3)
    m = _f32(musica)
    ns = round(min(som.CROSSFADE, 2 / 3) * 48000)
    i = np.arange(ns)
    x = m[len(m) - ns:] * (ns - 1 - i) / ns + m[:ns] * i / ns
    laco = np.concatenate([m[ns:len(m) - ns], x])
    ref = np.concatenate([m[:ns]] + [laco] * 30)[:30 * 48000]
    assert np.max(np.abs(y - ref)) < 2e-3
    assert sorted(a.name for a in tmp_path.iterdir()) == ["curta.wav", "m.wav"]  # sem sobra


def _fala_falsa(arq, ruido, dur=6.0):
    """Tom que liga e desliga (a "fala") com chiado por baixo, a 48 kHz."""
    import wave
    import numpy as np
    n = int(48000 * dur)
    t = np.arange(n) / 48000
    fala = .3 * np.sin(2 * np.pi * 300 * t) * (np.floor(t * 2) % 2 == 0)
    x = fala + ruido * np.random.default_rng(1).normal(size=n)
    with wave.open(str(arq), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return fala


def test_chiado_sai_sem_atrasar_a_voz(tmp_path):
    import subprocess
    import numpy as np
    from bora_lib import som
    arq = tmp_path / "v.wav"
    fala = _fala_falsa(arq, .01)
    filtro, fez = som.filtro_de_chiado(arq)
    assert "afftdn" in filtro and "chiado" in fez
    y = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(arq), "-af", filtro, "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
    assert len(y) == len(fala)
    assert np.std(y[26000:46000]) < .65 * .01  # o respiro ficou mais limpo
    erro = [np.std(np.roll(y, d)[2000:-2000] - fala[2000:-2000]) for d in (-24, 0, 24)]
    assert min(erro) == erro[1]  # no lugar certo, com folga de meio milissegundo


def test_gravacao_limpa_ou_com_musica_alta_nao_muda(tmp_path):
    from bora_lib import som
    _fala_falsa(tmp_path / "limpa.wav", .0002)
    _fala_falsa(tmp_path / "alta.wav", .12)
    assert som.filtro_de_chiado(tmp_path / "limpa.wav")[0] == ""
    f, fez = som.filtro_de_chiado(tmp_path / "alta.wav")
    assert f == "" and "barulho alto" in fez


def test_musica_mais_baixa_so_no_trecho(tmp_path):
    """A pessoa pede a música 50% mais baixa nos primeiros 4 s: abaixa ali e volta suave, sem mexer no resto."""
    voz = _wav(tmp_path / "voz.wav", "sine=f=1000:sample_rate=48000,volume=0", 10)
    musica = _wav(tmp_path / "música.wav", "sine=f=200:sample_rate=48000,volume=2.4", 10)
    normal = _ler(som.mixar(voz, musica, tmp_path / "a.wav", musica_db=-14, fim_ultima_palavra=9.9))
    baixo = _ler(som.mixar(voz, musica, tmp_path / "b.wav", musica_db=-14, fim_ultima_palavra=9.9,
                           trechos=[{"de": 0, "ate": 4, "volume": 50}]))
    assert -7.5 < _nivel_db(baixo, 0.5, 3.0, 200) - _nivel_db(normal, 0.5, 3.0, 200) < -4.5  # metade = -6 dB
    assert abs(_nivel_db(baixo, 5.5, 8.0, 200) - _nivel_db(normal, 5.5, 8.0, 200)) < 0.5  # depois, igual
    assert len(baixo) == len(normal)


def test_volume_no_trecho_guarda_e_troca(bora_home_tmp):
    p = _projeto(bora_home_tmp)
    som.volume_no_trecho(p, 0, 15, 88)
    som.volume_no_trecho(p, 30, 40, 120)
    ts = som.volume_no_trecho(p, 10, 20, 50)  # pisa no primeiro: fica o novo
    assert ts == [{"de": 10, "ate": 20, "volume": 50}, {"de": 30, "ate": 40, "volume": 120}]
    with pytest.raises(ErroBora):
        som.volume_no_trecho(p, 5, 2, 80)
    assert som.volume_no_trecho(p, limpar=True) == []


def test_pipeline_usa_os_trechos(bora_home_tmp):
    p = _projeto(bora_home_tmp)
    _wav(p.caminho("musica/faixa.wav"), "sine=f=300:sample_rate=48000,volume=0.3", 2)
    som.volume_no_trecho(p, 0, 2, 88)
    r = som.processar(p)
    assert r["musica"].endswith("faixa.wav")
    assert _amostras(p.caminho("trabalho/mix.wav")) == _amostras(p.caminho("trabalho/voz.wav"))


def test_fundo_alto_com_ia_usa_a_voz_separada(tmp_path, monkeypatch):
    """Com a limpeza com IA, a voz sai da separação (no tamanho exato da entrada) e o redutor de chiado não entra."""
    entrada = tmp_path / "v.wav"
    _fala_falsa(entrada, .01)
    chamadas = []

    def separar(e, s):
        chamadas.append(e)
        _wav(Path(s), "sine=f=300:sample_rate=44100,volume=0.3", 5.9)  # a IA devolve a 44,1 kHz, quase do mesmo tamanho
        return Path(s)

    monkeypatch.setattr(som, "tem_limpeza_ia", lambda: True)
    monkeypatch.setattr(som, "separar_voz", separar)
    saida = som.limpar_voz(entrada, tmp_path / "limpa.wav")
    assert chamadas == [entrada]
    assert _amostras(saida) == _amostras(entrada)
    assert not list(tmp_path.glob("*so-voz*"))


def test_ia_que_falha_volta_pra_limpeza_comum(tmp_path, monkeypatch, capsys):
    entrada = tmp_path / "v.wav"
    _fala_falsa(entrada, .01)

    def separar(e, s):
        raise ErroBora("A limpeza com IA não rodou: sem memória.")

    monkeypatch.setattr(som, "tem_limpeza_ia", lambda: True)
    monkeypatch.setattr(som, "separar_voz", separar)
    saida = som.limpar_voz(entrada, tmp_path / "limpa.wav")
    assert _amostras(saida) == _amostras(entrada)
    err = capsys.readouterr().err
    assert "limpeza comum" in err and "tirei o chiado" in err


def test_gravacao_limpa_tambem_passa_pela_ia(tmp_path, monkeypatch):
    # 17/12: a voz sem a IA foi reprovada mesmo com o medidor dizendo "limpa": com a IA instalada, ela roda sempre
    entrada = tmp_path / "v.wav"
    _fala_falsa(entrada, .0002)
    monkeypatch.setattr(som, "tem_limpeza_ia", lambda: True)
    chamou = []

    def separar(e, s):
        chamou.append(e)
        import shutil
        shutil.copy(e, s)
        return s

    monkeypatch.setattr(som, "separar_voz", separar)
    som.limpar_voz(entrada, tmp_path / "limpa.wav")
    assert chamou


def test_sem_ia_sugere_instalar(tmp_path, capsys):
    entrada = tmp_path / "v.wav"
    _fala_falsa(entrada, .01)
    som.limpar_voz(entrada, tmp_path / "limpa.wav")
    assert "--limpeza-ia" in capsys.readouterr().err


@pytest.mark.limpeza_ia
def test_separar_voz_de_verdade(tmp_path):
    """Roda o Demucs de verdade (só se estiver instalado): o chiado entre as falas cai muito."""
    import importlib.util
    if importlib.util.find_spec("demucs") is None:
        pytest.skip("limpeza com IA não instalada")
    entrada = tmp_path / "v ç.wav"
    _fala_falsa(entrada, .01)
    saida = som.limpar_voz(entrada, tmp_path / "limpa.wav")
    y = _ler(saida)
    assert _amostras(saida) == _amostras(entrada)
    assert np.std(y[int(0.55 * 48000):int(0.95 * 48000)]) < .004  # o fundo entre as falas (era .01)


def test_checagem_rapida_ve_comeco_mudo_e_buraco(tmp_path):
    bom = _wav(tmp_path / "bom.wav", "sine=f=300:sample_rate=48000,volume=0.3", 5)
    assert not any("abre" in a or "Silêncio" in a for a in som.checagem_rapida(bom))
    ruim = tmp_path / "ruim.wav"
    _ff("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=1", "-f", "lavfi", "-i", "sine=f=300:sample_rate=48000:duration=2",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=1.5", "-f", "lavfi", "-i", "sine=f=300:sample_rate=48000:duration=3",
        "-filter_complex", "[1]aformat=channel_layouts=stereo,volume=0.3[a];[3]aformat=channel_layouts=stereo,volume=0.3[b];"
        "[0][a][2][b]concat=n=4:v=0:a=1", str(ruim))
    avisos = " ".join(som.checagem_rapida(ruim))
    assert "abre quase mudo" in avisos and "3.0" in avisos


def _voz_com_respiro(arq):
    """'Fala' (300 Hz com harmônicos) alternando forte e fraca, e 'respiração' (chiado agudo) nos buracos."""
    import wave
    n = 48000 * 8
    t = np.arange(n) / 48000
    fase = (t % 1.0)
    forte = (np.floor(t) % 2 == 0)
    fala = (np.sin(2 * np.pi * 300 * t) + .5 * np.sin(2 * np.pi * 600 * t) + .3 * np.sin(2 * np.pi * 1200 * t)) * (fase < .6)
    fala *= np.where(forte, .35, .07)
    ruido = np.random.default_rng(2).normal(size=n)
    respiro = np.convolve(ruido, [1, -1], "same") * .004 * ((fase > .7) & (fase < .95))
    x = fala + respiro
    with wave.open(str(arq), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def _trechos_db(x):
    forte = 20 * np.log10(np.sqrt(np.mean(np.concatenate([x[int((k + .1) * 48000):int((k + .5) * 48000)] for k in (2, 4, 6)]) ** 2)))
    fraca = 20 * np.log10(np.sqrt(np.mean(np.concatenate([x[int((k + .1) * 48000):int((k + .5) * 48000)] for k in (1, 3, 5)]) ** 2)))
    respiro = 20 * np.log10(np.sqrt(np.mean(np.concatenate([x[int((k + .75) * 48000):int((k + .9) * 48000)] for k in range(1, 7)]) ** 2)))
    return forte, fraca, respiro


def test_voz_cheia_iguala_a_fala_sem_subir_a_respiracao(tmp_path):
    entrada = tmp_path / "voz.wav"
    _voz_com_respiro(entrada)
    saida = som.voz_cheia(entrada, tmp_path / "cheia.wav", amostras=48000 * 8)
    assert _amostras(saida) == 48000 * 8
    f0, d0, r0 = _trechos_db(_ler(entrada))
    f1, d1, r1 = _trechos_db(_ler(saida))
    assert (f0 - d0) - (f1 - d1) >= 3  # a parte fraca da fala chega mais perto da forte: voz mais cheia
    assert (d1 - r1) >= (d0 - r0) - 1.5 and (f1 - r1) >= (f0 - r0) - 1.5  # e a respiração não sobe junto
    assert 20 * np.log10(np.abs(_ler(saida)).max()) <= -4.5  # picos perto de -5 dB


def _musica_falsa(arq, dur, cresce_db=0.0, sr=44100):
    """'Música' de teste: batida a 120 bpm (mais forte a cada 4), acordes que trocam a cada 2 s num ciclo de 8 s, e um
    final de verdade (o último acorde soando e caindo por 3 s, depois 1 s de silêncio). 'cresce_db' sobe o meio."""
    import wave
    n = int(dur * sr)
    t = np.arange(n) / sr
    corpo = dur - 4.0
    batida = t % .5
    forte = np.where((t % 2.0) < .5, 1.0, .5)
    bumbo = forte * np.sin(2 * np.pi * 60 * batida) * np.exp(-batida / .05) * (t < corpo)
    raiz = np.array([220, 196, 175, 165])[(t // 2 % 4).astype(int)]
    acorde = .12 * (np.sin(2 * np.pi * raiz * t) + np.sin(2 * np.pi * raiz * 1.5 * t))
    cauda = np.where(t < corpo, 1.0, np.exp(-(t - corpo) / .6)) * (t < dur - 1)
    x = (.5 * bumbo + acorde) * cauda
    if cresce_db:
        meio = (t > dur * .35) & (t < dur * .65)
        x = x * np.where(meio, 10 ** (cresce_db / 20), 1.0)
    x = .5 * x / np.abs(x).max()
    with wave.open(str(arq), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return arq


def _rms_db(x, a, b):
    return 20 * np.log10(np.sqrt(np.mean(x[int(a * 48000):int(b * 48000)] ** 2)) + 1e-12)


def test_musica_longa_corta_o_comeco_e_o_fim_cai_no_fim(tmp_path):
    m = _musica_falsa(tmp_path / "longa.wav", 60.0)
    plano = som.trilha(m, 20.0, tmp_path / "t.wav", lufs_alvo=-30.0)
    y = _ler(tmp_path / "t.wav")
    assert len(y) == 20 * 48000 and plano["modo"] == "corta"
    assert -1.0 <= plano["sobra"] <= 3.0  # o fim natural (56 s) cai no fim do vídeo
    assert 36.0 <= plano["inicio"] <= 38.5 and abs(plano["inicio"] * 2 - round(plano["inicio"] * 2)) < .03  # numa batida
    assert _rms_db(y, 0, .25) > _rms_db(y, 2, 12) - 6  # já começa forte, sem fade de entrada
    assert _rms_db(y, 19.8, 20.0) < _rms_db(y, 2, 12) - 20  # e termina caindo
    assert abs(som.medir_lufs(tmp_path / "t.wav")[0] - (-30.0)) < 1.0


def test_musica_curta_salta_num_ponto_parecido_e_termina_no_fim(tmp_path):
    m = _musica_falsa(tmp_path / "curta.wav", 40.0)
    plano = som.trilha(m, 75.0, tmp_path / "t.wav", lufs_alvo=-30.0)
    y = _ler(tmp_path / "t.wav")
    assert len(y) == 75 * 48000 and plano["modo"] == "salto" and plano["semelhanca"] > .8
    a, b = plano["salto"]
    assert abs(((a - b) / 8.0) - round((a - b) / 8.0)) < .05  # volta um número inteiro de ciclos de acordes
    assert -1.0 <= plano["sobra"] <= 3.0
    seg = [_rms_db(y, k, k + 1) for k in range(73)]
    assert max(seg) - min(seg) < 6  # sem buraco nem pancada na emenda
    assert "fim dela cai no fim do vídeo" in som.texto_trilha(plano)


def test_musica_que_cresce_no_meio_e_nivelada(tmp_path):
    m = _musica_falsa(tmp_path / "cresce.wav", 64.0, cresce_db=12)
    plano = som.trilha(m, 30.0, tmp_path / "t.wav", lufs_alvo=-30.0)
    y = _ler(tmp_path / "t.wav")
    assert plano["nivelada_db"] >= 6
    seg = [_rms_db(y, k, k + 1) for k in range(1, 27)]
    assert max(seg) - min(seg) < 7  # eram 12 dB de diferença


def test_texto_grande_entra_com_um_pop(monkeypatch):
    from types import SimpleNamespace
    from bora_lib import som, destaque
    p = SimpleNamespace(canal="x")
    monkeypatch.setattr(destaque, "ler", lambda p: [{"de": 32.737, "ate": 35.2, "texto": "DIA *10*"}, {"de": 50, "ate": 52, "area": [0, 0, 1, 1]}])
    monkeypatch.setattr(som.estilo_mod, "carregar", lambda c: SimpleNamespace(efeitos=SimpleNamespace(sons=True)))
    assert som.sons_dos_textos(p) == [{"tipo": "pop", "t": 32.737, "vol": 0.6, "cena": "texto-0"}]
    monkeypatch.setattr(som.estilo_mod, "carregar", lambda c: SimpleNamespace(efeitos=SimpleNamespace(sons=False)))
    assert som.sons_dos_textos(p) == []
