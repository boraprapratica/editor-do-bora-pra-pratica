"""Legenda queimada no vídeo: 1 a 3 palavras por vez, com a palavra que está sendo dita na cor de destaque (arquivo ASS)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

from . import fontes, midia
from .caminhos import ErroBora, pasta_projeto
from .estilo import Estilo, carregar as carregar_estilo, problemas_de_cor
from .projeto import carregar

FIM_FRASE = (".", "?", "!")
EXTENSAO_FINAL_S = 0.25
AUMENTO_GRAVADO = 1.2  # o dono achou a legenda do vídeo gravado pequena (16/12): 20% maior que o tamanho do estilo
MARGEM_LADO = 0.07  # nenhuma letra perto da borda: a linha que não cabe diminui
LETRA = (0.55, 0.45)  # largura média de uma letra em fração do tamanho (maiúsculas, misturadas); medido: Arial 0,54/0,43
SHORT_BAIXO, SHORT_DIREITA = 0.24, 0.14  # vídeo em pé: o YouTube cobre o rodapé (título, canal) e a direita (botões)


def cor_ass(hex_rgb: str) -> str:
    """'#FFD400' -> '&H0000D4FF' (o ASS usa AABBGGRR, com transparência 00 na frente)."""
    h = hex_rgb.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _tem_letra(texto: str) -> bool:
    return any(c.isalnum() for c in texto)


def grupos(palavras: list[dict], por_vez: int, quebra_pausa_s: float = 0.35) -> list[list[dict]]:
    """Junta as palavras de `por_vez` em `por_vez`, sem atravessar pausa maior que `quebra_pausa_s` nem fim de frase (. ? !).

    Sinais de pontuação soltos (sem nenhuma letra) são ignorados.
    """
    saida: list[list[dict]] = []
    atual: list[dict] = []
    for p in palavras:
        if not _tem_letra(p["palavra"]):
            continue
        if atual and p["ini"] - atual[-1]["fim"] > quebra_pausa_s:
            saida.append(atual)
            atual = []
        atual.append(p)
        if len(atual) >= por_vez or p["palavra"].rstrip().endswith(FIM_FRASE):
            saida.append(atual)
            atual = []
    if atual:
        saida.append(atual)
    return saida


def _tempo(s: float) -> str:
    cs = round(max(s, 0) * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _limpar(texto: str, maiusculas: bool) -> str:
    # chaves e barra invertida abririam códigos do ASS: nunca deixa a fala virar comando
    t = re.sub(r"[{}]", "", texto.replace("\\", " "))
    t = " ".join(t.split())
    return t.upper() if maiusculas else t


def com_o_som(palavras: list[dict], voz: Path | None) -> list[dict]:
    """As palavras com o começo no som de verdade: o reconhecimento de fala costuma marcar a palavra antes de ela
    soar, e a legenda aparecia antes da fala (16/12). Mesma conta das cenas (som.volume_da_fala, som.comeco_real)."""
    if voz is None or not Path(voz).exists() or not palavras:
        return palavras
    from . import som
    db, limiar = som.volume_da_fala(Path(voz))
    if not len(db):
        return palavras
    saida = []
    for p in palavras:
        ini = som.comeco_real(p["ini"], db, limiar, min(p["ini"] + 0.6, p["fim"] - 0.05))
        saida.append(dict(p, ini=round(ini, 3)) if ini != p["ini"] else p)
    return saida


def _cabe(texto: str, tam: int, largura: float) -> str:
    """Tag \\fs que diminui a linha que passaria das margens dos lados; vazio se cabe."""
    letra = LETRA[0] if sum(c.isupper() for c in texto) > len(texto) * 0.5 else LETRA[1]
    ocupa = len(texto) * tam * letra
    return "" if ocupa <= largura else f"\\fs{max(20, int(tam * largura / ocupa))}"


def gerar_ass(palavras: list[dict], estilo: Estilo, w: int, h: int, saida: Path, voz: Path | None = None) -> Path:
    """voz: a voz cortada (trabalho/voz.wav); com ela, cada trecho entra com o som da fala, não antes."""
    l = estilo.legenda
    do_pack = fontes.achar(l.fonte)  # a do pack entra no tamanho em que a linha cabe, e com o nome que está dentro do arquivo
    nome_fonte, escala = (do_pack[1]["nome_interno"], min(1.0, do_pack[1]["escala_legenda"])) if do_pack else (l.fonte, 1.0)
    k = min(w, h) / 1080 * AUMENTO_GRAVADO  # o tamanho do estilo vale para 1080 de lado menor
    if l.borda == "contorno":
        borda, contorno, sombra, fundo, cor_borda = 1, round(4 * k), 0, "&H00000000", "&H00000000"
    else:
        # a caixa (BorderStyle 3) é desenhada com a cor do contorno; o Outline vira a folga em volta do texto
        borda, contorno, sombra, fundo, cor_borda = 3, round(10 * k), 0, "&H80000000", "&H80000000"
    em_pe = h > w
    if l.posicao == "baixo":
        alinh, margem_v = 2, round((SHORT_BAIXO if em_pe else 0.12 if estilo.formato == "rosto" else 0.06) * h)
    else:
        alinh, margem_v = 5, 0
    texto, destaque = cor_ass(l.cor_texto), cor_ass(l.cor_destaque)
    margem_lado = round(MARGEM_LADO * w)
    margem_dir = round(SHORT_DIREITA * w) if em_pe else margem_lado
    tam = round(l.tamanho * k * escala)
    largura_util = w - margem_lado - margem_dir - 2 * (contorno if borda == 1 else contorno * 2)
    linhas = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
        "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Padrao,{nome_fonte},{tam},{texto},{texto},{cor_borda},{fundo},{0 if do_pack and not do_pack[1]['negrito'] else -1},0,0,0,100,100,0,0,"
        f"{borda},{contorno},{sombra},{alinh},{margem_lado},{margem_dir},{margem_v},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    todas = com_o_som([p for p in palavras if _tem_letra(p["palavra"])], voz)
    indice = {id(p): i for i, p in enumerate(todas)}  # posição de cada palavra, sem varrer a lista a cada grupo
    for g in grupos(todas, l.palavras_por_vez):
        ultima = g[-1]
        pos = indice[id(ultima)]
        seguinte = todas[pos + 1]["ini"] if pos + 1 < len(todas) else None
        fim_grupo = ultima["fim"] + EXTENSAO_FINAL_S
        if seguinte is not None:
            fim_grupo = min(fim_grupo, seguinte)
        fim_grupo = max(fim_grupo, ultima["fim"])
        proximo_ini = seguinte
        for i, ativa in enumerate(g):
            fim = g[i + 1]["ini"] if i + 1 < len(g) else fim_grupo
            if fim <= ativa["ini"]:
                fim = ativa["ini"] + 0.05
            if proximo_ini is not None and i + 1 == len(g):
                fim = min(fim, max(proximo_ini, ativa["ini"] + 0.01))  # palavras sobrepostas: a fala não passa por cima da próxima
            partes = []
            for j, p in enumerate(g):
                t = _limpar(p["palavra"], l.maiusculas)
                partes.append(f"{{\\c{destaque}&}}{t}{{\\c{texto}&}}" if j == i else t)
            menor = _cabe(" ".join(_limpar(p["palavra"], l.maiusculas) for p in g), tam, largura_util)
            linhas.append(f"Dialogue: 0,{_tempo(ativa['ini'])},{_tempo(fim)},Padrao,,0,0,0,,{'{' + menor + '}' if menor else ''}{' '.join(partes)}")
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return saida


def legendar(p) -> dict:
    import json
    arq = p.caminho("trabalho/palavras-saida.json")
    if not arq.exists():
        raise ErroBora("Ainda não tem o vídeo cortado. Rode antes o comando: cortar --projeto \"<nome>\".")
    if not p.fontes:
        raise ErroBora("Este projeto não tem nenhum vídeo.")
    palavras = json.loads(arq.read_text(encoding="utf-8"))
    est = carregar_estilo(p.canal)
    erros_cor = problemas_de_cor(est)
    if erros_cor:  # R20.11: o estilo.json pode ter sido mexido à mão
        raise ErroBora(" ".join(erros_cor) + f" Corrija no estilo do canal '{p.canal}' (estilo criar) e rode de novo.")
    # a legenda segue por cima das cenas animadas também: sumir no meio do vídeo parece erro (pedido de 15/12)
    palavras = [x for x in palavras if est.legenda.ligada]
    w, h = midia.tamanho_saida(p.fontes[0].info)
    print("Montando a legenda...", file=sys.stderr, flush=True)
    saida = gerar_ass(palavras, est, w, h, p.caminho("trabalho/legenda.ass"), p.caminho("trabalho/voz.wav"))
    p.marcar("legenda")
    n = len(grupos(palavras, est.legenda.palavras_por_vez))
    texto = f"Legenda pronta: {n} trechos de até {est.legenda.palavras_por_vez} palavra(s)."
    if not palavras:
        texto = ("Seu estilo é sem legenda corrida: o vídeo sai sem ela." if not est.legenda.ligada
                 else "Não achei nenhuma palavra no vídeo cortado, então a legenda ficou vazia.")
    return {"arquivo": str(saida), "trechos": n, "texto": texto}


def _cmd_legendar(args):
    r = legendar(carregar(pasta_projeto(args.projeto)))
    return r if args.json else r["texto"]


def registrar(sub) -> None:
    c = sub.add_parser("legendar", help="cria a legenda com a palavra falada em destaque")
    c.add_argument("--projeto", required=True)
    c.set_defaults(funcao=_cmd_legendar)
