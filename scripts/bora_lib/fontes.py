"""O pack de fontes que vem com a skill (pasta fontes/): todas do Google Fonts, livres pra usar em vídeo e com os acentos do português."""
from __future__ import annotations

import dataclasses
import difflib
import functools
import json
import os
import re
from pathlib import Path

from .caminhos import ErroBora

PASTA = Path(__file__).resolve().parent.parent.parent / "fontes"
PADRAO = "Poppins"
GRUPOS = {"impacto": "grossa, de título que grita", "moderna": "limpa, serve pra tudo", "condensada": "estreita, cabe frase comprida",
          "divertida": "gordinha, de jogo, infantil e humor", "manuscrita": "escrita à mão", "elegante": "clássica, de luxo e documentário",
          "tecnologia": "tela, jogo e futuro", "terror-e-epoca": "medo, investigação, faroeste e máquina de escrever"}


def _chave(nome: str) -> str:
    return re.sub(r"[\s_-]+", "", nome.lower())


@functools.cache
def pack() -> dict[str, dict]:
    return json.loads((PASTA / "fontes.json").read_text(encoding="utf-8"))


def achar(nome: str | None) -> tuple[str, dict] | None:
    """(nome certo, dados) da fonte do pack, sem ligar pra maiúscula nem espaço."""
    alvo = _chave(nome or "")
    return next(((k, v) for k, v in pack().items() if alvo in (_chave(k), _chave(v["nome_interno"]))), None)


def exigir(nome: str) -> str:
    """Nome certo da fonte, pelo nome ou pelo número que está no mostruário."""
    num = re.fullmatch(r"\s*(?:n[ºo.]?\s*)?(\d+)\s*", nome.lower())
    achada = next(((k, v) for k, v in pack().items() if v["numero"] == int(num[1])), None) if num else achar(nome)
    if not achada:
        perto = difflib.get_close_matches(nome.title(), list(pack()), 3, .5)
        raise ErroBora(f"Não achei a fonte \"{nome}\" no pack." + (f" Você quis dizer: {', '.join(perto)}?" if perto else "")
                       + " Veja todas com: fontes listar.")
    return achada[0]


def da_cena(c: dict) -> tuple[str, dict]:
    """A fonte dos títulos da cena (cenas antigas não têm: ficam com a Poppins)."""
    return achar(c.get("fonte")) or (PADRAO, pack()[PADRAO])


def da_legenda(c: dict) -> tuple[str, dict]:
    """A da cena, se der pra ler em legenda. Fonte de enfeite fica só no título, e a legenda vai de Poppins."""
    nome, f = da_cena(c)
    return (nome, f) if f["legenda"] else (PADRAO, pack()[PADRAO])


def css_titulo(c: dict) -> str:
    """O @font-face dos títulos. Fonte larga encolhe pra ocupar o mesmo espaço da Poppins, e nada sai da caixa."""
    nome, f = da_cena(c)
    ajuste = "" if nome == PADRAO else (f";size-adjust:{f['escala_titulo'] * 100:.1f}%;ascent-override:{f['subida']}%;"
                                        f"descent-override:{f['descida']}%;line-gap-override:0%")
    return f"/* {nome} */ @font-face{{font-family:\"Titulo\";src:url(\"assets/titulo.ttf\");font-weight:100 900{ajuste}}}"


def usar(canal: str, nome: str) -> str:
    """Troca só a fonte do canal. Fonte de enfeite vale nos títulos, e a legenda vai de Poppins."""
    from . import estilo
    certo = exigir(nome)
    e = estilo.carregar(canal)
    da_leg = certo if pack()[certo]["legenda"] else PADRAO
    estilo.salvar(canal, dataclasses.replace(e, legenda=dataclasses.replace(e.legenda, fonte=da_leg),
                                             efeitos=dataclasses.replace(e.efeitos, fonte_titulo=certo)))
    return f"O canal '{canal}' agora usa {certo} nos títulos e {da_leg} na legenda."


def _cmd_usar(args):
    return usar(args.canal, args.fonte)


def _cmd_mostrar(args):
    imagem = PASTA / "mostruario.jpg"
    if args.abrir and hasattr(os, "startfile"):
        os.startfile(imagem)
    return {"imagem": str(imagem)} if args.json else f"Mostruário com as {len(pack())} fontes, numeradas: {imagem}"


def _cmd_listar(args):
    itens = {k: v for k, v in pack().items() if args.grupo in (None, v["grupo"])}
    if args.json:
        return {k: {"numero": v["numero"], "grupo": v["grupo"], "legenda": v["legenda"], "arquivo": str(PASTA / v["titulo"])} for k, v in itens.items()}
    saida = [f"{len(itens)} fontes (* = enfeite: só nos títulos, a legenda sai em Poppins). Pra ver a cara delas: {PASTA / 'mostruario.jpg'}"]
    for g, o_que in GRUPOS.items():
        nomes = [f"{v['numero']} {k}" + ("" if v["legenda"] else "*") for k, v in itens.items() if v["grupo"] == g]
        if nomes:
            saida.append(f"\n{g} ({o_que}):\n  " + ", ".join(nomes))
    return "\n".join(saida)


def registrar(sub) -> None:
    s = sub.add_parser("fontes", help="as fontes que já vêm com a skill").add_subparsers(dest="acao", metavar="<ação>", required=True)
    a = s.add_parser("mostrar", help="a imagem com a cara de todas as fontes, pra pessoa escolher")
    a.add_argument("--abrir", action="store_true", help="abre a imagem no computador")
    a.set_defaults(funcao=_cmd_mostrar)
    a = s.add_parser("usar", help="troca a fonte do canal")
    a.add_argument("--canal", required=True)
    a.add_argument("--fonte", required=True, help="nome ou número do mostruário")
    a.set_defaults(funcao=_cmd_usar)
    a = s.add_parser("listar", help="mostra as fontes por estilo")
    a.add_argument("--grupo", choices=list(GRUPOS))
    a.set_defaults(funcao=_cmd_listar)
