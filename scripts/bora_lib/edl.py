"""Lista de cortes em quadros inteiros (EDL), mapa de tempo e voz cortada sem dessincronizar.

Regras:
- cada remoção [a, b] (segundos) vira os quadros [ceil(a*fps), floor(b*fps)) da fonte; o fps vem sempre do Info;
- o corte nunca entra em [ini - folga, fim + folga] de uma palavra que fica (inclusive nas pausas);
- remoção com menos de 2 quadros some; pedaço que fica com menos de 3 quadros é absorvido pela remoção vizinha;
- o áudio é cortado nas amostras calculadas a partir do número do quadro com frações exatas, então o erro de
  arredondamento de um corte não se soma ao do próximo;
- fade linear de fade_ms nas duas pontas de TODO pedaço (inclusive o começo e o fim do arquivo todo).
"""
from __future__ import annotations

import bisect
import dataclasses
import json
import math
import sys
import wave
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING

from . import estilo
from .caminhos import ErroBora, ao_lado, escrever_texto, pasta_projeto, trocar
from .cortes import bordas_no_silencio, energias_do_projeto, pausas
from .midia import Info
from .projeto import VERSAO, Projeto, carregar, invalidar, so_campos

if TYPE_CHECKING:  # numpy só é carregado quando o áudio é cortado (o conferir roda sem ele)
    import numpy as np

QUADROS_REMOCAO_MIN = 2
QUADROS_PEDACO_MIN = 3
BLOCO_S = 10  # lê o áudio em blocos de no máximo 10 s
_EPS = 1e-9
_TOL_FIM = Fraction(1, 10**6)


@dataclass
class Segmento:
    fonte: str
    q_ini: int  # quadro inicial (inclusive)
    q_fim: int  # quadro final (exclusivo)


def _unir(intervalos: list[tuple[float, float]]) -> list[tuple[float, float]]:
    saida: list[list[float]] = []
    for a, b in sorted(intervalos):
        if saida and a <= saida[-1][1] + _EPS:
            saida[-1][1] = max(saida[-1][1], b)
        else:
            saida.append([a, b])
    return [(a, b) for a, b in saida]


def _tirar_zonas(a: float, b: float, zonas: list[tuple[float, float]]) -> list[tuple[float, float]]:
    partes = [(a, b)]
    for za, zb in zonas:
        novas = []
        for x, y in partes:
            if zb <= x or za >= y:
                novas.append((x, y))
                continue
            if x < za:
                novas.append((x, za))
            if zb < y:
                novas.append((zb, y))
        partes = novas
    return partes


def _quadros_da_fonte(i: Info) -> int:
    return int(round(i.dur * i.fps_num / i.fps_den))


def _construir_fonte(fonte: str, i: Info, remocoes: list[tuple[float, float]], palavras: list[dict],
                     folga: float) -> list[Segmento]:
    fps = Fraction(i.fps_num, i.fps_den)
    total = _quadros_da_fonte(i)
    zonas = _unir([(w["ini"] - folga, w["fim"] + folga) for w in palavras])
    quadros: list[list[int]] = []
    for a, b in _unir(remocoes):
        for x, y in _tirar_zonas(a, b, zonas):
            q0 = max(0, math.ceil(x * float(fps) - _EPS))
            q1 = min(total, math.floor(y * float(fps) + _EPS))
            if q1 - q0 >= QUADROS_REMOCAO_MIN:
                quadros.append([q0, q1])
    quadros.sort()
    # remoções coladas viram uma; pedaço que fica com menos de 3 quadros é absorvido
    fpsf = float(fps)

    def tem_palavra(q0: int, q1: int) -> bool:
        """O pedaço de quadros [q0, q1) encosta numa zona protegida de palavra que fica?"""
        return any(za * fpsf < q1 and zb * fpsf > q0 for za, zb in zonas)

    juntas: list[list[int]] = []
    for q in quadros:
        if juntas and q[0] - juntas[-1][1] < QUADROS_PEDACO_MIN and not tem_palavra(juntas[-1][1], q[0]):
            juntas[-1][1] = max(juntas[-1][1], q[1])
        else:
            juntas.append(list(q))
    quadros = juntas
    if quadros and 0 < quadros[0][0] < QUADROS_PEDACO_MIN and not tem_palavra(0, quadros[0][0]):
        quadros[0][0] = 0
    if quadros and 0 < total - quadros[-1][1] < QUADROS_PEDACO_MIN and not tem_palavra(quadros[-1][1], total):
        quadros[-1][1] = total
    segs, pos = [], 0
    for q0, q1 in quadros:
        if q0 > pos:
            segs.append(Segmento(fonte, pos, q0))
        pos = max(pos, q1)
    if pos < total:
        segs.append(Segmento(fonte, pos, total))
    return segs


