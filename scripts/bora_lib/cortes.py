"""Proposta de cortes (gaguejo, repetição, começo falso, muleta), pausas longas e aprovação por número.

O detector de repetições é um porte para Python do find-cut-candidates.mjs do herk-edit-kit
(textos da licença MIT e da "Herk Edit Kit Use Permission" em licencas/).

Limiares (original do Herk -> aqui), ajustados para português com a lista de palavras comuns abaixo:
- gaguejo: mesma palavra seguida com vão < 0,5 s (igual). Aqui a palavra tem de ser igual também com acento
  ("é e" não é gaguejo). Palavras de ênfase ("muito muito", "não não", "já já") ou com vírgula/exclamação
  só são marcadas.
- novo: repetição colada de 2 a 6 palavras dentro do mesmo trecho ("a gente vai a gente vai"), com vão
  < 0,85 s; fica a última vez. Vírgula/exclamação no fim da 1ª vez ("e aí, e aí") só marca.
- trechos: quebra com vão > 0,85 s, fim de frase com >= 7,5 s ou >= 16 s (igual).
- assinatura: palavras normalizadas (sem acento) com 2+ letras fora da lista comum e sem muletas, as 18
  primeiras (Herk: 3+ letras, lista em inglês).
- comparação: até 8 trechos seguintes, até 75 s (igual). Entre os dois só pode haver trecho curto
  (até 3 palavras, tipo "pera") ou outra tentativa parecida (novo).
- parecido: Jaccard >= 0,50 ou (mesma abertura e >= 75% da 1ª tentativa repetida na outra)
  (Herk: Jaccard >= 0,34 ou >= 0,24 com a mesma abertura). Com a lista em português as assinaturas ficam
  curtas e o Jaccard sobe à toa entre frases de estrutura parecida ("vou mostrar como fazer pão / bolo").
- cortar: >= 2 palavras em comum, 100% das palavras da 1ª tentativa aparecem na que fica (nada se perde) e
  (mesma abertura ou Jaccard >= 0,70); senão só marca (Herk: recomenda cortar com Jaccard >= 0,34).
  Assim "o primeiro passo… / o segundo passo…" (troca uma palavra) no máximo é marcado.
- quebra forçada (>= 16 s sem pausa nem fim de frase) numa borda do corte: só marca (pode ser meio de frase).
- começo falso: mesma abertura, 1ª tentativa < 6 s, recomeço em < 12 s (igual) e a 1ª tentativa com no
  máximo 75% das palavras da outra (novo: frase inteira dita de novo é repetição).
- fica sempre a ÚLTIMA tentativa completa (>= 75% das palavras da anterior).
- bordas (gaguejo, repetição, começo falso): o corte começa no meio do silêncio antes da 1ª palavra que sai
  e acaba min(metade do silêncio, 0,05 s) antes da palavra que fica; nunca dentro de palavra que fica. No
  'cortar', as bordas dos cortes aprovados ainda vão pro silêncio de verdade medido no áudio da fala
  (bordas_no_silencio), como as dos cortes de pausa.
"""
# Adaptado de nateherkai/herk-edit-kit (MIT e Herk Edit Kit Use Permission): .claude/skills/cut-mistakes/scripts/find-cut-candidates.mjs. Mudanças: porte para Python, palavras normalizadas sem acento, lista de palavras comuns em português, limiares recalibrados (acima), repetição colada de várias palavras, fica a última tentativa completa, separado por fonte, saída em português.
from __future__ import annotations

import dataclasses
import json
import math
import re
import sys
import unicodedata
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from . import estilo, revisao_html
from .caminhos import ErroBora, pasta_projeto
from .estilo import RITMOS
from .projeto import Projeto, carregar, invalidar, so_campos

MULETAS = {"éé", "ééé", "éééé", "eh", "ehh", "hã", "ãh", "ahn", "hum", "hmm", "humm", "uhm"}
MULETAS_OPCIONAIS = {"né", "tipo", "então"}
_MULETA_LONGA = re.compile(r"é{2,}|e?h{2,}|hm{2,}|hum{2,}")

PALAVRAS_COMUNS = ("a o as os de da do das dos e é que um uma em no na nos nas pra para com se eu você ele ela "
                   "isso esse essa aí então").split()  # mais "a gente" (duas palavras)

GAGUEJO_VAO_S = 0.5
TRECHO_VAO_S = 0.85
TRECHO_FRASE_S = 7.5
TRECHO_MAX_S = 16.0
ASSINATURA_MAX = 18
LETRAS_MIN = 2
JANELA_TRECHOS = 8
JANELA_S = 75.0
INTERMEDIARIO_MAX_PALAVRAS = 3
J_PARECIDO = 0.50
CONTIDO_PARECIDO = 0.75
J_CORTAR = 0.70
CONTIDO_CORTAR = 1.0  # tudo o que foi dito na 1ª vez aparece na que fica
COMECO_FALSO_MAX_S = 6.0
COMECO_FALSO_RECOMECO_S = 12.0
FRACAO_INCOMPLETA = 0.75
NGRAMA_MAX = 6
MULETA_SILENCIO_S = 0.10
CORTE_MIN_S = 0.02  # tempos iguais no Whisper geram corte vazio: descarta
FOLGA_FIM_S = 0.05  # o corte acaba até 50 ms antes da palavra que fica (no silêncio)
CABECA_S = 0.08  # silêncio mantido antes da primeira palavra: o vídeo não pode abrir mudo (16/12)
RABO_S = 0.50  # silêncio mantido depois da última palavra

ENFASE = {"muito", "nao", "sim", "nunca", "bem", "mais", "super", "tao", "ja", "logo", "tchau", "oi", "isso",
          "vai", "bora", "pronto", "calma", "corre"}


