"""Os visuais prontos (papel, giz, neon, quadrinhos...): cada um muda fundo, cartão, borda, sombra, cores e fonte das cenas de uma vez.
Os da skill ficam em cenas/visuais/; os que a pessoa criou a partir de uma referência, em <pasta bora>/visuais/."""
from __future__ import annotations

import difflib
import json
import os
import re
from collections import Counter
from pathlib import Path

from . import fontes
from .caminhos import ErroBora, bora_home, escrever_texto, rodar, slug

PASTA = Path(__file__).resolve().parent.parent.parent / "cenas" / "visuais"
PADRAO = "classico"
_COR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def prontos() -> dict[str, dict]:
    return json.loads((PASTA / "visuais.json").read_text(encoding="utf-8"))


def meus() -> dict[str, dict]:
    return {a.stem: json.loads(a.read_text(encoding="utf-8")) for a in sorted((bora_home() / "visuais").glob("*.json"))}


def exigir(nome: str) -> tuple[str, dict]:
    """(id, dados) do visual, pelo número do mostruário ou pelo nome. Os da pessoa valem antes dos prontos."""
    todos = {**prontos(), **meus()}
    num = re.fullmatch(r"\s*(?:n[ºo.]?\s*)?(\d+)\s*", nome.lower())
    for k, v in todos.items():
        if (num and v.get("numero") == int(num[1])) or (not num and slug(nome) in (k, slug(v["nome"]))):
            return k, v
    perto = difflib.get_close_matches(slug(nome), list(todos), 2, .4)
    raise ErroBora(f"Não achei o visual \"{nome}\"." + (f" Você quis dizer: {' ou '.join(perto)}?" if perto else "") + " Veja todos com: visual mostrar.")


def claro(cor: str) -> bool:
    r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    return .299 * r + .587 * g + .114 * b > 140


def css(c: dict) -> str:
    """As regras do visual da cena (cena antiga, sem visual, fica como era)."""
    if not c.get("visual"):
        return ""
    k, v = exigir(c["visual"])
    base = v.get("base", k)
    arq = PASTA / f"{base}.css"
    texto = arq.read_text(encoding="utf-8") if arq.exists() else ""
    proprio = bora_home() / "visuais" / f"{k}.css"  # estilo do pack extra: tem o desenho próprio
    if k not in prontos() and proprio.exists():
        texto = proprio.read_text(encoding="utf-8")
        if c["cores"]["fundo"].upper() == v["fundo"].upper():
            return texto
    if c["cores"]["fundo"].upper() != prontos()[base]["fundo"].upper() and base != PADRAO:  # fundo trocado: o papel segue a cor nova
        texto += "\n:root{--papel:radial-gradient(ellipse at 38% 44%,var(--brilho) 0%,var(--meio) 46%,var(--fundo) 100%)}"
    return texto


def cores(k: str, v: dict, trocas: tuple[str | None, str | None, str | None] | None = None) -> tuple[str, str, str]:
    """As três cores do visual, com as que a pessoa quis trocar."""
    d, s, f = (t or v[n] for t, n in zip(trocas or (None,) * 3, ("destaque", "segunda", "fundo")))
    base = prontos()[v.get("base", k)]
    if _COR.match(f) and claro(f) != claro(base["fundo"]):
        raise ErroBora(f"O visual {v['nome']} tem fundo {'claro' if claro(base['fundo']) else 'escuro'}, e o texto sumiria nessa cor. "
                       f"Use um fundo {'claro' if claro(base['fundo']) else 'escuro'}, ou parta de outro visual (visual listar).")
    return d, s, f


def criar(nome: str, base: str, trocas: tuple[str | None, str | None, str | None], fonte: str | None = None, nota: str = "") -> Path:
    k, v = exigir(base)
    raiz = v.get("base", k)
    for cor in trocas:
        if cor and not _COR.match(cor):
            raise ErroBora(f"A cor '{cor}' precisa ter o formato #RRGGBB, por exemplo #E5121D.")
    if slug(nome) in prontos():
        raise ErroBora(f"Já existe um visual pronto chamado '{nome}'. Escolha outro nome.")
    d, s, f = cores(k, v, trocas)
    novo = {"nome": nome, "base": raiz, "pra_que": nota or "criado de uma referência", "destaque": d.upper(), "segunda": s.upper(), "fundo": f.upper(),
            "fonte": fontes.exigir(fonte) if fonte else v["fonte"]}
    arq = bora_home() / "visuais" / f"{slug(nome)}.json"
    arq.parent.mkdir(parents=True, exist_ok=True)
    escrever_texto(arq, json.dumps(novo, ensure_ascii=False, indent=2) + "\n")
    return arq


# ---------------- referência (print ou vídeo de que a pessoa gosta) ----------------

IMAGENS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
OLHA_S = 180.0  # do vídeo, basta o começo