def construir(fontes: dict[str, Info], remocoes: list[tuple[str, float, float]], palavras_mantidas: list[dict],
              folga: float = 0.04) -> list[Segmento]:
    """Trechos que ficam, em quadros inteiros, na ordem das fontes. Remoções da mesma fonte que se tocam viram uma."""
    segs: list[Segmento] = []
    for fonte, i in fontes.items():
        rem = [(a, b) for f, a, b in remocoes if f == fonte]
        ws = [w for w in palavras_mantidas if w.get("fonte", fonte) == fonte]
        segs += _construir_fonte(fonte, i, rem, ws, folga)
    return segs


class MapaTempo:
    """Converte o tempo de cada fonte para o tempo do vídeo cortado."""

    def __init__(self, segmentos: list[Segmento], fontes: dict[str, Info]):
        por_fonte: dict[str, list[tuple[Fraction, Fraction, Fraction]]] = {}
        self._juncoes: list[Fraction] = []
        self._ordem: list[tuple[Fraction, Fraction, Segmento, Fraction]] = []  # (início na saída, fim, trecho, passo)
        acum = Fraction(0)
        for k, s in enumerate(segmentos):
            i = fontes[s.fonte]
            passo = Fraction(i.fps_den, i.fps_num)
            ini, fim = s.q_ini * passo, s.q_fim * passo
            por_fonte.setdefault(s.fonte, []).append((ini, fim, acum))
            if k:
                self._juncoes.append(acum)
            if s.q_fim > s.q_ini:
                self._ordem.append((acum, acum + fim - ini, s, passo))
            acum += fim - ini
        self._total = acum
        self._por_fonte = {f: sorted(v) for f, v in por_fonte.items()}
        self._inicios = {f: [x[0] for x in v] for f, v in self._por_fonte.items()}

    def para_saida(self, fonte: str, t: float, incluir_fim: bool = False) -> float | None:
        """Tempo na saída, ou None se t caiu num trecho cortado. incluir_fim aceita t == fim do trecho."""
        itens = self._por_fonte.get(fonte)
        if not itens:
            return None
        tt = Fraction(t)
        k = bisect.bisect_right(self._inicios[fonte], tt) - 1
        if k < 0:
            return None
        ini, fim, saida = itens[k]
        if tt < fim or (incluir_fim and abs(tt - fim) < _TOL_FIM):
            return float(saida + tt - ini)
        return None

    def para_fonte(self, t: float) -> tuple[str, int]:
        """O contrário de para_saida: (fonte, quadro da fonte) que aparece no tempo t do vídeo cortado.
        Antes do começo dá o primeiro quadro; depois do fim, o último."""
        if not self._ordem:
            raise ErroBora("A lista de cortes está vazia. Rode o comando 'cortar' de novo.")
        tt = Fraction(t).limit_denominator(10**6)
        for ini, fim, s, passo in self._ordem:
            if tt < fim:
                q = s.q_ini + math.floor(max(Fraction(0), tt - ini) / passo + Fraction(1, 10**6))
                return s.fonte, min(q, s.q_fim - 1)
        s = self._ordem[-1][2]
        return s.fonte, s.q_fim - 1

    def duracao(self) -> float:
        return float(self._total)

    def juncoes(self) -> list[float]:
        """Tempos da saída onde um trecho encontra o próximo (sem o 0 e sem o fim)."""
        return [float(x) for x in self._juncoes]


def carregar_segmentos(p: Projeto) -> list[Segmento]:
    """Os trechos que ficam, lidos do trabalho/edl.json que o comando 'cortar' salvou."""
    arq = p.caminho("trabalho/edl.json")
    if not arq.exists():
        raise ErroBora("Ainda não cortei o vídeo neste projeto. Rode o comando 'cortar' primeiro.")
    edl = json.loads(arq.read_text(encoding="utf-8"))
    return [Segmento(**so_campos(Segmento, s)) for s in edl["segmentos"]]


def carregar_mapa(p: Projeto) -> MapaTempo:
    """Refaz o mapa de tempo a partir do trabalho/edl.json que o comando 'cortar' salvou."""
    fontes = {f.id: Info.de_dict(f.info) for f in p.fontes}
    return MapaTempo(carregar_segmentos(p), fontes)


def retemporizar(palavras: list[dict], mapa: MapaTempo) -> list[dict]:
    """Palavras na linha do tempo da saída; a que foi cortada (ou cai no corte) sai da lista."""
    saida = []
    for w in palavras:
        ini = mapa.para_saida(w["fonte"], w["ini"])
        fim = mapa.para_saida(w["fonte"], w["fim"], incluir_fim=True)
        if ini is None or fim is None:
            continue
        saida.append({**w, "ini": round(ini, 4), "fim": round(fim, 4)})
    return saida