def normalizar(p: str) -> str:
    """Minúsculas, sem acento (NFD) e sem pontuação: "Você!" -> "voce"."""
    sem_acento = "".join(ch for ch in unicodedata.normalize("NFD", p) if not unicodedata.combining(ch))
    return re.sub(r"[\W_]+", "", sem_acento.lower())


_STOP = {normalizar(w) for w in PALAVRAS_COMUNS}


def _cru(p: str) -> str:
    """Minúsculas, sem pontuação nas pontas, com acento: "Hum," -> "hum"."""
    return re.sub(r"^[\W_]+|[\W_]+$", "", unicodedata.normalize("NFC", p).lower())


@dataclass
class Corte:
    id: str
    tipo: Literal["repeticao", "gaguejo", "comeco_falso", "muleta", "leitura"]
    fonte: str
    ini: float
    fim: float
    texto: str
    motivo: str
    padrao: Literal["cortar", "marcar"]


def _por_fonte(palavras: list[dict]) -> list[tuple[str, list[dict]]]:
    grupos: dict[str, list[dict]] = {}
    for w in palavras:
        grupos.setdefault(w.get("fonte", ""), []).append(w)
    return [(f, sorted(ws, key=lambda w: (w["ini"], w["fim"]))) for f, ws in grupos.items()]


def _numerar(cortes: list[Corte]) -> list[Corte]:
    for k, c in enumerate(cortes, 1):
        c.id = f"c{k:03d}"
    return cortes


def _sem_contidos(cortes: list[Corte]) -> list[Corte]:
    """Tira o corte que já está inteiro dentro de outro corte que vai ser cortado."""
    fica = []
    for k, c in enumerate(cortes):
        dentro = any(
            j != k and d.fonte == c.fonte and d.padrao == "cortar" and d.ini <= c.ini + 1e-6 and c.fim <= d.fim + 1e-6
            and (d.fim - d.ini > c.fim - c.ini + 1e-6 or j < k)
            for j, d in enumerate(cortes)
        )
        if not dentro:
            fica.append(c)
    return fica


# ---------------- muletas ----------------

def _e_muleta(cru: str, opcionais: bool) -> bool:
    return cru in MULETAS or bool(_MULETA_LONGA.fullmatch(cru)) or (opcionais and cru in MULETAS_OPCIONAIS)


def propor_muletas(palavras: list[dict], opcionais: bool = False) -> list[Corte]:
    """Muleta só sai se tiver silêncio (>= 0,10 s) dos dois lados; colada na palavra, fica."""
    saida = []
    for fonte, ws in _por_fonte(palavras):
        for k, w in enumerate(ws):
            cru = _cru(w["palavra"])
            if not _e_muleta(cru, opcionais):
                continue
            ant = ws[k - 1] if k > 0 else None
            prox = ws[k + 1] if k + 1 < len(ws) else None
            antes = w["ini"] - ant["fim"] if ant else math.inf
            depois = prox["ini"] - w["fim"] if prox else math.inf
            if round(antes, 6) < MULETA_SILENCIO_S or round(depois, 6) < MULETA_SILENCIO_S:
                continue
            ini = (ant["fim"] + w["ini"]) / 2 if ant else w["ini"]
            fim = (w["fim"] + prox["ini"]) / 2 if prox else w["fim"]
            saida.append(Corte(id="", tipo="muleta", fonte=fonte, ini=round(ini, 3), fim=round(fim, 3),
                               texto=w["palavra"], motivo=f"muleta \"{cru}\" com silêncio dos dois lados",
                               padrao="cortar"))
    return _numerar(saida)


# ---------------- repetições (porte do Herk) ----------------

def _assinatura(ws: list[dict]) -> list[str]:
    toks = [w["_t"] for w in ws]
    out = []
    for k, t in enumerate(toks):
        if t == "gente" and k > 0 and toks[k - 1] == "a":
            continue  # "a gente"
        if _e_muleta(_cru(ws[k]["palavra"]), False):
            continue
        if len(t) >= LETRAS_MIN and t not in _STOP:
            out.append(t)
    return out[:ASSINATURA_MAX]


def _trechos(W: list[dict]) -> list[tuple[int, int, bool]]:
    """(a, b, começo_de_verdade) de cada trecho de fala contínua; índices inclusivos.

    começo_de_verdade é False quando o trecho começa numa quebra forçada (>= 16 s sem pausa nem fim de frase),
    ou seja, no meio da fala.
    """
    if not W:
        return []
    out, ini, real = [], 0, True
    for i in range(1, len(W)):
        ant, cur = W[i - 1], W[i]
        vao = cur["ini"] - ant["fim"]
        passou = cur["fim"] - W[ini]["ini"]
        fim_frase = bool(re.search(r"[.!?]$", ant["palavra"].strip()))
        de_verdade = vao > TRECHO_VAO_S or (fim_frase and passou >= TRECHO_FRASE_S)
        if de_verdade or passou >= TRECHO_MAX_S:
            out.append((ini, i - 1, real))
            ini, real = i, de_verdade
    out.append((ini, len(W) - 1, real))
    return out


def _bordas(W: list[dict], a: int, b: int) -> tuple[float, float]:
    """Corte das palavras W[a:b] (W[b] fica) com as bordas no silêncio, nunca dentro de palavra que fica."""
    ini = (W[a - 1]["fim"] + W[a]["ini"]) / 2 if a > 0 and W[a]["ini"] > W[a - 1]["fim"] else W[a]["ini"]
    vao = max(0.0, W[b]["ini"] - W[b - 1]["fim"])
    fim = W[b]["ini"] - min(vao / 2, FOLGA_FIM_S)
    return round(ini, 3), round(fim, 3)


def _inicio_de_frase(W: list[dict], i: int) -> bool:
    if i == 0:
        return True
    ant = W[i - 1]
    return W[i]["ini"] - ant["fim"] > TRECHO_VAO_S or bool(re.search(r"[.!?]$", ant["palavra"].strip()))


