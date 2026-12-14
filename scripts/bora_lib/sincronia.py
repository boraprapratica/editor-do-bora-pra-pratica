"""Sincronia do áudio gravado à parte (microfone) com o vídeo: atraso e deriva.

Convenção: t_externo = offset_s + t_video * (1 + deriva).
"""
from __future__ import annotations

import wave
from pathlib import Path
from typing import TYPE_CHECKING

from . import midia
from .caminhos import ErroBora, pasta_projeto
from .projeto import carregar

if TYPE_CHECKING:  # numpy só é carregado quando a sincronia roda (o conferir roda sem ele)
    import numpy as np

_LIMIAR_PICO = 8.0  # pico da correlação contra o ruído de fundo dela


def _mono(x: np.ndarray) -> np.ndarray:
    import numpy as np

    x = np.asarray(x, dtype=np.float32)
    return x.mean(axis=1) if x.ndim == 2 else x


def _envelope(x: np.ndarray, sr: int) -> tuple[np.ndarray, float]:
    """Valor absoluto, média por bloco para ~1 kHz."""
    import numpy as np

    f = max(1, round(sr / 1000))
    n = len(x) // f
    env = np.abs(x[: n * f]).reshape(n, f).mean(axis=1)
    return env, sr / f


def _reduzir(env: np.ndarray, f: int) -> np.ndarray:
    import numpy as np

    n = len(env) // f
    return env[: n * f].reshape(n, f).mean(axis=1)


