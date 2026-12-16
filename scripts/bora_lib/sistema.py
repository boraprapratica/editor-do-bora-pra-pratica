"""Confere o PC da pessoa e instala o que falta (só quando ela deixar)."""
from __future__ import annotations

import ctypes
import importlib.util
import os
import re
import shutil
import sys
from pathlib import Path

from bora_lib import hyperframes
from bora_lib.caminhos import ErroBora, arquivo_da_casa, bora_home, dentro_de_projeto, escolher_casa, rodar
from bora_lib.midia import versao_maior

FILTROS_NECESSARIOS: tuple[str, ...] = (
    "zscale", "tonemap", "subtitles", "loudnorm", "sidechaincompress",
    "ebur128", "blackdetect", "freezedetect", "zoompan", "drawtext",
)

_IDS_WINGET = {
    "python": "Python.Python.3.12",
    "ffmpeg": "Gyan.FFmpeg",
    "node": "OpenJS.NodeJS.LTS",
    "git": "Git.Git",
}

ITENS_INSTALAVEIS = [*_IDS_WINGET, "hyperframes"]

PYTHON_MINIMO = (3, 12)
FFMPEG_MINIMO = 6
RAM_MINIMA_GB = 8
DISCO_MINIMO_GB = 20


def e_atalho_da_store(caminho: str) -> bool:
    """O 'python.exe' da pasta WindowsApps só abre a Microsoft Store: não é Python de verdade."""
    p = str(caminho).replace("/", "\\").lower()
    return "\\microsoft\\windowsapps\\" in p and Path(p).name.startswith("python")


def comando_instalar(item: str) -> list[str]:
    if item not in _IDS_WINGET:
        raise ErroBora(f"Não sei instalar '{item}'. Escolha um destes: {', '.join(_IDS_WINGET)}.")
    return ["winget", "install", "-e", "--id", _IDS_WINGET[item],
            "--accept-source-agreements", "--accept-package-agreements"]


# ---- leitores (cada um mexe com o Windows; os testes trocam por versões falsas) ----

def _programa_existe(nome: str) -> bool:
    return shutil.which(nome) is not None


def _ler_ram_gb() -> float | None:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]
    estado = MEMORYSTATUSEX()
    estado.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    try:
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado))
    except (AttributeError, OSError):
        return None
    if not ok or not estado.ullTotalPhys:
        return None
    return round(estado.ullTotalPhys / 1024**3, 1)


def _ler_gpus() -> list[str]:
    r = _tenta_rodar(["wmic", "path", "win32_VideoController", "get", "name"])
    linhas = []
    if r is not None and r.returncode == 0:
        linhas = [l.strip() for l in r.stdout.splitlines()[1:] if l.strip()]
    if not linhas:
        r = _tenta_rodar(["powershell", "-NoProfile", "-Command",
                          "(Get-CimInstance Win32_VideoController).Name"])
        if r is not None and r.returncode == 0:
            linhas = [l.strip() for l in r.stdout.splitlines() if l.strip()]
    return linhas


def _tenta(cmd: list[str]) -> bool:
    return shutil.which(cmd[0]) is not None


def _tenta_rodar(cmd: list[str]):
    try:
        return rodar(cmd, checar=False)
    except ErroBora:
        return None


def _disco_livre_gb(pasta: Path) -> float:
    alvo = Path(pasta)
    while not alvo.exists() and alvo.parent != alvo:
        alvo = alvo.parent
    return round(shutil.disk_usage(alvo).free / 1024**3, 1)


def _versao_do_python(caminho: str) -> str | None:
    r = _tenta_rodar([caminho, "-c", "import sys; print('.'.join(map(str, sys.version_info[:3])))"])
    if r is None or r.returncode != 0:
        return None
    v = r.stdout.strip()
    return v if re.fullmatch(r"\d+\.\d+\.\d+", v) else None


def _pythons_em_pastas_padrao() -> list[str]:
    """Onde o instalador do python.org/winget e o gerenciador de Python põem o Python. Acha uma instalação feita
    agora mesmo, que o py e o where só enxergam depois de reabrir o terminal (o PATH é lido quando ele abre)."""
    achados: list[str] = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        achados += sorted(Path(local).glob("Programs/Python/Python3*/python.exe"), reverse=True)
        achados += sorted(Path(local).glob("Python/pythoncore-3*/python.exe"), reverse=True)
    programas = os.environ.get("ProgramFiles")
    if programas:
        achados += sorted(Path(programas).glob("Python3*/python.exe"), reverse=True)
    return [str(a) for a in achados if a.is_file()]


