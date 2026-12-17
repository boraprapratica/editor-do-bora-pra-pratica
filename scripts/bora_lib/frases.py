"""Legenda de frase inteira das cenas: o texto é escrito (ou corrigido) pelo Claude em legenda.txt, uma legenda por linha,
e aqui cada linha ganha o tempo da fala."""
from __future__ import annotations

import difflib
import re
import unicodedata
from pathlib import Path

from .caminhos import ErroBora, escrever_texto

LETRAS_LINHA = {True: 26, False: 42}  # em pé, deitada: a legenda é sempre UMA linha, curta e grande (16/12)
LEITURA_MAX = 26.0  # letras por segundo: acima disso não dá tempo de ler
MINIMO_S = .8
ASTERISCO = "\ue000"  # \\* no legenda.txt é um asterisco de verdade na tela
SOLTAS = {"a", "o", "e", "é", "de", "do", "da", "em", "no", "na", "um", "uma", "os", "as", "que", "se", "pra", "para", "com", "por", "mas", "eu", "ele", "ela"}
CABECALHO = ("# Uma legenda por linha, com a frase inteira e bem escrita. O tempo entra sozinho.\n"
             "# Sempre uma linha só na tela: frase comprida vira duas legendas, cortada num lugar que faça sentido.\n"
             "# *palavra* sai na cor do canal. Pra aparecer um asterisco na tela, escreva \\*\n")


