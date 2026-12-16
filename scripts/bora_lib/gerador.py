"""Gera a imagem das cenas com vários navegadores ao mesmo tempo (cenas/gerar.cjs). Medido em 1080x1920, Ryzen 5 4600G:
1 navegador faz 11 quadros por segundo, 4 fazem 34 e 8 fazem 28."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from . import hyperframes
from .caminhos import ErroBora, rodar, trocar

PEDACO = 240  # quadros por pedaço: se parar no meio, perde no máximo isso por navegador
QUADROS_POR_S = {1: 11, 2: 20, 3: 28, 4: 33}


def abas() -> int:
    """Quantos navegadores abrir: 1 a 4, conforme os núcleos e a memória do PC."""
    from .sistema import _ler_ram_gb
    ram = _ler_ram_gb() or 8
    return max(1, min(4, (os.cpu_count() or 4) // 3, int(ram // 3.5)))


def minutos(quadros: int) -> int:
    return max(1, round(quadros / QUADROS_POR_S[abas()] / 60))


def ferramentas() -> dict:
    loc = hyperframes.localizar()
    if not loc["ok"]:
        raise ErroBora("Pra gerar animação precisa do Node, do HyperFrames e do Edge ou Chrome. Rode o comando 'conferir'.")
    mods = hyperframes.pasta_hf() / "node_modules"
    return {"pptr": str(mods / "puppeteer-core"), "nav": loc["navegador"],
            "gsap": str(mods / "hyperframes" / "dist" / "vendor" / "npm" / "gsap@3.14.2" / "dist" / "gsap.min.js")}


def _marca(comp: Path, extra: str) -> str:
    h = hashlib.sha256(extra.encode())
    for arq in sorted(comp.rglob("*")):
        if arq.is_file():
            h.update(arq.relative_to(comp).as_posix().encode())
            h.update(arq.read_bytes())
    return h.hexdigest()


def gerar(comp: Path, saida: Path, w: int, h: int, fps: Fraction, quadros: int, *, com_pessoa: bool = False, recorte: bool = False, filme: bool = False) -> Path:
    """comp: pasta com o index.html da cena. Os pedaços ficam em <saida>.pedacos até o fim, pra continuar se parar."""
    comp, saida, fps = Path(comp), Path(saida), Fraction(fps)
    f = ferramentas()
    marca = _marca(comp, f"{w}x{h} {fps} {quadros} {PEDACO}")
    feito = saida.with_suffix(".marca")
    if saida.exists() and feito.exists() and feito.read_text(encoding="utf-8") == marca:
        return saida  # o desenho não mudou desde a última vez
    print(f"Gerando {quadros / float(fps):.0f} s de animação (uns {minutos(quadros)} min)...", file=sys.stderr, flush=True)
    pasta = saida.with_name(saida.stem + "-pedacos")
    selo = pasta / "marca.txt"
    if not selo.exists() or selo.read_text(encoding="utf-8") != marca:
        shutil.rmtree(pasta, ignore_errors=True)
        pasta.mkdir(parents=True)
        selo.write_text(marca, encoding="utf-8")
    if com_pessoa:
        (comp / "assets" / "eu").mkdir(exist_ok=True)
        rodar(["ffmpeg", "-v", "error", "-y", "-i", comp / "assets" / "eu.mp4", "-fps_mode", "passthrough", "-vf",
               "scale=in_color_matrix=bt709:out_color_matrix=bt601:in_range=tv:out_range=pc,format=yuvj420p", "-q:v", "2",
               comp / "assets" / "eu" / "%06d.jpg"])
        tem = len(list((comp / "assets" / "eu").glob("*.jpg")))
        if tem < quadros:  # o último quadro se repete se o trecho veio curto
            for n in range(tem + 1, quadros + 1):
                shutil.copyfile(comp / "assets" / "eu" / f"{tem:06d}.jpg", comp / "assets" / "eu" / f"{n:06d}.jpg")
    cfg = pasta / "config.json"
    cfg.write_text(json.dumps({**f, "comp": str(comp), "saida": str(pasta), "w": w, "h": h, "fps": [fps.numerator, fps.denominator],
                               "quadros": quadros, "pedaco": PEDACO, "abas": abas(), "eu": com_pessoa, "recorte": recorte, "filme": filme,
                               "ultimoRecorte": len(list((comp / "assets" / "recorte").glob("*.png"))) if recorte else 0}), encoding="utf-8")
    raiz = Path(__file__).resolve().parent.parent.parent / "cenas"
    r = subprocess.Popen(["node", str(raiz / "gerar.cjs"), str(cfg)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    linhas = []
    try:
        for linha in r.stderr:
            linhas.append(linha.strip())
            if "% da imagem" in linha:
                print(linha.strip(), file=sys.stderr, flush=True)
        r.wait()
    except BaseException:
        hyperframes._matar_arvore(r)
        raise
    if r.returncode:
        raise ErroBora(f"Não consegui gerar a imagem da cena: {' '.join(linhas[-3:]).removeprefix('ERRO: ')}\n"
                       "O que já ficou pronto está guardado: rode de novo e ele continua.")
    lista = pasta / "lista.txt"
    lista.write_text("".join(f"file 'p{n:04d}.mkv'\n" for n in range(-(-quadros // PEDACO))), encoding="utf-8")
    parcial = saida.with_name(saida.stem + ".parcial" + saida.suffix)
    rodar(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", "-video_track_timescale", "90000", parcial])
    trocar(parcial, saida)
    feito.write_text(marca, encoding="utf-8")
    shutil.rmtree(pasta, ignore_errors=True)
    return saida
