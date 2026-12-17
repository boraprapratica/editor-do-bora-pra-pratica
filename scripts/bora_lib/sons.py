"""Sons das cenas: os feitos por conta (impacto, pop, moeda, tique), os da biblioteca, a passada anti-forçado e a faixa.

Cada som tem um golpe (o ataque: onde o volume passa da metade do pico). O tempo pedido no sons.json é o do golpe, e
a faixa adianta o arquivo por esse tanto, pra a pancada cair no quadro certo e não atrasada."""
from __future__ import annotations

import json
import re
import wave
from pathlib import Path

SR = 48000
TIPOS = ("impacto", "pop", "moeda", "tique")
REFERENCIA_LUFS = -14.0  # os volumes abaixo são pra uma voz neste volume

# família: (tipos, pico em dBFS com vol 1, segundos que o som pode durar depois do golpe).
# Curto e seco mais alto no pico, longo mais baixo: assim todos soam parecidos e ficam por baixo da voz (que pica perto
# de -2 dBFS). O impacto é grave e o grave soa mais baixo no mesmo pico, por isso ele fica mais alto.
FAMILIAS = {
    "pop": (("pop", "estouro"), -16.0, .8),
    "clique": (("tique", "clique", "camera"), -22.0, .8),
    "tecla": (("digitacao",), -24.0, .8),
    "carimbo": (("carimbo",), -17.0, .8),
    "impacto": (("impacto", "batida"), -10.0, 1.5),
    "whoosh": (("whoosh", "rewind", "glitch"), -21.0, 1.2),
    "brilho": (("acerto", "notificacao"), -19.0, 1.5),
    "moeda": (("moeda", "dinheiro"), -20.0, 1.5),
    "aviso": (("erro",), -21.0, .8),
    "longo": (("suspense", "aplausos", "risada", "trovao", "porta", "coracao", "papel"), -23.0, 2.5),
}
ANTES_DO_GOLPE = 1.5  # o que o som pode ter antes do golpe (o "vuuu" do whoosh, a subida do suspense)

# passada anti-forçado (tempos em segundos; os quadros são a 30 por segundo)
COLADO_S = 7 / 30  # dois sons da mesma família mais perto que isso: o segundo sai
WHOOSH_S = 1.0  # dois whoosh em menos de 1 s: o segundo sai
DEPOIS_SAIDA_S = 14 / 30  # nada de whoosh logo depois de um som de saída
LISTA_S = .7  # o mesmo som repetido com menos disso entre um e outro é uma lista: fica só o primeiro e o último
LISTA_MIN = 3
TRECHO_S = 2.5  # sem efeito por esse tempo, começa outro trecho (outro timbre de pop, outro brilho)
TIMBRES_POP = 6
REPETE_MIN, REPETE_FRACAO, REPETE_DB = 8, .3, -5.0  # som que se repete demais no vídeo desce 5 dB


def base(tipo: str) -> str:
    return re.sub(r"\d+$", "", tipo)


def familia(tipo: str) -> str:
    b = base(tipo)
    return next((f for f, (tipos, _, _) in FAMILIAS.items() if b in tipos), "longo")


def sintetizar(tipo: str, variacao: int = 0):
    import numpy as np
    if tipo == "impacto":
        t = np.arange(int(.45 * SR)) / SR
        chiado = np.random.default_rng(1).normal(size=t.size)
        return .42 * np.sin(2 * np.pi * (45 * t + 4.5 * (1 - np.exp(-t / .06)))) * np.exp(-t / .12) + .1 * chiado * np.exp(-t / .008)
    if tipo == "pop":
        # um timbre por trecho (bolha, vidro, abafado, oco, grave, bloop): dentro da cena é sempre o mesmo
        f, sobe, queda, harm = ((480, 2.0, .030, 0), (820, 1.0, .018, .35), (300, 2.5, .040, 0), (620, .5, .014, .5),
                                (220, 4.0, .050, 0), (900, -.8, .035, .2))[variacao % TIMBRES_POP]
        t = np.arange(int(.14 * SR)) / SR
        fase = 2 * np.pi * (f * t + sobe * f * t * t)
        return .16 * (np.sin(fase) + harm * np.sin(2.5 * fase)) * np.exp(-t / queda)
    if tipo == "moeda":
        t = np.arange(int(.35 * SR)) / SR
        return .07 * (np.sin(2 * np.pi * 1975 * t) + .6 * np.sin(2 * np.pi * 2637 * t) * (t > .05)) * np.exp(-t / .08)
    if tipo == "tique":
        t = np.arange(int(.02 * SR)) / SR
        return .06 * np.sin(2 * np.pi * 2600 * t) * np.exp(-t / .004)
    raise ValueError(f"som desconhecido: {tipo}")