def paleta(rgb: bytes, quantas: int = 6) -> list[tuple[str, float]]:
    """[(cor, parte da tela de 0 a 1)], juntando os tons parecidos. Cor viva conta mesmo quando ocupa pouco."""
    conta: Counter = Counter(zip(rgb[0::3], rgb[1::3], rgb[2::3]))
    total, grupos = max(1, sum(conta.values())), []
    for cor, n in conta.most_common(4000):
        perto = next((g for g in grupos if sum((x - y) ** 2 for x, y in zip(g[0], cor)) < 52 ** 2), None)
        if perto:
            perto[1] += n
        else:
            grupos.append([cor, n])

    def peso(g):
        return g[1] / total * (1 + 5 * (max(g[0]) - min(g[0])) / 255)
    return [("#%02X%02X%02X" % g[0], round(g[1] / total, 3)) for g in sorted(grupos, key=peso, reverse=True)[:quantas] if g[1] / total >= .004]


def referencia(arquivo: Path) -> dict:
    """Uma folha de quadros pra olhar, as cores principais e, se for vídeo, quantos cortes por minuto."""
    arquivo = Path(arquivo)
    if not arquivo.is_file():
        raise ErroBora(f"Não achei o arquivo: {arquivo}")
    pasta = bora_home() / "visuais" / "referencias"
    pasta.mkdir(parents=True, exist_ok=True)
    folha = pasta / f"{slug(arquivo.stem)}.jpg"
    r: dict = {"folha": str(folha), "tipo": "imagem" if arquivo.suffix.lower() in IMAGENS else "video"}
    if r["tipo"] == "imagem":
        rodar(["ffmpeg", "-v", "error", "-y", "-i", arquivo, "-vf", "scale='min(1600,iw)':-2", "-frames:v", "1", "-q:v", "3", folha])
    else:
        d = rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", arquivo]).stdout.strip()
        dur = min(OLHA_S, float(d) if re.fullmatch(r"[\d.]+", d) else OLHA_S)
        rodar(["ffmpeg", "-v", "error", "-y", "-t", f"{dur:.2f}", "-i", arquivo, "-an", "-vf", f"fps={16 / dur:.5f},scale=480:-2,tile=4x4:padding=6", "-frames:v", "1", "-q:v", "3", folha])
        s = rodar(["ffmpeg", "-nostdin", "-hide_banner", "-t", f"{dur:.2f}", "-i", arquivo, "-an", "-vf", "fps=15,scale=320:-2,select='gt(scene,0.12)',showinfo", "-f", "null", "-"])
        r["cortes_por_minuto"] = round(len(re.findall(r"pts_time:", s.stderr)) / dur * 60, 1)
        r["segundos_olhados"] = round(dur, 1)
    cru = pasta / "cores.raw"
    rodar(["ffmpeg", "-v", "error", "-y", "-i", folha, "-vf", "scale=200:-2:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", cru])
    r["cores"] = paleta(bytes(v & 0xF8 for v in cru.read_bytes()))
    cru.unlink()
    return r


def _cmd_referencia(args):
    r = referencia(Path(args.arquivo))
    if args.json:
        return r
    txt = f"Olhe a imagem: {r['folha']}\nCores: " + ", ".join(f"{c} ({p * 100:.0f}%)" for c, p in r["cores"])
    if "cortes_por_minuto" in r:
        txt += f"\nMudanças de imagem: {r['cortes_por_minuto']} por minuto (nos primeiros {r['segundos_olhados']:.0f} s)"
    return txt


def instalar(origem: Path) -> list[str]:
    """Instala um pack de estilos (pasta ou .zip com um .json e um .css por estilo). Devolve os nomes."""
    import shutil
    import tempfile
    import zipfile
    origem = Path(origem)
    with tempfile.TemporaryDirectory() as tmp:
        if origem.suffix.lower() == ".zip":
            with zipfile.ZipFile(origem) as z:
                for n in z.namelist():
                    if n.endswith((".json", ".css", ".jpg")) and ".." not in n and not n.startswith("/"):
                        (Path(tmp) / Path(n).name).write_bytes(z.read(n))
            origem = Path(tmp)
        if not origem.is_dir():
            raise ErroBora(f"Não achei o pack: {origem}")
        nomes, destino = [], bora_home() / "visuais"
        destino.mkdir(parents=True, exist_ok=True)
        for j in sorted(origem.glob("*.json")):
            v = json.loads(j.read_text(encoding="utf-8"))
            if not {"nome", "base", "destaque", "segunda", "fundo", "fonte"} <= set(v) or v["base"] not in prontos() or not fontes.achar(v["fonte"]):
                continue
            if j.stem in prontos():
                continue
            shutil.copyfile(j, destino / j.name)
            if (origem / f"{j.stem}.css").exists():
                shutil.copyfile(origem / f"{j.stem}.css", destino / f"{j.stem}.css")
            nomes.append(v["nome"])
        if (origem / "mostruario-extra.jpg").exists():
            shutil.copyfile(origem / "mostruario-extra.jpg", destino / "mostruario-extra.jpg")
    if not nomes:
        raise ErroBora("Esse arquivo não tem nenhum estilo que eu reconheça.")
    return nomes


def _cmd_instalar(args):
    nomes = instalar(Path(args.arquivo))
    return f"Instalei {len(nomes)} estilos: {', '.join(nomes)}. Eles aparecem no 'visual listar'."


