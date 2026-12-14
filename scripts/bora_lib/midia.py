"""Sondagem de arquivos de vídeo/áudio com ffprobe e extração de áudio."""
from __future__ import annotations

import functools
import json
import math
import re
import dataclasses
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .caminhos import ErroBora, rodar

_HDR = {"arib-std-b67", "smpte2084"}
TERMOS_POR_NIVEL = 10
_PADRAO = [(24, 1), (25, 1), (30000, 1001), (30, 1), (50, 1), (60000, 1001), (60, 1)]


@dataclass
class Info:
    arquivo: str
    dur: float
    w: int
    h: int
    fps_num: int
    fps_den: int
    vfr: bool
    hdr: bool
    transfer: str
    faixas_audio: int
    sr: int
    # start_time de cada fluxo no relógio do arquivo (s). O WAV de trabalho começa no 1º quadro do vídeo (I2).
    ini_video: float = 0.0
    ini_audio: list = field(default_factory=list)  # um por faixa de áudio
    # cor do vídeo SDR (color_space e color_range do ffprobe): bt601 ou faixa cheia é convertido na montagem
    espaco_cor: str = ""
    faixa_cor: str = ""

    @property
    def fps(self) -> float:
        return self.fps_num / self.fps_den

    @classmethod
    def de_dict(cls, d: dict) -> "Info":
        """Info a partir do dicionário salvo no projeto.json: só os campos conhecidos (projeto de outra versão da
        skill pode ter campo a mais ou a menos; o que falta fica com o valor padrão)."""
        nomes = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in nomes})


def _fracao(texto: str) -> Fraction:
    try:
        f = Fraction(texto)
    except (ValueError, ZeroDivisionError):
        return Fraction(0)
    return f


def _rotacao(v: dict) -> int:
    """Rotação de exibição em graus (celular em pé grava deitado e marca 90/-90/270)."""
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                return int(round(float(sd["rotation"])))
            except (TypeError, ValueError):
                pass
    try:
        return int(float((v.get("tags") or {}).get("rotate", 0)))
    except (TypeError, ValueError):
        return 0


def _segundos_etiqueta(texto: str) -> float:
    """'00:10:00.033000000' (etiqueta DURATION do MKV) em segundos; 0 se não der para ler."""
    m = re.fullmatch(r"(\d+):(\d+):(\d+(?:\.\d+)?)", (texto or "").strip())
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def _duracao_video(v: dict, dados: dict, num: int, den: int, vfr: bool) -> float:
    """Duração do VÍDEO (não do arquivo, que inclui o áudio): é ela que conta os quadros da lista de cortes.

    Ordem: duração do stream; etiqueta DURATION (MKV/OBS); quadros / fps (só CFR); duração do arquivo.
    """
    for valor in (v.get("duration"), _segundos_etiqueta((v.get("tags") or {}).get("DURATION", ""))):
        try:
            if valor and float(valor) > 0:
                return float(valor)
        except (TypeError, ValueError):
            pass
    try:
        nb = int(v.get("nb_frames") or 0)
    except (TypeError, ValueError):
        nb = 0
    if nb > 0 and not vfr:
        return nb * den / num
    return float(dados.get("format", {}).get("duration") or 0)


