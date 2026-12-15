"""Fotos de banco grátis (Pexels) pras cenas: a pessoa cria a conta dela, guarda a chave num arquivo do PC, e a skill busca,
mostra numerado e baixa só a escolhida. A chave nunca passa pelo chat."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from .caminhos import ErroBora, bora_home, escrever_texto, rodar
from .fontes import PASTA as PASTA_FONTES

API = "https://api.pexels.com/v1/search"
PADRAO_FONTE = PASTA_FONTES / "Poppins-Bold.ttf"
AGENTE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
COMO_PEGAR = ("Pra buscar fotos grátis, ela precisa de uma chave do Pexels (grátis): entrar em https://www.pexels.com/api/, criar a conta, "
              "pedir a chave e colar no arquivo que o comando 'banco chave' abre. A chave não vai pro chat.")


def arquivo_chave() -> Path:
    return bora_home() / "chaves" / "pexels.txt"


def chave() -> str:
    k = os.environ.get("PEXELS_API_KEY", "").strip()
    if not k and arquivo_chave().exists():
        k = arquivo_chave().read_text(encoding="utf-8").strip()
    if not k or k.startswith("#"):
        raise ErroBora(COMO_PEGAR)
    return k


def _get(url: str, cabecalho: dict | None = None) -> bytes:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENTE, **(cabecalho or {})}), timeout=40) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ErroBora("O Pexels recusou a chave. Confira se ela foi colada inteira no arquivo do 'banco chave'.") from None
        if e.code == 429:
            raise ErroBora("Muitas buscas seguidas: o Pexels pede uma pausa. Espere uma hora e tente de novo.") from None
        raise ErroBora(f"O Pexels respondeu com erro {e.code}. Tente de novo daqui a pouco.") from None
    except OSError as e:
        raise ErroBora(f"Não consegui falar com o Pexels ({e}). Confira a internet.") from None


def buscar(termo: str, formato: str = "deitado", quantas: int = 12) -> tuple[Path, list[dict]]:
    """Busca, baixa as miniaturas e monta uma folha numerada. Devolve (folha, resultados)."""
    q = {"query": termo, "per_page": max(1, min(30, quantas)), "locale": "pt-BR", "orientation": {"deitado": "landscape", "em-pe": "portrait"}.get(formato, "")}
    dados = json.loads(_get(API + "?" + urllib.parse.urlencode({k: v for k, v in q.items() if v}), {"Authorization": chave()}))
    fotos = [{"numero": i, "id": f["id"], "autor": f["photographer"], "pagina": f["url"], "url": f["src"]["large2x"], "mini": f["src"]["medium"],
              "alt": f.get("alt") or ""} for i, f in enumerate(dados.get("photos", []), 1)]
    if not fotos:
        raise ErroBora(f"Nenhuma foto pra \"{termo}\". Tente outra palavra, de preferência em inglês.")
    pasta = bora_home() / "banco" / "busca"
    if pasta.exists():
        for a in pasta.iterdir():
            a.unlink()
    pasta.mkdir(parents=True, exist_ok=True)
    for f in fotos:
        (pasta / f"{f['numero']:02d}.jpg").write_bytes(_get(f["mini"]))
    escrever_texto(pasta.parent / "ultima-busca.json", json.dumps(fotos, ensure_ascii=False, indent=1))
    folha = pasta.parent / "busca.jpg"
    shutil.copyfile(PADRAO_FONTE, pasta / "f.ttf")  # caminho curto e sem acento: o filtro de texto do ffmpeg não lida bem com eles
    for f in fotos:
        n = f"{f['numero']:02d}"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", f"{n}.jpg", "-vf", "scale=420:280:force_original_aspect_ratio=increase,crop=420:280,"
                        f"drawtext=fontfile=f.ttf:text={f['numero']}:x=14:y=8:fontsize=50:fontcolor=white:borderw=5:bordercolor=black", f"n{n}.jpg"],
                       cwd=pasta, capture_output=True, check=True)
    rodar(["ffmpeg", "-v", "error", "-y", "-i", pasta / "n%02d.jpg", "-vf", f"tile=4x{-(-len(fotos) // 4)}:padding=8:color=white", "-frames:v", "1", "-q:v", "3", folha])
    return folha, fotos


def baixar(numero: int, pasta: Path) -> Path:
    arq_busca = bora_home() / "banco" / "ultima-busca.json"
    if not arq_busca.exists():
        raise ErroBora("Faça uma busca antes: banco buscar --termo \"...\".")
    f = next((x for x in json.loads(arq_busca.read_text(encoding="utf-8")) if x["numero"] == numero), None)
    if not f:
        raise ErroBora(f"A última busca não tem a foto {numero}.")
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"pexels-{f['id']}.jpg"
    destino.write_bytes(_get(f["url"]))
    cred = pasta / "creditos.txt"
    linha = f"Foto: {f['autor']} no Pexels ({f['pagina']})"
    antes = cred.read_text(encoding="utf-8") if cred.exists() else ""
    if linha not in antes:
        escrever_texto(cred, (antes.rstrip() + "\n" if antes.strip() else "") + linha + "\n")
    return destino


def _cmd_chave(args):
    arq = arquivo_chave()
    arq.parent.mkdir(parents=True, exist_ok=True)
    if not arq.exists():
        escrever_texto(arq, "# Apague esta linha e cole aqui a sua chave do Pexels. Salve e feche.\n")
    if hasattr(os, "startfile"):
        subprocess.Popen(["notepad.exe", str(arq)])
    return f"Abri o arquivo da chave no Bloco de Notas: {arq}\nCole a chave, salve e feche. Não mande a chave no chat."


def _cmd_buscar(args):
    folha, fotos = buscar(args.termo, args.formato, args.quantas)
    if args.json:
        return {"folha": str(folha), "fotos": fotos}
    return f"Olhe a folha numerada: {folha}\n" + "\n".join(f"{f['numero']:>2} {f['alt'][:70]} (de {f['autor']})" for f in fotos)


def _cmd_baixar(args):
    arq = baixar(args.numero, Path(args.pasta))
    return f"Foto salva em {arq}. O crédito ficou em {Path(args.pasta) / 'creditos.txt'}."


def registrar(sub) -> None:
    s = sub.add_parser("banco", help="fotos de banco grátis (Pexels) pras cenas").add_subparsers(dest="acao", metavar="<ação>", required=True)
    s.add_parser("chave", help="abre o arquivo onde a pessoa cola a chave do Pexels").set_defaults(funcao=_cmd_chave)
    a = s.add_parser("buscar", help="busca e mostra uma folha numerada")
    a.add_argument("--termo", required=True)
    a.add_argument("--formato", choices=("deitado", "em-pe", "qualquer"), default="deitado")
    a.add_argument("--quantas", type=int, default=12)
    a.set_defaults(funcao=_cmd_buscar)
    a = s.add_parser("baixar", help="baixa a foto escolhida pra pasta de imagens da cena e anota o crédito")
    a.add_argument("--numero", type=int, required=True)
    a.add_argument("--pasta", required=True, help="a pasta imagens da cena")
    a.set_defaults(funcao=_cmd_baixar)
