"""Som do vídeo: limpa a voz, põe música baixinha que abaixa quando você fala e deixa o volume final em -14 LUFS.

Tudo sai com o mesmo número de amostras da voz cortada, porque a renderização final junta esse áudio com o vídeo.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import sys
import wave
from pathlib import Path

from . import estilo as estilo_mod
from .caminhos import ErroBora, ao_lado, escrever_texto, rodar, trocar
from .midia import args_script_filtro
from .projeto import Projeto, carregar
from .caminhos import pasta_projeto

EXTENSOES = (".mp3", ".wav", ".m4a", ".ogg", ".flac")
SR = 48000
ALVO_LUFS = -14.0
PICO_DBTP = -1.5
CHAVE_LUFS = -16.0
CROSSFADE = 3.0
SEM_SOM = -70.0  # o que o ffmpeg chama de -inf
# o áudio do vídeo final (render.py usa estes mesmos argumentos); o som mede o pico já codificado assim
ARGS_AAC = ["-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2"]
FOLGA_PICO_AAC = 0.1  # o pico do vídeo final pode passar até isso de PICO_DBTP
TENTATIVAS_PICO_AAC = 3


def _ffmpeg(*args) -> None:
    rodar(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args])


def _amostras(arq: Path) -> int:
    with wave.open(str(arq), "rb") as w:
        return w.getnframes()


def _duracao(arq: Path) -> float:
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", arq])
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise ErroBora(f"Não consegui ler a duração de '{Path(arq).name}'. O arquivo pode estar corrompido.") from None


def medir_lufs(arquivo: Path) -> tuple[float, float]:
    """(volume integrado em LUFS, pico real em dBTP). Silêncio devolve -70 LUFS."""
    r = rodar(["ffmpeg", "-hide_banner", "-nostats", "-i", arquivo, "-af", "ebur128=peak=true", "-f", "null", "-"], checar=False)
    texto = r.stderr or ""
    if r.returncode != 0 or "Summary" not in texto:
        raise ErroBora(f"Não consegui medir o volume de '{Path(arquivo).name}'.")
    resumo = texto[texto.rindex("Summary"):]
    m_i = re.search(r"\bI:\s+(-?inf|-?[\d.,]+)\s+LUFS", resumo)
    m_p = re.search(r"True peak:\s*Peak:\s+(-?inf|-?[\d.,]+)\s+dBFS", resumo)
    if not m_i or not m_p:
        raise ErroBora(f"Não consegui medir o volume de '{Path(arquivo).name}'.")

    def conv(t: str) -> float:
        t = t.replace(",", ".")
        return SEM_SOM if "inf" in t else max(float(t), SEM_SOM)

    return conv(m_i.group(1)), conv(m_p.group(1))


def medir_como_aac(wav: Path) -> tuple[float, float]:
    """(LUFS, pico real) do áudio como ele fica no vídeo final: codifica em AAC (ARGS_AAC) e mede.

    O AAC passa do pico do WAV (no teste real, -1,5 dBTP no WAV viraram -0,8 no MP4)."""
    wav = Path(wav)
    tmp = wav.with_name(f"{wav.stem}-teste-aac.m4a")
    try:
        _ffmpeg("-i", wav, *ARGS_AAC, tmp)
        return medir_lufs(tmp)
    finally:
        tmp.unlink(missing_ok=True)


ABRE_MUDO_ABAIXO_DB = 10.0  # o começo do vídeo (0,3 s) tanto abaixo do volume normal dele: parece que abre sem som
BURACO_DB, BURACO_S = -45.0, 0.7  # silêncio mais longo que isso no meio do vídeo


def inicio_da_fala(wav: Path) -> float:
    """Onde o som da fala começa de verdade (s), pelo volume: o reconhecimento de fala às vezes marca a primeira palavra
    antes do som (no teste de 16/12, 0,02 s com o som só em 0,4 s)."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-t", "20", "-i", str(wav), "-ac", "1", "-ar", "8000", "-f", "f32le", "-"],
                       capture_output=True)
    if r.returncode:
        return 0.0
    import numpy as np
    a = np.frombuffer(r.stdout, np.float32)
    passo = 160  # 20 ms
    if len(a) < passo * 5:
        return 0.0
    db = 20 * np.log10(np.sqrt((a[:len(a) // passo * passo].reshape(-1, passo) ** 2).mean(1)) + 1e-9)
    acima = np.nonzero(db >= np.percentile(db, 90) - 24)[0]
    return round(float(acima[0]) * passo / 8000, 3) if len(acima) else 0.0


def volume_da_fala(wav: Path):
    """(dB a cada 10 ms, limiar de fala): o som de verdade, pra acertar onde cada fala começa."""
    import numpy as np
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "8000", "-f", "f32le", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.float32) if not r.returncode else np.zeros(0, np.float32)
    if len(a) < 800:
        return np.zeros(0), 0.0
    db = 20 * np.log10(np.sqrt((a[:len(a) // 80 * 80].reshape(-1, 80) ** 2).mean(1)) + 1e-9)
    return db, float(np.percentile(db, 90) - 24)


def comeco_real(t: float, db, limiar: float, ate: float) -> float:
    """O primeiro instante a partir de t em que a fala soa de verdade (até 'ate'). O reconhecimento de fala costuma
    marcar a palavra antes do som, e a legenda aparecia antes da fala (16/12)."""
    i0, i1 = max(0, int(t * 100)), min(len(db), int(ate * 100))
    for i in range(i0, i1):
        if db[i] >= limiar:
            return max(t, i / 100 - 0.02)
    return t


def checagem_rapida(video: Path) -> list[str]:
    """Confere o som do vídeo pronto numa conta só, sem a IA olhar nada (não gasta o limite do plano): se abre mudo,
    se tem buraco de silêncio no meio e se o volume está no padrão. Devolve os avisos, vazio se está tudo certo."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "8000", "-f", "f32le", "-"],
                       capture_output=True)
    if r.returncode or not r.stdout:
        return ["O vídeo saiu sem áudio nenhum."]
    import numpy as np
    a = np.frombuffer(r.stdout, np.float32)
    passo = 400  # 50 ms
    db = 20 * np.log10(np.sqrt((a[:len(a) // passo * passo].reshape(-1, passo) ** 2).mean(1)) + 1e-9)
    avisos = []
    if len(db) >= 6 and db[:6].max() < np.percentile(db, 75) - ABRE_MUDO_ABAIXO_DB:
        avisos.append("O vídeo abre quase mudo: o som de verdade só começa depois de 0,3 s. Tire o silêncio do começo e ponha a música já no primeiro quadro.")
    quieto, ini, buracos = db < BURACO_DB, None, []
    for i, q in enumerate(list(quieto[:-20]) + [False]):  # o último segundo pode terminar em silêncio
        if q and ini is None:
            ini = i
        elif not q and ini is not None:
            if (i - ini) * .05 >= BURACO_S and ini > 0:
                buracos.append(f"{ini * .05:.1f}")
            ini = None
    if buracos:
        avisos.append(f"Silêncio de mais de {BURACO_S:.1f} s no meio do vídeo em {', '.join(buracos[:6])} s.")
    try:
        lufs, pico = medir_lufs(video)
        if abs(lufs - ALVO_LUFS) > 1.5:
            avisos.append(f"O volume ficou em {lufs:.1f} LUFS (o padrão é {ALVO_LUFS:.0f}).")
    except ErroBora:
        pass
    return avisos


def texto_checagem(video: Path) -> str:
    avisos = checagem_rapida(video)
    return ("\nChecagem do som: " + " ".join(avisos)) if avisos else "\nChecagem do som: começa com som, sem buraco e no volume certo."


ATRASO_LIMPEZA = 1200  # o afftdn devolve o som 25 ms depois (medido, a 48 kHz): sem tirar, a boca sai do lugar
SEM_CHIADO_DB, FUNDO_ALTO_DB = 40.0, 14.0  # distância entre a fala e o fundo


def fala_e_fundo(wav: Path) -> tuple[float, float]:
    """(volume da fala, volume do fundo nos respiros) em dB, medidos a cada 10 ms."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(wav), "-vn", "-af", "highpass=f=80", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                       capture_output=True)
    if r.returncode:
        raise ErroBora(f"Não consegui ler o áudio {Path(wav).name}.")
    import numpy as np
    am = np.frombuffer(r.stdout, "<i2")
    if len(am) < 1600:
        return -20.0, -90.0
    q = am[:len(am) // 160 * 160].reshape(-1, 160)
    db = np.concatenate([20 * np.log10(np.sqrt(((b.astype(np.float32) / 32768) ** 2).mean(1)) + 1e-6)
                         for b in (q[i:i + 6000] for i in range(0, len(q), 6000))])  # um minuto por vez, por causa da memória
    db = db[db > -100] if (db > -100).any() else db  # silêncio digital (corte, áudio de IA) não é fundo
    return float(np.percentile(db, 90)), float(np.percentile(db, 5))


def filtro_de_chiado(wav: Path) -> tuple[str, str]:
    """(filtro do ffmpeg, o que fez). Tira só o que precisa: forte demais, a voz fica metálica. Pede o som a 48 kHz."""
    fala, fundo = fala_e_fundo(wav)
    folga = fala - fundo
    if folga >= SEM_CHIADO_DB:
        return "", "a gravação já está limpa, não mexi"
    if folga < FUNDO_ALTO_DB:
        return "", "tem música ou barulho alto junto da voz, e tirar estragaria a fala. Se der, grave de novo num lugar quieto"
    tira = min(14.0, max(6.0, 44 - folga))
    piso = min(-20.0, max(-80.0, fundo + 6))
    return (f"aresample={SR},apad=pad_len={ATRASO_LIMPEZA},afftdn=nr={tira:.0f}:nf={piso:.0f},atrim=start_sample={ATRASO_LIMPEZA},asetpts=N/SR/TB",
            f"tirei o chiado do fundo ({tira:.0f} dB)")


VOZ_ANTES_LUFS = -18.0  # a voz entra no compressor neste volume, pro limiar valer igual pra toda gravação
VOZ_PRE_MAX_DB = 20.0  # mais que isso não é voz baixa, é quase silêncio: não sobe o chiado
# Voz mais cheia (receita de voz falada): compressor -24 dB, 4:1, ataque 3 ms, soltura 100 ms, joelho suave, +10 dB e
# limitador em -5 dB. Sozinho ele sobe a respiração (teste de 16/12: o respiro ficou 5 dB mais perto da fala), então
# antes vai um expansor leve que só olha a faixa da voz (100 a 900 Hz, onde a respiração quase não tem som): ele
# baixa até 10 dB o que fica abaixo de -30 dB nessa faixa, e o respiro volta pro mesmo lugar de antes.
EXPANSOR = "sidechaingate=threshold=0.03:ratio=2:range=0.3:attack=5:release=150:knee=3"
COMPRESSOR = "acompressor=threshold=-24dB:ratio=4:attack=3:release=100:knee=2.8:makeup=3.16"
LIMITADOR_VOZ = "alimiter=limit=0.56:attack=1:release=50:level=0"  # picos perto de -5 dB


def cadeia_voz(lufs: float, entrada: str = "[0:a]", saida: str = "[voz]") -> str:
    """Trecho do filtro complexo que deixa a voz mais cheia: tira o ronco, iguala o volume, expansor, compressor e
    limitador. 'lufs' é o volume medido da voz que entra."""
    pre = max(-VOZ_PRE_MAX_DB, min(VOZ_PRE_MAX_DB, VOZ_ANTES_LUFS - lufs)) if lufs > SEM_SOM else 0.0
    return (f"{entrada}highpass=f=80,volume={pre:.2f}dB,asplit[vc_s][vc_k];[vc_k]highpass=f=100,lowpass=f=900[vc_kk];"
            f"[vc_s][vc_kk]{EXPANSOR},{COMPRESSOR},{LIMITADOR_VOZ}{saida}")


def voz_cheia(entrada: Path, saida: Path, *, antes: str = "", canais: int = 2, amostras: int | None = None) -> Path:
    """Passa a voz (já limpa) pela cadeia de voz cheia. 'antes' é um filtro que roda primeiro (o redutor de chiado).
    Sai a 48 kHz, em 'canais' canais e, com 'amostras', exatamente desse tamanho."""
    entrada, saida = Path(entrada), Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    lufs, _ = medir_lufs(entrada)
    tamanho = f",apad=whole_len={amostras},atrim=end_sample={amostras}" if amostras else ""
    filtro = f"[0:a]{antes + ',' if antes else ''}aresample={SR}[vc_e];" + cadeia_voz(lufs, "[vc_e]", "[vc_c]") + f";[vc_c]anull{tamanho}[voz]"
    _ffmpeg("-i", entrada, "-filter_complex", filtro, "-map", "[voz]", "-ar", SR, "-ac", canais, "-c:a", "pcm_s16le", saida)
    return saida


def tem_limpeza_ia() -> bool:
    """A limpeza de voz com IA (Demucs) está instalada neste Python? Ela é opcional: preparar-ambiente --limpeza-ia."""
    import importlib.util
    return importlib.util.find_spec("demucs") is not None


def separar_voz(entrada: Path, saida: Path) -> Path:
    """Só a voz, sem o fundo (ronco, sala, ventilador, música), com o Demucs. O fundo grave da câmera fica na mesma
    faixa da voz, e o redutor de chiado não consegue tirar sem estragar a fala; a IA consegue (teste de 16/12: 9 de 10
    versões, a escolhida foi a da IA). Leva perto do tempo do áudio, sem placa de vídeo."""
    entrada, saida = Path(entrada), Path(saida)
    pasta = saida.with_name(saida.stem + "-separando")
    try:
        r = subprocess.run([sys.executable, "-m", "demucs", "--two-stems", "vocals", "-n", "htdemucs", "-o", str(pasta),
                            "--filename", "{stem}.{ext}", str(entrada)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        voz = pasta / "htdemucs" / "vocals.wav"
        if r.returncode or not voz.exists():
            raise ErroBora("A limpeza com IA não rodou: " + ((r.stderr or "").strip().splitlines() or ["sem detalhe"])[-1])
        voz.replace(saida)
    finally:
        import shutil
        shutil.rmtree(pasta, ignore_errors=True)
    return saida


def limpar_voz(entrada: Path, saida: Path) -> Path:
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    chiado, fez = filtro_de_chiado(entrada)
    # Com a IA instalada, a voz passa sempre por ela, até a que parece limpa: o fundo de sala que o medidor não pega
    # ainda aparece no fone, e a pessoa reprovou a voz sem a IA (17/12).
    if tem_limpeza_ia() or chiado or "barulho alto" in fez:
        if tem_limpeza_ia():
            n = _amostras(entrada) if Path(entrada).suffix.lower() == ".wav" else None
            so_voz = saida.with_name(saida.stem + "-so-voz.wav")
            try:
                print(f"Voz: limpando o fundo com IA (leva perto de {_duracao(entrada) / 60:.0f} min)...", file=sys.stderr, flush=True)
                separar_voz(entrada, so_voz)
                voz_cheia(so_voz, saida, amostras=n)  # o mesmo tamanho da voz cortada
                print("Voz: tirei o fundo com IA.", file=sys.stderr, flush=True)
                return saida
            except ErroBora as e:
                print(f"Voz: {e} Vou usar a limpeza comum.", file=sys.stderr, flush=True)
            finally:
                so_voz.unlink(missing_ok=True)
        elif chiado:
            fez += " (a limpeza com IA tira bem mais: preparar-ambiente --limpeza-ia)"
    print(f"Voz: {fez}.", file=sys.stderr, flush=True)
    voz_cheia(entrada, saida, antes=chiado)
    return saida


MUSICA_ABAIXO_DB = 14.0  # começo da música: o primeiro ponto a menos de 14 dB do volume normal dela
MUSICA_INTRO_MAX = 20.0  # não pula mais que isso


def inicio_da_musica(musica: Path) -> float:
    """Onde a música começa de verdade (s). Muita trilha abre com silêncio ou uma introdução baixinha, e aí o vídeo
    começa sem som (a pessoa reclamou disso em 16/12): a música entra a partir desse ponto."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-t", "60", "-i", str(musica), "-ac", "1", "-ar", "8000",
                        "-f", "f32le", "-"], capture_output=True)
    if r.returncode:
        return 0.0
    import numpy as np
    a = np.frombuffer(r.stdout, np.float32)
    passo = 400  # 50 ms
    if len(a) < passo * 4:
        return 0.0
    db = 20 * np.log10(np.sqrt((a[:len(a) // passo * passo].reshape(-1, passo) ** 2).mean(1)) + 1e-9)
    alvo = np.percentile(db, 80) - MUSICA_ABAIXO_DB
    acima = np.nonzero(db >= alvo)[0]
    t = float(acima[0]) * passo / 8000 if len(acima) else 0.0
    return round(t, 3) if 0.05 < t <= MUSICA_INTRO_MAX else 0.0


# ---------------- trilha: o fim da música cai no fim do vídeo ----------------

DISTANCIA_MIN, DISTANCIA_MAX = 9.0, 17.0  # quantos LU a música fica abaixo da voz, antes de abaixar quando ela fala
DISTANCIA_PADRAO = 11.0  # 17/12: a 14 LU a trilha ficou baixa demais ("aumenta um pouco a trilha")
FADE_FIM = 1.5  # o fade curto no fim do vídeo, por cima da queda natural da música
SALTO_X = 3.0  # crossfade quando a música curta precisa ser estendida
FINAL_MIN = 6.0  # o salto nunca é nos últimos 6 s da música: o final dela fica inteiro
VOLTA_MIN = 8.0
ENTRADA_ANTES, ENTRADA_DEPOIS = 3.0, .5  # quanto o começo pode andar pra cair num ataque (a música termina até 0,5 s antes)
NIVELA_ACIMA_DB = 3.0  # trecho mais alto que o normal da música + isso desce até esse ponto
NIVELA_MIN_DB = 2.0  # só nivela se algum trecho passa disso
_SRA, _HOP, _NFFT = 11025, 256, 1024
_MEIO = _NFFT / 2 / _SRA  # o quadro de análise k fala do instante k / fps + _MEIO (o meio da janela)


def _ler_mono(arq: Path, sr: int):
    import numpy as np
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(arq), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True)
    if r.returncode:
        raise ErroBora(f"Não consegui ler a música '{Path(arq).name}'.")
    return np.frombuffer(r.stdout, np.float32)


def analisar_musica(musica: Path) -> dict:
    """Ouve a música de um jeito simples (numpy): volume, ataques (onde uma batida ou frase começa), timbre e onde
    ela começa e termina de verdade. Tempos em quadros de análise ('fps' por segundo)."""
    import numpy as np
    x = _ler_mono(musica, _SRA)
    fps = _SRA / _HOP
    n = max(0, (len(x) - _NFFT) // _HOP)
    fr = np.fft.rfftfreq(_NFFT, 1 / _SRA)
    bordas = np.geomspace(60, 5000, 21)
    mascaras = [(fr >= a) & (fr < b) for a, b in zip(bordas, bordas[1:])]
    jan = np.hanning(_NFFT).astype(np.float32)
    bandas, fluxo, nivel, ant = [], [], [], None
    for c in range(0, n, 2000):  # aos pedaços, por causa da memória
        idx = np.arange(_NFFT)[None, :] + _HOP * np.arange(c, min(n, c + 2000))[:, None]
        q = x[idx]
        mag = np.abs(np.fft.rfft(q * jan, axis=1)).astype(np.float32)
        bandas.append(np.log(np.stack([mag[:, m].sum(1) for m in mascaras], 1) + 1e-6))
        lm = np.log1p(100 * mag)
        prev = lm[:1] if ant is None else ant
        fluxo.append(np.maximum(np.diff(np.concatenate([prev, lm]), axis=0), 0).sum(1))
        ant = lm[-1:]
        nivel.append(10 * np.log10((q.astype(np.float64) ** 2).mean(1) + 1e-12))
    if not n:
        return {"dur": len(x) / _SRA, "inicio": 0.0, "fim": len(x) / _SRA, "fps": fps, "picos": np.array([], int),
                "fluxo": np.zeros(0), "bandas": np.zeros((0, 20)), "nivel": np.zeros(0), "ref": SEM_SOM}
    bandas, fluxo, nivel = np.concatenate(bandas), np.concatenate(fluxo), np.concatenate(nivel)
    fluxo = np.maximum(fluxo - np.convolve(fluxo, np.ones(16) / 16, "same"), 0)
    ref = float(np.percentile(nivel, 80))
    soa = np.nonzero(nivel >= ref - 35)[0]
    fim = min(len(x) / _SRA, (soa[-1] + 1) / fps + _NFFT / _SRA) if len(soa) else len(x) / _SRA
    w = 8  # ataque: o maior fluxo em ±0,19 s, entre os 25% mais fortes
    corte = max(float(np.percentile(fluxo, 75)), 1e-6)
    from numpy.lib.stride_tricks import sliding_window_view
    maior = sliding_window_view(np.pad(fluxo, w, constant_values=0), 2 * w + 1).max(1)
    picos = np.nonzero((fluxo >= maior) & (fluxo >= corte))[0]
    return {"dur": len(x) / _SRA, "inicio": inicio_da_musica(musica), "fim": float(fim), "fps": fps, "picos": picos,
            "fluxo": fluxo, "bandas": bandas, "nivel": nivel, "ref": ref, "x": x}


def _comeca_forte(an: dict, t: float) -> bool:
    """A música já está no volume normal dela em t, nos primeiros 0,3 s e no primeiro 1,5 s (o vídeo não pode abrir
    com a música baixinha: a checagem do som olha os primeiros 0,3 s)."""
    import numpy as np

    def volume(dur):
        a, b = int((t - _MEIO) * an["fps"]), int((t + dur - _MEIO) * an["fps"]) + 1
        trecho = an["nivel"][max(0, a):b]
        return 10 * np.log10(np.mean(10 ** (trecho / 10))) if len(trecho) else SEM_SOM

    return volume(.3) >= an["ref"] - 8 and volume(1.5) >= an["ref"] - 8


def _ponto_de_entrada(an: dict, alvo: float, minimo: float) -> float:
    """O começo mais perto de 'alvo' que cai num ataque (começo de batida/frase) e já entra forte."""
    import numpy as np
    fps, picos = an["fps"], an["picos"]
    ts = picos / fps + _MEIO
    ok = ts[(ts >= max(minimo, alvo - ENTRADA_ANTES)) & (ts <= alvo + ENTRADA_DEPOIS)]
    melhor, nota = None, -1.0
    topo = float(np.max(an["fluxo"][picos])) if len(picos) else 1.0
    for t in ok:
        if not _comeca_forte(an, t):
            continue
        n = an["fluxo"][int(round((t - _MEIO) * fps))] / topo * (1 - .5 * abs(t - alvo) / ENTRADA_ANTES)
        if n > nota:
            melhor, nota = float(t), n
    if melhor is not None:
        return melhor
    return max(minimo, alvo)


def _melhor_salto(an: dict, minimo: float) -> tuple[float, float, float] | None:
    """(A, B, semelhança): de A a música pode voltar pra B sem a pessoa perceber. Compara 1,5 s de cada lado em timbre
    (20 faixas de frequência) e ritmo (ataques), só entre ataques; prefere voltas longas (repete menos)."""
    import numpy as np
    fps = an["fps"]
    J = int(1.5 * fps)
    util = an["fim"] - minimo
    ts = an["picos"] / fps + _MEIO
    cand = an["picos"][(ts >= minimo + SALTO_X + .5) & (ts <= an["fim"] - FINAL_MIN) & (an["picos"] > J)
                       & (an["picos"] < len(an["fluxo"]) - J)]
    if len(cand) < 2:
        return None
    if len(cand) > 300:  # os 300 ataques mais fortes bastam
        cand = np.sort(cand[np.argsort(an["fluxo"][cand])[-300:]])

    def vetor(i):
        b = an["bandas"][i - J:i + J]
        b = b[:len(b) // 6 * 6].reshape(6, -1, b.shape[1]).mean(1).ravel()
        f = an["fluxo"][i - J:i + J]
        return np.concatenate([b, f / (np.linalg.norm(f) + 1e-9) * 10])

    vs = np.array([vetor(i) for i in cand])
    vs = vs - vs.mean(0)
    vs /= np.linalg.norm(vs, axis=1, keepdims=True) + 1e-9
    sim = vs @ vs.T
    t = cand / fps + _MEIO
    volta = t[None, :] - t[:, None]  # [b, a] = A - B
    nota = np.where(volta >= max(VOLTA_MIN, .2 * util), sim + .15 * volta / util, -np.inf)
    if not np.isfinite(nota).any():
        return None
    b, a = np.unravel_index(np.argmax(nota), nota.shape)
    return float(t[a]), float(t[b]), float(sim[b, a])


def _alinhar(x, a: float, b: float) -> tuple[float, float]:
    """Acerta B em até ±25 ms pra a onda em B ficar em fase com a de A (emenda sem cancelar o som). Devolve (B, quanto
    as duas se parecem: 1 = igual)."""
    import numpy as np
    m, d = int(.025 * _SRA), int(.5 * _SRA)
    ia, ib = int(a * _SRA), int(b * _SRA)
    if ia - d < 0 or ib - d - m < 0 or ia + d > len(x) or ib + d + m > len(x):
        return b, 0.0
    ja = x[ia - d:ia + d].astype(np.float64)
    jb = x[ib - d - m:ib + d + m].astype(np.float64)
    c = np.correlate(jb, ja, "valid")
    k = int(np.argmax(c))
    jb_ok = jb[k:k + 2 * d]
    corr = float(c[k] / (np.linalg.norm(ja) * np.linalg.norm(jb_ok) + 1e-12))
    return b + (k - m) / _SRA, corr


def plano_da_musica(an: dict, dur: float) -> dict:
    """Onde a música começa e se precisa saltar, pra o fim natural dela cair no fim do vídeo.

    Música longa: corta o começo (o vídeo começa num ataque, com a música já forte). Música curta: volta de A pra B
    (pontos parecidos) com crossfade de 3 s quantas vezes precisar. 'sobra' é quanto do fim da música ficou de fora
    (negativo: a música acabou esse tanto antes do vídeo)."""
    ini, fim = an["inicio"], an["fim"]
    if fim - ini >= dur:
        s = _ponto_de_entrada(an, fim - dur, ini)
        return {"modo": "corta", "inicio": round(s, 3), "sobra": round(fim - (s + dur), 3)}
    salto = _melhor_salto(an, ini)
    if salto is None:
        return {"modo": "repete", "inicio": ini, "sobra": None}
    a, b, sim = salto
    b, fase = _alinhar(an["x"], a, b)
    voltas = max(0, math.ceil((dur - (a - ini) - (fim - b)) / (a - b)))
    alvo = a + voltas * (a - b) + (fim - b) - dur  # começo que faz o fim cair no fim
    s = min(_ponto_de_entrada(an, alvo, ini), a - SALTO_X / 2 - 1)
    total = (a - s) + voltas * (a - b) + (fim - b)
    return {"modo": "salto", "inicio": round(s, 3), "salto": [round(a, 3), round(b, 3)], "semelhanca": round(sim, 2),
            "voltas": voltas, "x": min(SALTO_X, (a - b) / 3), "sobra": round(total - dur, 3),
            "curva": "tri" if fase > .7 else "qsin"}  # em fase, a transição reta soma certinho; fora, a de potência igual


def _preparar_musica(musica: Path, dur: float, saida: Path) -> dict:
    """Música com exatamente 'dur' segundos, começando forte no quadro zero e com o fim natural dela no fim do vídeo.
    Devolve o plano (plano_da_musica)."""
    musica, saida = Path(musica), Path(saida)
    n = int(round(dur * SR))
    plano = plano_da_musica(analisar_musica(musica), dur)
    fmt = f"aresample={SR},aformat=sample_fmts=fltp:channel_layouts=stereo"
    if plano["modo"] == "corta":
        _ffmpeg("-i", musica, "-filter_complex",
                f"[0:a]{fmt},atrim=start_sample={round(plano['inicio'] * SR)},asetpts=PTS-STARTPTS,apad=whole_len={n},atrim=end_sample={n}[m]",
                "-map", "[m]", "-c:a", "pcm_f32le", saida)
        return plano
    if plano["modo"] == "repete":
        _repetir_musica(musica, dur, saida)
        return plano
    a, b = plano["salto"]
    x = plano["x"]
    am = lambda t: round(t * SR)  # noqa: E731
    seg = lambda i, de, ate=None: (f"[{i}:a]{fmt},atrim=start_sample={am(de)}" + (f":end_sample={am(ate)}" if ate else "")  # noqa: E731
                                  + ",asetpts=PTS-STARTPTS")
    ponte = f"acrossfade=ns={am(x)}:c1={plano['curva']}:c2={plano['curva']}"
    cabeca, laco, cauda = (saida.with_name(saida.stem + f".{k}.wav") for k in ("cabeca", "laco", "cauda"))
    try:
        _ffmpeg("-i", musica, "-filter_complex", seg(0, plano["inicio"], a - x / 2) + "[m]", "-map", "[m]", "-c:a", "pcm_f32le", cabeca)
        _ffmpeg("-i", musica, "-i", musica, "-filter_complex",
                f"{seg(0, a - x / 2, a + x / 2)}[p];{seg(1, b - x / 2)}[q];[p][q]{ponte}[m]", "-map", "[m]", "-c:a", "pcm_f32le", cauda)
        entradas, n_ent = ["-i", cabeca], 1
        if plano["voltas"]:
            _ffmpeg("-i", musica, "-i", musica, "-filter_complex",
                    f"{seg(0, a - x / 2, a + x / 2)}[p];{seg(1, b - x / 2, a - x / 2)}[q];[p][q]{ponte}[m]", "-map", "[m]",
                    "-c:a", "pcm_f32le", laco)
            entradas += ["-stream_loop", str(plano["voltas"] - 1), "-i", laco]
            n_ent += 1
        entradas += ["-i", cauda]
        n_ent += 1
        _ffmpeg(*entradas, "-filter_complex",
                "".join(f"[{i}:a]" for i in range(n_ent)) + f"concat=n={n_ent}:v=0:a=1,apad=whole_len={n},atrim=end_sample={n}[m]",
                "-map", "[m]", "-c:a", "pcm_f32le", saida)
    finally:
        for f in (cabeca, laco, cauda):
            f.unlink(missing_ok=True)
    return plano


def _repetir_musica(musica: Path, dur: float, saida: Path) -> Path:
    """Música curta demais pra achar um salto (menos de uns 18 s): repete a música inteira com 3 s de transição."""
    saida = Path(saida)
    ini = inicio_da_musica(musica)
    if ini:
        sem_intro = saida.with_name(saida.stem + ".sem-intro.wav")
        _ffmpeg("-ss", f"{ini:.3f}", "-i", musica, "-c:a", "pcm_f32le", sem_intro)
        try:
            return _preparar_musica_inteira(sem_intro, dur, saida)
        finally:
            sem_intro.unlink(missing_ok=True)
    return _preparar_musica_inteira(musica, dur, saida)


def nivelamento(arq: Path) -> list[tuple[float, float]]:
    """Pontos (s, dB) de uma curva que baixa os trechos em que a música cresce muito (mais de 3 dB acima do volume
    normal dela, medido a cada segundo e alisado em 3 s). Só baixa, nunca sobe: a entrada e a queda do fim ficam como
    são. Vazio se a música não cresce."""
    import numpy as np
    x = _ler_mono(arq, 8000)
    seg = len(x) // 8000
    if seg < 6:
        return []
    db = 10 * np.log10((x[:seg * 8000].astype(np.float64).reshape(seg, 8000) ** 2).mean(1) + 1e-12)
    soa = db > np.percentile(db, 80) - 30
    if soa.sum() < 6:
        return []
    alisado = np.convolve(np.pad(db, 1, mode="edge"), np.ones(3) / 3, "valid")
    normal = float(np.median(alisado[soa]))
    ganho = np.minimum(0.0, normal + NIVELA_ACIMA_DB - alisado)
    ganho[~soa] = 0.0
    if -ganho.min() < NIVELA_MIN_DB:
        return []
    ganho = np.round(ganho * 2) / 2  # meio dB
    pontos = [(0.0, float(ganho[0]))]
    for k in range(1, seg):
        if ganho[k] != ganho[k - 1]:
            pontos += [(k - .5, float(ganho[k - 1])), (k + .5, float(ganho[k]))]
    return pontos + [(seg + 1.0, float(ganho[-1]))]


def expressao_curva(pontos: list[tuple[float, float]]) -> str:
    """Expressão do filtro volume (por quadro) que segue uma curva em dB ligando os pontos em linha reta."""
    if not pontos:
        return "1"
    termos = [f"{pontos[0][1]:.2f}"]
    for (t0, g0), (t1, g1) in zip(pontos, pontos[1:]):
        if g1 != g0 and t1 > t0:
            termos.append(f"{g1 - g0:+.2f}*clip((t-{t0:.2f})/{t1 - t0:.2f},0,1)")
    return f"pow(10,({''.join(termos)})/20)"


def distancia_da_voz(musica_db: float | None) -> float:
    """Quantos LU a música fica abaixo da voz: o do estilo do canal, dentro de 12 a 17."""
    return DISTANCIA_PADRAO if musica_db is None else max(DISTANCIA_MIN, min(DISTANCIA_MAX, -float(musica_db)))


def trilha(musica: Path, dur: float, saida: Path, *, lufs_alvo: float, trechos: list[dict] | None = None) -> dict:
    """A música pronta pra ir por baixo da voz: 'dur' segundos, forte desde o quadro zero (sem fade de entrada), o fim
    natural dela no fim do vídeo com um fade curto, nivelada se cresce muito, em 'lufs_alvo' (antes de abaixar sob a
    voz) e com os trechos de volume que a pessoa pediu. Devolve o plano, com o que foi feito."""
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    crua = saida.with_name(saida.stem + ".crua.wav")
    nivelada = saida.with_name(saida.stem + ".nivelada.wav")
    roteiro = saida.with_name(saida.stem + ".filtro.txt")
    n = int(round(dur * SR))
    try:
        plano = _preparar_musica(Path(musica), dur, crua)
        curva = nivelamento(crua)
        plano["nivelada_db"] = round(-min(g for _, g in curva), 1) if curva else 0.0
        if curva:
            roteiro.write_text(f"[0:a]volume=eval=frame:volume='{expressao_curva(curva)}'[m]\n", encoding="utf-8")
            _ffmpeg("-i", crua, *args_script_filtro(roteiro), "-map", "[m]", "-c:a", "pcm_f32le", nivelada)
            trocar(nivelada, crua)
        lufs_mus, _ = medir_lufs(crua)
        if lufs_mus <= SEM_SOM:
            raise ErroBora(f"A música '{Path(musica).name}' está muda. Escolha outra.")
        plano["ganho_db"] = round(lufs_alvo - lufs_mus, 2)
        fade = min(FADE_FIM, dur)
        roteiro.write_text(
            f"[0:a]volume={lufs_alvo - lufs_mus:.3f}dB,"
            + (f"volume=eval=frame:volume='{expressao_trechos(trechos)}'," if trechos else "")
            + f"afade=t=in:d=0.01,afade=t=out:st={dur - fade:.3f}:d={fade:.3f},apad=whole_len={n},atrim=end_sample={n}[m]\n", encoding="utf-8")
        _ffmpeg("-i", crua, *args_script_filtro(roteiro), "-map", "[m]", "-c:a", "pcm_f32le", saida)
    finally:
        for f in (crua, nivelada, roteiro):
            f.unlink(missing_ok=True)
    return plano


def texto_trilha(plano: dict) -> str:
    """O que foi feito com a música, numa frase."""
    m, s = divmod(int(plano["inicio"]), 60)
    partes = [f"a música entra forte no primeiro quadro, a partir de {m}:{s:02d} dela"]
    if plano["modo"] == "salto":
        emendas = plano["voltas"] + 1
        partes.append(f"foi estendida com {emendas} emenda{'s' if emendas > 1 else ''} de {plano['x']:.0f} s num ponto em que ela soa igual")
    if plano.get("sobra") is not None and -1.0 <= plano["sobra"] <= 4.0:
        partes.append("e o fim dela cai no fim do vídeo")
    elif plano["modo"] == "repete":
        partes.append("e, curta demais, foi repetida inteira; termina com fade")
    if plano.get("nivelada_db"):
        partes.append(f"o trecho em que ela cresce desceu até {plano['nivelada_db']:.1f} dB")
    return "Música: " + ", ".join(partes) + "."


def _preparar_musica_inteira(musica: Path, dur: float, saida: Path) -> Path:
    saida = Path(saida)
    d = _duracao(musica)
    n = int(round(dur * SR))
    fmt = f"aresample={SR},aformat=sample_fmts=fltp:channel_layouts=stereo"
    if d >= dur:
        filtro = f"[0:a]{fmt},apad=whole_len={n},atrim=end_sample={n}[m]"
        _ffmpeg("-i", musica, "-filter_complex", filtro, "-map", "[m]", "-c:a", "pcm_f32le", saida)
        return saida
    ns = int(round(min(CROSSFADE, d / 3) * SR))  # amostras da transição
    cabeca = saida.with_name(saida.stem + ".cabeca.wav")
    laco = saida.with_name(saida.stem + ".laco.wav")
    try:
        _ffmpeg("-i", musica, "-filter_complex", f"[0:a]{fmt},atrim=end_sample={ns}[m]", "-map", "[m]",
                "-c:a", "pcm_f32le", cabeca)
        _ffmpeg("-i", musica, "-i", musica, "-filter_complex",
                f"[0:a]{fmt},atrim=start_sample={ns},asetpts=PTS-STARTPTS[a];[1:a]{fmt},atrim=end_sample={ns}[b];"
                f"[a][b]acrossfade=ns={ns}:c1=tri:c2=tri[m]", "-map", "[m]", "-c:a", "pcm_f32le", laco)
        _ffmpeg("-i", cabeca, "-stream_loop", "-1", "-i", laco, "-filter_complex",
                f"[0:a][1:a]concat=n=2:v=0:a=1,apad=whole_len={n},atrim=end_sample={n}[m]", "-map", "[m]",
                "-c:a", "pcm_f32le", saida)
    finally:
        cabeca.unlink(missing_ok=True)
        laco.unlink(missing_ok=True)
    return saida


RAMPA_TRECHO = 0.6  # segundos pra música chegar no volume do trecho e voltar


def expressao_trechos(trechos: list[dict]) -> str:
    """Expressão do filtro volume (por quadro) que muda a música só nos trechos, com rampa suave na entrada e na saída.
    Trecho que começa no 0 já começa no volume pedido."""
    partes = []
    for tr in trechos:
        de, ate, g = float(tr["de"]), float(tr["ate"]), float(tr["volume"]) / 100
        r = min(RAMPA_TRECHO, (ate - de) / 2)
        janela = f"({ate:.3f}-t)/{r:.3f}" if de <= 0 else f"min((t-{de:.3f})/{r:.3f},({ate:.3f}-t)/{r:.3f})"
        partes.append(f"(1+({g:.4f}-1)*clip({janela},0,1))")
    return "*".join(partes) or "1"


def trechos_da_musica(p: Projeto) -> list[dict]:
    arq = p.caminho("trabalho/musica-volume.json")
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else []


def volume_no_trecho(p: Projeto, de: float | None = None, ate: float | None = None, volume: float | None = None,
                     limpar: bool = False) -> list[dict]:
    """Guarda um trecho em que a música fica mais baixa ou mais alta (volume em % do normal: 88 = 12% mais baixa)."""
    arq = p.caminho("trabalho/musica-volume.json")
    trechos = [] if limpar else trechos_da_musica(p)
    if volume is not None:
        if de is None or ate is None or not 0 <= de < ate:
            raise ErroBora("Diga o trecho com começo e fim em segundos, o fim depois do começo (ex.: --de 0 --ate 15).")
        if not 0 <= volume <= 300:
            raise ErroBora("O volume vai de 0 (música muda no trecho) a 300 (três vezes mais alta). 100 é o normal.")
        trechos = [t for t in trechos if t["ate"] <= de or t["de"] >= ate] + [{"de": de, "ate": ate, "volume": volume}]
        trechos.sort(key=lambda t: t["de"])
    arq.parent.mkdir(parents=True, exist_ok=True)
    escrever_texto(arq, json.dumps(trechos, ensure_ascii=False) + "\n")
    return trechos


def mixar(voz: Path, musica: Path | None, saida: Path, *, musica_db: float, fim_ultima_palavra: float | None = None,
          trechos: list[dict] | None = None) -> Path:
    """Voz + música (se tiver). A música fica 'musica_db' dB abaixo da voz (entre 9 e 17), abaixa mais ainda quando a
    voz fala e termina junto com o vídeo. 'trechos' muda o volume da música só em partes do vídeo, com volta suave.
    'fim_ultima_palavra' ficou só por compatibilidade: a música vai até o fim do vídeo."""
    voz, saida = Path(voz), Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    n = _amostras(voz)
    dur = n / SR
    if musica is None:
        _ffmpeg("-i", voz, "-af", f"aresample={SR},apad=whole_len={n},atrim=end_sample={n}", "-ac", 2, "-c:a", "pcm_f32le", saida)
        return saida
    tmp = saida.with_name(saida.stem + ".musica-temp.wav")
    try:
        lufs_voz, _ = medir_lufs(voz)
        alvo = (lufs_voz if lufs_voz > SEM_SOM else CHAVE_LUFS) - distancia_da_voz(musica_db)
        plano = trilha(Path(musica), dur, tmp, lufs_alvo=alvo, trechos=trechos)
        print(texto_trilha(plano), file=sys.stderr, flush=True)
        # a chave do ducking é a voz igualada a -16 LUFS: quem fala baixo também abaixa a música (limiar 0.03 fixo)
        ganho_chave = (CHAVE_LUFS - lufs_voz) if lufs_voz > SEM_SOM else 0.0
        filtro = (
            f"[0:a]aresample={SR},aformat=sample_fmts=fltp:channel_layouts=stereo,asplit=2[v][k0];"
            f"[k0]volume={ganho_chave:.3f}dB[k];"
            f"[1:a][k]sidechaincompress=threshold=0.03:ratio=4:attack=20:release=350[duck];"
            f"[v][duck]amix=inputs=2:normalize=0:duration=longest,apad=whole_len={n},atrim=end_sample={n}[out]"
        )
        roteiro = saida.with_suffix(".filtro.txt")
        roteiro.write_text(filtro + "\n", encoding="utf-8")
        try:
            _ffmpeg("-i", voz, "-i", tmp, *args_script_filtro(roteiro), "-map", "[out]", "-c:a", "pcm_f32le", saida)
        finally:
            roteiro.unlink(missing_ok=True)
    finally:
        tmp.unlink(missing_ok=True)
    return saida


def normalizar(entrada: Path, saida: Path, alvo: float = ALVO_LUFS, pico: float = PICO_DBTP, *, amostras: int | None = None) -> Path:
    """Deixa o volume em 'alvo' LUFS com pico real até 'pico' dBTP (loudnorm em duas passadas, linear)."""
    entrada, saida = Path(entrada), Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    n = amostras if amostras is not None else (_amostras(entrada) if _eh_pcm_inteiro(entrada) else None)
    base = f"loudnorm=I={alvo}:TP={pico}:LRA=11"
    r = rodar(["ffmpeg", "-hide_banner", "-nostats", "-i", entrada, "-af", f"{base}:print_format=json", "-f", "null", "-"])
    achados = re.findall(r"\{[^{}]*\}", r.stderr)
    if not achados:
        raise ErroBora("Não consegui medir o volume da voz para ajustar.")
    med = json.loads(achados[-1])
    try:
        if float(med["input_i"]) <= SEM_SOM or "inf" in str(med["input_i"]).lower():
            raise ValueError
        segunda = (f"{base}:measured_I={med['input_i']}:measured_TP={med['input_tp']}:measured_LRA={med['input_lra']}"
                   f":measured_thresh={med['input_thresh']}:offset={med['target_offset']}:linear=true")
    except (KeyError, ValueError):
        raise ErroBora("O áudio está mudo ou baixo demais para ajustar o volume. Confira o microfone da gravação.") from None
    filtros = f"{segunda},aresample={SR}"
    if n is not None:
        filtros += f",apad=whole_len={n},atrim=end_sample={n}"
    _ffmpeg("-i", entrada, "-af", filtros, "-ar", SR, "-ac", 2, "-c:a", "pcm_s16le", saida)
    return saida


def limitar_pico(entrada: Path, saida: Path, pico: float, amostras: int, folga_db: float = 0.5) -> Path:
    """Passa um limitador de pico (para quando o loudnorm linear não segurou o pico) e mantém o tamanho exato."""
    limite = 10 ** ((pico - folga_db) / 20)
    _ffmpeg("-i", entrada, "-af", f"alimiter=limit={limite:.6f}:level=disabled:latency=1,apad=whole_len={amostras},atrim=end_sample={amostras}",
            "-ar", SR, "-ac", 2, "-c:a", "pcm_s16le", saida)
    return Path(saida)


def _segurar_pico_wav(final: Path, teto: float, n: int, trab: Path) -> None:
    """Se o loudnorm linear não segurou o pico do WAV em 'teto', passa o limitador (com folga 0,5 e depois 1,5 dB)."""
    _, pico = medir_lufs(final)
    if pico <= teto + 0.2:
        return
    print("O pico do áudio passou do limite, vou segurar com um limitador...", file=sys.stderr, flush=True)
    for folga in (0.5, 1.5):
        tmp = trab / "mix-limitado.wav"
        try:
            limitar_pico(final, tmp, teto, n, folga)
            tmp.replace(final)
        finally:
            tmp.unlink(missing_ok=True)
        _, pico = medir_lufs(final)
        if pico <= teto + 0.2:
            break


def _eh_pcm_inteiro(arq: Path) -> bool:
    try:
        with wave.open(str(arq), "rb"):
            return True
    except (wave.Error, EOFError):
        return False


def achar_musica(p: Projeto) -> Path | None:
    pasta = p.caminho("musica")
    if not pasta.is_dir():
        return None
    achados = sorted(f for f in pasta.iterdir() if f.is_file() and f.suffix.lower() in EXTENSOES)
    return achados[0] if achados else None


def creditos_musica(p: Projeto) -> str:
    arq = p.caminho("musica/creditos.txt")
    if arq.exists():
        texto = arq.read_text(encoding="utf-8").strip()
        if texto:
            return texto
    return "Créditos da música: anote o nome da música e do artista (se a licença pedir) na descrição do vídeo."


AVISO_SEM_MUSICA = (
    "Seu estilo usa música, mas a pasta de músicas está vazia:\n  {pasta}\n"
    "Pra escolher uma das músicas grátis da skill: musica ouvir (abre a página com play) e musica baixar --numero <n> "
    "--projeto \"<nome>\". Ou coloque nessa pasta uma música que você já tem.\n"
    "Por enquanto, vou seguir só com a sua voz."
)


def sons_dos_textos(p: Projeto) -> list[dict]:
    """Cada texto grande (destaque --texto) entra com um pop baixinho, no quadro em que aparece. Se o estilo do canal
    desligou os sons, nenhum."""
    try:
        if not estilo_mod.carregar(p.canal).efeitos.sons:
            return []
    except (ErroBora, AttributeError):
        pass
    from .destaque import ler
    return [{"tipo": "pop", "t": round(float(d["de"]), 3), "vol": 0.6, "cena": f"texto-{i}"}
            for i, d in enumerate(ler(p)) if d.get("texto")]


def _por_sons_das_cenas(p: Projeto, voz: Path, misto: Path, n: int) -> str:
    """Soma na mistura os sons das cenas aprovadas, depois da passada anti-forçado, no volume certo perto da voz.
    Sem cena, não mexe em nada. Devolve o resumo da passada (vazio se não mudou nada)."""
    from . import cenas, sons
    eventos, resumo = sons.afinar(cenas.sons_do_video(p) + sons_dos_textos(p))
    if not eventos:
        return ""
    lufs_voz, _ = medir_lufs(voz)
    arq = misto.with_name("sons-cenas.wav")
    juntos = misto.with_name("mix-com-sons.wav")
    try:
        sons.faixa(eventos, n, arq, ganho_db=max(-40.0, min(12.0, lufs_voz - sons.REFERENCIA_LUFS)))
        st = "aformat=channel_layouts=stereo"
        _ffmpeg("-i", misto, "-i", arq, "-filter_complex",
                f"[0:a]{st}[b];[1:a]{st}[s];[b][s]amix=inputs=2:normalize=0:duration=first,atrim=end_sample={n}[a]",
                "-map", "[a]", "-c:a", "pcm_f32le", juntos)
        trocar(juntos, misto)
    finally:
        arq.unlink(missing_ok=True)
        juntos.unlink(missing_ok=True)
    texto = sons.texto_afinar(resumo)
    if texto:
        print(texto, file=sys.stderr, flush=True)
    return texto


def processar(p: Projeto) -> dict:
    voz = p.caminho("trabalho/voz.wav")
    if not voz.exists():
        raise ErroBora("Ainda não tem a voz cortada. Rode antes o comando: cortar --projeto \"<nome>\".")
    est = estilo_mod.carregar(p.canal)
    fim = 0.0
    arq_pal = p.caminho("trabalho/palavras-saida.json")
    if arq_pal.exists():
        palavras = json.loads(arq_pal.read_text(encoding="utf-8"))
        fim = max((float(w["fim"]) for w in palavras), default=0.0)
    n = _amostras(voz)
    if fim <= 0:
        fim = n / SR
    musica = None
    if est.musica:
        musica = achar_musica(p)
        if musica is None:
            print(AVISO_SEM_MUSICA.format(pasta=p.caminho("musica")), file=sys.stderr, flush=True)
    trab = p.caminho("trabalho")
    misto = trab / "mix-bruto.wav"
    destino = trab / "mix.wav"
    final = ao_lado(destino)  # o mix.wav só é trocado quando o novo está pronto e conferido
    limpa = trab / "voz-limpa.wav"
    try:
        print("Limpando a voz...", file=sys.stderr, flush=True)
        limpar_voz(voz, limpa)
        print("Misturando a música..." if musica else "Preparando a voz...", file=sys.stderr, flush=True)
        mixar(limpa, musica, misto, musica_db=est.musica_db, fim_ultima_palavra=fim, trechos=trechos_da_musica(p))
        efeitos = _por_sons_das_cenas(p, limpa, misto, n)
        print("Ajustando o volume final...", file=sys.stderr, flush=True)
        teto = PICO_DBTP  # pico pedido ao WAV; desce se o AAC do vídeo final passar do limite
        for _ in range(TENTATIVAS_PICO_AAC):
            normalizar(misto, final, pico=teto, amostras=n)
            _segurar_pico_wav(final, teto, n, trab)
            lufs, pico = medir_como_aac(final)  # o que o vídeo final vai ter
            if pico <= PICO_DBTP + FOLGA_PICO_AAC:
                break
            teto -= pico - PICO_DBTP + 0.1
            print(f"No vídeo final o pico passaria do limite ({pico:.1f} dBTP); vou deixar o pico um pouco mais "
                  "baixo...", file=sys.stderr, flush=True)
        if _amostras(final) != n:
            raise ErroBora("O áudio final saiu com tamanho diferente da voz. Rode o comando de novo.")
        trocar(final, destino)
    finally:
        for temporario in (misto, final, limpa):  # temporários grandes: não ficam ocupando o disco (R20.9)
            temporario.unlink(missing_ok=True)
    final = destino
    # o vídeo final só dá crédito de música se ela entrou mesmo nesta mistura (R20.6)
    escrever_texto(trab / "som.json", json.dumps({"versao": 1, "musica": musica.name if musica else None},
                                                ensure_ascii=False) + "\n")
    avisos = []
    if abs(lufs - ALVO_LUFS) > 1.0:
        avisos.append(f"O volume final ficou em {lufs:.1f} LUFS (o alvo é {ALVO_LUFS:.0f}). Ouça o vídeo antes de publicar.")
    if pico > PICO_DBTP + 0.2:
        avisos.append(f"O pico final ficou em {pico:.1f} dBTP (o limite é {PICO_DBTP}). Ouça o vídeo para ver se há estalos.")
    for a_ in avisos:
        print(a_, file=sys.stderr, flush=True)
    p.marcar("som")
    txt = f"Som pronto: {lufs:.1f} LUFS, pico {pico:.1f} dBTP, " + (f"com a música {musica.name}." if musica else "só a voz.")
    if efeitos:
        txt += " " + efeitos
    return {"arquivo": str(final), "musica": str(musica) if musica else None, "lufs": round(lufs, 1),
            "pico_dbtp": round(pico, 1), "avisos": avisos, "creditos": creditos_musica(p) if musica else None, "texto": txt}


def _cmd_som(args):
    r = processar(carregar(pasta_projeto(args.projeto)))
    if args.json:
        return r
    return r["texto"] + (f"\n{r['creditos']}" if r["creditos"] else "")


def registrar(sub) -> None:
    c = sub.add_parser("som", help="limpa a voz, põe a música baixinha e deixa o volume final em -14 LUFS")
    c.add_argument("--projeto", required=True)
    c.set_defaults(funcao=_cmd_som)
