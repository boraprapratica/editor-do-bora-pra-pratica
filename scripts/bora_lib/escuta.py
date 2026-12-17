"""Escuta da fala: onde cada palavra começa e acaba de verdade, medido no som, e a conferência dos cortes.

O tempo que o Whisper dá pra palavra erra: estica a palavra por cima da pausa, começa cedo (na respiração) e não
"ouve" o chiado do s nem a última sílaba dita baixinho. Aqui a borda vem do áudio da fala (trabalho/fala-<id>.wav),
quadro a quadro (10 ms): volume em dB, se o som é vozeado (tem tom de voz) e quanto dele é agudo (chiado de s, x, f).

Regras (das notas da leitura da skill de decupagem, com os números de lá):
- piso de ruído do arquivo (piso_de_ruido); com o piso 3 dB ou mais acima de -57 dB, todos os limiares sobem junto
  (gravação mais barulhenta não faz respiração virar fala);
- fala = quadro vozeado acima de -47 dB, ou qualquer som acima de -36 dB (mais o deslocamento do piso);
- fim da palavra: piso local (percentil 15 da janela do fim até o limite); a fala só acaba quando o volume fica
  perto do piso (+7 dB) por 30 ms seguidos, ou abaixo de piso +12 dB por 80 ms (o que sobe depois é respiração);
  a oclusiva (d, t) fecha por até 60 ms e solta de novo: se o som volta antes do fim da palavra no Whisper
  (+40 ms), a palavra não acabou; nunca passa do começo da próxima palavra nem estica mais de 0,6 s;
- começo da palavra: ataque = primeiro quadro de fala acima de piso +15 dB que se sustenta (3 dos 4 seguintes
  acima de piso +12); daí volta enquanto ainda tem voz colada (consoante de ataque), e chiado só conta se a palavra
  começa com s, z, x, f, ch, ce, ci, ç, j, ge, gi; respiração (som sem voz e sem agudo) nunca conta como fala;
- palavra que fica e palavra que sai grudadas (corte aprovado): fronteira() procura o silêncio de verdade perto da
  fronteira do Whisper, e sem silêncio corta no vale de volume;
- depois do corte, conferir_fonte(), reouvir_emendas() e consertar_emenda() conferem só o áudio (sem IA).
"""
from __future__ import annotations

import math
import re
import unicodedata
import wave
from dataclasses import dataclass, field


class _NumpyQuandoPrecisar:
    """O numpy só é carregado no primeiro uso: abrir o bora (e o conferir, o instalar) roda sem ele."""

    def __getattr__(self, nome):
        import numpy
        globals()["np"] = numpy
        return getattr(numpy, nome)


np = _NumpyQuandoPrecisar()

PASSO_S = 0.01  # um quadro de escuta = 10 ms (o mesmo da energia dos cortes)
JANELA_VOZ = 3  # vozeamento e agudo medidos em 30 ms em volta do quadro
SR_ESPERADO = 16000

PISO_REFERENCIA_DB = -57.0
PISO_ZONA_MORTA_DB = 3.0
FALA_REFERENCIA_DB = -16.0  # o p95 do volume de uma voz no volume normal (medido em -18 LUFS)
FALA_ACIMA_DO_PISO_DB = 15.0  # o limiar da voz nunca desce a menos disso acima do fundo
VOZ_DB = -47.0  # quadro vozeado acima disso é fala
FORTE_DB = -36.0  # qualquer som acima disso é fala
CHIADO_DB = -50.0  # chiado (s, x, f) a partir daqui
VOZEADO_MIN = 0.5  # autocorrelação mínima pra ter tom de voz
AGUDO_MIN = 0.5  # fração da energia acima de 3,5 kHz pra ser chiado
AGUDO_HZ = 3500.0

FIM_PERTO_DO_PISO_DB = 7.0
FIM_PERTO_QUADROS = 3  # 30 ms
FIM_RESPIRO_DB = 12.0
FIM_RESPIRO_QUADROS = 8  # 80 ms
FIM_OCLUSIVA_QUADROS = 6  # fechamento de d/t: até 60 ms
FIM_SOLTURA_S = 0.04  # soltura da oclusiva vale até 40 ms depois do fim da palavra no Whisper
FIM_ESTICA_MAX_S = 0.6
FIM_PISO_MIN_DB = -62.0
ATAQUE_DB = 15.0
ATAQUE_SUSTENTA_DB = 12.0
INICIO_ANTES_MAX_S = 0.25  # o ataque é procurado até 0,25 s antes do começo pelo Whisper
INICIO_RECUO_MAX_S = 0.15  # consoante de ataque colada: no máximo 150 ms
PISO_LOCAL_S = 0.6
PISO_JANELA_QUADROS = 50  # piso de ruído: o mais baixo de cada meio segundo
PISO_LOCAL_TETO_DB = 15.0  # no meio da fala o "piso local" não sobe mais que isso acima do piso do arquivo

_COMECA_CHIADO = ("s", "z", "x", "f", "ch", "ce", "ci", "ç", "ç", "j", "ge", "gi")


