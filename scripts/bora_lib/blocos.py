"""Catálogo dos blocos de efeito (HyperFrames adaptados): a ficha de cada um, lida de blocos/catalogo.json.

Cada bloco mora em blocos/<nome>/<nome>.html e segue o mesmo contrato (subcomposição elástica, texto por
variável, cor e fonte do estilo). O contrato está em testes/test_blocos.py.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from .caminhos import ErroBora

PASTA_BLOCOS = Path(__file__).resolve().parent.parent.parent / "blocos"


@dataclass
class Campo:
    id: str
    rotulo: str
    max_letras: int
    obrigatorio: bool


@dataclass
class Ficha:
    nome: str
    grupo: str  # um de estilo.GRUPOS
    tipo: Literal["sobre", "tela_cheia", "apontador", "transicao"]
    lugar: Literal["titulo", "tarja", "canto", "tela", "ponto"]
    campos: list[Campo]
    itens_max: int
    dur_padrao: float
    dur_min: float
    dur_max: float
    batida_s: float  # instante da animação em que o principal acontece (o título bate, o número para)
    som: str | None
    tira_legenda: bool
    quando: str  # quando usar, em uma linha, pro Claude escolher
    arquivo: str  # relativo a PASTA_BLOCOS
    exemplo: dict = field(default_factory=dict)  # variáveis de exemplo (teste de render de verdade)


def _ficha(d: dict) -> Ficha:
    nomes = {f.name for f in dataclasses.fields(Ficha)}
    sobrando = set(d) - nomes
    if sobrando:
        raise TypeError(f"chave desconhecida {sorted(sobrando)}")
    d = dict(d)
    d["campos"] = [Campo(**c) for c in d.get("campos", [])]
    return Ficha(**d)


def carregar_catalogo() -> dict[str, Ficha]:
    caminho = PASTA_BLOCOS / "catalogo.json"
    try:
        itens = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ErroBora(f"Não consegui ler o catálogo de efeitos ({caminho}): {e}") from None
    fichas: dict[str, Ficha] = {}
    for i, item in enumerate(itens, 1):
        try:
            ficha = _ficha(item)
        except TypeError as e:
            nome = item.get("nome", f"item {i}") if isinstance(item, dict) else f"item {i}"
            raise ErroBora(f"O catálogo de efeitos tem uma ficha com problema ({nome}): {e}") from None
        if ficha.nome in fichas:
            raise ErroBora(f"O catálogo de efeitos tem o bloco '{ficha.nome}' duas vezes.")
        fichas[ficha.nome] = ficha
    return fichas


def _campo_legivel(c: Campo) -> str:
    return f"{c.id} (até {c.max_letras} letras{', obrigatório' if c.obrigatorio else ''})"


def listar_para_claude() -> str:
    """Uma linha por bloco: nome, grupo, campos com o limite de letras e quando usar."""
    linhas = []
    for nome, f in sorted(carregar_catalogo().items()):
        campos = ", ".join(_campo_legivel(c) for c in f.campos) or "sem texto"
        if f.itens_max:
            campos += f"; até {f.itens_max} itens"
        linhas.append(f"{nome} | {f.grupo} | {campos} | quando: {f.quando}")
    return "\n".join(linhas) + "\n"
