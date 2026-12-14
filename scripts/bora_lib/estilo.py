"""Estilo do canal: ritmo dos cortes, legenda, zoom e música. Vem de um modelo pronto e fica salvo por canal."""
from __future__ import annotations

import dataclasses
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from . import fontes
from .caminhos import ErroBora, pasta_canal

# (pausa mantida, pausa máxima) em segundos
RITMOS: dict[str, tuple[float, float]] = {"enxuto": (0.20, 0.30), "medio": (0.24, 0.40), "respirado": (0.35, 0.60)}

# efeitos por minuto (mínimo, máximo) para cada densidade
POR_MINUTO: dict[str, tuple[int, int]] = {"nenhum": (0, 0), "pouco": (1, 2), "medio": (4, 6), "muito": (6, 8)}
GRUPOS = ("titulos", "tarjas", "palavra", "numeros", "listas", "cartoes", "setas", "tela_cheia", "transicoes", "chamada")

PASTA_PRESETS = Path(__file__).resolve().parent.parent.parent / "modelos" / "estilos"


@dataclass
class EstiloLegenda:
    fonte: str
    tamanho: int
    cor_texto: str
    cor_destaque: str
    borda: Literal["contorno", "caixa"]
    posicao: Literal["baixo", "meio"]
    palavras_por_vez: int
    maiusculas: bool
    ligada: bool = True  # False: sem legenda corrida (só a ênfase das cenas)


@dataclass
class EstiloEfeitos:
    densidade: Literal["nenhum", "pouco", "medio", "muito"]
    familia: list[str]  # grupos de blocos preferidos (ver GRUPOS)
    sons: bool
    cor_fundo: str  # fundo dos efeitos de tela cheia
    fonte_titulo: str | None
    pessoa: str  # nome de quem fala, para os efeitos
    canal: str  # nome do canal para aparecer na tela (o id do canal é Estilo.nome)


@dataclass
class Estilo:
    nome: str
    base: str
    ritmo: Literal["enxuto", "medio", "respirado"]
    formato: Literal["rosto", "tela"]
    legenda: EstiloLegenda
    zoom: Literal["nenhum", "leve", "dinamico"]
    musica: bool
    musica_db: float
    efeitos: EstiloEfeitos
    cenas: dict | None = None  # {"destaque", "segunda", "fundo"}; o que faltar vem da legenda e dos efeitos


# ---------------- fontes da legenda ----------------

FONTES_CONHECIDAS = {  # fontes dos estilos prontos → arquivos no Windows (normal e negrito)
    "bahnschrift": ["bahnschrift.ttf"],
    "segoe ui": ["segoeui.ttf", "segoeuib.ttf"],
    "impact": ["impact.ttf"],
}
EXTENSOES_FONTE = (".ttf", ".otf", ".ttc")