def _sem_acento(p: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", p) if not unicodedata.combining(ch))


def comeca_com_chiado(palavra: str) -> bool:
    """A palavra começa com som de chiado (s, z, x, f, ch, ce, ci, ç, j, ge, gi)?"""
    cru = re.sub(r"^[\W_]+", "", unicodedata.normalize("NFC", palavra).lower())
    if cru.startswith("ç"):
        return True
    return _sem_acento(cru).startswith(_COMECA_CHIADO)


@dataclass
class Perfil:
    """O som da fala de uma fonte, quadro a quadro (10 ms): volume (dB), vozeado e fração de agudo.

    Também serve onde se usa a Energia dos cortes (db, limiar, quieto, silencio)."""
    db: np.ndarray
    voz: np.ndarray
    agudo: np.ndarray
    piso: float = 0.0
    desloc: float = 0.0
    baixa: float = 0.0  # gravação baixa: quanto os limiares da fala descem (negativo)
    limiar: float = 0.0  # silêncio "largo" da energia antiga (pros cortes de Short)
    fala: np.ndarray = field(default=None, repr=False)  # type: ignore[assignment]
    chiado: np.ndarray = field(default=None, repr=False)  # type: ignore[assignment]

    def __post_init__(self):
        if len(self.db) == 0:
            self.piso, self.desloc = -100.0, 0.0
        else:
            self.piso = piso_de_ruido(self.db)
            excesso = self.piso - PISO_REFERENCIA_DB
            self.desloc = excesso if excesso >= PISO_ZONA_MORTA_DB else 0.0
            p5, p95 = np.percentile(self.db, [5, 95])
            # Gravação baixa (microfone longe ou ganho baixo): a fala inteira fica uns dB abaixo do normal e a vogal fraca
            # do começo de uma palavra ("e", "E também") não passa do limiar da voz: o corte comia a palavra (17/12).
            # Os limiares descem junto com o volume da fala, sem chegar perto do fundo.
            falta = float(p95) - FALA_REFERENCIA_DB
            if self.desloc == 0.0 and falta <= -PISO_ZONA_MORTA_DB:
                self.baixa = min(0.0, max(falta, self.piso + FALA_ACIMA_DO_PISO_DB - VOZ_DB))
            self.limiar = float(max(p95 - 30.0, p5 + 6.0))
        d = self.desloc
        # com a gravação baixa, só o limiar da voz (som vozeado) desce; o "qualquer som forte" e o chiado (s, x, f)
        # continuam onde estavam, senão respiração e chiado de fundo virariam fala
        self.fala = (self.voz & (self.db >= VOZ_DB + d + self.baixa)) | (self.db >= FORTE_DB + d)
        self.chiado = ~self.voz & (self.agudo >= AGUDO_MIN) & (self.db >= CHIADO_DB + d)

    def __len__(self) -> int:
        return len(self.db)

    # compatível com cortes.Energia
    def quieto(self, i: int) -> bool:
        return 0 <= i < len(self.db) and self.db[i] < self.limiar

    def silencio(self, t: float) -> bool:
        return self.quieto(int(t / PASSO_S))

    def piso_local(self, i0: int, i1: int) -> float:
        """Percentil 15 do volume em [i0, i1), entre o piso do arquivo e o piso + 15 dB."""
        i0, i1 = max(0, i0), min(len(self.db), i1)
        if i1 - i0 < 5:
            return self.piso
        return float(min(max(np.percentile(self.db[i0:i1], 15), self.piso), self.piso + PISO_LOCAL_TETO_DB))


def piso_de_ruido(db: np.ndarray) -> float:
    """Piso de ruído do arquivo: em cada meio segundo, o percentil 10 do volume; depois, o percentil 10 disso.

    O percentil 10 de todos os quadros (o das notas) sobe demais em fala corrida: no teste de 3 min deu -46 dB, com
    as pausas de verdade perto de -60. Olhando o mais baixo de cada meio segundo, o piso só sobe quando o ruído de
    fundo está em toda parte (ventilador, rua). Silêncio digital conta como -100 dB."""
    v = np.maximum(np.asarray(db, dtype=float), -100.0)
    if len(v) == 0:
        return -100.0
    n = len(v) // PISO_JANELA_QUADROS
    if n < 2:
        return float(np.percentile(v, 10))
    baixos = np.percentile(v[: n * PISO_JANELA_QUADROS].reshape(n, PISO_JANELA_QUADROS), 10, axis=1)
    return float(np.percentile(baixos, 10))


def _quadro(t: float) -> int:
    return int(math.floor(t / PASSO_S + 1e-6))


def _medir(x: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """dB por quadro de 10 ms; vozeado e agudo na janela de 30 ms em volta (x já tem 10 ms a mais de cada lado)."""
    passo = int(round(sr * PASSO_S))
    n = (len(x) - 2 * passo) // passo
    if n <= 0:
        z = np.zeros(0)
        return z, z.astype(bool), z
    meio = x[passo: passo + n * passo].reshape(n, passo).astype(np.float64)
    db = 20 * np.log10(np.sqrt((meio ** 2).mean(axis=1)) + 1e-9)
    larg = JANELA_VOZ * passo
    idx = np.arange(n)[:, None] * passo + np.arange(larg)[None, :]
    jan = x[idx].astype(np.float64)
    jan -= jan.mean(axis=1, keepdims=True)
    nfft = 1 << (2 * larg - 1).bit_length()
    janela = np.hanning(larg)
    espec = np.fft.rfft(jan * janela, nfft)
    pot = np.abs(espec) ** 2
    ac = np.fft.irfft(pot, nfft)[:, : larg]
    # a janela também encolhe a autocorrelação nos atrasos maiores (voz grave): divide pela da própria janela
    ac_jan = np.fft.irfft(np.abs(np.fft.rfft(janela, nfft)) ** 2, nfft)[: larg]
    lo, hi = int(sr / 400), min(int(sr / 75), larg - 1)  # voz entre 75 e 400 Hz
    r = ac[:, lo:hi] / (ac[:, :1] + 1e-12) / (ac_jan[lo:hi] / ac_jan[0])[None, :]
    voz = r.max(axis=1) >= VOZEADO_MIN
    freqs = np.fft.rfftfreq(nfft, 1 / sr)
    agudo = pot[:, freqs >= AGUDO_HZ].sum(axis=1) / (pot.sum(axis=1) + 1e-12)
    return db, voz, agudo


def perfil_da_fala(wav) -> Perfil:
    """Lê o WAV da fala (16 bits) aos poucos (blocos de 10 s) e mede cada quadro de 10 ms."""
    partes: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    with wave.open(str(wav), "rb") as r:
        sr, canais = r.getframerate(), r.getnchannels()
        passo = max(1, int(round(sr * PASSO_S)))
        bloco = passo * 1000
        buf = np.zeros(passo, dtype=np.float32)  # buf[0] = amostra (proximo - 1) * passo; 10 ms de silêncio antes
        proximo, total, fim = 0, 0, False
        while not fim:
            dados = r.readframes(bloco)
            if dados:
                x = np.frombuffer(dados, dtype="<i2").astype(np.float32) / 32768.0
                if canais > 1:
                    x = x.reshape(-1, canais).mean(axis=1)
                total += len(x)
                buf = np.concatenate([buf, x])
            else:
                fim = True
                buf = np.concatenate([buf, np.zeros(2 * passo, dtype=np.float32)])
            n = len(buf) // passo - 2
            if fim:
                n = min(n, total // passo - proximo)
            if n > 0:
                partes.append(_medir(buf[: (n + 2) * passo], sr))
                buf = buf[n * passo:]
                proximo += n
    if not partes:
        z = np.zeros(0)
        return Perfil(db=z, voz=z.astype(bool), agudo=z)
    db = np.concatenate([p[0] for p in partes])
    voz = np.concatenate([p[1] for p in partes])
    agudo = np.concatenate([p[2] for p in partes])
    return Perfil(db=db, voz=voz, agudo=agudo)


# ---------------- bordas de cada palavra ----------------

def fim_da_palavra(pf: Perfil, w: dict, limite: float) -> tuple[float, bool]:
    """(fim de verdade da palavra, colada) pelo som. limite: começo da próxima palavra no bruto (ou o fim do
    arquivo). colada: a fala não parou antes do limite (a próxima palavra está grudada nesta)."""
    h, n = PASSO_S, len(pf.db)
    e = float(w["fim"])
    lim_t = min(e + FIM_ESTICA_MAX_S, max(limite, e))
    i_ini, i_e, i_lim = _quadro(w["ini"]), _quadro(e), min(n, _quadro(lim_t))
    if n == 0 or i_ini >= n or i_lim <= i_ini:
        return e, False
    piso = pf.piso_local(i_e, max(i_lim, i_e + 30))
    lim7 = max(piso + FIM_PERTO_DO_PISO_DB, FIM_PISO_MIN_DB)
    lim12 = piso + FIM_RESPIRO_DB
    fim_busca = max(i_ini + 1, min(i_e + 1, i_lim))
    trecho = np.nonzero(pf.fala[i_ini:fim_busca])[0]
    if len(trecho) == 0:
        trecho = np.nonzero(pf.db[i_ini:fim_busca] >= lim12)[0]
        if len(trecho) == 0:
            return e, False  # a palavra não tem som que dê pra medir: fica o Whisper
    i = i_ini + int(trecho[-1])
    db = pf.db
    soltura_ate = min(i_lim, _quadro(e + FIM_SOLTURA_S) + 1)
    while True:
        fim_i = None
        k = i
        while k < i_lim:
            if k + FIM_PERTO_QUADROS <= n and all(db[k + j] < lim7 for j in range(FIM_PERTO_QUADROS)):
                fim_i = k
                break
            if k + FIM_RESPIRO_QUADROS <= n and all(db[k + j] < lim12 for j in range(FIM_RESPIRO_QUADROS)):
                fim_i = k
                break
            k += 1
        if fim_i is None:
            return round(lim_t, 3), lim_t < e + FIM_ESTICA_MAX_S - 1e-9
        # a fala volta logo? fechamento de oclusiva (até 60 ms) ou soltura antes do fim da palavra no Whisper
        volta = None
        for m in range(fim_i + 1, min(i_lim, fim_i + FIM_OCLUSIVA_QUADROS + 1)):
            if pf.fala[m]:
                volta = m
                break
        if volta is None:  # soltura fraca do d/t: volta depois de um fechamento curto (80 ms ou mais é respiração)
            for m in range(fim_i + 1, min(soltura_ate, fim_i + FIM_RESPIRO_QUADROS)):
                if db[m] >= lim12:
                    volta = m
                    break
        if volta is None:
            break
        j = volta
        while j + 1 < i_lim and db[j + 1] >= lim7:  # a soltura vai até cair de novo
            j += 1
        i = j
    fim = (fim_i + 1) * h  # + 1 quadro de folga
    return round(min(max(fim, float(w["ini"]) + 0.03), lim_t), 3), False


def _ataque(pf: Perfil, lo: int, hi: int, lim15: float, lim12: float, chiado_vale: bool = False) -> int | None:
    """Primeiro quadro em [lo, hi) acima de lim15 que se sustenta (3 dos 4 seguintes acima de lim12) e que é fala
    (ou chiado, se a palavra começa com chiado): respiração forte não é ataque."""
    db, n = pf.db, len(pf.db)
    for a in range(lo, hi):
        if (db[a] >= lim15 and (pf.fala[a] or (chiado_vale and pf.chiado[a]))
                and sum(1 for j in range(a + 1, min(n, a + 5)) if db[j] >= lim12) >= 3):
            return a
    return None


def inicio_da_palavra(pf: Perfil, w: dict, anterior_fim: float) -> tuple[float, bool]:
    """(começo de verdade da palavra, colada) pelo som: o ataque da voz e a consoante colada antes dele.
    anterior_fim: fim da palavra anterior no bruto (0 no começo). colada: não tem ataque separado (fala contínua)."""
    h, n = PASSO_S, len(pf.db)
    ini = float(w["ini"])
    lo_t = max(min(anterior_fim, ini), ini - INICIO_ANTES_MAX_S, 0.0)
    hi_t = min(float(w["fim"]), ini + 0.4)
    lo, hi = _quadro(lo_t), min(n, _quadro(hi_t) + 1)
    if n == 0 or hi <= lo:
        return ini, False
    piso = pf.piso_local(_quadro(ini - PISO_LOCAL_S), _quadro(ini))
    lim15, lim12 = piso + ATAQUE_DB, piso + ATAQUE_SUSTENTA_DB
    lim7 = max(piso + FIM_PERTO_DO_PISO_DB, FIM_PISO_MIN_DB)
    db = pf.db
    chiado_vale = comeca_com_chiado(w.get("palavra", ""))
    ataque = _ataque(pf, lo, hi, lim15, lim12, chiado_vale)
    if ataque is None:
        return ini, False
    if ataque == lo and lo_t > ini - INICIO_ANTES_MAX_S + 1e-9 and db[max(0, lo - 1)] >= lim7:
        return round(lo_t, 3), True  # som desde a palavra anterior: fala contínua
    b = ataque
    recuo = int(round(INICIO_RECUO_MAX_S / h))
    # volta pela consoante colada: voz acima de piso +12 dB (a respiração fica abaixo disso) ou, se a palavra começa
    # com chiado, o chiado acima de piso +7 dB
    while b - 1 >= lo and ataque - (b - 1) <= recuo and (
            (pf.voz[b - 1] and db[b - 1] >= lim12) or (chiado_vale and pf.chiado[b - 1] and db[b - 1] >= lim7)):
        b -= 1
    return round(max(b * h, lo_t), 3), False


def _vale(pf: Perfil, a: float, b: float, penaliza_antes: float | None = None,
          penaliza_depois: float | None = None) -> float:
    """O ponto mais baixo (média de 30 ms) entre a e b; quadro que morde a palavra que fica pesa +6 dB."""
    i0, i1 = max(0, _quadro(a)), min(len(pf.db) - 1, _quadro(b))
    if i1 <= i0:
        return round((a + b) / 2, 3)
    db = pf.db
    melhor, valor = i0, math.inf
    for i in range(i0, i1 + 1):
        v = float(np.mean(db[max(0, i - 1): i + 2]))
        t = i * PASSO_S
        if penaliza_antes is not None and t < penaliza_antes:
            v += 6.0
        if penaliza_depois is not None and t > penaliza_depois:
            v += 6.0
        if v < valor - 1e-9:
            melhor, valor = i, v
    return round(melhor * PASSO_S, 3)


def bordas_das_palavras(pf: Perfil, ws: list[dict], dur: float | None = None) -> list[dict]:
    """Cada palavra (em ordem) ganha ini_som e fim_som (pelo som) e colada_antes/colada_depois."""
    saida = []
    for k, w in enumerate(ws):
        ant_fim = ws[k - 1]["fim"] if k > 0 else 0.0
        prox_ini = ws[k + 1]["ini"] if k + 1 < len(ws) else (dur if dur is not None else w["fim"] + FIM_ESTICA_MAX_S)
        ini, colada_a = inicio_da_palavra(pf, w, ant_fim)
        fim, colada_d = fim_da_palavra(pf, w, prox_ini)
        if fim <= ini:
            ini, fim = float(w["ini"]), float(w["fim"])
        saida.append(dict(w, ini_som=ini, fim_som=fim, colada_antes=colada_a, colada_depois=colada_d))
    return saida


VALE_JANELA_S = 0.08
FRONTEIRA_JANELA_S = 0.35  # o Whisper erra a fronteira entre duas palavras em até ~0,3 s
FRONTEIRA_DENTRO_QUADROS = 7  # silêncio dentro da palavra que fica só vale com 70 ms (fechamento de d/t vai até 60)


def _trechos_baixos(db: np.ndarray, lim: float, i0: int, i1: int, minimo: int) -> list[tuple[int, int]]:
    saida, ini = [], None
    for i in range(i0, i1 + 1):
        baixo = i < i1 and db[i] < lim
        if baixo and ini is None:
            ini = i
        elif not baixo and ini is not None:
            if i - ini >= minimo:
                saida.append((ini, i))
            ini = None
    return saida


def fronteira(pf: Perfil, esq: dict, dir_: dict, fica_esq: bool, desde: float | None = None) -> tuple[float, float, bool]:
    """Onde acaba a palavra da esquerda e começa a da direita, quando uma fica e a outra sai (corte aprovado):
    (fim da esquerda, começo da direita, colada).

    Procura o silêncio de verdade (30 ms perto do piso, ou 80 ms abaixo de piso +12 dB) mais perto da fronteira do
    Whisper, até 0,35 s pra cada lado (ele erra muito aí: no "por que que" do teste, o "que" começava 0,3 s depois
    do que ele disse). Silêncio dentro da palavra que fica só conta com 70 ms ou mais (não é o fechamento de um d/t).
    Sem silêncio: as duas estão grudadas, e o corte vai pro vale de volume, mordendo a que sai e não a que fica.
    desde: não procura antes disso (o começo de verdade da palavra da esquerda, quando ela também sai)."""
    h, n = PASSO_S, len(pf.db)
    f = (float(esq["fim"]) + float(dir_["ini"])) / 2
    if float(dir_["ini"]) - float(esq["fim"]) > FRONTEIRA_JANELA_S:  # longe uma da outra: a fronteira é a da que fica
        f = float(esq["fim"]) if fica_esq else float(dir_["ini"])
    lo = max(f - FRONTEIRA_JANELA_S, float(esq.get("ini_som", esq["ini"])) + 0.03, desde if desde is not None else 0.0, 0.0)
    hi = min(f + FRONTEIRA_JANELA_S, float(dir_["fim"]) - 0.03)
    if n == 0 or hi - lo < 0.03:
        return round(f, 3), round(f, 3), True
    i0, i1 = _quadro(lo), min(n, _quadro(hi) + 1)
    piso = pf.piso_local(_quadro(f - PISO_LOCAL_S), _quadro(f + PISO_LOCAL_S))
    lim7 = max(piso + FIM_PERTO_DO_PISO_DB, FIM_PISO_MIN_DB)
    lim12 = piso + FIM_RESPIRO_DB
    fica = esq if fica_esq else dir_
    melhor = None
    for lim, minimo in ((lim7, FIM_PERTO_QUADROS), (lim12, FIM_RESPIRO_QUADROS)):
        for r0, r1 in _trechos_baixos(pf.db, lim, i0, i1, minimo):
            dentro_da_que_fica = (r0 * h < float(fica["fim"]) - 0.05) if fica_esq else (r1 * h > float(fica["ini"]) + 0.05)
            if dentro_da_que_fica and r1 - r0 < FRONTEIRA_DENTRO_QUADROS:
                continue
            dist = 0.0 if r0 * h <= f <= r1 * h else min(abs(f - r0 * h), abs(f - r1 * h))
            chave = (round(dist, 3), -(r1 - r0))
            if melhor is None or chave < melhor[0]:
                melhor = (chave, r0, r1)
    if melhor is not None:
        _, r0, r1 = melhor
        return round(min((r0 + 1) * h, r1 * h), 3), round(r1 * h, 3), False
    # grudadas: vale de volume (média de 30 ms) a até 80 ms da fronteira do Whisper (mais longe que isso o vale
    # costuma ser entre duas sílabas de uma palavra só); quadro dentro da que fica pesa +6 dB
    v = _vale(pf, max(lo, f - VALE_JANELA_S), min(hi, f + VALE_JANELA_S),
              penaliza_antes=float(esq["fim"]) if fica_esq else None,
              penaliza_depois=None if fica_esq else float(dir_["ini"]))
    return v, v, True


FALA_SOLIDA_QUADROS = 8  # fala que não pode sumir no corte: 80 ms seguidos de fala firme
FALA_SOLIDA_ACIMA_DB = 15.0


def falas_solidas(pf: Perfil, a: float, b: float) -> list[tuple[float, float]]:
    """Trechos de fala firme em [a, b]: 4 de cada 6 quadros com fala, acima do piso + 15 dB, por 80 ms ou mais."""
    i0, i1 = max(0, _quadro(a)), min(len(pf.db), _quadro(b))
    if i1 - i0 < FALA_SOLIDA_QUADROS:
        return []
    f = pf.fala[i0:i1] & (pf.db[i0:i1] >= pf.piso + FALA_SOLIDA_ACIMA_DB)
    soma = np.concatenate([[0], np.cumsum(f.astype(int))])
    k = np.arange(len(f))

    def conta(a: int, b: int) -> np.ndarray:  # quadros com fala em [k + a, k + b]
        return soma[np.clip(k + b + 1, 0, len(f))] - soma[np.clip(k + a, 0, len(f))]

    firme = f & ((conta(-2, 3) >= 4) | (conta(-3, 2) >= 4))  # o quadro tem fala e 4 de 6 em volta também
    saida = []
    for r0, r1 in _trechos_baixos(np.where(firme, 0.0, 1.0), 0.5, 0, len(firme), FALA_SOLIDA_QUADROS):
        saida.append(((i0 + r0) * PASSO_S, (i0 + r1) * PASSO_S))
    return saida


def ataque_depois(pf: Perfil, t: float, ate: float) -> int | None:
    """Quadro do primeiro ataque de voz em [t, ate) (piso local +15 dB, sustentado), ou None."""
    n = len(pf.db)
    lo, hi = max(0, _quadro(t)), min(n, _quadro(ate))
    piso = pf.piso_local(lo - int(PISO_LOCAL_S / PASSO_S), lo + 5)
    return _ataque(pf, lo, hi, piso + ATAQUE_DB, piso + ATAQUE_SUSTENTA_DB)


# ---------------- conferência depois do corte (só áudio, sem IA) ----------------

DURACAO_MIN_S = 0.05  # palavra com menos que isso no Whisper (às vezes ele dá duração zero) não dá pra medir
COBERTURA_MIN = 0.30  # palavra que fica com menos que isso do som dentro do corte = palavra perdida
SOM_DA_PALAVRA_DB = 15.0  # o "som" da palavra: quadros acima do piso local + 15 dB
RESPIRACAO_ANTES_S = 0.10  # mais que isso de som antes do ataque, no começo de um trecho = começo com respiração
RESPIRACAO_SOM_QUADROS = 3
FOLGA_ANTES_S = 0.05  # o que fica antes do começo da fala num trecho
EMENDA_ANTES_S = 1.6  # retranscrição de cada emenda: 1,6 s antes e 1,4 s depois
EMENDA_DEPOIS_S = 1.4
EMENDA_PERTO_S = 0.15


@dataclass
class Conferencia:
    """O que a conferência achou (e o que corrigiu sozinha)."""
    perdidas: list[dict] = field(default_factory=list)
    mordidas_corrigidas: list[dict] = field(default_factory=list)
    vazadas: list[dict] = field(default_factory=list)
    respiracao: list[dict] = field(default_factory=list)
    respiracao_corrigida: int = 0
    respiros: list[float] = field(default_factory=list)
    emendas: int = 0
    emendas_ouvidas: int = 0
    emendas_acusadas: list[dict] = field(default_factory=list)
    emendas_movidas: list[dict] = field(default_factory=list)
    cortes_desfeitos: list[dict] = field(default_factory=list)
    alarmes_falsos: int = 0
    avisos: list[str] = field(default_factory=list)

    def numeros(self, fps: float | None = None) -> dict:
        r = np.array(self.respiros) if self.respiros else np.zeros(0)
        q = (lambda s: round(s * fps, 1)) if fps else (lambda s: None)
        med = float(np.median(r)) if len(r) else 0.0
        p90 = float(np.percentile(r, 90)) if len(r) else 0.0
        return {"palavras_perdidas": len(self.perdidas), "mordidas_corrigidas": len(self.mordidas_corrigidas),
                "palavras_que_vazaram": len(self.vazadas), "inicios_com_respiracao": len(self.respiracao),
                "inicios_corrigidos": self.respiracao_corrigida, "emendas": self.emendas,
                "respiro_mediana_ms": round(med * 1000), "respiro_p90_ms": round(p90 * 1000),
                "respiro_mediana_quadros": q(med), "respiro_p90_quadros": q(p90),
                "respiros_acima_de_8_quadros_24fps": int((r > 8 / 24 + 1e-9).sum()),
                "emendas_reouvidas": self.emendas_ouvidas, "emendas_acusadas": len(self.emendas_acusadas),
                "emendas_movidas": len(self.emendas_movidas), "cortes_desfeitos": len(self.cortes_desfeitos),
                "alarmes_falsos": self.alarmes_falsos}


def _som_da_palavra(pf: Perfil, w: dict) -> np.ndarray:
    """Quadros com som de verdade da palavra (acima do piso local + 15 dB; sem isso, + 12). Na que fica, olha o
    tempo do Whisper e o do som juntos (na dúvida, protege); na que sai, só o som medido."""
    if w.get("sai") and "ini_som" in w:
        a, b = _quadro(w["ini_som"]), _quadro(w["fim_som"])
    else:
        a = _quadro(min(w["ini"], w.get("ini_som", w["ini"])))
        b = _quadro(max(w["fim"], w.get("fim_som", w["fim"])))
    a, b = max(0, a), min(len(pf.db), max(b, a + 1))
    if b <= a:
        return np.zeros(0, dtype=int)
    piso = pf.piso_local(a - int(PISO_LOCAL_S / PASSO_S), b + int(PISO_LOCAL_S / PASSO_S))
    idx = np.arange(a, b)
    for lim in (SOM_DA_PALAVRA_DB, ATAQUE_SUSTENTA_DB):
        som = idx[pf.db[a:b] >= piso + lim]
        if len(som):
            return som
    return som


def _dentro_de(intervalos: list[list[float]], t: float) -> int | None:
    for k, (a, b) in enumerate(intervalos):
        if a - 1e-9 <= t < b:
            return k
    return None


def _cobertura(som: np.ndarray, intervalos: list[list[float]]) -> float:
    if len(som) == 0:
        return 1.0
    t = (som + 0.5) * PASSO_S
    dentro = np.zeros(len(t), dtype=bool)
    for a, b in intervalos:
        dentro |= (t >= a) & (t < b)
    return float(dentro.mean())


def conferir_fonte(pf: Perfil, palavras: list[dict], intervalos: list[list[float]], fps: float,
                   corrigir: bool = True) -> tuple[list[list[float]], Conferencia]:
    """Confere os trechos que ficam de uma fonte ([ini, fim] em segundos, em ordem) contra o som das palavras.

    palavras: todas as palavras da fonte, em ordem, com ini_som/fim_som e "sai" (True nas que foram cortadas).
    Corrige sozinho (se corrigir): palavra que fica com som fora do trecho, na ponta do trecho (estica a ponta até
    o som, sem entrar em palavra que sai), e começo de trecho com respiração antes da voz (puxa o começo pro
    ataque). Devolve os trechos corrigidos e o que achou."""
    conf = Conferencia()
    iv = [list(x) for x in intervalos]
    h = PASSO_S
    sai = [w for w in palavras if w.get("sai")]

    def bate_em_quem_sai(a: float, b: float) -> bool:
        return any(min(b, w["fim_som"]) - max(a, w["ini_som"]) > 0.02 for w in sai)

    # 1) palavra que fica com som fora dos trechos: na ponta de um trecho, estica; senão, é palavra perdida
    for w in palavras:
        if w.get("sai") or w["fim"] - w["ini"] < DURACAO_MIN_S:
            continue
        som = _som_da_palavra(pf, w)
        if len(som) == 0:
            continue
        cob = _cobertura(som, iv)
        if cob >= 1.0 - 1e-9:
            continue
        a_som, b_som = som[0] * h, (som[-1] + 1) * h
        k_ini, k_fim = _dentro_de(iv, a_som), _dentro_de(iv, b_som - 1e-6)
        corrigiu = False
        if corrigir:
            if k_ini is not None and iv[k_ini][1] < b_som:  # o fim do trecho morde o fim da palavra
                novo = b_som + h
                prox = iv[k_ini + 1][0] if k_ini + 1 < len(iv) else math.inf
                if not bate_em_quem_sai(iv[k_ini][1], novo):
                    iv[k_ini][1] = min(novo, prox)
                    corrigiu = True
            if k_fim is not None and iv[k_fim][0] > a_som:  # o começo do trecho morde o começo da palavra
                novo = max(0.0, a_som - h)
                ant = iv[k_fim - 1][1] if k_fim > 0 else 0.0
                if not bate_em_quem_sai(novo, iv[k_fim][0]):
                    iv[k_fim][0] = max(novo, ant)
                    corrigiu = True
            iv = _juntar(iv)
        cob2 = _cobertura(som, iv)
        if corrigiu and cob2 > cob + 1e-9:
            conf.mordidas_corrigidas.append({"palavra": w["palavra"], "t": w["ini"], "antes": round(cob, 2),
                                             "depois": round(cob2, 2)})
        if cob2 < COBERTURA_MIN:
            conf.perdidas.append({"palavra": w["palavra"], "t": w["ini"], "cobertura": round(cob2, 2)})

    # 2) palavra que devia sair e ficou (mais de 30% do som dela ainda no vídeo)
    for w in sai:
        if w["fim"] - w["ini"] < DURACAO_MIN_S:
            continue
        som = _som_da_palavra(pf, w)
        if len(som) and _cobertura(som, iv) > COBERTURA_MIN:
            conf.vazadas.append({"palavra": w["palavra"], "t": w["ini"], "cobertura": round(_cobertura(som, iv), 2)})

    # 3) começo de trecho com respiração antes da voz
    fica = [w for w in palavras if not w.get("sai")]
    for k in range(len(iv)):
        s = iv[k][0]
        if s <= 1e-6:
            continue
        prim = next((w for w in fica if w["fim_som"] > s + 0.02), None)
        if prim is None or prim["ini_som"] > iv[k][1]:
            continue
        a = ataque_depois(pf, s, min(iv[k][1], s + 0.8))
        if a is None:
            continue
        antes = a * h - s
        piso = pf.piso_local(_quadro(s) - int(PISO_LOCAL_S / PASSO_S), _quadro(s))
        som = int((pf.db[_quadro(s):a] >= piso + FIM_PERTO_DO_PISO_DB).sum())
        if antes > RESPIRACAO_ANTES_S + 1e-9 and som >= RESPIRACAO_SOM_QUADROS:
            conf.respiracao.append({"t": s, "antes_ms": round(antes * 1000), "palavra": prim["palavra"]})
            novo = min(prim["ini_som"], a * h) - FOLGA_ANTES_S
            if corrigir and novo > s + h:
                iv[k][0] = round(novo, 3)
                conf.respiracao_corrigida += 1

    # 4) respiro em cada emenda: silêncio que fica depois da fala + antes da próxima fala
    for k in range(len(iv) - 1):
        e, s = iv[k][1], iv[k + 1][0]
        antes_w = [w for w in fica if w["fim_som"] <= e + 1e-6 and w["ini_som"] >= iv[k][0] - 0.05]
        depois_w = [w for w in fica if w["ini_som"] >= s - 1e-6 and w["fim_som"] <= iv[k + 1][1] + 0.05]
        if antes_w and depois_w:
            conf.respiros.append(max(0.0, e - antes_w[-1]["fim_som"]) + max(0.0, depois_w[0]["ini_som"] - s))
    conf.emendas = max(0, len(iv) - 1)
    return iv, conf


def _juntar(iv: list[list[float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + 1e-9:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _ler_trecho(wav, a: float, b: float) -> np.ndarray:
    with wave.open(str(wav), "rb") as r:
        sr, canais = r.getframerate(), r.getnchannels()
        i0 = max(0, int(round(a * sr)))
        r.setpos(min(i0, r.getnframes()))
        x = np.frombuffer(r.readframes(max(0, int(round(b * sr)) - i0)), dtype="<i2").astype(np.float32) / 32768.0
    if canais > 1:
        x = x.reshape(-1, canais).mean(axis=1)
    return x


def audio_da_emenda(trechos: list[tuple[str, float, float]], wavs: dict, t: float, antes: float = EMENDA_ANTES_S,
                    depois: float = EMENDA_DEPOIS_S) -> np.ndarray:
    """O áudio do vídeo cortado (16 kHz mono, das falas) de t - antes até t + depois. trechos: (fonte, ini, fim) na
    ordem do vídeo cortado, em segundos da fonte."""
    t0, t1 = max(0.0, t - antes), t + depois
    partes, acum = [], 0.0
    for fonte, a, b in trechos:
        d = b - a
        x0, x1 = max(t0, acum), min(t1, acum + d)
        if x1 > x0:
            partes.append(_ler_trecho(wavs[fonte], a + x0 - acum, a + x1 - acum))
        acum += d
        if acum >= t1:
            break
    return np.concatenate(partes) if partes else np.zeros(0, dtype=np.float32)


def _transcrever_curto(modelo, x: np.ndarray, nomes: list[str]) -> list[dict]:
    """Transcrição de um trecho curto, sem sorteio (temperatura 0, o resultado é sempre o mesmo), sem o filtro de
    voz (que come a palavra fraca da ponta) e sem o texto de muletas do transcrever (em 3 s ele faz o modelo
    escrever "éééé" sem parar)."""
    segmentos, _ = modelo.transcribe(x, language="pt", word_timestamps=True, vad_filter=False, temperature=0.0,
                                     condition_on_previous_text=False, initial_prompt=", ".join(nomes) or None)
    return [{"palavra": w.word.strip(), "ini": float(w.start), "fim": float(w.end)}
            for seg in segmentos for w in (seg.words or []) if w.word.strip()]


def reouvir_emendas(emendas: list[dict], trechos: list[tuple[str, float, float]], wavs: dict, modelo,
                    nomes: list[str] | None = None) -> list[dict]:
    """Retranscreve cada emenda (1,6 s antes, 1,4 s depois) e acusa a palavra da ponta que sumiu (mordida) ou a
    palavra cortada que apareceu (vazou). emendas: {t (no vídeo cortado), antes, depois, saiu_antes, saiu_depois}
    com as palavras esperadas. Devolve as acusadas, com o motivo."""
    from .cortes import normalizar
    from .qa import PALAVRAS_FRACAS, _achou

    def achou(n: str, lista: list[str], vizinhas: set[str]) -> bool:
        # o Whisper junta duas palavras na escrita ("por que" vira "porque"): vale, se o resto é a palavra vizinha
        return _achou(n, lista) or any(len(f) > len(n) and ((f.startswith(n) and f[len(n):] in vizinhas)
                                                            or (f.endswith(n) and f[:-len(n)] in vizinhas)) for f in lista)

    def forte(p: str) -> str | None:
        n = normalizar(p or "")
        return n if len(n) >= 3 and n not in PALAVRAS_FRACAS else None

    acusadas = []
    for e in emendas:
        x = audio_da_emenda(trechos, wavs, e["t"])
        if len(x) < SR_ESPERADO // 2:
            continue
        meio = min(EMENDA_ANTES_S, e["t"])
        achadas = _transcrever_curto(modelo, x, nomes or [])
        esq = [n for n in (normalizar(w["palavra"]) for w in achadas if w["ini"] < meio + EMENDA_PERTO_S) if n]
        dir_ = [n for n in (normalizar(w["palavra"]) for w in achadas if w["fim"] > meio - EMENDA_PERTO_S) if n]
        tudo = [n for n in (normalizar(w["palavra"]) for w in achadas) if n]
        motivos = []
        a, b = forte(e.get("antes")), forte(e.get("depois"))
        vizinhas = {normalizar(p) for p in e.get("esperadas", [])} - {""}
        if a and not achou(a, esq, vizinhas):
            motivos.append(f"\"{e['antes']}\" (antes do corte) não apareceu")
        if b and not achou(b, dir_, vizinhas):
            motivos.append(f"\"{e['depois']}\" (depois do corte) não apareceu")
        mordida = bool(motivos)
        esperadas = [normalizar(p) for p in e.get("esperadas", [])]
        pontas = {normalizar(e.get("antes") or ""), normalizar(e.get("depois") or "")}
        for chave in ("saiu_antes", "saiu_depois"):
            # palavra curta ("que", "pra") só conta quando é a repetida do gaguejo ("por que que")
            s = forte(e.get(chave)) or (normalizar(e.get(chave) or "") if normalizar(e.get(chave) or "") in pontas else None)
            if s and sum(_achou(s, [n]) for n in tudo) > sum(n == s for n in esperadas):
                motivos.append(f"\"{e[chave]}\", que foi cortada, ainda aparece")
        if motivos:
            acusadas.append(dict(e, motivos=motivos, mordida=mordida, ouvido=" ".join(w["palavra"] for w in achadas)))
    return acusadas


CONSERTO_CORTE_MAX_S = 1.0  # só corte curto (gaguejo, muleta) é mudado de lugar ou desfeito sozinho
CONSERTO_PASSOS_S = (0.1, -0.1, 0.2, -0.2, 0.3, -0.3)
CONSERTO_VALE_S = 0.04


def consertar_emenda(pf: Perfil, iv: list[list[float]], k: int, emenda: dict, ouvir) -> tuple[list[list[float]], str]:
    """Emenda acusada pela retranscrição (entre iv[k] e iv[k+1], em segundos da fonte): tenta consertar sozinho.

    ouvir(iv) diz se a emenda passa (True), com os trechos iv no lugar dos de agora. Primeiro ouve o trecho sem o
    corte: se nem assim a palavra aparece, o erro é da transcrição e nada muda ("engano"). Corte curto (até 1 s):
    procura o corte do mesmo tamanho até 0,3 s pra frente ou pra trás, com as pontas no vale de volume, que passe
    ("movida"); se nenhum passa, desfaz o corte ("desfeita": a gagueira fica, mas nenhuma palavra some). Corte longo
    só avisa ("aviso")."""
    a, b = iv[k][1], iv[k + 1][0]
    junto = [list(x) for x in iv[:k]] + [[iv[k][0], iv[k + 1][1]]] + [list(x) for x in iv[k + 2:]]
    if emenda.get("mordida") and not ouvir(junto, palavra_cortada=False):
        return iv, "engano"
    if b - a > CONSERTO_CORTE_MAX_S:
        return iv, "aviso"

    def vale(t: float) -> float:
        return _vale(pf, t - CONSERTO_VALE_S, t + CONSERTO_VALE_S)

    for d in CONSERTO_PASSOS_S:
        a2, b2 = vale(a + d), vale(b + d)
        if a2 <= iv[k][0] + 0.1 or b2 >= iv[k + 1][1] - 0.1 or b2 - a2 < 0.5 * (b - a):
            continue
        novo = [list(x) for x in iv]
        novo[k][1], novo[k + 1][0] = a2, b2
        if ouvir(novo, palavra_cortada=True):
            return novo, "movida"
    return junto, "desfeita"


def emendas_da_fonte(palavras: list[dict], intervalos: list[list[float]], inicio_saida: float = 0.0) -> list[dict]:
    """Uma entrada por emenda entre dois trechos que ficam da mesma fonte: o tempo no vídeo cortado (contando de
    inicio_saida), a última palavra antes e a primeira depois, as palavras que saíram ali (editorial = saiu palavra)
    e as que devem ser ouvidas na janela da retranscrição."""
    fica = [w for w in palavras if not w.get("sai")]
    saida, acum = [], inicio_saida
    pos = []  # (tempo na saída, palavra) de tudo o que fica
    a0 = inicio_saida
    for a, b in intervalos:
        for w in fica:
            meio = (w.get("ini_som", w["ini"]) + w.get("fim_som", w["fim"])) / 2  # pelo som: o Whisper erra o começo
            if a - 1e-6 <= meio < b:
                pos.append((a0 + meio - a, w["palavra"]))
        a0 += b - a
    for k in range(len(intervalos) - 1):
        acum += intervalos[k][1] - intervalos[k][0]
        e, s = intervalos[k][1], intervalos[k + 1][0]
        antes = [w for w in fica if w["ini"] < e - 0.02]
        depois = [w for w in fica if w["fim"] > s + 0.02]
        # as que saíram ali: entre a última que fica antes e a primeira que fica depois (pela ordem, não pelo tempo
        # do Whisper, que erra justamente nesses lugares)
        ka = max((j for j, w in enumerate(palavras) if not w.get("sai") and w["ini"] < e - 0.02), default=-1)
        kb = min((j for j, w in enumerate(palavras) if not w.get("sai") and w["fim"] > s + 0.02 and j > ka),
                 default=len(palavras))
        saiu = [w for w in palavras[ka + 1:kb] if w.get("sai")]
        esperadas = [p for t, p in pos if acum - EMENDA_ANTES_S <= t <= acum + EMENDA_DEPOIS_S - 0.1]
        saida.append({"t": round(acum, 3), "t_fonte": round(e, 3), "antes": antes[-1]["palavra"] if antes else "",
                      "depois": depois[0]["palavra"] if depois else "",
                      "saiu_antes": saiu[0]["palavra"] if saiu else "", "saiu_depois": saiu[-1]["palavra"] if saiu else "",
                      "editorial": bool(saiu), "esperadas": esperadas})
    return saida