def ataque(x) -> float:
    """Segundos do começo do som até o golpe: a primeira janela de 5 ms com mais da metade do volume mais alto."""
    import numpy as np
    j = int(.005 * SR)
    n = len(x) // j
    if not n:
        return 0.0
    env = np.sqrt((np.asarray(x[:n * j], float).reshape(n, j) ** 2).mean(1))
    return float(np.argmax(env >= .5 * env.max())) * j / SR if env.max() > 0 else 0.0


def _ler_arquivo(arq: Path):
    import subprocess
    import numpy as np
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(arq), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True)
    return np.frombuffer(r.stdout, np.float32).astype(float)


def ataque_do_arquivo(arq: Path, x=None) -> float:
    """O golpe de um arquivo do banco, guardado em ataques.json na pasta dos efeitos (medido uma vez só)."""
    arq = Path(arq)
    cache = arq.parent / "ataques.json"
    try:
        dados = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    except (OSError, ValueError):
        dados = {}
    marca = f"{arq.stat().st_size}:{int(arq.stat().st_mtime)}"
    if dados.get(arq.name, {}).get("marca") == marca:
        return float(dados[arq.name]["ataque"])
    a = round(ataque(_ler_arquivo(arq) if x is None else x), 3)
    dados[arq.name] = {"marca": marca, "ataque": a}
    try:
        cache.write_text(json.dumps(dados, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    except OSError:
        pass  # sem poder gravar, mede de novo da próxima vez
    return a


def de_arquivo(tipo: str):
    """(som, golpe em s) de um efeito da biblioteca (risada, porta...): até 1,5 s antes do golpe e o que a família
    deixa depois, com o fim suave."""
    import numpy as np
    from .biblioteca import arquivo_do_efeito
    arq = arquivo_do_efeito(tipo)
    x = _ler_arquivo(arq)
    a = ataque_do_arquivo(arq, x)
    ini = max(0, int((a - ANTES_DO_GOLPE) * SR))
    fim = min(len(x), int((a + FAMILIAS[familia(tipo)][2]) * SR))
    s = x[ini:fim].copy()
    if fim < len(x):
        k = min(len(s), int(.3 * SR))
        s[len(s) - k:] *= np.linspace(1, 0, k)
    return s, a - ini / SR


def som_do_tipo(tipo: str, variacao: int = 0):
    """(som no pico da família, golpe em s)."""
    import numpy as np
    if tipo in TIPOS:
        s = sintetizar(tipo, variacao)
        golpe = ataque(s)
    else:
        s, golpe = de_arquivo(tipo)
    pico = np.max(np.abs(s)) if s.size else 0
    alvo = 10 ** (FAMILIAS[familia(tipo)][1] / 20)
    return (s * (alvo / pico) if pico > 0 else s), golpe


def afinar(eventos: list[dict]) -> tuple[list[dict], dict]:
    """A passada anti-forçado, antes de mixar. Devolve (os sons que ficam, o resumo do que tirou).

    Lista repetida (o mesmo som a cada menos de 0,7 s) fica só com o primeiro e o último; dois sons da mesma família a
    menos de 7 quadros, sai o segundo; dois whoosh a menos de 1 s, sai o segundo; nada de whoosh nos 14 quadros depois
    de um som de saída ({"saida": true}); no máximo um brilho por trecho; o pop troca de timbre entre trechos e fica o
    mesmo dentro de um; o som que se repete demais no vídeo desce 5 dB."""
    ss = sorted((dict(e) for e in eventos), key=lambda e: float(e["t"]))
    tirados: dict[str, int] = {}

    def tira(motivo: str) -> None:
        tirados[motivo] = tirados.get(motivo, 0) + 1

    # listas: corridas do mesmo som com pouco espaço entre um e outro
    fora = set()
    i = 0
    while i < len(ss):
        j = i
        while j + 1 < len(ss) and base(ss[j + 1]["tipo"]) == base(ss[i]["tipo"]) and float(ss[j + 1]["t"]) - float(ss[j]["t"]) <= LISTA_S \
                and ss[j + 1].get("cena") == ss[i].get("cena"):
            j += 1
        if j - i + 1 >= LISTA_MIN:
            fora.update(range(i + 1, j))
        i = j + 1
    for _ in fora:
        tira("lista")
    ss = [e for k, e in enumerate(ss) if k not in fora]
    # trechos: a cena (se veio) e, dentro dela, pausas sem efeito
    trecho, anterior = -1, None
    for e in ss:
        if anterior is None or e.get("cena") != anterior.get("cena") or float(e["t"]) - float(anterior["t"]) >= TRECHO_S:
            trecho += 1
        e["_trecho"] = trecho
        anterior = e
    ficam: list[dict] = []
    ultimo: dict[str, float] = {}
    saida = None
    brilhos = set()
    for e in ss:
        t, fam = float(e["t"]), familia(e["tipo"])
        if fam in ultimo and t - ultimo[fam] < COLADO_S:
            tira("colado")
            continue
        if fam == "whoosh" and "whoosh" in ultimo and t - ultimo["whoosh"] < WHOOSH_S:
            tira("whoosh")
            continue
        if fam == "whoosh" and saida is not None and 0 <= t - saida < DEPOIS_SAIDA_S:
            tira("saida")
            continue
        if fam == "brilho":
            if e["_trecho"] in brilhos:
                tira("brilho")
                continue
            brilhos.add(e["_trecho"])
        ultimo[fam] = t
        if e.get("saida"):
            saida = t
        if e["tipo"] == "pop":
            e["timbre"] = e["_trecho"] % TIMBRES_POP
        ficam.append(e)
    contagem: dict[str, int] = {}
    for e in ficam:
        contagem[base(e["tipo"])] = contagem.get(base(e["tipo"]), 0) + 1
    baixos = {b: n for b, n in contagem.items() if n >= REPETE_MIN and n / len(ficam) > REPETE_FRACAO}
    for e in ficam:
        del e["_trecho"]
        if base(e["tipo"]) in baixos:
            e["vol"] = round(float(e.get("vol", 1)) * 10 ** (REPETE_DB / 20), 4)
    return ficam, {"antes": len(eventos), "depois": len(ficam), "tirados": tirados, "mais_baixos": baixos}


MOTIVOS = {"lista": "em sequência repetida (ficou o primeiro e o último)", "colado": "colados num do mesmo tipo",
           "whoosh": "whoosh a menos de 1 s de outro", "saida": "whoosh logo depois de uma saída",
           "brilho": "brilho a mais no mesmo trecho"}


def texto_afinar(resumo: dict) -> str:
    """O resumo da passada anti-forçado em uma frase, vazio se não mudou nada."""
    partes = []
    if resumo["antes"] != resumo["depois"]:
        detalhe = ", ".join(f"{n} {MOTIVOS.get(m, m)}" for m, n in sorted(resumo["tirados"].items(), key=lambda x: -x[1]))
        partes.append(f"tirei {resumo['antes'] - resumo['depois']} de {resumo['antes']} efeitos ({detalhe})")
    for b, n in resumo["mais_baixos"].items():
        partes.append(f"o '{b}' aparece {n} vezes e ficou {abs(REPETE_DB):.0f} dB mais baixo")
    return ("Efeitos sonoros: " + "; ".join(partes) + ".") if partes else ""


def faixa(eventos: list[dict], amostras: int, saida: Path, ganho_db: float = 0.0) -> Path:
    """WAV mono com cada som no seu tempo, o golpe caindo em "t": eventos [{"tipo", "t", "vol"}]."""
    import numpy as np
    x = np.zeros(amostras)
    prontos: dict = {}
    for e in sorted(eventos, key=lambda e: e["t"]):
        chave = (e["tipo"], int(e.get("timbre", 0)))
        if chave not in prontos:
            prontos[chave] = som_do_tipo(*chave)
        s, golpe = prontos[chave]
        p = round((float(e["t"]) - golpe) * SR)
        s = s * float(e.get("vol", 1))
        if p < 0:
            s, p = s[-p:], 0
        if p >= amostras:
            continue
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