def _correlacionar(janela: np.ndarray, alvo: np.ndarray) -> tuple[float, float]:
    """Posição (em amostras, fracionária) de `janela` dentro de `alvo` (pode ser negativa) e força do pico."""
    import numpy as np

    a = janela - janela.mean()
    b = alvo - alvo.mean()
    n = 1 << (len(a) + len(b) - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    # índice k >= 0 : janela começa em b[k]; k < 0 aparece no fim do vetor circular
    lags = np.concatenate([np.arange(0, len(b)), np.arange(-(len(a) - 1), 0)])
    vals = np.concatenate([c[: len(b)], c[n - (len(a) - 1):]]) if len(a) > 1 else c[: len(b)]
    i = int(np.argmax(vals))
    pico = vals[i]
    resto = np.delete(vals, slice(max(0, i - 50), i + 51))
    forca = float((pico - resto.mean()) / (resto.std() + 1e-12)) if len(resto) > 10 else 0.0
    frac = 0.0
    if 0 < i < len(vals) - 1 and lags[i - 1] == lags[i] - 1 and lags[i + 1] == lags[i] + 1:
        y0, y1, y2 = vals[i - 1], vals[i], vals[i + 1]
        den = y0 - 2 * y1 + y2
        if den != 0:
            frac = 0.5 * (y0 - y2) / den
    return float(lags[i]) + frac, forca


def _erro_fraco() -> ErroBora:
    return ErroBora(
        "Não consegui acertar o áudio gravado à parte com o vídeo: os dois não parecem ter o mesmo som. "
        "Confira se é a gravação certa. Pra ficar fácil, dê uma palma bem no começo da próxima gravação, "
        "com o vídeo e o microfone ligados."
    )


def medir(ref: np.ndarray, externo: np.ndarray, sr: int, janela_s: float = 30.0) -> tuple[float, float]:
    """Mede (offset_s, deriva) do áudio externo em relação ao áudio do vídeo (`ref`)."""
    import numpy as np

    ref, externo = _mono(ref), _mono(externo)
    e_ref, fs = _envelope(ref, sr)
    e_ext, _ = _envelope(externo, sr)
    if len(e_ref) < 5 * fs or len(e_ext) < 5 * fs:
        raise _erro_fraco()
    # 1) passada grossa (100 Hz) com tudo, só pra achar a região em comum
    f = 10
    pos0, forca = _correlacionar(_reduzir(e_ref, f), _reduzir(e_ext, f))
    if forca < _LIMIAR_PICO:
        raise _erro_fraco()
    off0 = pos0 * f / fs  # onde o t=0 do vídeo cai no externo (s)
    dur_ref, dur_ext = len(e_ref) / fs, len(e_ext) / fs
    lo = max(0.0, -off0) + 1.0
    hi = min(dur_ref, dur_ext - off0) - 1.0
    if hi - lo < 4.0:
        raise _erro_fraco()
    w = min(janela_s, (hi - lo) / 2)
    folga = 3.0

    def fino(tv0: float, d: float) -> float:
        """Onde o trecho do vídeo que começa em tv0 cai no externo (s). Com d != 0 o trecho é esticado antes."""
        i0 = int(tv0 * fs)
        jan = e_ref[i0: i0 + int(w * fs)]
        if d:
            jan = np.interp(np.arange(int(len(jan) * (1 + d))) / (1 + d), np.arange(len(jan)), jan)
        ini = max(0, int((tv0 * (1 + d) + off0 - folga) * fs))
        alvo = e_ext[ini: int((tv0 * (1 + d) + off0 + w + folga) * fs)]
        if len(alvo) < len(jan):
            raise _erro_fraco()
        k, forca_ = _correlacionar(jan, alvo)
        if forca_ < _LIMIAR_PICO:
            raise _erro_fraco()
        return (ini + k) / fs

    t0, t1 = lo, hi - w
    try:
        return _por_dois_trechos(fino, t0, t1)
    except ErroBora:
        # celular longe e microfone perto soam diferente: um trecho sozinho fica fraco, mas vários que concordam não
        return _por_consenso(e_ref, e_ext, fs, off0, lo, hi)


def _por_consenso(e_ref: np.ndarray, e_ext: np.ndarray, fs: float, off0: float, lo: float, hi: float) -> tuple[float, float]:
    """Mede em vários trechos, perto do atraso grosso, e só aceita se a maioria cair na mesma reta."""
    import numpy as np

    w, folga, passos = 12.0, .6, 24
    if hi - lo < 4 * w:
        raise _erro_fraco()
    ts, ds = [], []
    for t in np.linspace(lo, hi - w, passos):
        jan = e_ref[int(t * fs): int((t + w) * fs)]
        ini = max(0, int((t + off0 - folga) * fs))
        alvo = e_ext[ini: int((t + off0 + w + folga) * fs)]
        if len(alvo) < len(jan) or jan.std() < .25 * e_ref.std():  # trecho em silêncio não ajuda
            continue
        k, _ = _correlacionar(jan, alvo)
        d = (ini + k) / fs - t
        if abs(d - off0) < folga * .9:
            ts.append(t + w / 2)
            ds.append(d)
    if len(ts) < 6:
        raise _erro_fraco()
    ts, ds = np.array(ts), np.array(ds)
    i, j = np.triu_indices(len(ts), 1)
    longe = ts[j] - ts[i] > (ts[-1] - ts[0]) / 4
    deriva = float(np.median((ds[j] - ds[i])[longe] / (ts[j] - ts[i])[longe]))
    offset = float(np.median(ds - deriva * ts))
    perto = np.abs(ds - offset - deriva * ts) < .03
    if perto.sum() < max(6, .6 * passos * .7) or abs(deriva) > 1e-3:
        raise _erro_fraco()
    deriva, offset = (float(v) for v in np.polyfit(ts[perto], ds[perto], 1))
    return offset, deriva


def _por_dois_trechos(fino, t0: float, t1: float) -> tuple[float, float]:
    deriva = 0.0
    for _ in range(2):  # 1a passada acha a deriva; 2a desfaz a deriva dentro da janela e afina
        p0, p1 = fino(t0, deriva), fino(t1, deriva)
        if t1 - t0 > 1.0:
            deriva = (p1 - p0) / (t1 - t0) - 1.0
    offset = p0 - t0 * (1.0 + deriva)
    return float(offset), float(deriva)


def alinhar(externo_wav: Path, saida_wav: Path, offset_s: float, deriva: float,
            dur_video_s: float, sr: int = 48000) -> Path:
    """Escreve o áudio externo na linha do tempo do vídeo (estéreo, 16 bits), em blocos de 10 s."""
    import numpy as np

    saida_wav = Path(saida_wav)
    saida_wav.parent.mkdir(parents=True, exist_ok=True)
    total = round(dur_video_s * sr)
    bloco = 10 * sr
    with wave.open(str(externo_wav), "rb") as r, wave.open(str(saida_wav), "wb") as w:
        if r.getsampwidth() != 2:
            raise ErroBora("O áudio externo precisa estar em WAV de 16 bits.")
        sr_e, canais, n_e = r.getframerate(), r.getnchannels(), r.getnframes()
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        for ini in range(0, total, bloco):
            n = min(bloco, total - ini)
            te = offset_s + (np.arange(ini, ini + n) / sr) * (1.0 + deriva)  # s no externo
            pos = te * sr_e
            if n and pos[-1] >= 0 and pos[0] < n_e:
                a = max(0, int(np.floor(pos.min())) - 1)
                b = min(n_e, int(np.ceil(pos.max())) + 2)
                r.setpos(a)
                dados = np.frombuffer(r.readframes(b - a), dtype="<i2").astype(np.float32)
                dados = dados.reshape(-1, canais)
                if canais == 1:
                    dados = np.repeat(dados, 2, axis=1)
                dados = dados[:, :2]
                x = np.arange(a, a + len(dados))
                fora = (pos < 0) | (pos > n_e - 1)
                saida = np.stack([np.interp(pos, x, dados[:, c]) for c in range(2)], axis=1)
                saida[fora] = 0.0
            else:
                saida = np.zeros((n, 2), dtype=np.float32)
            w.writeframes(np.clip(np.rint(saida), -32768, 32767).astype("<i2").tobytes())
    return saida_wav


def _ler_wav_mono(caminho: Path) -> tuple[np.ndarray, int]:
    import numpy as np

    with wave.open(str(caminho), "rb") as r:
        d = np.frombuffer(r.readframes(r.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
        return d, r.getframerate()


def _aviso_sem_som(fid: str, atraso_ms: float | None) -> str:
    if atraso_ms is None:
        return (f"{fid}: o vídeo está sem som, então não dá pra medir o atraso do áudio gravado à parte. Considerei que "
                "os dois começaram juntos (atraso 0 ms). Confira na prévia: se a voz vier depois da boca, rode de novo "
                "com --atraso-ms e um número positivo (por exemplo --atraso-ms 200); se vier antes, com um número "
                "negativo.")
    return (f"{fid}: o vídeo está sem som, então usei o atraso que você informou ({atraso_ms:g} ms). Confira na "
            "prévia e ajuste o --atraso-ms se precisar.")


def sincronizar(args):
    p = carregar(pasta_projeto(args.projeto))
    atraso_ms = getattr(args, "atraso_ms", None)
    resultados, avisos = [], []
    algum_medido = False
    for f in p.fontes:
        if not f.audio_externo:
            continue
        ext_arq = Path(f.audio_externo["arquivo"])
        if not ext_arq.exists():
            raise ErroBora(f"Não encontrei o áudio gravado à parte: {ext_arq}")
        if not f.info.get("faixas_audio", 1):
            # vídeo mudo (I4): não tem com o que comparar. Atraso 0, ou o que a pessoa mediu na prévia.
            offset = (atraso_ms or 0.0) / 1000
            f.audio_externo["offset_s"] = offset
            f.audio_externo["deriva"] = 0.0
            avisos.append(_aviso_sem_som(f.id, atraso_ms))
            resultados.append({"fonte": f.id, "atraso_ms": round(offset * 1000, 1), "deriva_ppm": 0.0, "medido": False})
            continue
        sr = 8000
        # mesmo corte do transcrever: o áudio do vídeo começa no 1º quadro, o externo no começo dele (I2)
        wav_v = p.caminho(f"trabalho/{f.id}_sinc_video.wav")
        wav_e = p.caminho(f"trabalho/{f.id}_sinc_externo.wav")
        try:
            midia.extrair_wav(Path(f.arquivo), wav_v, sr=sr, canais=1, faixa=f.faixa_audio,
                              inicio_s=f.info.get("ini_video"))
            midia.extrair_wav(ext_arq, wav_e, sr=sr, canais=1)
            ref, _ = _ler_wav_mono(wav_v)
            ext, _ = _ler_wav_mono(wav_e)
        finally:
            wav_v.unlink(missing_ok=True)  # só servem pra medir: não ocupam o disco depois
            wav_e.unlink(missing_ok=True)
        offset, deriva = medir(ref, ext, sr)
        f.audio_externo["offset_s"] = offset
        f.audio_externo["deriva"] = deriva
        algum_medido = True
        resultados.append({"fonte": f.id, "atraso_ms": round(offset * 1000, 1), "deriva_ppm": round(deriva * 1e6, 1),
                           "medido": True})
    if not resultados:
        raise ErroBora("Nenhum arquivo deste projeto tem áudio gravado à parte para sincronizar.")
    if atraso_ms is not None and algum_medido:
        avisos.append("O --atraso-ms só vale para vídeo sem som; nos vídeos com som eu medi o atraso.")
    p.marcar("sincronia")
    if args.json:
        return {"fontes": resultados, "avisos": avisos}
    linhas = [f"{r['fonte']}: atraso {r['atraso_ms']:g} ms" + (f", deriva {r['deriva_ppm']:g} ppm" if r["medido"] else
                                                               " (sem medir: o vídeo está sem som)")
              for r in resultados]
    return "\n".join(linhas + [f"AVISO: {a}" for a in avisos])


def registrar(sub) -> None:
    p = sub.add_parser("sincronizar", help="acerta o áudio gravado à parte com o vídeo")
    p.add_argument("--projeto", required=True)
    p.add_argument("--atraso-ms", type=float,
                   help="só para vídeo sem som: atraso do áudio à parte em milissegundos (positivo se a voz vem depois da boca)")
    p.set_defaults(funcao=sincronizar)