# ---------------- comandos ----------------

def _cmd_mostrar(args):
    imagem, anim, filmes = PASTA / "mostruario.jpg", PASTA / "mostruario-animacao.jpg", PASTA / "mostruario-filmes.jpg"
    if anim.exists():
        if args.json:
            return {"imagem": str(imagem), "animacao": str(anim), **({"filmes": str(filmes)} if filmes.exists() else {})}
        if args.abrir and hasattr(os, "startfile"):
            os.startfile(imagem); os.startfile(anim)
        return (f"Mostruário com os visuais de cor (1 a 12): {imagem}\nOs estilos de animação (13 a 26): {anim}"
                + (f"\nE os estilos de filme, só com a voz (27 a 55): {filmes}" if filmes.exists() else "")
                + (f"\nE os do pack extra: {bora_home() / 'visuais' / 'mostruario-extra.jpg'}" if (bora_home() / "visuais" / "mostruario-extra.jpg").exists() else ""))
    extra = bora_home() / "visuais" / "mostruario-extra.jpg"
    if extra.exists() and not args.json:
        if args.abrir and hasattr(os, "startfile"):
            os.startfile(extra)
        return f"Mostruário com os {len(prontos())} visuais, numerados: {imagem}\nE os do pack extra: {extra}"
    if args.abrir and hasattr(os, "startfile"):
        os.startfile(imagem)
    return {"imagem": str(imagem)} if args.json else f"Mostruário com os {len(prontos())} visuais, numerados: {imagem}"


def _cmd_listar(args):
    if args.json:
        return {**prontos(), **meus()}
    linhas = [f"{v['numero']:>2} {v['nome']}: {v['pra_que']} (fonte {v['fonte']})" for v in prontos().values()]
    return "\n".join(linhas + [f"{v['numero']:>2} {v['nome']}: {v['pra_que']} (do pack extra)" if v.get("numero") else f" * {v['nome']}: {v['pra_que']} (a partir de {v['base']})"
                                for v in meus().values()])


def _cmd_criar(args):
    arq = criar(args.nome, args.base, (args.destaque, args.segunda, args.fundo), args.fonte, args.nota or "")
    return f"Visual '{args.nome}' salvo em {arq}. Use com: --visual \"{args.nome}\"."


def _cmd_usar(args):
    from . import estilo
    import dataclasses
    k, v = exigir(args.visual)
    e = estilo.carregar(args.canal)
    antes = e.cenas or {}
    trocas = (antes.get("destaque") or e.legenda.cor_destaque, None, None) if args.manter_cor else None
    d, s, f = cores(k, v, trocas)
    fonte = v["fonte"]
    leg = fonte if fontes.pack()[fonte]["legenda"] else fontes.PADRAO
    estilo.salvar(args.canal, dataclasses.replace(
        e, cenas={"visual": k, "destaque": d, "segunda": s, "fundo": f}, legenda=dataclasses.replace(e.legenda, fonte=leg, cor_destaque=d),
        efeitos=dataclasses.replace(e.efeitos, fonte_titulo=fonte, cor_fundo=f)))
    return f"O canal '{args.canal}' agora usa o visual {v['nome']}, com a fonte {fonte}."


def registrar(sub) -> None:
    s = sub.add_parser("visual", help="os visuais prontos das cenas (papel, giz, neon, quadrinhos...)").add_subparsers(dest="acao", metavar="<ação>", required=True)
    a = s.add_parser("mostrar", help="a imagem com todos os visuais, pra pessoa escolher")
    a.add_argument("--abrir", action="store_true", help="abre a imagem no computador")
    a.set_defaults(funcao=_cmd_mostrar)
    s.add_parser("listar", help="os visuais e pra que cada um serve").set_defaults(funcao=_cmd_listar)
    a = s.add_parser("usar", help="troca o visual do canal (cores, fonte e cenas)")
    a.add_argument("--canal", required=True)
    a.add_argument("--visual", required=True, help="número ou nome")
    a.add_argument("--manter-cor", action="store_true", help="fica com a cor de destaque que o canal já tem")
    a.set_defaults(funcao=_cmd_usar)
    a = s.add_parser("criar", help="cria um visual da pessoa, a partir de um pronto, com as cores e a fonte de uma referência")
    a.add_argument("--nome", required=True)
    a.add_argument("--base", required=True, help="o visual pronto mais parecido (número ou nome)")
    for k in ("destaque", "segunda", "fundo"):
        a.add_argument(f"--{k}", help=f"cor ({k}) no formato #RRGGBB")
    a.add_argument("--fonte", help="nome ou número da fonte")
    a.add_argument("--nota", help="de onde veio a ideia")
    a.set_defaults(funcao=_cmd_criar)
    a = s.add_parser("instalar", help="instala um pack de estilos extras (.zip)")
    a.add_argument("--arquivo", required=True)
    a.set_defaults(funcao=_cmd_instalar)
    a = s.add_parser("referencia", help="lê um print ou vídeo de que a pessoa gosta: quadros, cores e ritmo")
    a.add_argument("--arquivo", required=True)
    a.set_defaults(funcao=_cmd_referencia)