def _ler_python() -> dict:
    candidatos: list[str] = []
    r = _tenta_rodar(["py", "-0p"])
    if r is not None and r.returncode == 0:
        for linha in r.stdout.splitlines():
            m = re.search(r"([A-Za-z]:\\.*?python\w*\.exe)\s*$", linha.strip(), re.IGNORECASE)
            if m:
                candidatos.append(m.group(1))
    r = _tenta_rodar(["where", "python"])
    if r is not None and r.returncode == 0:
        candidatos += [l.strip() for l in r.stdout.splitlines() if l.strip()]
    candidatos += _pythons_em_pastas_padrao()
    achados = []
    vistos: set[str] = set()
    unicos: list[str] = []
    for c in candidatos:  # o mesmo arquivo pode vir do py, do where e das pastas padrão: testa uma vez só
        chave = os.path.normcase(os.path.normpath(c))
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(c)
    for c in unicos:
        if e_atalho_da_store(c):
            continue
        v = _versao_do_python(c)
        if v:
            achados.append({"ok": True, "versao": v, "caminho": c})
    for a in achados:
        if tuple(int(x) for x in a["versao"].split(".")[:2]) >= PYTHON_MINIMO:
            return a
    return achados[0] if achados else {"ok": False, "versao": None, "caminho": None}


def _ler_ffmpeg_versao_maior() -> int | None:
    """Mesma leitura da montagem (midia.versao_maior). -1: versão que não dá pra ler (build de teste); não acusa
    "velho", e a montagem pergunta ao próprio ffmpeg qual forma de script de filtro ele aceita."""
    r = _tenta_rodar(["ffmpeg", "-version"])
    if r is None or r.returncode != 0:
        return None
    maior = versao_maior(r.stdout)
    return -1 if maior is None else maior


def _ler_ffmpeg_filtros() -> str:
    r = _tenta_rodar(["ffmpeg", "-hide_banner", "-filters"])
    return r.stdout if r is not None and r.returncode == 0 else ""


def _ler_node() -> dict:
    r = _tenta_rodar(["node", "--version"])
    if r is None or r.returncode != 0:
        return {"ok": False, "versao": None}
    return {"ok": True, "versao": r.stdout.strip().lstrip("v")}


# ---- conferir ----

def conferir() -> dict:
    """Olha o PC e devolve o que tem e o que falta. Não instala nada e não usa a internet."""
    avisos: list[str] = []

    python = _ler_python()
    if not python["ok"]:
        avisos.append("Não achei o Python. Posso instalar pra você (comando: instalar python).")
    elif tuple(int(x) for x in python["versao"].split(".")[:2]) < PYTHON_MINIMO:
        avisos.append(f"Seu Python é o {python['versao']}, e eu preciso do 3.12 ou mais novo. Posso instalar um novo.")

    versao_ffmpeg = _ler_ffmpeg_versao_maior()
    if versao_ffmpeg is None:
        ffmpeg = {"ok": False, "versao_maior": None, "filtros_faltando": list(FILTROS_NECESSARIOS)}
        avisos.append("Não achei o ffmpeg (o programa que mexe no vídeo). Posso instalar pra você.")
    else:
        existentes = {p[1] for p in (l.split() for l in _ler_ffmpeg_filtros().splitlines()) if len(p) >= 2}
        faltando = [f for f in FILTROS_NECESSARIOS if f not in existentes]
        ffmpeg = {"ok": (versao_ffmpeg >= FFMPEG_MINIMO or versao_ffmpeg == -1) and not faltando,
                  "versao_maior": versao_ffmpeg, "filtros_faltando": faltando}
        if 0 <= versao_ffmpeg < FFMPEG_MINIMO:
            avisos.append(f"Seu ffmpeg é velho (versão {versao_ffmpeg}). Eu preciso do 6 ou mais novo. Posso instalar o novo.")
        if faltando:
            avisos.append("Seu ffmpeg não tem estes recursos: " + ", ".join(faltando) + ". Posso instalar a versão completa.")

    ram = _ler_ram_gb()
    if ram is not None and ram < RAM_MINIMA_GB:
        avisos.append(f"Seu PC tem {ram:g} GB de memória. Vai funcionar, mas devagar.")

    disco = _disco_livre_gb(bora_home())
    if disco < DISCO_MINIMO_GB:
        avisos.append(f"Você tem só {disco:g} GB livres no disco da pasta bora ({bora_home()}). Libere pelo menos 20 GB, ou use "
                      "uma pasta num disco com mais espaço (comando casa --pasta).")

    return {
        "python": python,
        "ffmpeg": ffmpeg,
        "node": _ler_node(),
        "efeitos": hyperframes.localizar(),
        "git": {"ok": _programa_existe("git")},
        "limpeza_ia": {"ok": importlib.util.find_spec("demucs") is not None},
        "winget": {"ok": _programa_existe("winget")},
        "ram_gb": ram,
        "nucleos": os.cpu_count() or 0,
        "gpus": _ler_gpus(),
        "disco_livre_gb": disco,
        "pasta_bora": str(bora_home()),
        "avisos": avisos,
    }