def _inicio(fluxo: dict) -> float:
    try:
        return float(fluxo.get("start_time") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _fluxos(arquivo: Path) -> tuple[list[dict], list[dict]]:
    """(vídeos sem capa, áudios) do ffprobe; listas vazias se não deu para ler."""
    r = rodar(["ffprobe", "-v", "error", "-show_streams", "-of", "json", arquivo], checar=False)
    try:
        streams = json.loads(r.stdout or "{}").get("streams", [])
    except ValueError:
        streams = []
    videos = [s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")]
    return videos, [s for s in streams if s.get("codec_type") == "audio"]


def inicio_da_midia(arquivo: Path, faixa: int = 0) -> float:
    """Onde o WAV de trabalho começa, no relógio do arquivo: no 1º quadro do vídeo (é ele que conta os quadros da
    lista de cortes). Arquivo só de áudio: no começo da própria faixa."""
    videos, audios = _fluxos(Path(arquivo))
    if videos:
        return _inicio(videos[0])
    return _inicio(audios[faixa]) if 0 <= faixa < len(audios) else 0.0


def sondar(arquivo: Path) -> Info:
    arquivo = Path(arquivo)
    if not arquivo.exists():
        raise ErroBora(f"Não encontrei o arquivo: {arquivo}")
    r = rodar(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", arquivo], checar=False)
    if r.returncode != 0:
        raise ErroBora(f"Não consegui ler o arquivo '{arquivo.name}'. Ele pode estar corrompido ou não ser um vídeo.")
    dados = json.loads(r.stdout or "{}")
    streams = dados.get("streams", [])
    videos = [s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    if not videos:
        raise ErroBora(f"O arquivo '{arquivo.name}' não tem vídeo.")
    v = videos[0]
    rfr, afr = _fracao(v.get("r_frame_rate", "0/1")), _fracao(v.get("avg_frame_rate", "0/1"))
    vfr = bool(rfr > 0 and afr > 0 and abs(rfr - afr) / rfr > Fraction(5, 1000))
    if vfr:
        # Ruling R3: usa a média, arredondada para a taxa padrão mais próxima
        num, den = min(_PADRAO, key=lambda p: abs(Fraction(*p) - afr))
    else:
        base = rfr if rfr > 0 else afr
        num, den = base.numerator, base.denominator
        if num == 0:
            raise ErroBora(f"Não consegui descobrir os quadros por segundo de '{arquivo.name}'.")
    transfer = v.get("color_transfer", "") or ""
    dur = _duracao_video(v, dados, num, den, vfr)
    w, h = int(v["width"]), int(v["height"])
    if abs(_rotacao(v)) % 180 == 90:
        w, h = h, w  # o ffmpeg desvira sozinho ao decodificar: o tamanho que importa é o de exibição
    return Info(
        arquivo=str(arquivo), dur=dur, w=w, h=h,
        fps_num=num, fps_den=den, vfr=vfr, hdr=transfer in _HDR, transfer=transfer,
        faixas_audio=len(audios), sr=int(audios[0].get("sample_rate", 0)) if audios else 0,
        ini_video=_inicio(v), ini_audio=[_inicio(a) for a in audios],
        espaco_cor=v.get("color_space", "") or "", faixa_cor=v.get("color_range", "") or "",
    )


def versao_maior(texto: str) -> int | None:
    """Número maior da versão no texto de `ffmpeg -version` ("ffmpeg version 9.0.2-..." ou "n7.1" → 9 / 7).

    Versão de teste (git do BtbN "N-110000-g...", git do gyan "2025-01-01-git-...") devolve None: o número não diz
    nada. Quem precisa saber o que essa versão aceita pergunta ao próprio ffmpeg (flag_script_filtro).
    """
    m = re.search(r"ffmpeg version\s+n?(\d+)\.", texto)
    return int(m.group(1)) if m else None


def ffmpeg_maior() -> int | None:
    return versao_maior(rodar(["ffmpeg", "-version"]).stdout)


@functools.lru_cache(maxsize=None)
def flag_script_filtro() -> str:
    """'-/filter_complex' (ffmpeg 7 ou mais novo) ou '-filter_complex_script' (antes; o 9 não tem mais).

    Com a versão desconhecida, olha a ajuda completa do ffmpeg: se ela ainda cita o -filter_complex_script, usa ele;
    senão, a forma nova. A resposta fica guardada (uma pergunta por execução)."""
    maior = ffmpeg_maior()
    if maior is None:
        r = rodar(["ffmpeg", "-hide_banner", "-h", "full"], checar=False)
        return "-filter_complex_script" if "filter_complex_script" in (r.stdout or "") + (r.stderr or "") else "-/filter_complex"
    return "-/filter_complex" if maior >= 7 else "-filter_complex_script"


def args_script_filtro(arquivo: Path) -> list[str]:
    """Argumentos do ffmpeg para ler o filtro complexo de um arquivo."""
    return [flag_script_filtro(), str(arquivo)]


def extrair_wav(arquivo: Path, saida: Path, *, sr: int = 48000, canais: int = 2, faixa: int = 0,
                inicio_s: float | None = None) -> Path:
    """WAV 16 bits da faixa de áudio, começando em inicio_s do relógio do arquivo (None: inicio_da_midia, o 1º
    quadro do vídeo). Áudio que começa depois ganha silêncio na frente; o que começa antes é aparado; buraco no
    meio vira silêncio (aresample async=1 com -copyts). Sem isso, um áudio que começa 0,48 s depois do vídeo saía
    0,48 s adiantado no vídeo final (I2)."""
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    if inicio_s is None:
        inicio_s = inicio_da_midia(Path(arquivo), faixa)
    rodar(["ffmpeg", "-y", "-loglevel", "error", "-copyts", "-i", arquivo, "-map", f"0:a:{faixa}", "-vn",
           "-af", f"aresample={sr}:async=1:first_pts={round(inicio_s * sr)}",
           "-ac", str(canais), "-ar", str(sr), "-c:a", "pcm_s16le", saida])
    return saida


def soma_em_arvore(termos: list[str]) -> str:
    """Soma "a+b+…" em grupos entre parênteses, no máximo TERMOS_POR_NIVEL por nível (fica rasa para o ffmpeg).

    O ffmpeg 9 recusa expressão com uma soma de ~100 termos em fila (no select, 101 between(); no zoompan, 98 termos).
    Usada no select da renderização e no zoompan do zoom.
    """
    if len(termos) <= TERMOS_POR_NIVEL:
        return "+".join(termos)
    tam = math.ceil(len(termos) / TERMOS_POR_NIVEL)
    return "+".join(f"({soma_em_arvore(termos[i:i + tam])})" for i in range(0, len(termos), tam))


def tamanho_saida(info) -> tuple[int, int]:
    """Tamanho do vídeo final (largura, altura): o da fonte, reduzido para caber em 1080p mantendo a proporção.

    Horizontal cabe em 1920x1080; vertical cabe em 1080x1920. Nunca aumenta. Lados sempre pares.
    Aceita um Info ou o dicionário `info` de uma fonte do projeto. A legenda e a renderização usam a mesma conta.
    """
    w = info["w"] if isinstance(info, dict) else info.w
    h = info["h"] if isinstance(info, dict) else info.h
    maxw, maxh = (1920, 1080) if w >= h else (1080, 1920)
    f = min(1.0, maxw / w, maxh / h)
    if f < 1.0:
        w, h = round(w * f), round(h * f)
    return w - w % 2, h - h % 2