def _texto(ws: list[dict]) -> str:
    return " ".join(w["palavra"] for w in ws)


def _repeticoes_coladas(fonte: str, W: list[dict]) -> list[Corte]:
    saida = []
    toks = [w["_t"] for w in W]
    i = 0
    while i < len(W):
        achou = None
        for n in range(NGRAMA_MAX, 0, -1):
            if i + 2 * n > len(W):
                continue
            bloco = toks[i:i + n]
            if n == 1:
                if _cru(W[i]["palavra"]) != _cru(W[i + 1]["palavra"]):
                    continue
            elif toks[i + n:i + 2 * n] != bloco:
                continue
            limite = GAGUEJO_VAO_S if n == 1 else TRECHO_VAO_S
            if any(W[m + 1]["ini"] - W[m]["fim"] >= (limite if m == i + n - 1 else TRECHO_VAO_S)
                   for m in range(i, i + 2 * n - 1)):
                continue
            vezes = 2
            while (i + (vezes + 1) * n <= len(W) and toks[i + vezes * n:i + (vezes + 1) * n] == bloco
                   and W[i + vezes * n]["ini"] - W[i + vezes * n - 1]["fim"] < limite
                   and (n > 1 or _cru(W[i + vezes * n]["palavra"]) == _cru(W[i]["palavra"]))):
                vezes += 1
            achou = (n, vezes)
            break
        if not achou:
            i += 1
            continue
        n, vezes = achou
        fica = i + (vezes - 1) * n
        sai = W[i:fica]
        # vírgula ou exclamação no fim da 1ª vez ("não, não", "e aí, e aí") parece de propósito
        enfase = bool(re.search(r"[,!]$", W[i + n - 1]["palavra"].strip())) or (n == 1 and toks[i] in ENFASE)
        padrao = "marcar" if enfase else "cortar"
        if n == 1:
            tipo = "gaguejo"
            motivo = f"palavra repetida (\"{_texto(W[i:fica + 1])}\"); fica a última"
        else:
            tipo = "comeco_falso" if _inicio_de_frase(W, i) else "repeticao"
            motivo = f"\"{_texto(W[i:i + n])}\" dito {vezes} vezes seguidas; fica a última"
        if enfase:
            motivo += "; pode ser ênfase, por isso só marquei"
        ini, fim = _bordas(W, i, fica)
        saida.append(Corte(id="", tipo=tipo, fonte=fonte, ini=ini, fim=fim,
                           texto=_texto(sai), motivo=motivo, padrao=padrao))
        i = fica
    return saida


def _parecido(si: list[str], sj: list[str]) -> dict | None:
    a, b = set(si), set(sj)
    comum = len(a & b)
    if not a or not b or comum == 0:
        return None
    jac = comum / len(a | b)
    contido = comum / len(a)
    k = min(4, len(si), len(sj))
    abertura = sum(1 for x, y in zip(si[:4], sj[:4]) if x == y) >= min(2, k)
    if jac >= J_PARECIDO or (abertura and contido >= CONTIDO_PARECIDO):
        # só corta se nada do que foi dito na 1ª vez se perde e a frase abre igual (ou é quase idêntica);
        # "o primeiro passo… / o segundo passo…" perde "primeiro": só marca
        cortar = comum >= 2 and contido >= CONTIDO_CORTAR and (abertura or jac >= J_CORTAR)
        return {"jaccard": jac, "abertura": abertura, "cortar": cortar}
    return None


def _retakes(fonte: str, W: list[dict]) -> list[Corte]:
    trechos = _trechos(W)
    sigs = [_assinatura(W[a:b + 1]) for a, b, _ in trechos]
    saida = []
    for i, (ai, bi, real_i) in enumerate(trechos):
        if not sigs[i]:
            continue
        n_i = bi - ai + 1
        melhor = None
        for j in range(i + 1, min(len(trechos), i + 1 + JANELA_TRECHOS)):
            aj, bj, _ = trechos[j]
            if W[aj]["ini"] - W[bi]["fim"] > JANELA_S:
                break
            r = _parecido(sigs[i], sigs[j])
            n_j = bj - aj + 1
            if r is not None:
                if n_j >= FRACAO_INCOMPLETA * n_i:  # tentativa completa: candidata a ficar
                    melhor = (j, r)
            elif n_j > INTERMEDIARIO_MAX_PALAVRAS:
                break  # fala diferente no meio: não é mais a mesma frase
        if melhor is None:
            continue
        j, r = melhor
        aj, bj, real_j = trechos[j]
        dur_i = W[bi]["fim"] - W[ai]["ini"]
        recomeco = W[aj]["ini"] - W[bi]["fim"]
        falso = (r["abertura"] and dur_i < COMECO_FALSO_MAX_S and recomeco < COMECO_FALSO_RECOMECO_S
                 and n_i <= FRACAO_INCOMPLETA * (bj - aj + 1))
        pct = round(r["jaccard"] * 100)
        if falso:
            motivo = "começou a frase e recomeçou; fica a versão completa"
        else:
            motivo = f"frase dita de novo logo depois ({pct}% parecida); fica a última"
        cortar = r["cortar"]
        if not (real_i and real_j):  # borda numa quebra forçada: pode estar no meio da frase
            cortar = False
            motivo += "; a borda cai no meio da fala, confira"
        if not cortar:
            motivo += "; não tenho certeza, por isso só marquei"
        ini, fim = _bordas(W, ai, aj)
        saida.append(Corte(id="", tipo="comeco_falso" if falso else "repeticao", fonte=fonte, ini=ini, fim=fim,
                           texto=_texto(W[ai:aj]), motivo=motivo, padrao="cortar" if cortar else "marcar"))
    return saida


