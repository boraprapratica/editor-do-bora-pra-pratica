"""Página de revisão dos cortes: HTML estático que abre direto no navegador (file://), sem servidor.

Cada corte ganha dois trechinhos de áudio em revisao/trechos/: como está (com o trecho) e como fica (sem o trecho).
A ideia da página veio de scripts/build-edl-review.mjs do herk-edit-kit, refeita do zero (nenhum código copiado).
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

from .caminhos import rodar

FOLGA_S = 1.0  # áudio antes e depois do corte, nos trechos de revisão
_MINIMO_S = 0.01

NOME_TIPO = {"gaguejo": "gaguejo", "repeticao": "repetição", "comeco_falso": "começo falso", "muleta": "muleta",
             "leitura": "erro achado na leitura"}
NOME_PADRAO = {"cortar": "cortar", "marcar": "marcar (na dúvida, fica)"}


def tempo(s: float) -> str:
    """0:01,6 — minutos:segundos com vírgula."""
    m, r = divmod(max(0.0, s), 60)
    return f"{int(m)}:{r:04.1f}".replace(".", ",")


def num(x: float, casas: int = 1) -> str:
    return f"{x:.{casas}f}".replace(".", ",")


def contexto(palavras: list[dict], corte, n: int = 6) -> tuple[str, str, str]:
    """(antes, cortado, depois): até n palavras de cada lado do corte, da mesma fonte."""
    mesmas = sorted((w for w in palavras if w.get("fonte") == corte.fonte), key=lambda w: w["ini"])
    dentro = [k for k, w in enumerate(mesmas) if corte.ini - 1e-6 <= (w["ini"] + w["fim"]) / 2 <= corte.fim + 1e-6]
    if dentro:
        a, b = dentro[0], dentro[-1]
        cortado = " ".join(w["palavra"] for w in mesmas[a:b + 1])
    else:
        a = b = next((k for k, w in enumerate(mesmas) if w["ini"] >= corte.ini), len(mesmas))
        b -= 1
        cortado = corte.texto
    antes = " ".join(w["palavra"] for w in mesmas[max(0, a - n):a])
    depois = " ".join(w["palavra"] for w in mesmas[b + 1:b + 1 + n])
    return antes, cortado, depois


def recortar_trecho(wav: Path, saida: Path, partes: list[tuple[float, float]]) -> Path:
    """MP3 com as partes [ini, fim] do WAV, emendadas na ordem (fade de 10 ms em cada emenda)."""
    cmd: list = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for a, b in partes:
        cmd += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", wav]
    if len(partes) == 1:
        cmd += ["-map", "0:a"]
    else:
        filtros = [f"[{i}:a]afade=t=in:d=0.01,afade=t=out:st={max(0.0, b - a - 0.01):.3f}:d=0.01[p{i}]"
                   for i, (a, b) in enumerate(partes)]
        juntar = "".join(f"[p{i}]" for i in range(len(partes))) + f"concat=n={len(partes)}:v=0:a=1[a]"
        cmd += ["-filter_complex", ";".join(filtros + [juntar]), "-map", "[a]"]
    cmd += ["-c:a", "libmp3lame", "-b:a", "128k", saida]
    rodar(cmd)
    return saida


def _partes(c, dur: float | None) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    a = max(0.0, c.ini - FOLGA_S)
    b = c.fim + FOLGA_S if dur is None else min(dur, c.fim + FOLGA_S)
    com = [(round(a, 3), round(b, 3))]
    sem = [(round(x, 3), round(y, 3)) for x, y in ((a, c.ini), (c.fim, b)) if y - x > _MINIMO_S]
    return com, sem


_CSS = """
body{font-family:'Segoe UI',Arial,sans-serif;max-width:980px;margin:24px auto;padding:0 16px;color:#222;background:#fafafa}
h1{font-size:26px;margin-bottom:4px}
.resumo{background:#fff;border:1px solid #ddd;border-radius:8px;padding:12px 16px;line-height:1.5}
table{width:100%;border-collapse:collapse;margin-top:16px;background:#fff}
th,td{padding:10px;border-bottom:1px solid #e3e3e3;vertical-align:top;text-align:left}
th{background:#f0f0f0}
.id{font-weight:700;font-size:18px}
.frase{font-size:17px;line-height:1.5}
.frase strong{background:#ffe0e0;color:#b00000;text-decoration:line-through}
.motivo{color:#666;font-size:14px}
.cortar{color:#b00000;font-weight:600}
.marcar{color:#a86400;font-weight:600}
audio{width:240px;display:block;margin:2px 0 8px}
.aviso{color:#a86400}
"""


def gerar(p, cortes: list, *, palavras: list[dict] | None = None, resumo: str = "") -> Path:
    """Escreve revisao/cortes.html e os trechos revisao/trechos/<id>.mp3 e <id>-sem.mp3."""
    rev = p.caminho("revisao")
    trechos = rev / "trechos"
    trechos.mkdir(parents=True, exist_ok=True)
    for velho in trechos.glob("c*.mp3"):
        velho.unlink()
    palavras = palavras or []
    durs = {f.id: (f.info or {}).get("dur") for f in p.fontes}

    linhas = []
    for k, c in enumerate(cortes, 1):
        wav = p.caminho(f"trabalho/audio-{c.fonte}.wav")
        if wav.exists():
            print(f"trecho de áudio {k} de {len(cortes)}…", file=sys.stderr, flush=True)
            com, sem = _partes(c, durs.get(c.fonte))
            recortar_trecho(wav, trechos / f"{c.id}.mp3", com)
            ouvir = (f"Com o trecho<audio controls preload=\"none\" src=\"trechos/{c.id}.mp3\"></audio>")
            if sem:
                recortar_trecho(wav, trechos / f"{c.id}-sem.mp3", sem)
                ouvir += f"Sem o trecho<audio controls preload=\"none\" src=\"trechos/{c.id}-sem.mp3\"></audio>"
        else:
            ouvir = "<span class=\"aviso\">Não achei o áudio de trabalho desta parte. Rode 'transcrever' de novo para ouvir aqui.</span>"
        antes, cortado, depois = contexto(palavras, c)
        frase = (f"…{html.escape(antes)} <strong>{html.escape(cortado)}</strong> {html.escape(depois)}…")
        linhas.append(
            f"<tr id=\"{c.id}\"><td><div class=\"id\">{c.id}</div>{NOME_TIPO.get(c.tipo, c.tipo)}<br>"
            f"<span class=\"{c.padrao}\">{NOME_PADRAO.get(c.padrao, c.padrao)}</span><br>"
            f"em {tempo(c.ini)} ({html.escape(c.fonte)})<br>tira {num(c.fim - c.ini)} s</td>"
            f"<td><div class=\"frase\">{frase}</div><div class=\"motivo\">{html.escape(c.motivo)}</div></td>"
            f"<td>{ouvir}</td></tr>"
        )
    if linhas:
        tabela = ("<table><tr><th>Corte</th><th>Frase (o riscado sai)</th><th>Ouvir</th></tr>\n"
                  + "\n".join(linhas) + "\n</table>")
    else:
        tabela = "<p>Não achei erro nem repetição para cortar.</p>"
    pagina = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>Cortes propostos: {html.escape(p.nome)}</title>
<style>{_CSS}</style>
</head>
<body>
<h1>Cortes propostos</h1>
<p>{html.escape(p.nome)}</p>
<div class="resumo">{html.escape(resumo).replace(chr(10), '<br>')}<br>
Ouça cada corte: o primeiro áudio é como está agora, o segundo é como fica sem o trecho.
Depois responda no chat, por exemplo: <b>pode tudo</b>, <b>c03 mantém, c07 corta</b> ou <b>tudo menos c05</b>.</div>
{tabela}
</body>
</html>
"""
    saida = rev / "cortes.html"
    saida.write_text(pagina, encoding="utf-8")
    return saida
