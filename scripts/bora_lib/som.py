"""Som do vídeo: limpa a voz, põe música baixinha que abaixa quando você fala e deixa o volume final em -14 LUFS.

Tudo sai com o mesmo número de amostras da voz cortada, porque a renderização final junta esse áudio com o vídeo.
"""
from __future__ import annotations

import json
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
FADE_DUR = 2.0
FADE_ATRASO = 0.5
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


VOZ_FINAL = "highpass=f=80,acompressor=threshold=-18dB:ratio=2.5:attack=10:release=200"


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
    if chiado or "barulho alto" in fez:
        if tem_limpeza_ia():
            n = _amostras(entrada) if Path(entrada).suffix.lower() == ".wav" else None
            so_voz = saida.with_name(saida.stem + "-so-voz.wav")
            try:
                print(f"Voz: limpando o fundo com IA (leva perto de {_duracao(entrada) / 60:.0f} min)...", file=sys.stderr, flush=True)
                separar_voz(entrada, so_voz)
                tamanho = f",apad=whole_len={n},atrim=end_sample={n}" if n else ""  # o mesmo tamanho da voz cortada
                _ffmpeg("-i", so_voz, "-af", f"aresample={SR},{VOZ_FINAL}{tamanho}", "-ar", SR, "-ac", 2, "-c:a", "pcm_s16le", saida)
                print("Voz: tirei o fundo com IA.", file=sys.stderr, flush=True)
                return saida
            except ErroBora as e:
                print(f"Voz: {e} Vou usar a limpeza comum.", file=sys.stderr, flush=True)
            finally:
                so_voz.unlink(missing_ok=True)
        elif chiado:
            fez += " (a limpeza com IA tira bem mais: preparar-ambiente --limpeza-ia)"
    print(f"Voz: {fez}.", file=sys.stderr, flush=True)
    _ffmpeg("-i", entrada, "-af", (chiado + "," if chiado else "") + VOZ_FINAL,
            "-ar", SR, "-ac", 2, "-c:a", "pcm_s16le", saida)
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


def _preparar_musica(musica: Path, dur: float, saida: Path) -> Path:
    """Música com exatamente 'dur' segundos: corta se for maior, repete com 3 s de transição se for menor.

    Para repetir, faz um laço uma vez só (a música sem o começo, com o fim já misturado no começo: acrossfade de
    min(3 s, 1/3 da música)) e repete esse laço com -stream_loop depois do começo da música, até o número exato de
    amostras. O resultado é o mesmo de emendar cópias com acrossfade, sem guardar a saída inteira na memória (a
    cadeia asplit + acrossfade segurava todas as cópias) (R20.8)."""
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


def mixar(voz: Path, musica: Path | None, saida: Path, *, musica_db: float, fim_ultima_palavra: float,
          trechos: list[dict] | None = None) -> Path:
    """Voz + música (se tiver). A música fica 'musica_db' dB abaixo da voz e abaixa mais ainda quando a voz fala.
    'trechos' muda o volume da música só em partes do vídeo, com volta suave."""
    voz, saida = Path(voz), Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    n = _amostras(voz)
    dur = n / SR
    if musica is None:
        _ffmpeg("-i", voz, "-af", f"aresample={SR},apad=whole_len={n},atrim=end_sample={n}", "-ac", 2, "-c:a", "pcm_f32le", saida)
        return saida
    tmp = saida.with_name(saida.stem + ".musica-temp.wav")
    try:
        _preparar_musica(Path(musica), dur, tmp)
        lufs_voz, _ = medir_lufs(voz)
        lufs_mus, _ = medir_lufs(tmp)
        if lufs_mus <= SEM_SOM:
            raise ErroBora(f"A música '{Path(musica).name}' está muda. Escolha outra.")
        ganho = (lufs_voz + musica_db) - lufs_mus if lufs_voz > SEM_SOM else musica_db
        fade_dur = min(FADE_DUR, dur)
        inicio = min(fim_ultima_palavra + FADE_ATRASO, dur - fade_dur)
        inicio = max(inicio, 0.0)
        # a chave do ducking é a voz igualada a -16 LUFS: quem fala baixo também abaixa a música (limiar 0.03 fixo)
        ganho_chave = (CHAVE_LUFS - lufs_voz) if lufs_voz > SEM_SOM else 0.0
        filtro = (
            f"[0:a]aresample={SR},aformat=sample_fmts=fltp:channel_layouts=stereo,asplit=2[v][k0];"
            f"[k0]volume={ganho_chave:.3f}dB[k];"
            f"[1:a]volume={ganho:.3f}dB,"
            + (f"volume=eval=frame:volume='{expressao_trechos(trechos)}'," if trechos else "")
            + f"afade=t=out:st={inicio:.3f}:d={fade_dur:.3f}[m];"
            f"[m][k]sidechaincompress=threshold=0.03:ratio=4:attack=20:release=350[duck];"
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


def _por_sons_das_cenas(p: Projeto, voz: Path, misto: Path, n: int) -> None:
    """Soma na mistura os sons das cenas aprovadas, no volume certo perto da voz. Sem cena, não mexe em nada."""
    from . import cenas, sons
    eventos = cenas.sons_do_video(p)
    if not eventos:
        return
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
        _por_sons_das_cenas(p, limpa, misto, n)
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