def propor_repeticoes(palavras: list[dict]) -> list[Corte]:
    """Gaguejo, repetição e começo falso. Fica sempre a última tentativa completa."""
    saida: list[Corte] = []
    for fonte, ws in _por_fonte(palavras):
        W = [dict(w, _t=normalizar(w["palavra"])) for w in ws]
        W = [w for w in W if w["_t"]]
        achados = sorted(_repeticoes_coladas(fonte, W) + _retakes(fonte, W), key=lambda c: (c.ini, c.fim))
        saida += _sem_contidos([c for c in achados if c.fim - c.ini >= CORTE_MIN_S])
    return _numerar(saida)


# ---------------- leitura do Claude ----------------

# Recado que a pessoa fala pra quem vai editar. A frase ruim que vem antes só dá pra achar lendo: aqui é só o alerta.
_RECADO = re.compile(r"\b(?:(?:vou |vamos |deixa eu )?(?:fazer|falar|comecar|comecando|gravar|repetir)(?: tudo| isso)? de novo|de novo hein"
                     r"|vou (?:refazer|repetir|recomecar)|(?:agora )?(?:o |vou fazer o |vamos para o )?trecho (?:\d+|um|dois|tres|quatro|cinco)"
                     r"|corta (?:isso|essa parte)|errei|apaga (?:isso|essa))\b")


def recados(palavras: list[dict]) -> list[dict]:
    """Onde a pessoa fala com quem edita ("vou fazer de novo", "agora o trecho 2"): [{fonte, ini, texto}]."""
    saida = []
    for fonte, ws in _por_fonte(palavras):
        texto, pos = "", []
        for w in ws:
            t = normalizar(w["palavra"])
            if t:
                pos.append((len(texto), w))
                texto += t + " "
        for m in _RECADO.finditer(texto):
            ini = next(w["ini"] for i, w in reversed(pos) if i <= m.start())
            saida.append({"fonte": fonte, "ini": ini, "texto": m.group(0)})
    return saida


def ler_leitura(texto: str, palavras: list[dict]) -> list[Corte]:
    """Cortes que o Claude achou lendo a fala, um por linha: "41.62 > 59.18 : errou e refez".

    O 1º tempo é o começo da primeira palavra que sai e o 2º, o da primeira palavra que fica ("fim" = até o final).
    Com mais de um arquivo, a linha começa com o nome dele: "f2 41.62 > 59.18 : ..."."""
    from .transcricao import ler_tempo
    fontes = dict(_por_fonte(palavras))
    saida = []
    for n, linha in enumerate(texto.splitlines(), 1):
        if not linha.strip() or linha.strip().startswith("#"):
            continue
        m = re.fullmatch(r"\s*(?:(f\d+)\s+)?([\d:.,]+)\s*>\s*([\d:.,]+|fim)\s*:\s*(.+?)\s*", linha)
        if not m:
            raise ErroBora(f"Não entendi a linha {n} da leitura: '{linha.strip()}'. O formato é: 41.62 > 59.18 : motivo.")
        fonte = m[1] or next(iter(fontes))
        if fonte not in fontes:
            raise ErroBora(f"A linha {n} da leitura fala do arquivo {fonte}, que não existe neste projeto.")
        W = fontes[fonte]

        def acha(s: str) -> int:
            t = ler_tempo(s.replace(",", "."))
            k = min(range(len(W)), key=lambda i: abs(W[i]["ini"] - t))
            if abs(W[k]["ini"] - t) > .06:
                raise ErroBora(f"Na linha {n} da leitura, nenhuma palavra começa em {s}. A mais perto é \"{W[k]['palavra']}\", em "
                               f"{W[k]['ini']:.2f}. Pegue os tempos com: texto --palavras.")
            return k

        a, b = acha(m[2]), len(W) if m[3] == "fim" else acha(m[3])
        if b <= a:
            raise ErroBora(f"Na linha {n} da leitura, o fim vem antes do começo.")
        if b < len(W):
            ini, fim = _bordas(W, a, b)
        else:
            ini, fim = round((W[a - 1]["fim"] + W[a]["ini"]) / 2 if a else W[a]["ini"], 3), round(W[-1]["fim"], 3)
        saida.append(Corte(id="", tipo="leitura", fonte=fonte, ini=ini, fim=fim, texto=_texto(W[a:b]), motivo=m[4], padrao="cortar"))
    return saida


# ---------------- pausas ----------------

# O Whisper erra o tempo das palavras (no teste real, "trava" saiu com duração zero e começo 0,2 s atrasado), então
# a ponta de um corte de pausa só fica onde o áudio da fala (trabalho/fala-<id>.wav) está mesmo em silêncio.
PASSO_ENERGIA_S = 0.01  # energia medida em quadros de 10 ms
SILENCIO_ABAIXO_DA_FALA_DB = 30.0  # silêncio: 30 dB abaixo da fala forte (95% dos quadros ficam abaixo dela)...
SILENCIO_ACIMA_DO_RUIDO_DB = 6.0  # ...mas nunca abaixo do ruído da sala (os 5% mais baixos) mais 6 dB
SILENCIO_FIRME_QUADROS = 3  # silêncio de verdade: pelo menos 30 ms seguidos


@dataclass
class Energia:
    """Volume da fala de uma fonte, em dB por quadro de PASSO_ENERGIA_S, e o limiar abaixo do qual é silêncio."""
    db: list[float]
    limiar: float

    def quieto(self, i: int) -> bool:
        return 0 <= i < len(self.db) and self.db[i] < self.limiar

    def silencio(self, t: float) -> bool:
        return self.quieto(int(t / PASSO_ENERGIA_S))