def resumo(r: dict) -> str:
    def marca(ok):
        return "OK" if ok else "FALTA"
    linhas = [
        "Conferi o seu computador:",
        f"  Python:  {marca(r['python']['ok'])} {r['python']['versao'] or ''}".rstrip(),
        f"  ffmpeg:  {marca(r['ffmpeg']['ok'])} {('versão ' + str(r['ffmpeg']['versao_maior'])) if r['ffmpeg']['versao_maior'] is not None else ''}".rstrip(),
        f"  Node:    {marca(r['node']['ok'])} {r['node']['versao'] or ''}".rstrip(),
        f"  Git:     {marca(r['git']['ok'])}",
        f"  Winget:  {marca(r['winget']['ok'])}",
        f"  Memória: {('%g GB' % r['ram_gb']) if r['ram_gb'] is not None else 'não consegui ler'}, {r['nucleos']} núcleos",
        f"  Placa de vídeo: {', '.join(r['gpus']) if r['gpus'] else 'não achei'}",
        f"  Pasta bora: {r.get('pasta_bora', '')} ({r['disco_livre_gb']:g} GB livres nesse disco)",
    ]
    ef = r["efeitos"]
    if ef["ok"]:
        linhas.append("  Efeitos: OK (só precisa pra vídeos com efeitos)")
    else:
        nomes = {"node": "Node", "hyperframes": "HyperFrames", "navegador": "navegador (Edge ou Chrome)"}
        linhas.append("  Efeitos: FALTA " + ", ".join(nomes.get(f, f) for f in ef["falta"])
                      + " (só precisa pra vídeos com efeitos)")
    if r["avisos"]:
        linhas += ["", "Atenção:"] + [f"  - {a}" for a in r["avisos"]]
    else:
        linhas += ["", "Tudo certo, dá pra começar."]
    return "\n".join(linhas)


# ---- instalar e preparar ----

def instalar(item: str) -> str:
    if item == "hyperframes":
        return hyperframes.instalar()
    cmd = comando_instalar(item)
    if not _programa_existe("winget"):
        raise ErroBora("Seu Windows não tem o winget (instalador de programas). Atualize o 'Instalador de Aplicativo' na Microsoft Store e tente de novo.")
    rodar(cmd)
    return f"Pronto, '{item}' instalado. Feche e abra este terminal pra ele ser encontrado."


def _pasta_da_skill() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def _mesma_pasta(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))
    except OSError:
        return False


LIMPEZA_IA = ["demucs==4.1.0"]  # puxa o torch (perto de 1 GB instalado); o modelo (80 MB) baixa no primeiro uso


def preparar_ambiente(limpeza_ia: bool = False) -> Path:
    """Cria o ambiente do Python da skill em <pasta bora>/venv e instala as bibliotecas, nas versões testadas
    (constraints.txt trava também as dependências das dependências). Rodando já com o Python desse venv, não recria
    o venv (o Windows não deixa copiar o python.exe em uso: "Unable to copy"), só atualiza as bibliotecas."""
    venv = bora_home() / "venv"
    bora_home().mkdir(parents=True, exist_ok=True)
    if not _mesma_pasta(Path(sys.prefix), venv):
        rodar([sys.executable, "-m", "venv", str(venv)])
    py = venv / "Scripts" / "python.exe"
    skill = _pasta_da_skill()
    rodar([py, "-m", "pip", "install", "-r", str(skill / "requirements.txt"), "-c", str(skill / "constraints.txt")])
    if limpeza_ia:
        rodar([py, "-m", "pip", "install", *LIMPEZA_IA])
    return py


