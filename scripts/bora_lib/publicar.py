"""Descrição pronta pra colar no YouTube: o texto, os capítulos (conferidos nas regras do YouTube) e os créditos."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .caminhos import ErroBora, bora_home, escrever_texto, pasta_projeto, rodar, slug

MIN_CAPITULOS, MIN_ENTRE_S = 3, 10  # regras do YouTube pra mostrar os capítulos


def _seg(t: str) -> float:
    partes = [float(x) for x in t.split(":")]
    s = 0.0
    for x in partes:
        s = s * 60 + x
    return s


def _hms(s: float) -> str:
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def ler_capitulos(texto: str, dur: float) -> tuple[list[tuple[float, str]], list[str]]:
    """[(segundos, nome)] e os problemas. Linha: "1:20 Nome do capítulo"."""
    caps, prob = [], []
    for n, linha in enumerate(texto.splitlines(), 1):
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        m = re.match(r"^(\d{1,2}(?::\d{2}){1,2})\s+[-–]?\s*(.+)$", linha)
        if not m:
            prob.append(f"linha {n}: comece com o tempo, como \"1:20 Nome do capítulo\"")
            continue
        caps.append((_seg(m[1]), m[2].strip()))
    if not caps:
        return [], prob
    if caps[0][0] != 0:
        prob.append("o primeiro capítulo tem que começar em 0:00")
    if len(caps) < MIN_CAPITULOS:
        prob.append(f"o YouTube só mostra capítulos a partir de {MIN_CAPITULOS}")
    for (a, na), (b, nb) in zip(caps, caps[1:]):
        if b - a < MIN_ENTRE_S:
            prob.append(f"\"{na}\" e \"{nb}\" estão a menos de {MIN_ENTRE_S} s um do outro")
    if dur and caps[-1][0] >= dur - 2:
        prob.append(f"o capítulo \"{caps[-1][1]}\" começa depois do fim do vídeo ({_hms(dur)})")
    return caps, prob


def _duracao(arq: Path) -> float:
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", arq], checar=False)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def montar(pasta: Path, video: Path | None, creditos: list[Path], texto: str, capitulos: str | None,
           extras: list[str] | None = None, so_musica: str | None = None) -> tuple[Path, list[str]]:
    """so_musica: o título da música usada; da pasta de músicas, só entra o crédito dela (não o de outras baixadas antes)."""
    dur = _duracao(video) if video and video.exists() else 0.0
    partes, prob = [texto.strip()], []
    if capitulos:
        caps, prob = ler_capitulos(capitulos, dur)
        if caps:
            partes.append("Capítulos:\n" + "\n".join(f"{_hms(t)} {n}" for t, n in caps))
    cred = [e for e in (extras or []) if e]
    for i, c in enumerate(creditos):
        if c.exists():
            for bloco in c.read_text(encoding="utf-8").strip().split("\n\n"):
                if so_musica and i > 0 and so_musica.lower() not in bloco.lower():
                    continue  # crédito de outra música da pasta
                if bloco.strip() and bloco.strip() not in cred and not bloco.startswith("Sem música"):
                    cred.append(bloco.strip())
    if cred:
        partes.append("Créditos:\n" + "\n\n".join(cred))
    arq = pasta / "descricao.txt"
    escrever_texto(arq, "\n\n".join(p for p in partes if p) + "\n")
    if len(arq.read_text(encoding="utf-8")) > 5000:
        prob.append("a descrição passou de 5.000 letras, o limite do YouTube: encurte o texto")
    return arq, prob


def credito_do_filme(estilo: str) -> str:
    """O crédito que a licença CC BY 4.0 pede pros estilos de filme de Gabriel Sartori (pasta estilos-filme)."""
    return (f"Estilo de Gabriel Sartori (https://gsartori.com/skills/{estilo}), licença CC BY 4.0 "
            "(https://creativecommons.org/licenses/by/4.0/deed.pt_BR).")


def _cmd_descricao(args):
    if bool(args.projeto) == bool(args.cena):
        raise ErroBora("Diga de qual vídeo é: --projeto \"<nome>\" (vídeo gravado) ou --cena \"<nome>\" (vídeo só de voz).")
    texto = Path(args.texto).read_text(encoding="utf-8") if args.texto else ""
    caps = Path(args.capitulos).read_text(encoding="utf-8") if args.capitulos else None
    if args.projeto:
        p = pasta_projeto(args.projeto)
        pasta = p / "entrega"
        videos = sorted(pasta.glob("*.mp4"))
        cred = [pasta / "creditos.txt"]
    else:
        pasta = bora_home() / "so-voz" / slug(args.cena)
        if not (pasta / "cena.json").exists():
            raise ErroBora(f"Não achei o vídeo '{args.cena}'.")
        c = json.loads((pasta / "cena.json").read_text(encoding="utf-8"))
        videos = [pasta / "cena.mp4"]
        cred = [pasta / "creditos.txt"] + ([Path(c["musica"]).parent / "creditos.txt"] if c.get("musica") else [])
        import re as _re
        so_musica = _re.sub(r"^\d+\s+", "", Path(c["musica"]).stem) if c.get("musica") else None
        extras = [credito_do_filme(c["filme"])] if c.get("filme") else []
    arq, prob = montar(pasta, videos[0] if videos else None, cred, texto, caps,
                       **({"extras": extras, "so_musica": so_musica} if not args.projeto else {}))
    txt = f"Descrição pronta pra colar: {arq}"
    if prob:
        txt += "\nARRUME antes de colar:\n  " + "\n  ".join(prob)
    return {"arquivo": str(arq), "problemas": prob} if args.json else txt


def registrar(sub) -> None:
    a = sub.add_parser("descricao", help="junta o texto, os capítulos e os créditos numa descrição pronta pro YouTube")
    a.add_argument("--projeto")
    a.add_argument("--cena", help="vídeo só de voz")
    a.add_argument("--texto", help="arquivo com o texto da descrição")
    a.add_argument("--capitulos", help="arquivo com um capítulo por linha: 1:20 Nome")
    a.set_defaults(funcao=_cmd_descricao)