def energia_da_fala(wav) -> Energia:
    """Lê o WAV da fala (16 bits) em blocos de 10 s e mede o volume a cada 10 ms.

    Cada bloco vira dB na hora e só os dB ficam (100 por segundo): o áudio inteiro nunca fica na memória (30 min a
    16 kHz seriam mais de 200 MB nas contas). A janela que fica pela metade no fim de um bloco passa pro seguinte,
    então o resultado é o mesmo de medir tudo de uma vez."""
    import numpy as np

    partes_db = []
    with wave.open(str(wav), "rb") as r:
        sr, canais = r.getframerate(), r.getnchannels()
        passo = max(1, int(round(sr * PASSO_ENERGIA_S)))
        bloco = passo * 1000  # 10 s por leitura
        resto = np.zeros(0, dtype=np.float32)
        while True:
            dados = r.readframes(bloco)
            if not dados:
                break
            x = np.frombuffer(dados, dtype="<i2").astype(np.float32) / 32768.0
            if canais > 1:
                x = x.reshape(-1, canais).mean(axis=1)
            x = np.concatenate([resto, x])
            n = len(x) // passo
            if n:
                q = x[: n * passo].reshape(n, passo).astype(np.float64)
                partes_db.append(20 * np.log10(np.sqrt((q ** 2).mean(axis=1)) + 1e-9))
            resto = x[n * passo:]
    if not partes_db:
        return Energia(db=[], limiar=-200.0)
    db = np.concatenate(partes_db)
    p5, p95 = np.percentile(db, [5, 95])
    limiar = max(p95 - SILENCIO_ABAIXO_DA_FALA_DB, p5 + SILENCIO_ACIMA_DO_RUIDO_DB)
    return Energia(db=db.tolist(), limiar=float(limiar))


def _no_silencio(a: float, b: float, en: Energia, margem_esq: float | None,
                 margem_dir: float | None) -> tuple[float, float] | None:
    """Encolhe o corte [a, b] para as pontas caírem em silêncio de verdade, deixando a margem do ritmo entre o som e
    o corte (None: a ponta é o começo ou o fim do arquivo e não mexe). None se não sobra silêncio firme."""
    h, firme = PASSO_ENERGIA_S, SILENCIO_FIRME_QUADROS
    i0, i1 = math.ceil(a / h - 1e-9), math.floor(b / h + 1e-9)
    n = len(en.db)

    def firme_em(i: int) -> bool:
        return all(en.quieto(k) for k in range(i, i + firme))

    na, nb = a, b
    if margem_esq is not None:
        ia = i0
        while ia + firme <= i1 and not firme_em(ia):
            ia += 1
        if ia + firme > i1:
            return None
        while ia > 0 and en.quieto(ia - 1):  # volta até onde o som acabou
            ia -= 1
        na = max(a, ia * h + margem_esq)
    if margem_dir is not None:
        ib = i1
        while ib - firme >= i0 and not firme_em(ib - firme):
            ib -= 1
        if ib - firme < i0:
            return None
        while ib < n and en.quieto(ib):  # avança até onde o som seguinte começa
            ib += 1
        nb = min(b, ib * h - margem_dir)
    return (round(na, 3), round(nb, 3)) if nb > na else None


JANELA_BORDA_S = 0.25  # até onde a borda de um corte aprovado anda dentro da palavra que sai (erro típico do Whisper)


def _trechos_quietos(en: Energia, i0: int, i1: int) -> list[tuple[int, int]]:
    """Trechos [a, b) de quadros de energia em silêncio firme (>= SILENCIO_FIRME_QUADROS) dentro de [i0, i1)."""
    saida, ini = [], None
    for i in range(i0, i1 + 1):
        quieto = i < i1 and en.quieto(i)
        if quieto and ini is None:
            ini = i
        elif not quieto and ini is not None:
            if i - ini >= SILENCIO_FIRME_QUADROS:
                saida.append((ini, i))
            ini = None
    return saida


def _borda(t: float, en: Energia, lo: float, hi: float, fica_depois: bool) -> float:
    """Põe a borda t num silêncio de verdade dentro de [lo, hi]: o trecho quieto firme que contém t ou o mais perto
    dele, a no máximo FOLGA_FIM_S do som da palavra que fica (fica_depois: ela vem depois da borda). Sem silêncio
    firme na janela, fica t."""
    h = PASSO_ENERGIA_S
    trechos = _trechos_quietos(en, max(0, math.ceil(lo / h - 1e-9)), max(0, math.floor(hi / h + 1e-9)))
    if not trechos:
        return t
    a, b = min(trechos, key=lambda r: 0.0 if r[0] * h <= t <= r[1] * h else min(abs(t - r[0] * h), abs(t - r[1] * h)))
    ini, fim = a * h, b * h
    margem = min(FOLGA_FIM_S, (fim - ini) / 2)
    if fica_depois:
        return round(min(max(t, ini), fim - margem), 3)
    return round(max(min(t, fim), ini + margem), 3)


def bordas_no_silencio(c: dict, ws: list[dict], en: Energia | None) -> tuple[float, float]:
    """Bordas do corte aprovado (gaguejo, repetição, começo falso, muleta) no silêncio de verdade, medido no áudio da
    fala, como no corte de pausa: o Whisper erra o começo e o fim das palavras em até ~0,2 s e a borda tirada só
    das palavras podia comer o começo da palavra que fica (R20.18). A borda nunca entra numa palavra que fica (pelo
    Whisper) e anda no máximo JANELA_BORDA_S dentro da palavra que sai. ws: as palavras da fonte do corte, em
    ordem. Sem a energia (sem fala-<id>.wav), ou sem silêncio firme perto, ficam as bordas das palavras."""
    ini, fim = float(c["ini"]), float(c["fim"])
    if en is None:
        return ini, fim

    def sai(w: dict) -> bool:
        dur = w["fim"] - w["ini"]
        sobra = min(w["fim"], fim) - max(w["ini"], ini)
        return sobra >= 0.5 * dur - 1e-9 if dur > 0 else ini <= w["ini"] <= fim

    dentro = [k for k, w in enumerate(ws) if sai(w)]
    if not dentro:
        return ini, fim
    a, b = ws[dentro[0]], ws[dentro[-1]]
    antes = ws[dentro[0] - 1] if dentro[0] > 0 else None
    depois = ws[dentro[-1] + 1] if dentro[-1] + 1 < len(ws) else None
    novo_ini = _borda(ini, en, antes["fim"] if antes else 0.0, min(a["fim"], a["ini"] + JANELA_BORDA_S), False)
    novo_fim = fim
    if depois is not None:
        novo_fim = _borda(fim, en, max(b["ini"], b["fim"] - JANELA_BORDA_S), depois["ini"], True)
    if novo_fim - novo_ini < CORTE_MIN_S:
        return ini, fim
    return novo_ini, novo_fim