def atualizar() -> str:
    pasta = _pasta_da_skill()
    if (pasta / ".git").exists():
        r = rodar(["git", "-C", str(pasta), "pull", "--ff-only"])
        return "Atualizei a skill.\n" + (r.stdout or "").strip()
    return ("Esta cópia da skill veio do ZIP (sem Git), então ela não se atualiza sozinha. O caminho: baixar o ZIP "
            "novo numa pasta temporária nova, extrair lá, apagar a pasta antiga da skill e pôr a pasta nova no lugar "
            f"dela ({pasta}). O passo a passo está no SKILL.md, em \"Atualizar a skill\". "
            "Os vídeos e os estilos não são tocados.")


# ---- linha de comando ----

def _cmd_conferir(args):
    r = conferir()
    return r if args.json else resumo(r)


def _cmd_instalar(args):
    return instalar(args.item)


def _cmd_preparar(args):
    py = preparar_ambiente(limpeza_ia=args.limpeza_ia)
    return {"python": str(py)} if args.json else f"Ambiente pronto: {py}"


def _cmd_atualizar(args):
    return {"mensagem": atualizar()} if args.json else atualizar()


def casa(pasta: str | None = None) -> dict:
    """Mostra a pasta bora (onde ficam o ambiente, os modelos e os projetos) ou troca por outra."""
    aviso = ""
    if pasta:
        if os.environ.get("BORA_HOME") or dentro_de_projeto():
            raise ErroBora(f"Aqui a pasta bora já é {bora_home()}, porque " + ("a variável BORA_HOME está ligada." if os.environ.get("BORA_HOME")
                           else "a skill está instalada dentro dessa pasta.") + " Pra usar outra pasta, instale a skill dentro dela.")
        escolher_casa(pasta)
        aviso = "Pasta bora trocada. O que já estava na pasta antiga fica lá: o ambiente e o modelo são baixados de novo na nova."
    h = bora_home()
    origem = ("variável BORA_HOME" if os.environ.get("BORA_HOME") else "a pasta aberta no programa" if dentro_de_projeto()
              else "escolhida por você" if arquivo_da_casa().exists() else "padrão")
    return {"pasta": str(h), "origem": origem, "python_do_venv": str(h / "venv" / "Scripts" / "python.exe"),
            "venv_pronto": (h / "venv" / "Scripts" / "python.exe").exists(), "disco_livre_gb": _disco_livre_gb(h), "aviso": aviso}


def _cmd_casa(args):
    r = casa(args.pasta)
    if args.json:
        return r
    linhas = [f"Pasta bora: {r['pasta']} ({r['origem']}), {r['disco_livre_gb']:g} GB livres no disco.",
              f"Python do ambiente: {r['python_do_venv']}" + ("" if r["venv_pronto"] else " (ainda não criado: rode preparar-ambiente)")]
    return "\n".join(([r["aviso"]] if r["aviso"] else []) + linhas)


def registrar(sub) -> None:
    p = sub.add_parser("casa", help="mostra a pasta bora (ou troca, com --pasta)")
    p.add_argument("--pasta", help="nova pasta bora, com o caminho completo (ex.: F:\\bora)")
    p.set_defaults(funcao=_cmd_casa)
    p = sub.add_parser("conferir", help="confere o computador (não instala nada)")
    p.set_defaults(funcao=_cmd_conferir)
    p = sub.add_parser("instalar", help="instala um programa que falta, com o winget")
    p.add_argument("item", choices=ITENS_INSTALAVEIS)
    p.set_defaults(funcao=_cmd_instalar)
    p = sub.add_parser("preparar-ambiente", help="cria o ambiente do Python da skill")
    p.add_argument("--limpeza-ia", action="store_true",
                   help="instala também a limpeza de voz com IA (Demucs, perto de 1 GB)")
    p.set_defaults(funcao=_cmd_preparar)
    p = sub.add_parser("atualizar", help="atualiza a skill")
    p.set_defaults(funcao=_cmd_atualizar)
