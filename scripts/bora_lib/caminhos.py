"""Caminhos da pasta de trabalho, nomes seguros e chamada de programas externos.

A regra de escape de caminhos para filtros do ffmpeg foi adaptada de
kajisho5/ffmpeg-skill (MIT).
"""
# Adaptado de kajisho5/ffmpeg-skill (MIT): scripts/_common/decision.py (escape_filter_path). Mudanças: só Windows, valor entre aspas simples.
from __future__ import annotations

import os
import re
import subprocess
import unicodedata
from pathlib import Path


class ErroBora(Exception):
    """Problema que a pessoa consegue resolver. A mensagem é em português e vai pra tela."""


def bora_home() -> Path:
    env = os.environ.get("BORA_HOME")
    return Path(env) if env else Path(r"C:\bora")


def slug(texto: str) -> str:
    """Nome de pasta seguro: "Vídeo do Zé!" -> "video-do-ze". Nome sem letra nem número não vira pasta."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    minusculo = re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")
    if not minusculo:
        raise ErroBora(f"O nome '{texto}' não tem letras nem números. Escolha um nome com letras, como \"receita de bolo\".")
    return minusculo


def pasta_projeto(nome: str) -> Path:
    return bora_home() / "projetos" / slug(nome)


def pasta_canal(canal: str) -> Path:
    return bora_home() / "canais" / slug(canal)


def ao_lado(caminho: Path | str) -> Path:
    """Arquivo temporário ao lado de 'caminho', com a mesma extensão (o ffmpeg escolhe o formato por ela)."""
    caminho = Path(caminho)
    return caminho.with_name(f"{caminho.stem}.parcial{caminho.suffix}")


def trocar(temporario: Path, caminho: Path) -> None:
    """Põe o arquivo pronto no lugar de uma vez (os.replace). Até aqui o arquivo antigo continua inteiro."""
    try:
        os.replace(temporario, caminho)
    finally:
        Path(temporario).unlink(missing_ok=True)


def escrever_texto(caminho: Path | str, texto: str) -> Path:
    """Grava um texto (UTF-8) de uma vez: se o PC desligar ou o disco encher no meio, o arquivo antigo fica inteiro."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = ao_lado(caminho)
    try:
        tmp.write_text(texto, encoding="utf-8")
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    trocar(tmp, caminho)
    return caminho


def escapar_caminho_filtro(p: Path | str) -> str:
    """Valor de opção de filtro do ffmpeg (subtitles=, textfile=...) para um caminho do Windows.

    A aspa simples precisa de 3 barras (fecha aspas, \\\', reabre): medido com ffmpeg 9.0.2 em subtitles= e drawtext=.
    """
    texto = str(p).replace("\\", "/")
    texto = texto.replace(":", "\\:")
    texto = texto.replace("'", "'\\\\\\''")
    return f"'{texto}'"


def rodar(cmd: list[str], *, cwd=None, env: dict | None = None, checar: bool = True, binario: bool = False) -> subprocess.CompletedProcess:
    """Roda um programa (lista, nunca shell). binario=True: stdout em bytes (quadros crus do ffmpeg)."""
    env = dict(env if env is not None else os.environ, PYTHONUTF8="1")
    texto_kw = {} if binario else {"text": True, "encoding": "utf-8", "errors": "replace"}
    args = [str(c) for c in cmd]
    if args and Path(args[0]).stem.lower() == "ffmpeg" and "-nostdin" not in args:
        args.insert(1, "-nostdin")  # nunca espera o teclado (comando em segundo plano travava)
    try:
        r = subprocess.run(args, cwd=cwd, env=env, capture_output=True, stdin=subprocess.DEVNULL, **texto_kw)
    except FileNotFoundError:
        raise ErroBora(f"Não encontrei o programa '{cmd[0]}'. Confira se ele está instalado.") from None
    except OSError as e:
        raise ErroBora(f"Não consegui abrir o programa '{cmd[0]}' ({e.strerror or e}). Confira se ele está instalado e se você tem permissão.") from None
    if checar and r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace") if binario else r.stderr
        out = "" if binario else r.stdout
        texto = (err or "").strip() or (out or "").strip()
        fim = "\n".join(texto.splitlines()[-15:])
        raise ErroBora(f"O programa '{Path(str(cmd[0])).name}' deu erro:\n{fim}")
    return r