def pausas(palavras: list[dict], ritmo: str, dur_por_fonte: dict[str, float],
           energias: dict[str, Energia] | None = None) -> list[tuple[str, float, float]]:
    """Trechos de silêncio a tirar: (fonte, ini, fim). Aplicados sozinhos, sem aprovação um a um.

    energias (energia_da_fala de cada fonte): as pontas de cada corte ficam no silêncio de verdade, com a margem do
    ritmo; pausa cujo silêncio de verdade não passa do máximo do ritmo não é cortada. Sem energia, só as palavras."""
    if ritmo not in RITMOS:
        raise ErroBora(f"Ritmo '{ritmo}' não existe. Use um destes: {', '.join(RITMOS)}.")
    mantida, maxima = RITMOS[ritmo]
    energias = energias or {}
    saida = []

    def por(fonte: str, a: float, b: float, margem_esq: float | None, margem_dir: float | None) -> None:
        en = energias.get(fonte)
        if en is not None:
            ajuste = _no_silencio(a, b, en, margem_esq, margem_dir)
            if ajuste is None:
                return
            a, b = ajuste
            meio = margem_esq is not None and margem_dir is not None
            if meio and b - a < maxima - mantida - 1e-6:
                return
        saida.append((fonte, round(a, 3), round(b, 3)))

    for fonte, ws in _por_fonte(palavras):
        if not ws:
            continue
        if ws[0]["ini"] - CABECA_S > 0.05:  # menos que isso não vale um corte
            por(fonte, 0.0, ws[0]["ini"] - CABECA_S, None, CABECA_S)
        fim_ant = ws[0]["fim"]
        for prox in ws[1:]:
            vao = prox["ini"] - fim_ant
            if round(vao, 6) > maxima:
                por(fonte, fim_ant + mantida / 2, prox["ini"] - mantida / 2, mantida / 2, mantida / 2)
            fim_ant = max(fim_ant, prox["fim"])
        dur = dur_por_fonte.get(fonte)
        if dur is not None and dur - fim_ant - RABO_S > 1e-6:
            por(fonte, fim_ant + RABO_S, dur, RABO_S, None)
    return saida


def energias_do_projeto(p: Projeto) -> dict[str, Energia]:
    """Energia da fala de cada fonte que já tem trabalho/fala-<id>.wav (feito no transcrever). Sem o arquivo, avisa:
    os cortes de pausa dessa fonte ficam só com o tempo das palavras."""
    saida = {}
    for f in p.fontes:
        wav = p.caminho(f"trabalho/fala-{f.id}.wav")
        if wav.exists():
            saida[f.id] = energia_da_fala(wav)
        else:
            print(f"Aviso: não achei o arquivo trabalho/fala-{f.id}.wav, então os cortes de pausa de {f.id} usam só o "
                  "tempo das palavras e podem comer o começo de alguma palavra. Para refazer esse arquivo, rode o "
                  "comando 'transcrever' de novo (ele continua de onde parou e é rápido).", file=sys.stderr, flush=True)
    return saida


# ---------------- propor (arquivos de revisão) ----------------

def _ler_palavras(p: Projeto) -> list[dict]:
    arq = p.caminho("trabalho/palavras.json")
    if not arq.exists():
        raise ErroBora("Ainda não tem transcrição neste projeto. Rode o comando 'transcrever' primeiro.")
    return json.loads(arq.read_text(encoding="utf-8"))


def _ritmo(p: Projeto) -> str:
    try:
        return estilo.carregar(p.canal).ritmo
    except ErroBora:
        print(f"O canal '{p.canal}' ainda não tem estilo; usando o ritmo médio.", file=sys.stderr, flush=True)
        return "medio"


def _md(p: Projeto, cortes: list[Corte], palavras: list[dict], linha_pausas: str) -> str:
    n_cortar = sum(c.padrao == "cortar" for c in cortes)
    out = [f"# Cortes propostos: {p.nome}", "", linha_pausas, ""]
    if cortes:
        out += [f"{len(cortes)} corte(s) para você aprovar: {n_cortar} para cortar e {len(cortes) - n_cortar} "
                "marcado(s) (na dúvida, fica). Ouça cada um em revisao/cortes.html.", ""]
    else:
        out += ["Não achei erro nem repetição para cortar.", ""]
    out += ["Responda no chat, por exemplo: \"pode tudo\", \"c03 mantém, c07 corta\" ou \"tudo menos c05\".", ""]
    for c in cortes:
        antes, cortado, depois = revisao_html.contexto(palavras, c)
        esc = lambda s: s.replace("*", "\\*")  # noqa: E731
        out += [
            f"## {c.id} · {revisao_html.NOME_TIPO[c.tipo]} · {revisao_html.NOME_PADRAO[c.padrao]}",
            f"Em {revisao_html.tempo(c.ini)} ({c.fonte}), tira {revisao_html.num(c.fim - c.ini)} s.",
            "",
            f"…{esc(antes)} **{esc(cortado)}** {esc(depois)}…".replace("… **", "…**").replace("** …", "**…"),
            "",
            f"Motivo: {c.motivo}.",
            "",
        ]
    return "\n".join(out)


