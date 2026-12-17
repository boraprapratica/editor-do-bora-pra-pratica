"""Lista de cortes em quadros inteiros (EDL), mapa de tempo e voz cortada sem dessincronizar.

Regras:
- cada remoção [a, b] (segundos) vira os quadros [ceil(a*fps), floor(b*fps)) da fonte; o fps vem sempre do Info;
- o corte nunca entra em [ini - folga, fim + folga] de uma palavra que fica (inclusive nas pausas); com o som medido
  (ini_som/fim_som, da escuta), a zona protegida é o som da palavra, e o respiro já vem do plano dos cortes;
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

from . import escuta, estilo
from .caminhos import ErroBora, ao_lado, escrever_texto, pasta_projeto, trocar
from .cortes import bordas_no_silencio, energias_do_projeto, pausas, plano_pelo_som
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
    zonas = _unir([(w["ini_som"], w["fim_som"]) if "ini_som" in w else (w["ini"] - folga, w["fim"] + folga)
                   for w in palavras])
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


def _no_corte(w: dict, aprovados: list[dict]) -> bool:
    return any(_dentro(w, c) for c in aprovados)


def _modelo_da_conferencia(p: Projeto):
    """O modelo de transcrição já baixado (o do projeto, senão small ou medium), ou None. Nunca baixa nada."""
    from . import transcricao
    gravado = getattr(p, "modelo_transcricao", "") or ""
    for nome in ([gravado] if gravado else []) + ["small", "medium"]:
        if transcricao.modelo_no_disco(nome):
            try:
                return transcricao.carregar_modelo(nome, False)
            except ErroBora:
                return None
    return None


def _segmentos_de(fonte: str, iv: list[list[float]], i: Info) -> list[Segmento]:
    """Trechos em segundos de volta para quadros inteiros, arredondando pra fora (fica um pouco mais, nunca menos)."""
    fps = i.fps_num / i.fps_den
    total = _quadros_da_fonte(i)
    q: list[list[int]] = []
    for a, b in iv:
        q0 = max(0, math.floor(a * fps + 1e-6))
        q1 = min(total, math.ceil(b * fps - 1e-6))
        if q and q0 <= q[-1][1]:
            q[-1][1] = max(q[-1][1], q1)
        elif q1 > q0:
            q.append([q0, q1])
    return [Segmento(fonte, a, b) for a, b in q]


def _conferir(p: Projeto, fontes: dict[str, Info], segs: list[Segmento], com_som: dict[str, list[dict]],
              perfis: dict, aprovados: list[dict]) -> tuple[list[Segmento], escuta.Conferencia]:
    """Conferência só de áudio depois do corte (roda sempre, sem IA): palavra que fica e sumiu, palavra mordida na
    ponta de um trecho (corrige), começo com respiração (corrige), palavra cortada que ficou e, em cada emenda de
    corte aprovado, a retranscrição de 3 s em volta (pega palavra mordida que a energia não vê). Emenda de corte
    curto acusada é mudada de lugar ou desfeita sozinha (escuta.consertar_emenda)."""
    total = escuta.Conferencia()
    ivs: dict[str, list[list[float]]] = {}
    for fonte, i in fontes.items():
        meus = [s for s in segs if s.fonte == fonte]
        fps = i.fps_num / i.fps_den
        iv = [[s.q_ini / fps, s.q_fim / fps] for s in meus]
        if fonte in com_som and meus:
            iv, conf = escuta.conferir_fonte(perfis[fonte], com_som[fonte], iv, fps)
            iv = [[s.q_ini / fps, s.q_fim / fps] for s in _segmentos_de(fonte, iv, i)]
            for campo in ("perdidas", "mordidas_corrigidas", "vazadas", "respiracao", "respiros"):
                getattr(total, campo).extend(dict(x, fonte=fonte) if isinstance(x, dict) else x for x in getattr(conf, campo))
            total.respiracao_corrigida += conf.respiracao_corrigida
            total.emendas += conf.emendas
        ivs[fonte] = iv

    def trechos_de(ivs_: dict) -> list[tuple[str, float, float]]:
        return [(f, a, b) for f in fontes for a, b in ivs_[f]]

    def inicio_da_fonte(ivs_: dict, fonte: str) -> float:
        acum = 0.0
        for f in fontes:
            if f == fonte:
                return acum
            acum += sum(b - a for a, b in ivs_[f])
        return acum

    emendas: list[dict] = []
    for fonte in com_som:
        for e in escuta.emendas_da_fonte(com_som[fonte], ivs[fonte], inicio_da_fonte(ivs, fonte)):
            if e["editorial"]:
                c = next((c for c in aprovados if c["fonte"] == fonte and c["ini"] - 0.4 <= e["t_fonte"] <= c["fim"] + 0.4), None)
                emendas.append(dict(e, fonte=fonte, corte=c["id"] if c else ""))
    if emendas:
        modelo = _modelo_da_conferencia(p)
        if modelo is None:
            total.avisos.append(f"Não ouvi de novo as emendas dos cortes aprovados ({len(emendas)}) porque o modelo "
                                "de transcrição não está no computador. O resto da conferência foi feito.")
        else:
            print(f"Ouvindo de novo as {len(emendas)} emendas dos cortes aprovados...", file=sys.stderr, flush=True)
            wavs = {f.id: p.caminho(f"trabalho/fala-{f.id}.wav") for f in p.fontes}
            total.emendas_ouvidas = len(emendas)
            acusadas = escuta.reouvir_emendas(emendas, trechos_de(ivs), wavs, modelo)
            total.emendas_acusadas = _consertar(acusadas, ivs, perfis, trechos_de, inicio_da_fonte, wavs, modelo, total)
    novos = [s for f, i in fontes.items() for s in _segmentos_de(f, ivs[f], i)]
    return novos, total


def _consertar(acusadas: list[dict], ivs: dict, perfis: dict, trechos_de, inicio_da_fonte, wavs: dict, modelo,
               total: escuta.Conferencia) -> list[dict]:
    """Tenta consertar cada emenda acusada; devolve as que continuam acusadas (viram aviso)."""
    ficam = []
    for e in acusadas:
        fonte = e["fonte"]
        iv = ivs[fonte]
        k = next((k for k in range(len(iv) - 1) if abs(iv[k][1] - e["t_fonte"]) < 1e-3), None)
        if k is None:
            ficam.append(e)
            continue
        ponto = iv[k][1]

        def ouvir(cand: list[list[float]], palavra_cortada: bool) -> bool:
            outros = dict(ivs, **{fonte: cand})
            acum = inicio_da_fonte(outros, fonte)
            for a, b in cand:  # tempo, no vídeo cortado, da emenda (ou de onde ela era)
                if b >= ponto - 1e-6:
                    acum += max(0.0, min(ponto, b) - a)
                    break
                acum += b - a
            res = escuta.reouvir_emendas([dict(e, t=acum)], trechos_de(outros), wavs, modelo)
            return not res if palavra_cortada else not any(r.get("mordida") for r in res)

        novo, como = escuta.consertar_emenda(perfis[fonte], iv, k, e, ouvir)
        if como == "engano":
            total.alarmes_falsos += 1
        elif como == "movida":
            ivs[fonte] = novo
            total.emendas_movidas.append(e)
        elif como == "desfeita":
            ivs[fonte] = novo
            total.cortes_desfeitos.append(e)
        else:
            ficam.append(e)
    return ficam


def _avisos_da_conferencia(conf: escuta.Conferencia, mapa: MapaTempo) -> list[str]:
    def quando(fonte: str, t: float) -> str:
        s = mapa.para_saida(fonte, t)
        return f"em {_tempo_fino(s)} do vídeo cortado" if s is not None else f"em {_tempo_fino(t)} do arquivo {fonte}"

    avisos = list(conf.avisos)
    for x in conf.perdidas:
        avisos.append(f"A palavra \"{x['palavra']}\" ({quando(x['fonte'], x['t'])}) devia ficar, mas quase não "
                      "aparece no corte. Ouça esse trecho.")
    for x in conf.vazadas:
        avisos.append(f"A palavra \"{x['palavra']}\", que você mandou cortar, ainda aparece {quando(x['fonte'], x['t'])}, "
                      "porque está grudada numa palavra que fica.")
    for e in conf.cortes_desfeitos:
        qual = f"o corte {e['corte']}" if e.get("corte") else "um corte"
        avisos.append(f"Não fiz {qual} (\"{e.get('saiu_antes', '')}\", perto de {_tempo_fino(e['t'])} do vídeo cortado): "
                      f"ouvindo de novo, {'; '.join(e['motivos'])}, e mudar o corte de lugar não resolveu. "
                      "A repetição ficou no vídeo, mas nenhuma palavra sumiu.")
    for e in conf.emendas_acusadas:
        qual = f" (corte {e['corte']})" if e.get("corte") else ""
        avisos.append(f"Emenda em {_tempo_fino(e['t'])} do vídeo cortado{qual}: ouvindo de novo, {'; '.join(e['motivos'])}. "
                      "Pode ser engano da transcrição, mas vale ouvir. Se mordeu, aprove de novo mantendo esse corte"
                      + (f" (\"{e['corte']} mantém\")" if e.get("corte") else "") + " ou ajuste a leitura.")
    return avisos


def _emenda_do_corte(segs: list[Segmento], fontes: dict[str, Info], c: dict) -> float | None:
    """Tempo no vídeo cortado da emenda que um corte aprovado deixou (o começo do trecho que vem depois dele)."""
    acum = 0.0
    for s in segs:
        i = fontes[s.fonte]
        passo = i.fps_den / i.fps_num
        if s.fonte == c["fonte"] and s.q_ini * passo >= c["ini"] - 0.05:
            return acum
        acum += (s.q_fim - s.q_ini) * passo
    return None


def _tempo_fino(s: float) -> str:
    s = max(0.0, s)
    return f"{int(s // 60)}:{s % 60:04.1f}"


VALE_VOZ_DB = 25.0  # no ponto do corte, mais que isso acima do fundo é voz: a emenda morde
VALE_BOM_DB = 20.0  # o vale pra onde a emenda vai tem que ser quase silêncio
VALE_BUSCA_S = 0.45  # até onde procura o vale, pro lado que não entra na palavra que fica (vogal fraca e o som morrendo passam de 0,25 s)


def _fundo(pf) -> float:
    """O fundo de verdade pra decidir o que é som: a voz limpa pela IA tem silêncio digital (-95 dB) e aí o eco baixinho da
    sala contava como palavra (17/12: pausas de 0,8 s). Nunca mais que 60 dB abaixo do volume da fala (o p95)."""
    import numpy as np

    if getattr(pf, "_fundo", None) is None:
        pf._fundo = max(pf.piso, float(np.percentile(pf.db, 95)) - 60.0) if len(pf.db) else pf.piso
    return pf._fundo


def _cola(pf) -> float:
    """O som que ainda se ouve colado na palavra: acima do fundo e no máximo 30 dB abaixo do volume da fala (p95)."""
    import numpy as np

    if getattr(pf, "_cola", None) is None:
        p95 = float(np.percentile(pf.db, 95)) if len(pf.db) else _fundo(pf) + 45.0
        pf._cola = max(_fundo(pf) + 15.0, p95 - 30.0)
    return pf._cola


def emendas_no_vale(segs: list[Segmento], fontes: dict[str, Info], perfis: dict,
                    sem_vale: list[tuple[str, float]] | None = None) -> list[Segmento]:
    """Última passada, só pelo som: a ponta de um trecho que caiu em cima da voz (a transcrição errou o lugar da
    palavra) vai pro vale de silêncio mais perto, no máximo 0,25 s, sem encostar no trecho vizinho. O começo só recua e
    o fim só avança: a palavra que fica sai inteira (17/12: palavra comida em gravação com o Whisper fora do lugar)."""
    import numpy as np

    novos = [dataclasses.replace(s) for s in segs]
    for i, s in enumerate(novos):
        pf = perfis.get(s.fonte)
        if not isinstance(pf, escuta.Perfil) or not len(pf.db):
            continue
        fi = fontes[s.fonte]
        fps = fi.fps_num / fi.fps_den
        db = pf.db

        def k(t: float) -> int:
            return min(len(db) - 1, max(0, int(round(t / escuta.PASSO_S))))

        def voz_em(t: float) -> bool:
            return float(db[max(0, k(t) - 1):k(t) + 2].max()) > _fundo(pf) + VALE_VOZ_DB

        ant = novos[i - 1] if i and novos[i - 1].fonte == s.fonte else None
        prox = novos[i + 1] if i + 1 < len(novos) and novos[i + 1].fonte == s.fonte else None
        a, b = s.q_ini / fps, s.q_fim / fps
        if voz_em(a):
            lo = max(a - VALE_BUSCA_S, ant.q_fim / fps if ant else 0.0)
            j0, j1 = k(lo), k(a)
            if j1 > j0:
                j = j0 + int(np.argmin(db[j0:j1]))
                if db[j] <= _fundo(pf) + VALE_BOM_DB:
                    s.q_ini = max(ant.q_fim if ant else 0, int(math.floor(j * escuta.PASSO_S * fps)))
                elif sem_vale is not None:
                    sem_vale.append((s.fonte, a))
        if voz_em(b):
            hi = min(b + VALE_BUSCA_S, prox.q_ini / fps if prox else fi.dur)
            j0, j1 = k(b), k(hi)
            if j1 > j0:
                j = j0 + int(np.argmin(db[j0:j1]))
                if db[j] <= _fundo(pf) + VALE_BOM_DB:
                    s.q_fim = min(prox.q_ini if prox else s.q_fim + 10 ** 9, int(math.ceil(j * escuta.PASSO_S * fps)))
                elif sem_vale is not None:
                    sem_vale.append((s.fonte, b))
    return [s for s in novos if s.q_fim > s.q_ini]


def sem_respiro_longo(segs: list[Segmento], fontes: dict[str, Info], perfis: dict, ritmo: str) -> list[Segmento]:
    """Pausa com respiração (ou barulho baixo) que ficou dentro de um trecho: a respiração não é silêncio, então o corte
    de pausa não pegava, e sobrava 1 s ou mais de puxar o ar (17/12). Pelo som: todo buraco sem fala (nem chiado de
    consoante) mais longo que o limite do ritmo + 0,1 s vira o limite do ritmo, e a ponta do trecho fica com no máximo
    0,15 s antes da primeira fala e 0,22 s depois da última."""
    from .estilo import RITMOS

    # 17/12: com 0,3 s de pausa e 0,15 + 0,22 nas pontas, a frase seguinte ainda "demorava pra começar"
    # 17/12 (3ª vez): a voz limpa pela IA não tem som de sala, então cada pausa vira um buraco morto ("vários momentos
    # que não tem som"). A pausa entre frases fica curta (0,18 s no enxuto) e o que conta como som é o que se ouve: até
    # 30 dB abaixo do volume da fala.
    fica = RITMOS.get(ritmo, RITMOS["medio"])[1] - 0.12
    buraco, antes, depois, q = fica + 0.04, 0.08, 0.10, escuta.PASSO_S
    saida: list[Segmento] = []
    for n_s, s in enumerate(segs):
        pf = perfis.get(s.fonte)
        if not isinstance(pf, escuta.Perfil) or not len(pf.db):
            saida.append(s)
            continue
        fi = fontes[s.fonte]
        fps = fi.fps_num / fi.fps_den
        som = pf.fala | pf.chiado
        a, b = s.q_ini / fps, s.q_fim / fps
        ka, kb = max(0, int(a / q)), min(len(som), int(b / q))
        idx = [i for i in range(ka, kb) if som[i]]
        if not idx:
            saida.append(s)
            continue
        # a palavra começa e acaba mais suave do que a "fala" (vogal fraca, consoante, o som morrendo): a borda acompanha
        # o som colado nela até ele cair perto do fundo, e só então entra a folga. Respiração separada por um vale fica fora.
        cola = _cola(pf)
        i0, i1 = idx[0], idx[-1]
        while i0 - 1 >= ka and pf.db[i0 - 1] > cola:
            i0 -= 1
        while i1 + 1 < kb and pf.db[i1 + 1] > cola:
            i1 += 1
        a2, b2 = max(a, i0 * q - antes), min(b, (i1 + 1) * q + depois)
        a2 = a if a2 - a < 0.15 or n_s == 0 else a2  # o começo e o fim do vídeo ficam como o corte decidiu
        b2 = b if b - b2 < 0.15 or n_s == len(segs) - 1 else b2
        pedacos, ini, i = [], a2, int(a2 / q)
        while i < int(b2 / q):
            if som[i]:
                i += 1
                continue
            j = i
            while j < int(b2 / q) and not som[j]:
                j += 1
            i_, j_ = i, j  # o buraco de verdade: sem o fim da palavra de antes e sem o começo da de depois
            while i_ < j_ and pf.db[i_] > cola:
                i_ += 1
            while j_ > i_ and pf.db[j_ - 1] > cola:
                j_ -= 1
            if (j_ - i_) * q > buraco and i * q > a2 + 0.05 and j * q < b2 - 0.05:
                i, j = i_, j_
                pedacos.append((ini, i * q + fica / 2))
                ini = j * q - fica / 2
            i = j
        pedacos.append((ini, b2))
        for x, y in pedacos:
            qa, qb = int(round(x * fps)), int(round(y * fps))
            if qb - qa >= 3:
                saida.append(Segmento(s.fonte, qa, qb))
    return saida or segs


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
    por_fonte: dict[str, list[dict]] = {}
    for w in sorted(palavras, key=lambda w: (w["ini"], w["fim"])):
        por_fonte.setdefault(w.get("fonte", ""), []).append(w)
    remocoes: list[tuple[str, float, float]] = []
    mantidas: list[dict] = []
    ajustados: list[dict] = []  # cortes aprovados das fontes sem o som medido (caminho antigo)
    com_som: dict[str, list[dict]] = {}
    for fonte, i in fontes.items():
        ws = por_fonte.get(fonte, [])
        meus = [c for c in aprovados if c["fonte"] == fonte]
        en = energias.get(fonte)
        if isinstance(en, escuta.Perfil):
            # as bordas saem do som de cada palavra, com o respiro do ritmo (cortes.plano_pelo_som)
            rem, wb = plano_pelo_som(ws, en, ritmo, i.dur, [_no_corte(w, meus) for w in ws],
                                     [(c["ini"], c["fim"]) for c in meus])
            remocoes += [(fonte, a, b) for a, b, _t in rem]
            for c in meus:  # corte aprovado que não pega nenhuma palavra (só som): vai como está, no silêncio
                if not any(_dentro(w, c) for w in ws):
                    ini, fim = bordas_no_silencio(c, ws, en)
                    remocoes.append((fonte, ini, fim))
            mantidas += [w for w in wb if not w["sai"]]
            com_som[fonte] = wb
            continue
        mantidas += [w for w in ws if not _no_corte(w, meus)]
        for c in meus:  # as bordas dos cortes aprovados vão pro silêncio de verdade (R20.18)
            ini, fim = bordas_no_silencio(c, ws, en)
            ajustados.append({**c, "ini": ini, "fim": fim})
        remocoes += [(c["fonte"], c["ini"], c["fim"]) for c in ajustados if c["fonte"] == fonte]
        remocoes += pausas(ws, ritmo, {fonte: i.dur}, {fonte: en} if en is not None else None)
    segs = construir(fontes, remocoes, mantidas)
    if not segs:
        raise ErroBora("Os cortes tiram o vídeo inteiro. Revise os cortes aprovados.")
    segs, conf = _conferir(p, fontes, segs, com_som, energias, aprovados)
    sem_vale: list[tuple[str, float]] = []
    segs = emendas_no_vale(segs, fontes, energias, sem_vale)
    segs = sem_respiro_longo(segs, fontes, energias, ritmo)
    mapa = MapaTempo(segs, fontes)
    reduzidos = _reduzidos(ajustados, segs, fontes)
    for x in conf.vazadas:
        c = next((c for c in aprovados if c["fonte"] == x["fonte"] and c["ini"] - 0.05 <= x["t"] <= c["fim"]), None)
        if c is not None and c["id"] not in reduzidos:
            reduzidos.append(c["id"])
    for cid in reduzidos:
        print(f"Aviso: o corte {cid} saiu menor do que você aprovou, porque encosta numa palavra que fica. "
              "Ouça esse trecho no vídeo.", file=sys.stderr, flush=True)
    avisos = _avisos_da_conferencia(conf, mapa)
    for fonte, t in sem_vale:  # emenda no meio da fala corrida: a palavra encostada perde o fim ou o começo
        s = mapa.para_saida(fonte, t)
        onde = f"em {_tempo_fino(s)} do vídeo cortado" if s is not None else f"em {_tempo_fino(t)} do arquivo {fonte}"
        avisos.append(f"Emenda {onde} no meio da fala, sem pausa perto: a palavra encostada pode sair comida. Mude o corte "
                      "pra uma pausa de verdade (o fim da frase inteira), em vez de tirar um pedaço da frase.")
    for c in aprovados:  # certeza média: cortou, mas a pessoa confere
        if c.get("certeza") == "media":
            t = _emenda_do_corte(segs, fontes, c)
            onde = f"em {_tempo_fino(t)} do vídeo cortado" if t is not None else "no vídeo cortado"
            avisos.append(f"O corte {c['id']} (\"{c.get('texto', '')}\") eu fiz sem certeza total: ouça a emenda {onde}.")
    for a in avisos:
        print(f"Aviso: {a}", file=sys.stderr, flush=True)
    wavs = {f.id: p.caminho(f"trabalho/audio-{f.id}.wav") for f in p.fontes}
    invalidar(p)  # legenda, zoom, som e prévia do corte anterior não valem mais (I3)
    print("Cortando a voz...", file=sys.stderr, flush=True)
    voz = cortar_audio(segs, wavs, fontes, p.caminho("trabalho/voz.wav"))
    fps0 = next(iter(fontes.values()))
    numeros = conf.numeros(fps0.fps_num / fps0.fps_den)
    edl = {"versao": VERSAO, "fps": {k: [i.fps_num, i.fps_den] for k, i in fontes.items()},
           "segmentos": [dataclasses.asdict(s) for s in segs],
           "cortes_reduzidos": reduzidos, "conferencia": numeros}
    escrever_texto(p.caminho("trabalho/edl.json"), json.dumps(edl, ensure_ascii=False, indent=2) + "\n")
    saida = retemporizar([{k: v for k, v in w.items() if k not in _CAMPOS_DO_SOM} for w in mantidas], mapa)
    escrever_texto(p.caminho("trabalho/palavras-saida.json"), json.dumps(saida, ensure_ascii=False, indent=2) + "\n")
    p.marcar("cortes_aplicados")
    antes = sum(i.dur for i in fontes.values())
    juncoes = len(mapa.juncoes())  # N = quantas emendas tem o vídeo cortado
    return {"de_s": round(antes, 1), "para_s": round(mapa.duracao(), 1), "cortes": juncoes, "cortes_reduzidos": reduzidos,
            "voz": str(voz), "edl": str(p.caminho("trabalho/edl.json")), "conferencia": numeros, "avisos": avisos,
            "texto": f"de {_tempo(antes)} para {_tempo(mapa.duracao())}, {juncoes} cortes"
                     + (f" ({len(avisos)} aviso(s) da conferência)" if avisos else "")}


_CAMPOS_DO_SOM = ("ini_som", "fim_som", "colada_antes", "colada_depois", "sai")


def _cmd_cortar(args):
    r = cortar(carregar(pasta_projeto(args.projeto)))
    return r if args.json else r["texto"]


def registrar(sub) -> None:
    c = sub.add_parser("cortar", help="aplica os cortes aprovados e as pausas e corta a voz")
    c.add_argument("--projeto", required=True)
    c.set_defaults(funcao=_cmd_cortar)
