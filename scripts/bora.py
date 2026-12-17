"""Entrada da skill /bora: uma linha de comando com vários comandos."""
import argparse
import errno
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bora_lib import banco, biblioteca, cenas, cortes, destaque, edl, estilo, fontes, legenda, projeto, publicar, qa, render, sincronia, shorts, sistema, som, thumb, transcricao, visuais, zoom  # noqa: E402
from bora_lib.caminhos import ErroBora  # noqa: E402

# Cada módulo de comandos expõe registrar(subparsers). Entram aqui conforme forem criados.
MODULOS: list = [sistema, estilo, fontes, visuais, projeto, sincronia, transcricao, cortes, edl, legenda, zoom, som, render, qa, thumb, cenas, shorts, biblioteca, publicar, banco, destaque]


def mensagem_de_arquivo(e: OSError) -> str:
    """Erro do Windows ao ler ou gravar um arquivo, em português e dizendo o que fazer."""
    nome = Path(e.filename).name if getattr(e, "filename", None) else ""
    sobre = f" ({nome})" if nome else ""
    if e.errno == errno.ENOSPC or getattr(e, "winerror", None) in (39, 112):
        return ("O disco encheu e não deu pra gravar" + sobre + ". Apague arquivos que você não usa mais (ou esvazie a "
                "lixeira) e rode de novo.")
    if isinstance(e, PermissionError) or getattr(e, "winerror", None) in (5, 32, 33):
        return ("Não consegui mexer no arquivo" + sobre + ": ele está aberto em outro programa ou sem permissão. "
                "Feche o arquivo (o vídeo no player, por exemplo) e rode de novo.")
    return (f"Não consegui ler ou gravar um arquivo{sobre} ({e.strerror or e}). Confira se o disco tem espaço e se "
            "o arquivo não está aberto em outro programa, e rode de novo.")


def criar_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bora", description="Bora: editor de vídeo para quem está começando.")
    p.add_argument("--json", action="store_true", help="imprime o resultado como JSON")
    sub = p.add_subparsers(dest="comando", title="comandos", metavar="<comando>")
    for modulo in MODULOS:
        modulo.registrar(sub)
    return p


def main(argv=None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            try:
                fluxo.reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass
    parser = criar_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "funcao", None):
        parser.print_help()
        return 2
    try:
        resultado = args.funcao(args)
    except ErroBora as e:
        print(json.dumps({"erro": str(e)}, ensure_ascii=False) if args.json else e)
        return 2
    except OSError as e:  # disco cheio, arquivo travado por outro programa, sem permissão: a pessoa resolve
        msg = mensagem_de_arquivo(e)
        print(json.dumps({"erro": msg}, ensure_ascii=False) if args.json else msg)
        return 2
    if resultado is not None:
        print(json.dumps(resultado, ensure_ascii=False, indent=2) if args.json else resultado)
    return 0


if __name__ == "__main__":
    sys.exit(main())