def _amostra(q: int, i: Info, sr: int) -> int:
    """Amostra onde o quadro q começa na fonte."""
    return round(Fraction(q) * i.fps_den * sr / i.fps_num)


def _fade_bloco(bloco: np.ndarray, pos0: int, total: int, nf: int) -> np.ndarray:
    import numpy as np

    if nf <= 0:
        return bloco
    pos = np.arange(pos0, pos0 + len(bloco))
    ganho = np.minimum(1.0, np.minimum((pos + 1) / (nf + 1), (total - pos) / (nf + 1)))
    return np.clip(np.rint(bloco * ganho[:, None]), -32768, 32767).astype("<i2")


def cortar_audio(segmentos: list[Segmento], wav_por_fonte: dict[str, Path], fontes: dict[str, Info],
                 saida: Path, fade_ms: float = 12.0) -> Path:
    """Junta os trechos do áudio (48 kHz, 16 bits, estéreo) sem carregar o arquivo inteiro na memória."""
    import numpy as np

    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    parcial = ao_lado(saida)  # a voz antiga fica inteira até a nova ficar pronta
    abertos: dict[str, wave.Wave_read] = {}
    try:
        for s in segmentos:
            if s.fonte not in abertos:
                arq = wav_por_fonte.get(s.fonte)
                if arq is None or not Path(arq).exists():
                    raise ErroBora(f"Não achei o áudio do arquivo '{s.fonte}'. Rode o comando 'transcrever' primeiro.")
                w = wave.open(str(arq), "rb")
                abertos[s.fonte] = w
                if w.getsampwidth() != 2 or w.getnchannels() != 2:
                    raise ErroBora(f"O áudio de '{s.fonte}' não está no formato esperado (estéreo, 16 bits). Rode 'transcrever' de novo.")
        sr = next(iter(abertos.values())).getframerate() if abertos else 48000
        with wave.open(str(parcial), "wb") as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(sr)
            acum = Fraction(0)  # segundos de saída; o fim de cada pedaço vem do total, sem somar arredondamentos
            for s in segmentos:
                w, i = abertos[s.fonte], fontes[s.fonte]
                a0 = _amostra(s.q_ini, i, sr)
                antes = round(acum * sr)
                acum += Fraction(s.q_fim - s.q_ini) * i.fps_den / i.fps_num
                total = round(acum * sr) - antes
                nf = min(round(fade_ms / 1000 * sr), total // 2)
                w.setpos(min(a0, w.getnframes()))
                feito = 0
                while feito < total:
                    n = min(BLOCO_S * sr, total - feito)
                    cru = w.readframes(n)
                    bloco = np.frombuffer(cru, dtype="<i2").reshape(-1, 2)
                    if len(bloco) < n:  # áudio mais curto que o vídeo: completa com silêncio
                        bloco = np.vstack([bloco, np.zeros((n - len(bloco), 2), dtype="<i2")])
                    out.writeframes(_fade_bloco(bloco, feito, total, nf).tobytes())
                    feito += n
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    finally:
        for w in abertos.values():
            w.close()
    trocar(parcial, saida)
    return saida


# ---------------- linha de comando ----------------

def _tempo(s: float) -> str:
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def _dentro(w: dict, c: dict) -> bool:
    """A palavra sai quando pelo menos metade dela está dentro do corte aprovado."""
    if w.get("fonte") != c["fonte"]:
        return False
    dur = w["fim"] - w["ini"]
    sobra = min(w["fim"], c["fim"]) - max(w["ini"], c["ini"])
    return sobra >= 0.5 * dur - 1e-9 if dur > 0 else c["ini"] <= w["ini"] <= c["fim"]


def _reduzidos(aprovados: list[dict], segs: list[Segmento], fontes: dict[str, Info]) -> list[str]:
    """Ids dos cortes aprovados que perderam mais de 30% do tamanho (por proteção de palavra ou arredondamento)."""
    mantido: dict[str, list[tuple[float, float]]] = {}
    for s in segs:
        i = fontes[s.fonte]
        mantido.setdefault(s.fonte, []).append((s.q_ini * i.fps_den / i.fps_num, s.q_fim * i.fps_den / i.fps_num))
    ids = []
    for c in aprovados:
        tam = c["fim"] - c["ini"]
        i = fontes.get(c["fonte"])
        if i is None or tam <= 0:
            continue
        fica = sum(max(0.0, min(b, c["fim"]) - max(a, c["ini"])) for a, b in mantido.get(c["fonte"], []))
        tirado = tam - fica
        quadro = i.fps_den / i.fps_num
        if tirado < 0.7 * tam and tam - tirado > 2 * quadro:
            ids.append(c["id"])
    return ids


def cortar(p: Projeto) -> dict:
    arq_pal = p.caminho("trabalho/palavras.json")
    if not arq_pal.exists():
        raise ErroBora("Ainda não tem transcrição neste projeto. Rode o comando 'transcrever' primeiro.")
    arq_apr = p.caminho("revisao/cortes-aprovados.json")
    if not arq_apr.exists():
        raise ErroBora("Os cortes ainda não foram aprovados. Aprove primeiro, por exemplo: aprovar --projeto \"<nome>\" \"pode tudo\".")
    palavras = json.loads(arq_pal.read_text(encoding="utf-8"))
    aprovados = json.loads(arq_apr.read_text(encoding="utf-8")).get("cortes", [])
    try:
        ritmo = estilo.carregar(p.canal).ritmo
    except ErroBora:
        print(f"O canal '{p.canal}' ainda não tem estilo; usando o ritmo médio.", file=sys.stderr, flush=True)
        ritmo = "medio"
    fontes = {f.id: Info.de_dict(f.info) for f in p.fontes}
    energias = energias_do_projeto(p)
    mantidas = [w for w in palavras if not any(_dentro(w, c) for c in aprovados)]
    # as bordas dos cortes aprovados vão pro silêncio de verdade, como as dos cortes de pausa (R20.18)
    por_fonte: dict[str, list[dict]] = {}
    for w in sorted(palavras, key=lambda w: (w["ini"], w["fim"])):
        por_fonte.setdefault(w.get("fonte", ""), []).append(w)
    ajustados = []
    for c in aprovados:
        ini, fim = bordas_no_silencio(c, por_fonte.get(c["fonte"], []), energias.get(c["fonte"]))
        ajustados.append({**c, "ini": ini, "fim": fim})
    remocoes = [(c["fonte"], c["ini"], c["fim"]) for c in ajustados]
    remocoes += pausas(palavras, ritmo, {k: i.dur for k, i in fontes.items()}, energias)
    segs = construir(fontes, remocoes, mantidas)
    if not segs:
        raise ErroBora("Os cortes tiram o vídeo inteiro. Revise os cortes aprovados.")
    mapa = MapaTempo(segs, fontes)
    reduzidos = _reduzidos(ajustados, segs, fontes)
    for cid in reduzidos:
        print(f"Aviso: o corte {cid} saiu menor do que você aprovou, porque encosta numa palavra que fica. "
              "Ouça esse trecho no vídeo.", file=sys.stderr, flush=True)
    wavs = {f.id: p.caminho(f"trabalho/audio-{f.id}.wav") for f in p.fontes}
    invalidar(p)  # legenda, zoom, som e prévia do corte anterior não valem mais (I3)
    print("Cortando a voz...", file=sys.stderr, flush=True)
    voz = cortar_audio(segs, wavs, fontes, p.caminho("trabalho/voz.wav"))
    edl = {"versao": VERSAO, "fps": {k: [i.fps_num, i.fps_den] for k, i in fontes.items()},
           "segmentos": [dataclasses.asdict(s) for s in segs],
           "cortes_reduzidos": reduzidos}
    escrever_texto(p.caminho("trabalho/edl.json"), json.dumps(edl, ensure_ascii=False, indent=2) + "\n")
    saida = retemporizar(mantidas, mapa)
    escrever_texto(p.caminho("trabalho/palavras-saida.json"), json.dumps(saida, ensure_ascii=False, indent=2) + "\n")
    p.marcar("cortes_aplicados")
    antes = sum(i.dur for i in fontes.values())
    juncoes = len(mapa.juncoes())  # N = quantas emendas tem o vídeo cortado
    return {"de_s": round(antes, 1), "para_s": round(mapa.duracao(), 1), "cortes": juncoes, "cortes_reduzidos": reduzidos,
            "voz": str(voz), "edl": str(p.caminho("trabalho/edl.json")),
            "texto": f"de {_tempo(antes)} para {_tempo(mapa.duracao())}, {juncoes} cortes"}


def _cmd_cortar(args):
    r = cortar(carregar(pasta_projeto(args.projeto)))
    return r if args.json else r["texto"]


def registrar(sub) -> None:
    c = sub.add_parser("cortar", help="aplica os cortes aprovados e as pausas e corta a voz")
    c.add_argument("--projeto", required=True)
    c.set_defaults(funcao=_cmd_cortar)