def _linha_pausas(ritmo: str, n: int, seg: float) -> str:
    if n == 0:
        return f"Pausas: nenhuma pausa longa para encurtar no ritmo \"{ritmo}\"."
    plural = "pausa longa" if n == 1 else "pausas longas"
    return (f"Pausas: no ritmo \"{ritmo}\", vou encurtar {n} {plural} sozinho (economiza "
            f"{revisao_html.num(seg)} s). Essas não precisam de aprovação.")


def _propor(p: Projeto, muletas_opcionais: bool = False, leitura: str = "") -> tuple[list[Corte], str, dict]:
    palavras = _ler_palavras(p)
    ritmo = _ritmo(p)
    ordem = {f.id: k for k, f in enumerate(p.fontes)}
    achados = propor_repeticoes(palavras) + propor_muletas(palavras, muletas_opcionais) + ler_leitura(leitura, palavras)
    achados.sort(key=lambda c: (ordem.get(c.fonte, len(ordem)), c.fonte, c.ini, c.fim))
    cortes = _numerar(_sem_contidos(achados))

    pz = pausas(palavras, ritmo, {f.id: (f.info or {}).get("dur") for f in p.fontes}, energias_do_projeto(p))
    resumo_pausas = {"quantidade": len(pz), "segundos": round(sum(b - a for _, a, b in pz), 1)}
    linha = _linha_pausas(ritmo, resumo_pausas["quantidade"], resumo_pausas["segundos"])

    rev = p.caminho("revisao")
    rev.mkdir(parents=True, exist_ok=True)
    dados = {"ritmo": ritmo, "pausas": resumo_pausas, "cortes": [dataclasses.asdict(c) for c in cortes]}
    (rev / "cortes-propostos.json").write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (rev / "cortes-propostos.md").write_text(_md(p, cortes, palavras, linha), encoding="utf-8")
    revisao_html.gerar(p, cortes, palavras=palavras, resumo=linha)
    (rev / "cortes-aprovados.json").unlink(missing_ok=True)  # números mudaram: aprovação antiga não vale
    p.etapas.pop("cortes_aprovados", None)
    invalidar(p, corte=True)  # e o corte aplicado com ela, com tudo o que veio dele (I3)
    p.marcar("cortes_propostos")
    return cortes, ritmo, resumo_pausas


def propor(p: Projeto, muletas_opcionais: bool = False) -> list[Corte]:
    """Escreve revisao/cortes-propostos.json e .md e revisao/cortes.html (com os trechos de áudio)."""
    return _propor(p, muletas_opcionais)[0]


# ---------------- aprovação ----------------

VERBOS_MANTER = {"mantem", "manter", "mantenha", "deixa", "deixar", "deixe", "fica"}
VERBOS_CORTAR = {"corta", "cortar", "corte", "tira", "tirar", "tire"}
_EXEMPLOS = "Responda, por exemplo: \"pode tudo\", \"c03 mantém, c07 corta\" ou \"tudo menos c05\"."


def carregar_propostos(p: Projeto) -> list[Corte]:
    arq = p.caminho("revisao/cortes-propostos.json")
    if not arq.exists():
        raise ErroBora("Ainda não tem cortes propostos neste projeto. Rode o comando 'propor-cortes' primeiro.")
    dados = json.loads(arq.read_text(encoding="utf-8"))
    return [Corte(**so_campos(Corte, c)) for c in dados.get("cortes", [])]


def _fichas(resposta: str) -> list[tuple[str, str | None]]:
    texto = "".join(ch for ch in unicodedata.normalize("NFD", resposta) if not unicodedata.combining(ch)).lower()
    seq: list[tuple[str, str | None]] = []
    for t in re.findall(r"c\s*\d+|[a-z]+|[,;.!?\n]", texto):
        m = re.fullmatch(r"c\s*(\d+)", t)
        if m:
            seq.append(("id", f"c{int(m.group(1)):03d}"))
        elif t in VERBOS_MANTER or t in VERBOS_CORTAR:
            acao = "manter" if t in VERBOS_MANTER else "cortar"
            if seq and seq[-1][0] == "nao":
                seq.pop()
                acao = "cortar" if acao == "manter" else "manter"
            seq.append(("verbo", acao))
        elif t == "nao":
            seq.append(("nao", None))
        elif t in ("menos", "exceto", "fora"):
            seq.append(("menos", None))
        elif t in ("tudo", "todos", "todas"):
            seq.append(("tudo", None))
        elif t in ("nada", "nenhum", "nenhuma"):
            seq.append(("nada", None))
        elif t == "pode":
            seq.append(("pode", None))
        elif t in ",;.!?\n":
            seq.append(("pausa", None))
    return seq


