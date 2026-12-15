"""Biblioteca de músicas e efeitos grátis de verdade: só fontes que liberam uso em vídeo monetizado (CC0 e CC BY 4.0).
Os arquivos não vêm na skill: a pessoa ouve numa página, escolhe, e só a escolhida é baixada, direto do site do autor."""
from __future__ import annotations

import html
import json
import os
import shutil
import urllib.request
from pathlib import Path

from .caminhos import ErroBora, bora_home, escrever_texto, pasta_projeto, rodar

PASTA = Path(__file__).resolve().parent.parent.parent / "audio"
AGENTE = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
LIMITE_MB = 40


def musicas() -> list[dict]:
    return json.loads((PASTA / "musicas.json").read_text(encoding="utf-8"))


def efeitos() -> dict[str, list[dict]]:
    return json.loads((PASTA / "efeitos.json").read_text(encoding="utf-8"))


def pasta_efeitos() -> Path:
    return bora_home() / "efeitos"


def _baixar(url: str, destino: Path) -> Path:
    tmp = destino.with_name(destino.name + ".baixando")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENTE), timeout=60) as r, open(tmp, "wb") as f:
            lido = 0
            while bloco := r.read(1 << 16):
                lido += len(bloco)
                if lido > LIMITE_MB << 20:
                    raise ErroBora(f"O arquivo passou de {LIMITE_MB} MB e eu parei.")
                f.write(bloco)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise ErroBora(f"Não consegui baixar ({e}). Confira a internet e tente de novo.") from None
    if rodar(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", tmp], checar=False).stdout.strip().startswith("audio") is False:
        tmp.unlink(missing_ok=True)
        raise ErroBora("O que veio não é um arquivo de áudio. O site pode ter mudado: escolha outra.")
    tmp.replace(destino)
    return destino


def musica(numero: int) -> dict:
    m = next((m for m in musicas() if m["numero"] == numero), None)
    if not m:
        raise ErroBora(f"Não existe a música {numero}. Veja as opções com: musica ouvir.")
    return m


def baixar_musica(numero: int, pasta: Path) -> tuple[Path, str]:
    """Baixa a música pra pasta e anota o crédito em creditos.txt. Devolve (arquivo, crédito)."""
    m = musica(numero)
    pasta.mkdir(parents=True, exist_ok=True)
    nome = "".join(ch for ch in f"{numero:04d} {m['titulo']}" if ch.isalnum() or ch in " -").strip() + Path(m["url"].split("?")[0]).suffix
    arq = pasta / nome
    if not arq.exists():
        _baixar(m["url"], arq)
    credito = m["credito"] or f"Música: {m['titulo']}, de {m['autor']} (CC0, crédito não exigido)"
    cred = pasta / "creditos.txt"
    antes = cred.read_text(encoding="utf-8") if cred.exists() else ""
    if credito not in antes:
        escrever_texto(cred, (antes.rstrip() + "\n\n" if antes.strip() else "") + credito + "\n")
    return arq, credito


def pagina(clima: str | None = None) -> Path:
    """Página com play em todas as músicas, por clima, pra pessoa ouvir e escolher o número."""
    ms = [m for m in musicas() if not clima or clima in m["climas"]]
    climas = sorted({c for m in musicas() for c in m["climas"]})
    linhas = "".join(
        f'<tr data-c="{" ".join(m["climas"])}" data-l="{"cc0" if m["licenca"] == "CC0" else "by"}"><td class=n>{m["numero"]}</td>'
        f'<td><button onclick="toca(this,{html.escape(json.dumps(m["url"]))})">▶</button></td><td><b>{html.escape(m["titulo"])}</b><br><small>{html.escape(m["autor"])}'
        f'{" · sem crédito" if m["licenca"] == "CC0" else ""}</small></td><td>{", ".join(m["climas"])}</td>'
        f'<td>{(str(m["dur"] // 60) + ":" + f"{m["dur"] % 60:02d}") if m.get("dur") else ""}</td></tr>' for m in ms)
    botoes = "".join(f'<button class=f onclick="filtra(\'{c}\')">{c}</button>' for c in climas)
    arq = bora_home() / "musicas.html"
    arq.parent.mkdir(parents=True, exist_ok=True)
    escrever_texto(arq, f"""<!doctype html><meta charset=utf-8><title>Músicas grátis</title><style>
body{{font:16px Segoe UI,Arial;background:#111;color:#eee;margin:0;padding:24px 32px}}h1{{margin:0 0 4px}}p{{color:#aaa;margin:0 0 14px}}
.f{{background:#222;color:#eee;border:1px solid #444;border-radius:16px;padding:6px 12px;margin:3px;cursor:pointer}}.f.on{{background:#E5121D;border-color:#E5121D}}
table{{border-collapse:collapse;width:100%;margin-top:12px}}td{{padding:7px 10px;border-bottom:1px solid #2a2a2a}}td.n{{font:700 22px Segoe UI;color:#ff4b55;width:60px}}
td button{{width:38px;height:38px;border-radius:50%;border:0;background:#E5121D;color:#fff;font-size:16px;cursor:pointer}}small{{color:#999}}
#s{{padding:8px 12px;border-radius:8px;border:1px solid #444;background:#1b1b1b;color:#eee;width:260px}}
body{{padding-bottom:120px}}#bar{{position:fixed;left:0;right:0;bottom:0;background:#18181B;border-top:1px solid #2a2a2e;padding:12px 32px;display:none}}
#bar.on{{display:block}}#rot{{font-weight:700;margin-bottom:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
#bar .l{{display:flex;align-items:center;gap:10px}}#bar button{{background:#2a2a2e;color:#fff;border:0;border-radius:18px;height:36px;min-width:48px;padding:0 10px;cursor:pointer;font-size:15px}}
#bar #pp{{background:#E5121D;width:44px;height:44px;border-radius:50%;font-size:18px}}#t{{flex:1;accent-color:#E5121D;height:6px;cursor:pointer}}
.tp{{color:#bbb;font:14px Consolas,monospace;min-width:44px;text-align:center}}</style>
<h1>{len(ms)} músicas grátis pra vídeo monetizado</h1>
<p>Aperte o play pra ouvir e me diga o número. As "sem crédito" não pedem nada; as outras pedem o crédito na descrição, que eu escrevo pra você.</p>
<input id=s placeholder="procurar pelo nome" oninput="filtra()"> <button class=f onclick="semCredito=!semCredito;this.classList.toggle('on');filtra()">só sem crédito</button><br>{botoes}
<table>{linhas}</table><audio id=a></audio>
<div id=bar><div id=rot></div><div class=l><button onclick="vizinha(-1)" title="música anterior">⏮</button><button onclick="pula(-10)" title="voltar 10 segundos">-10s</button>
<button id=pp onclick="if(atual)toca(atual)" title="tocar ou pausar (barra de espaço)">▶</button><button onclick="pula(10)" title="avançar 10 segundos">+10s</button>
<button onclick="vizinha(1)" title="próxima música">⏭</button><span class=tp id=cur>0:00</span><input id=t type=range min=0 max=1000 value=0 title="clique pra ir pra esse ponto">
<span class=tp id=tot>0:00</span></div></div><script>
var clima=null,semCredito=false,a=document.getElementById('a'),atual=null,arrasta=false,t=document.getElementById('t'),pp=document.getElementById('pp');
function filtra(c){{if(c!==undefined){{clima=clima===c?null:c;document.querySelectorAll('.f').forEach(function(b){{if(b.textContent===c)b.classList.toggle('on',clima===c);else if(b.textContent!=='só sem crédito')b.classList.remove('on')}})}}
var q=document.getElementById('s').value.toLowerCase();document.querySelectorAll('tr').forEach(function(r){{r.style.display=(!clima||r.dataset.c.split(' ').indexOf(clima)>=0)&&(!semCredito||r.dataset.l==='cc0')&&(!q||r.textContent.toLowerCase().indexOf(q)>=0)?'':'none'}})}}
function fmt(x){{x=Math.max(0,Math.floor(x||0));return Math.floor(x/60)+':'+('0'+x%60).slice(-2)}}
function toca(b,u){{if(atual===b){{if(a.paused)a.play();else a.pause();return}}if(atual)atual.textContent='▶';atual=b;a.src=u;a.play();
var r=b.closest('tr');document.getElementById('rot').textContent=r.querySelector('.n').textContent+' · '+r.querySelector('b').textContent;document.getElementById('bar').classList.add('on')}}
a.onplay=function(){{if(atual)atual.textContent='❚❚';pp.textContent='❚❚'}};a.onpause=function(){{if(atual)atual.textContent='▶';pp.textContent='▶'}};
a.onloadedmetadata=function(){{document.getElementById('tot').textContent=fmt(a.duration)}};
a.ontimeupdate=function(){{if(!arrasta)t.value=a.duration?a.currentTime/a.duration*1000:0;if(!arrasta)document.getElementById('cur').textContent=fmt(a.currentTime)}};
t.oninput=function(){{arrasta=true;document.getElementById('cur').textContent=fmt(t.value/1000*(a.duration||0))}};
t.onchange=function(){{arrasta=false;if(a.duration)a.currentTime=t.value/1000*a.duration}};
function pula(s){{if(a.duration)a.currentTime=Math.min(a.duration-.1,Math.max(0,a.currentTime+s))}}
function vizinha(d){{var bs=[].slice.call(document.querySelectorAll('tr')).filter(function(r){{return r.style.display!=='none'}}).map(function(r){{return r.querySelector('td button')}});
var b=bs[bs.indexOf(atual)+d];if(b)b.click()}}
document.addEventListener('keydown',function(e){{if(e.target.tagName==='INPUT'&&e.target.type==='text'||!atual)return;
if(e.code==='Space'){{e.preventDefault();toca(atual)}}else if(e.key==='ArrowRight'){{e.preventDefault();pula(10)}}else if(e.key==='ArrowLeft'){{e.preventDefault();pula(-10)}}}});
</script>""")
    return arq


def baixar_efeitos() -> int:
    """Baixa todos os efeitos uma vez (cerca de 15 MB). Devolve quantos baixou agora."""
    n = 0
    for nome, lista in efeitos().items():
        for i, e in enumerate(lista, 1):
            arq = pasta_efeitos() / f"{nome}{i}{Path(e['url']).suffix}"
            if not arq.exists():
                arq.parent.mkdir(parents=True, exist_ok=True)
                _baixar(e["url"], arq)
                n += 1
    return n


def arquivo_do_efeito(tipo: str) -> Path | None:
    """'risada' é o primeiro da lista, 'risada3' o terceiro. None se o nome não é de efeito da biblioteca."""
    import re
    m = re.fullmatch(r"([a-z]+?)(\d*)", tipo)
    if not m or m[1] not in efeitos():
        return None
    k = int(m[2] or 1)
    lista = efeitos()[m[1]]
    if not 1 <= k <= len(lista):
        raise ErroBora(f"O efeito '{m[1]}' vai de 1 a {len(lista)}.")
    arq = pasta_efeitos() / f"{m[1]}{k}{Path(lista[k - 1]['url']).suffix}"
    if not arq.exists():
        raise ErroBora("Os efeitos da biblioteca ainda não foram baixados (cerca de 15 MB, uma vez só). Peça a permissão e rode: efeitos baixar.")
    return arq


# ---------------- comandos ----------------

def _cmd_ouvir(args):
    arq = pagina(args.clima)
    if args.abrir and hasattr(os, "startfile"):
        os.startfile(arq)
    return {"pagina": str(arq)} if args.json else f"Página com as músicas pra ouvir: {arq}"


def _cmd_listar(args):
    ms = [m for m in musicas() if (not args.clima or args.clima in m["climas"]) and (not args.sem_credito or m["licenca"] == "CC0")]
    if args.json:
        return ms[:args.limite]
    climas = sorted({c for m in musicas() for c in m["climas"]})
    return (f"{len(ms)} músicas. Climas: {', '.join(climas)}\n" +
            "\n".join(f"{m['numero']:>4} {m['titulo']} ({m['autor']}) {', '.join(m['climas'])}{' · sem crédito' if m['licenca'] == 'CC0' else ''}" for m in ms[:args.limite]))


def _cmd_baixar(args):
    if bool(args.projeto) == bool(args.pasta):
        raise ErroBora("Diga pra onde vai a música: --projeto \"<nome>\" (vídeo gravado) ou --pasta \"<pasta>\" (cena).")
    pasta = pasta_projeto(args.projeto) / "musica" if args.projeto else Path(args.pasta)
    if args.projeto:
        outras = [a for a in pasta.glob("*") if a.is_file() and a.suffix.lower() in (".mp3", ".wav", ".ogg", ".m4a", ".flac")] if pasta.is_dir() else []
        if outras:
            guardadas = pasta / "outras"
            guardadas.mkdir(exist_ok=True)
            for a in outras:
                shutil.move(str(a), guardadas / a.name)  # o som usa a primeira da pasta: as de antes ficam guardadas, não apagadas
    arq, credito = baixar_musica(args.numero, pasta)
    return {"arquivo": str(arq), "credito": credito} if args.json else f"Música salva em {arq}\nCrédito pra descrição:\n{credito}"


def _cmd_efeitos_baixar(args):
    n = baixar_efeitos()
    return f"Efeitos prontos em {pasta_efeitos()} ({n} baixados agora)."


def _cmd_efeitos_listar(args):
    return "\n".join(f"{k} (1 a {len(v)}): {v[0]['titulo']}" for k, v in efeitos().items())


def _cmd_volume(args):
    from . import som
    from .projeto import carregar
    p = carregar(pasta_projeto(args.projeto))
    ts = som.volume_no_trecho(p, args.de, args.ate, args.volume, limpar=args.limpar)
    if args.json:
        return {"trechos": ts}
    if not ts:
        return "A música fica no mesmo volume no vídeo todo. Rode o som de novo pra valer."
    return ("Trechos da música:\n" + "\n".join(f"  {t['de']:g} s a {t['ate']:g} s: {t['volume']:g}% do volume" for t in ts)
            + "\nRode o som de novo (comando som) pra valer no vídeo. A voz não muda.")


def registrar(sub) -> None:
    s = sub.add_parser("musica", help="músicas grátis pra vídeo monetizado: ouvir, escolher e baixar").add_subparsers(dest="acao", metavar="<ação>", required=True)
    a = s.add_parser("ouvir", help="página com play em todas, pra pessoa escolher o número")
    a.add_argument("--clima")
    a.add_argument("--abrir", action="store_true", help="abre a página no navegador")
    a.set_defaults(funcao=_cmd_ouvir)
    a = s.add_parser("listar", help="as músicas de um clima")
    a.add_argument("--clima")
    a.add_argument("--sem-credito", action="store_true")
    a.add_argument("--limite", type=int, default=40)
    a.set_defaults(funcao=_cmd_listar)
    a = s.add_parser("baixar", help="baixa a música escolhida e anota o crédito")
    a.add_argument("--numero", type=int, required=True)
    a.add_argument("--projeto")
    a.add_argument("--pasta")
    a.set_defaults(funcao=_cmd_baixar)
    a = s.add_parser("volume", help="música mais baixa ou mais alta só num trecho do vídeo, com volta suave (vale no próximo som)")
    a.add_argument("--projeto", required=True)
    a.add_argument("--de", type=float, help="começo do trecho no vídeo cortado (s)")
    a.add_argument("--ate", type=float, help="fim do trecho no vídeo cortado (s)")
    a.add_argument("--volume", type=float, help="em %% do normal: 88 = 12%% mais baixa, 50 = metade, 0 = muda, 120 = 20%% mais alta")
    a.add_argument("--limpar", action="store_true", help="tira todos os trechos (a música volta igual no vídeo todo)")
    a.set_defaults(funcao=_cmd_volume)
    s = sub.add_parser("efeitos", help="efeitos sonoros grátis (risada, porta, dinheiro...)").add_subparsers(dest="acao", metavar="<ação>", required=True)
    s.add_parser("baixar", help="baixa todos, uma vez só (cerca de 15 MB)").set_defaults(funcao=_cmd_efeitos_baixar)
    s.add_parser("listar", help="os efeitos que existem").set_defaults(funcao=_cmd_efeitos_listar)