def _norma(p: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", p.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s)


def limpa(linha: str) -> str:
    return " ".join(linha.replace("\\*", ASTERISCO).replace("*", "").replace(ASTERISCO, "*").split())


def rascunho(palavras: list[dict], em_pe: bool) -> list[str]:
    """Primeira versão, só com a pontuação e as pausas da transcrição. O Claude reescreve depois."""
    maximo = LETRAS_LINHA[em_pe]
    frases, atual = [], []
    for i, w in enumerate(palavras):
        atual.append(w["p"])
        prox = palavras[i + 1] if i + 1 < len(palavras) else None
        if prox is None or w["p"].rstrip()[-1:] in ".?!" or prox["t"] - w["f"] > .6:
            frases.append(atual)
            atual = []
    saida = []
    for f in frases:
        while len(" ".join(f)) > maximo:
            cabe = [k for k in range(1, len(f)) if len(" ".join(f[:k])) <= maximo]
            k = max(cabe or [1], key=lambda k: len(" ".join(f[:k])) + (30 if f[k - 1][-1] in ",;:" else 0) - (25 if _norma(f[k - 1]) in SOLTAS else 0))
            saida.append(" ".join(f[:k]))
            f = f[k:]
        if f:
            saida.append(" ".join(f))
    return saida


def ler(arq: Path) -> list[str]:
    return [l.strip() for l in arq.read_text(encoding="utf-8-sig").splitlines() if l.strip() and not l.lstrip().startswith("#")]


def tempos(linhas: list[str], palavras: list[dict], dur: float) -> list[tuple[float, float]]:
    """(início, fim) de cada legenda, achando as palavras dela na fala. Aguenta correção de palavra, número e pontuação."""
    ficha, dono = [], []
    for i, l in enumerate(linhas):
        for p in limpa(l).split():
            if _norma(p):
                ficha.append(_norma(p))
                dono.append(i)
    fala = [w for w in palavras if _norma(w["p"])]
    achadas: list[list[int]] = [[] for _ in linhas]
    for tipo, a0, a1, b0, b1 in difflib.SequenceMatcher(None, ficha, [_norma(w["p"]) for w in fala], autojunk=False).get_opcodes():
        for a in range(a0, a1):
            if b1 > b0:
                achadas[dono[a]].append(b0 + (a - a0 if tipo == "equal" else (a - a0) * (b1 - b0) // (a1 - a0)))
    for i, l in enumerate(linhas):
        if not achadas[i]:
            raise ErroBora(f"Não achei na fala a legenda da linha {i + 1}: \"{limpa(l)}\". Ela precisa seguir o que foi dito.")
    inicios = [max(0.0, fala[min(a)]["t"] - .04) for a in achadas]
    for i in range(1, len(inicios)):
        if inicios[i] <= inicios[i - 1]:
            raise ErroBora(f"As legendas das linhas {i} e {i + 1} estão fora da ordem da fala.")
    saida = []
    for i, a in enumerate(achadas):
        prox = inicios[i + 1] if i + 1 < len(inicios) else dur
        fim = fala[max(a)]["f"] + .7
        saida.append((inicios[i], prox if prox - fim < .5 else fim))  # pausa curta: fica até a próxima, sem piscar
    return saida


def avisos(linhas: list[str], ts: list[tuple[float, float]], palavras: list[dict], em_pe: bool) -> list[str]:
    out, maximo = [], LETRAS_LINHA[em_pe]
    for n, (l, (a, b)) in enumerate(zip(linhas, ts), 1):
        t = limpa(l)
        if len(t) > maximo:
            out.append(f"linha {n}: comprida demais ({len(t)} letras, cabem {maximo}). Divida em duas legendas.")
        # só manda juntar quando a linha junta ainda cabe: senão os avisos "junte" e "comprida demais" brigam sem fim
        vizinhas = [limpa(linhas[k]) for k in (n - 2, n) if 0 <= k < len(linhas)]
        da_pra_juntar = any(len(t) + 1 + len(v) <= maximo for v in vizinhas)
        if b - a < (.45 if t[-1] in "?!" else MINIMO_S):
            if da_pra_juntar:
                out.append(f"linha {n}: fica só {b - a:.1f} s na tela. Junte com a vizinha.")
        elif len(t) / (b - a) > LEITURA_MAX:
            out.append(f"linha {n}: rápida demais pra ler ({len(t) / (b - a):.0f} letras por segundo). "
                       + ("Encurte ou junte com a vizinha." if da_pra_juntar else "Encurte (tire uma palavra que não faz falta)."))
        if _norma(t.split()[-1]) in SOLTAS and t[-1] not in ".?!":
            out.append(f"linha {n}: termina em \"{t.split()[-1]}\". Quebre num lugar em que a frase faça sentido.")
    for w in palavras:
        if not any(a - .3 <= w["t"] < b + .05 for a, b in ts):
            out.append(f"sem legenda em {w['t']:.1f} s (\"{w['p']}\").")
            break
    return out


def escrever_rascunho(arq: Path, palavras: list[dict], em_pe: bool) -> list[str]:
    linhas = rascunho(palavras, em_pe)
    escrever_texto(arq, CABECALHO + "\n".join(linhas) + "\n")
    return linhas


PULINHO = "\\fscx86\\fscy86\\t(0,90,\\fscx104\\fscy104)\\t(90,160,\\fscx100\\fscy100)"  # a linha entra crescendo, em 0,16 s


MARGEM_LADO = 0.09  # sobra dos lados da legenda (fração da largura): nenhuma letra encosta na borda (16/12)


def _cabe(texto: str, tam: int, w: int, em_pe: bool, fonte: dict) -> str:
    """Tag \\fs que diminui a linha que passaria da margem dos lados; vazio se cabe. A largura de cada letra vem da
    escala da fonte (escala_legenda: no tamanho base, uma linha cheia de LETRAS_REF letras ocupa 90% da tela)."""
    ref_letras, ref_tam = (34, 98) if em_pe else (54, 92)
    por_letra = (w * 0.9) / (ref_letras * ref_tam * fonte["escala_legenda"])  # largura de uma letra por ponto de tamanho
    maiusculas = sum(ch.isupper() for ch in texto) > len(texto) * 0.5
    largura = len(texto) * tam * por_letra * (1.12 if maiusculas else 1.0) * 1.04 + 2 * 9  # pulinho e contorno
    limite = w * (1 - 2 * MARGEM_LADO)
    return "" if largura <= limite else f"\\fs{max(20, int(tam * limite / largura))}"


def ass(linhas: list[str], ts: list[tuple[float, float]], w: int, h: int, cor: str, saida: Path, fonte: dict) -> Path:
    """Branca, embaixo, com contorno preto grosso e uma sombra suave (sem faixa atrás); cada linha entra com um
    pulinho, como as legendas automáticas. A pessoa achou a de só contorno simples demais (16/12)."""
    from .legenda import _limpar, _tempo
    em_pe = h > w
    tam = round((125 if em_pe else 118) * min(1.15, fonte["escala_legenda"]))  # cada fonte no tamanho em que a linha cabe
    pos = f"\\an5\\pos({w // 2},{round(h * .78)})" if em_pe else f"\\an2\\pos({w // 2},{h - 34})"
    out = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
           "[V4+ Styles]", "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, Encoding",
           f"Style: Fala,{fonte['nome_interno']},{tam},&H00FFFFFF,&H00080808,&H60000000,{-1 if fonte['negrito'] else 0},1,9,5,2,1",
           "", "[Events]", "Format: Layer, Start, End, Style, Text"]
    for l, (a, b) in zip(linhas, ts):
        partes = _limpar(l.replace("\\*", ASTERISCO), False)
        pinta = [0]

        def troca(_: re.Match) -> str:
            pinta[0] ^= 1
            return f"{{\\c{cor}&}}" if pinta[0] else "{\\c&H00FFFFFF&}"
        out.append(f"Dialogue: 1,{_tempo(a)},{_tempo(b)},Fala,{{{pos}{PULINHO}{_cabe(limpa(l), tam, w, em_pe, fonte)}}}{re.sub(r'[*]', troca, partes).replace(ASTERISCO, '*')}")
    escrever_texto(saida, "\n".join(out) + "\n")
    return saida