def _interpretar(resposta: str, lista: list[Corte]) -> set[str]:
    seq = _fichas(resposta)
    tipos = [k for k, _ in seq]
    if any(a == "nao" and b in ("pode", "tudo") for a, b in zip(tipos, tipos[1:])):
        raise ErroBora("A resposta tem um \"não\" junto de \"pode tudo\" e eu não quero adivinhar. "
                       f"Diga quais cortes ficam e quais saem. {_EXEMPLOS}")
    padrao = {c.id for c in lista if c.padrao == "cortar"}
    if "tudo" in tipos:
        k = tipos.index("tudo")
        manter_tudo = k > 0 and seq[k - 1] == ("verbo", "manter")
        base, acao_base = (set(), "manter") if manter_tudo else (set(padrao), "cortar")
    elif "nada" in tipos:
        base, acao_base = set(), "manter"
    else:
        base, acao_base = set(padrao), "cortar"
    if "id" not in tipos and not {"tudo", "nada", "pode"} & set(tipos):
        raise ErroBora(f"Não entendi a resposta. {_EXEMPLOS}")

    validos = [c.id for c in lista]
    for k, v in seq:
        if k == "id" and v not in validos:
            if not validos:
                raise ErroBora(f"Não tem nenhum corte proposto, então não existe o {v}. Responda \"pode tudo\" para seguir.")
            raise ErroBora(f"Não existe o corte {v}. Os cortes vão de {validos[0]} a {validos[-1]}.")

    primeiro = next((k for k in tipos if k in ("id", "verbo")), None)
    prefixo = primeiro == "verbo"
    oposto = "manter" if acao_base == "cortar" else "cortar"
    i = 0
    while i < len(seq):
        if seq[i][0] != "id":
            i += 1
            continue
        a = i  # grupo de ids, que podem vir separados por vírgula: "c01, c03 e c05"
        b = i
        while True:
            k = b + 1
            while k < len(seq) and seq[k][0] == "pausa":
                k += 1
            if k < len(seq) and seq[k][0] == "id":
                b = k
            else:
                break
        ids = [v for kk, v in seq[a:b + 1] if kk == "id"]
        depois = seq[b + 1][1] if b + 1 < len(seq) and seq[b + 1][0] == "verbo" else None
        antes = None
        if a > 0 and seq[a - 1][0] == "verbo":
            antes = seq[a - 1][1]
        elif a > 0 and seq[a - 1][0] == "menos":
            antes = oposto
        acao = (antes or depois) if prefixo else (depois or antes)
        if acao is None:
            raise ErroBora(f"Não entendi o que fazer com {', '.join(ids)}: diga se mantém ou corta, "
                           f"por exemplo \"{ids[0]} mantém\" ou \"{ids[0]} corta\".")
        for v in ids:
            (base.add if acao == "cortar" else base.discard)(v)
        i = b + 1
    return base


def aprovar(p: Projeto, resposta: str) -> list[str]:
    """Lê a resposta da pessoa ("pode tudo", "c03 mantém, c07 corta", "tudo menos c05") e grava os aprovados."""
    lista = carregar_propostos(p)
    cortar = _interpretar(resposta, lista)
    aprovados = [c for c in lista if c.id in cortar]
    dados = {"resposta": resposta, "ids": [c.id for c in aprovados],
             "cortes": [dataclasses.asdict(c) for c in aprovados]}
    p.caminho("revisao/cortes-aprovados.json").write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n",
                                                           encoding="utf-8")
    invalidar(p, corte=True)  # o corte aplicado e tudo o que veio dele são da aprovação anterior (I3)
    p.marcar("cortes_aprovados")
    return dados["ids"]


# ---------------- linha de comando ----------------

def _cmd_propor(args):
    p = carregar(pasta_projeto(args.projeto))
    leitura = ""
    if args.leitura:
        if not Path(args.leitura).exists():
            raise ErroBora(f"Não achei o arquivo da leitura: {args.leitura}")
        leitura = Path(args.leitura).read_text(encoding="utf-8-sig")
    cortes, ritmo, pz = _propor(p, args.muletas_opcionais, leitura)
    soltos = [r for r in recados(_ler_palavras(p))
              if not any(c.fonte == r["fonte"] and c.padrao == "cortar" and c.ini <= r["ini"] + .05 < c.fim for c in cortes)]
    n_cortar = sum(c.padrao == "cortar" for c in cortes)
    md, html = p.caminho("revisao/cortes-propostos.md"), p.caminho("revisao/cortes.html")
    if args.json:
        return {"cortes": len(cortes), "cortar": n_cortar, "marcar": len(cortes) - n_cortar, "ritmo": ritmo,
                "pausas": pz, "recados_fora_dos_cortes": soltos, "arquivos": {"md": str(md), "html": str(html)}}
    alerta = ""
    if soltos:
        alerta = ("\nATENÇÃO: recado pra quem edita que ainda vai sair no vídeo. Leia a fala em volta e ponha na leitura:\n"
                  + "\n".join(f"  [{r['ini']:.2f}] {r['texto']}" for r in soltos))
    return (f"{len(cortes)} corte(s) proposto(s): {n_cortar} para cortar e {len(cortes) - n_cortar} marcado(s).\n"
            f"{_linha_pausas(ritmo, pz['quantidade'], pz['segundos'])}\n"
            f"Leia {md} e ouça em {html}.\n{_EXEMPLOS}{alerta}")


def _cmd_aprovar(args):
    p = carregar(pasta_projeto(args.projeto))
    ids = aprovar(p, args.resposta)
    manter = [c.id for c in carregar_propostos(p) if c.id not in ids]
    if args.json:
        return {"cortar": ids, "manter": manter, "arquivo": str(p.caminho("revisao/cortes-aprovados.json"))}
    texto = f"Aprovado: {len(ids)} {'corte' if len(ids) == 1 else 'cortes'} para tirar"
    texto += f" ({', '.join(ids)})." if ids else "."
    if manter:
        texto += f" Ficam: {', '.join(manter)}."
    return texto


def registrar(sub) -> None:
    c = sub.add_parser("propor-cortes", help="acha erros, repetições e muletas e monta a página de revisão")
    c.add_argument("--projeto", required=True)
    c.add_argument("--muletas-opcionais", action="store_true", help="também propõe tirar \"né\", \"tipo\" e \"então\"")
    c.add_argument("--leitura", help="arquivo com os erros achados na leitura, um por linha: 41.62 > 59.18 : motivo")
    c.set_defaults(funcao=_cmd_propor)
    a = sub.add_parser("aprovar", help="aprova os cortes pela resposta, ex.: \"c03 mantém, c07 corta\"")
    a.add_argument("--projeto", required=True)
    a.add_argument("resposta", help="\"pode tudo\", \"c03 mantém, c07 corta\" ou \"tudo menos c05\"")
    a.set_defaults(funcao=_cmd_aprovar)
