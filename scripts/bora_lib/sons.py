"""Sons próprios das cenas, feitos por conta (sem arquivo de ninguém): impacto, pop, moeda e tique."""
from __future__ import annotations

import wave
from pathlib import Path

SR = 48000
TIPOS = ("impacto", "pop", "moeda", "tique")
REFERENCIA_LUFS = -14.0  # os volumes abaixo são pra uma voz neste volume


def sintetizar(tipo: str, variacao: int = 0):
    import numpy as np
    if tipo == "impacto":
        t = np.arange(int(.45 * SR)) / SR
        chiado = np.random.default_rng(1).normal(size=t.size)
        return .42 * np.sin(2 * np.pi * (45 * t + 4.5 * (1 - np.exp(-t / .06)))) * np.exp(-t / .12) + .1 * chiado * np.exp(-t / .008)
    if tipo == "pop":
        t = np.arange(int(.12 * SR)) / SR
        f = 480 + 45 * (variacao % 7)
        return .16 * np.sin(2 * np.pi * (f * t + 2 * f * t * t)) * np.exp(-t / .03)
    if tipo == "moeda":
        t = np.arange(int(.35 * SR)) / SR
        return .07 * (np.sin(2 * np.pi * 1975 * t) + .6 * np.sin(2 * np.pi * 2637 * t) * (t > .05)) * np.exp(-t / .08)
    if tipo == "tique":
        t = np.arange(int(.02 * SR)) / SR
        return .06 * np.sin(2 * np.pi * 2600 * t) * np.exp(-t / .004)
    raise ValueError(f"som desconhecido: {tipo}")


def de_arquivo(tipo: str):
    """Efeito da biblioteca (risada, porta...): no máximo 2,5 s, com o pico no mesmo nível dos sons feitos aqui."""
    import subprocess
    import numpy as np
    from .biblioteca import arquivo_do_efeito
    arq = arquivo_do_efeito(tipo)
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(arq), "-t", "2.5", "-af", "afade=t=out:st=2.2:d=0.3", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True)
    x = np.frombuffer(r.stdout, np.float32).astype(float)
    pico = np.max(np.abs(x)) if x.size else 0
    return x * (.32 / pico) if pico > 0 else x


def faixa(eventos: list[dict], amostras: int, saida: Path, ganho_db: float = 0.0) -> Path:
    """WAV mono com cada som no seu tempo: eventos [{"tipo", "t", "vol"}]."""
    import numpy as np
    x = np.zeros(amostras)
    for i, e in enumerate(sorted(eventos, key=lambda e: e["t"])):
        p = round(e["t"] * SR)
        if not 0 <= p < amostras:
            continue
        s = (sintetizar(e["tipo"], i) if e["tipo"] in TIPOS else de_arquivo(e["tipo"])) * float(e.get("vol", 1))
        s = s[:amostras - p]
        x[p:p + s.size] += s
    x = np.clip(x * 10 ** (ganho_db / 20), -1, 1)
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(saida), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return saida