def pastas_de_fontes() -> list[Path]:
    """Fontes do sistema e as instaladas só para o usuário (Windows 10 1809+)."""
    pastas = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
    if os.environ.get("LOCALAPPDATA"):
        pastas.append(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Windows" / "Fonts")
    return [p for p in pastas if p.is_dir()]


def _sem_espaco(texto: str) -> str:
    return re.sub(r"[\s_-]+", "", texto.lower())


def arquivos_da_fonte(nome: str) -> list[Path]:
    """Arquivos da fonte (normal e negrito). Nomes dos estilos prontos vêm da tabela; os outros, pelo nome do arquivo."""
    do_pack = fontes.achar(nome)
    if do_pack:
        return [fontes.PASTA / do_pack[1]["texto"]]
    pastas = pastas_de_fontes()
    achados: list[Path] = []
    for arquivo in FONTES_CONHECIDAS.get(nome.strip().lower(), []):
        achado = next((p / arquivo for p in pastas if (p / arquivo).is_file()), None)
        if achado is not None:
            achados.append(achado)
    if achados:
        return achados
    alvo = _sem_espaco(nome)
    if not alvo:
        return []
    nomes = {alvo, alvo + "b", alvo + "bd", alvo + "bold"}
    for pasta in pastas:
        try:
            itens = sorted(pasta.iterdir())
        except OSError:
            continue
        achados += [f for f in itens if f.suffix.lower() in EXTENSOES_FONTE and _sem_espaco(f.stem) in nomes]
    return achados


def _de_dict(d: dict) -> Estilo:
    campos_ef = {f.name for f in dataclasses.fields(EstiloEfeitos)}
    if "efeitos" in d:
        efeitos = EstiloEfeitos(**{k: v for k, v in d["efeitos"].items() if k in campos_ef})
    else:  # estilo antigo (fase 1): usa os efeitos do modelo pronto em que ele se baseou
        try:
            efeitos = carregar_preset(d.get("base", "bora")).efeitos
        except ErroBora:
            efeitos = carregar_preset("bora").efeitos
    campos = {f.name for f in dataclasses.fields(Estilo)}
    resto = {k: v for k, v in d.items() if k in campos}
    return Estilo(**{**resto, "legenda": EstiloLegenda(**d["legenda"]), "efeitos": efeitos})


def carregar_preset(nome: str) -> Estilo:
    arq = PASTA_PRESETS / f"{nome}.json"
    if not arq.exists():
        validos = ", ".join(sorted(p.stem for p in PASTA_PRESETS.glob("*.json")))
        raise ErroBora(f"Não existe o estilo pronto '{nome}'. Os que existem: {validos}.")
    return _de_dict(json.loads(arq.read_text(encoding="utf-8")))


def carregar(canal: str) -> Estilo:
    arq = pasta_canal(canal) / "estilo.json"
    if not arq.exists():
        raise ErroBora(f"O canal '{canal}' ainda não tem estilo. Crie um com: estilo criar --canal \"{canal}\" --preset bora")
    return _de_dict(json.loads(arq.read_text(encoding="utf-8")))


def _por_minuto(densidade: str) -> str:
    a, b = POR_MINUTO.get(densidade, (0, 0))
    return str(a) if a == b else f"{a} a {b}"


def _texto_legivel(e: Estilo) -> str:
    l = e.legenda
    return (
        f"# Estilo do canal: {e.nome}\n\n"
        f"Baseado no estilo pronto \"{e.base}\".\n\n"
        f"- Ritmo dos cortes: {e.ritmo}\n"
        f"- Formato: {'você falando para a câmera' if e.formato == 'rosto' else 'gravação de tela'}\n"
        f"- Legenda: fonte {l.fonte}, tamanho {l.tamanho}, texto {l.cor_texto}, destaque {l.cor_destaque}\n"
        f"- Legenda: {'contorno' if l.borda == 'contorno' else 'caixa'}, na parte de {l.posicao}, "
        f"{l.palavras_por_vez} palavra(s) por vez, {'MAIÚSCULAS' if l.maiusculas else 'minúsculas normais'}\n"
        f"- Legenda corrida: {'sim' if l.ligada else 'não, só a ênfase das cenas'}\n"
        f"- Cores das cenas: {', '.join((e.cenas or {}).values()) or 'as da legenda'}\n"
        f"- Zoom: {e.zoom}\n"
        f"- Música de fundo: {'sim, a ' + str(e.musica_db) + ' dB' if e.musica else 'não'}\n"
        f"- Efeitos: {e.efeitos.densidade} ({_por_minuto(e.efeitos.densidade)} efeitos por minuto), "
        f"de preferência {', '.join(e.efeitos.familia) or 'sem preferência'}; "
        f"sons {'ligados' if e.efeitos.sons else 'desligados'}; fundo da tela cheia {e.efeitos.cor_fundo}\n"
    )


def salvar(canal: str, e: Estilo) -> Path:
    pasta = pasta_canal(canal)
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / "estilo.json"
    arq.write_text(json.dumps(dataclasses.asdict(e), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (pasta / "estilo-do-canal.md").write_text(_texto_legivel(e), encoding="utf-8")
    return arq


_COR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def problemas_de_cor(e: Estilo) -> list[str]:
    """Cores da legenda fora do formato #RRGGBB (o ASS precisa das 6 casas)."""
    l = e.legenda
    return [f"A cor {nome} ('{cor}') precisa ter o formato #RRGGBB, por exemplo #FFD400."
            for nome, cor in (("do texto", l.cor_texto), ("de destaque", l.cor_destaque)) if not _COR.match(str(cor))]


def problemas_de_efeitos(e: Estilo) -> list[str]:
    ef = e.efeitos
    problemas = []
    if ef.densidade not in POR_MINUTO:
        problemas.append(f"A quantidade de efeitos '{ef.densidade}' não existe. Use: {', '.join(POR_MINUTO)}.")
    fora = [g for g in ef.familia if g not in GRUPOS]
    if fora:
        problemas.append(f"Tipo de efeito que não existe: {', '.join(fora)}. Os que existem: {', '.join(GRUPOS)}.")
    if not _COR.match(str(ef.cor_fundo)):
        problemas.append(f"A cor de fundo dos efeitos ('{ef.cor_fundo}') precisa ter o formato #RRGGBB, por exemplo #111111.")
    return problemas


def aviso_de_fonte(e: Estilo) -> str | None:
    """Aviso se a fonte da legenda não está nas pastas de fontes do Windows (a legenda sairia com outra fonte)."""
    if arquivos_da_fonte(e.legenda.fonte):
        return None
    return (f"Não achei a fonte '{e.legenda.fonte}' nas fontes do Windows, então a legenda sairia com outra fonte. "
            "Confira o nome (como aparece em Configurações > Personalização > Fontes), instale a fonte (clique duas "
            "vezes no arquivo .ttf e em Instalar) ou escolha outra.")


def validar(e: Estilo) -> list[str]:
    """Problemas que a pessoa precisa resolver. Lista vazia = estilo pronto."""
    problemas = problemas_de_cor(e) + problemas_de_efeitos(e)
    l = e.legenda
    try:
        base = carregar_preset(e.base)
    except ErroBora:
        return problemas
    fonte_igual = l.fonte.lower() == base.legenda.fonte.lower()
    cor_igual = l.cor_destaque.lower() == base.legenda.cor_destaque.lower()
    if fonte_igual and cor_igual:
        problemas.append(
            "Seu estilo ainda é igual ao modelo pronto. Troque a fonte e a cor de destaque da legenda "
            "para o seu canal ter cara própria."
        )
    elif fonte_igual:
        problemas.append("Troque a fonte da legenda: ela ainda é a do modelo pronto.")
    elif cor_igual:
        problemas.append("Troque a cor de destaque da legenda: ela ainda é a do modelo pronto.")
    return problemas


def _cmd_criar(args):
    e = carregar_preset(args.preset)
    e = dataclasses.replace(e, nome=args.canal)
    ajustes = {}
    if args.fonte:
        do_pack = fontes.exigir(args.fonte) if args.fonte.strip().isdigit() else (fontes.achar(args.fonte) or [None])[0]
        # a de enfeite fica só nos títulos, e a legenda vai de Poppins
        ajustes["fonte"] = do_pack if do_pack and fontes.pack()[do_pack]["legenda"] else fontes.PADRAO if do_pack else args.fonte
    if args.destaque:
        ajustes["cor_destaque"] = args.destaque.upper()
    if args.cor_texto:
        ajustes["cor_texto"] = args.cor_texto.upper()
    if args.tamanho:
        ajustes["tamanho"] = args.tamanho
    if args.palavras:
        ajustes["palavras_por_vez"] = args.palavras
    e = dataclasses.replace(e, legenda=dataclasses.replace(e.legenda, **ajustes))
    erros_cor = problemas_de_cor(e)
    if erros_cor:  # cor errada nem é salva: a legenda sairia com cor de lixo (R20.11)
        raise ErroBora(" ".join(erros_cor))
    if args.ritmo:
        e = dataclasses.replace(e, ritmo=args.ritmo)
    if args.zoom:
        e = dataclasses.replace(e, zoom=args.zoom)
    if args.formato:
        e = dataclasses.replace(e, formato=args.formato)
    if args.musica:
        e = dataclasses.replace(e, musica=args.musica == "sim")
    if args.legenda:
        e = dataclasses.replace(e, legenda=dataclasses.replace(e.legenda, ligada=args.legenda == "sim"))
    if args.cores_cenas:
        cores = [c.strip() for c in args.cores_cenas.split(",")]
        if len(cores) != 3 or not all(_COR.match(c) for c in cores):
            raise ErroBora("As cores das cenas são três, no formato #RRGGBB e separadas por vírgula: destaque, segunda e fundo. "
                           "Por exemplo: --cores-cenas \"#F23A9A,#FF8A3D,#12060F\".")
        e = dataclasses.replace(e, cenas=dict(zip(("destaque", "segunda", "fundo"), cores)))
    ajustes_ef = {}
    if args.pessoa:
        ajustes_ef["pessoa"] = args.pessoa
    if args.fonte and do_pack:
        ajustes_ef["fonte_titulo"] = do_pack
    if args.nome_canal:
        ajustes_ef["canal"] = args.nome_canal
    if ajustes_ef:
        e = dataclasses.replace(e, efeitos=dataclasses.replace(e.efeitos, **ajustes_ef))
    arq = salvar(args.canal, e)  # salva mesmo com problema; a pessoa corrige depois
    problemas = validar(e)
    avisos = [a for a in (aviso_de_fonte(e),) if a]
    if args.json:
        return {"arquivo": str(arq), "problemas": problemas, "avisos": avisos}
    texto = f"Estilo salvo em {arq}"
    if problemas:
        texto += "\nFalta resolver:\n" + "\n".join(f"- {p}" for p in problemas)
    texto += "".join(f"\nAviso: {a}" for a in avisos)
    return texto


def _cmd_mostrar(args):
    e = carregar(args.canal)
    return dataclasses.asdict(e) if args.json else _texto_legivel(e)


def _cmd_validar(args):
    problemas = validar(carregar(args.canal))
    if args.json:
        return {"problemas": problemas}
    return "Estilo pronto." if not problemas else "Falta resolver:\n" + "\n".join(f"- {p}" for p in problemas)


def registrar(sub) -> None:
    p = sub.add_parser("estilo", help="estilo do canal (legenda, ritmo, zoom, música)")
    s = p.add_subparsers(dest="acao", metavar="<ação>", required=True)
    c = s.add_parser("criar", help="cria o estilo do canal a partir de um modelo pronto")
    c.add_argument("--canal", required=True)
    c.add_argument("--preset", default="bora", help="bora, limpo ou explosivo")
    c.add_argument("--fonte", help="nome ou número da fonte (fontes mostrar), ou uma instalada no Windows")
    c.add_argument("--destaque", help="cor de destaque no formato #RRGGBB")
    c.add_argument("--cor-texto")
    c.add_argument("--tamanho", type=int)
    c.add_argument("--palavras", type=int, help="palavras por vez na legenda")
    c.add_argument("--ritmo", choices=list(RITMOS))
    c.add_argument("--zoom", choices=["nenhum", "leve", "dinamico"])
    c.add_argument("--formato", choices=["rosto", "tela"], help="rosto: você falando para a câmera; tela: gravação de tela")
    c.add_argument("--musica", choices=["sim", "nao"], help="se o vídeo leva música de fundo")
    c.add_argument("--legenda", choices=["sim", "nao"], help="legenda corrida no vídeo (sem ela, só a ênfase das cenas)")
    c.add_argument("--cores-cenas", help="cores das cenas animadas: \"#destaque,#segunda,#fundo\"")
    c.add_argument("--pessoa", help="seu nome, para os efeitos que mostram quem fala")
    c.add_argument("--nome-canal", help="nome do canal como aparece na tela (diferente do identificador --canal)")
    c.set_defaults(funcao=_cmd_criar)
    m = s.add_parser("mostrar", help="mostra o estilo do canal")
    m.add_argument("--canal", required=True)
    m.set_defaults(funcao=_cmd_mostrar)
    v = s.add_parser("validar", help="diz o que falta ajustar no estilo")
    v.add_argument("--canal", required=True)
    v.set_defaults(funcao=_cmd_validar)
