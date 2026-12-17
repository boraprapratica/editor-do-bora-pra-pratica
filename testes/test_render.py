import dataclasses
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from bora_lib import edl, estilo, legenda, midia, projeto, render
from bora_lib.caminhos import ErroBora, escapar_caminho_filtro
from bora_lib.edl import Segmento
from bora_lib.midia import Info
from conftest import gerar_clipe


# ---------------- ajudantes ----------------

def _info(**kw) -> dict:
    base = dict(arquivo="x.mp4", dur=10.0, w=1280, h=720, fps_num=60, fps_den=1, vfr=False, hdr=False,
                transfer="bt709", faixas_audio=1, sr=48000)
    base.update(kw)
    return base


def _proj_falso(tmp_path, *infos) -> projeto.Projeto:
    fontes = [projeto.Fonte(id=f"f{i + 1}", arquivo=f"x{i}.mp4", info=inf) for i, inf in enumerate(infos)]
    return projeto.Projeto(nome="falso", pasta=tmp_path, canal="c", fontes=fontes)


def _montar_projeto(clipes, trechos, nome="teste") -> projeto.Projeto:
    """Projeto de verdade (BORA_HOME temporário) com edl.json, voz.wav e mix.wav prontos.

    trechos: [(índice da fonte, q_ini, q_fim)]. A voz sai do mesmo cortar_audio do comando 'cortar'.
    """
    p = projeto.criar(nome, "canal", clipes)
    fontes = {f.id: Info(**f.info) for f in p.fontes}
    segs = [Segmento(p.fontes[i].id, a, b) for i, a, b in trechos]
    wavs = {f.id: midia.extrair_wav(Path(f.arquivo), p.caminho(f"trabalho/audio-{f.id}.wav")) for f in p.fontes}
    voz = edl.cortar_audio(segs, wavs, fontes, p.caminho("trabalho/voz.wav"))
    p.caminho("trabalho/edl.json").write_text(
        json.dumps({"segmentos": [dataclasses.asdict(s) for s in segs]}), encoding="utf-8")
    # os planos vêm depois do 'cortar' (a renderização exige os três e recusa plano mais velho que a lista de cortes)
    shutil.copyfile(voz, p.caminho("trabalho/mix.wav"))
    legenda.gerar_ass([], estilo.carregar_preset("bora"), *midia.tamanho_saida(p.fontes[0].info),
                      p.caminho("trabalho/legenda.ass"))
    p.caminho("trabalho/zoom.json").write_text(json.dumps({"plano": []}), encoding="utf-8")
    return p


def _clipe(caminho, size="320x180", fps="60", dur=2, vf=None, saida_extra=()) -> Path:
    """Clipe pequeno (testsrc2 + seno 48 kHz) para os testes que precisam de muitos quadros sem ficar lentos."""
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={fps}:duration={dur}",
           "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={dur}", "-ac", "2", "-c:a", "aac"]
    if vf:
        cmd += ["-vf", vf]
    cmd += [*saida_extra, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(caminho)]
    subprocess.run(cmd, check=True, capture_output=True)
    return Path(caminho)


def _streams(arq) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                        "stream=codec_type,nb_read_frames,width,height,r_frame_rate,avg_frame_rate,duration,"
                        "color_transfer,color_primaries,color_space,sample_rate",
                        "-of", "json", str(arq)], capture_output=True, text=True, check=True, encoding="utf-8")
    return {s["codec_type"]: s for s in json.loads(r.stdout)["streams"]}


def _quadro(arq, n) -> np.ndarray:
    """Luma crua do quadro n (sem conversão de cor, que mudaria com a marcação bt709 da saída), em 320x180."""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(arq), "-vf", f"select=eq(n\\,{n}),extractplanes=y,scale=320:180",
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.uint8).astype(float)


def _cita_pasta_de_fontes_do_sistema(filtro: str) -> bool:
    """O filtro aponta alguma pasta de fontes do sistema? (sem depender de onde fica a pasta temporária do teste)"""
    pastas = estilo.pastas_de_fontes() + [Path(r"C:\Windows\Fonts")]
    return any(escapar_caminho_filtro(pasta).strip("'").lower() in filtro.lower() for pasta in pastas)


def _mais_parecido(saida, n_saida, fonte, candidatos) -> int:
    q = _quadro(saida, n_saida)
    return min(candidatos, key=lambda c: np.abs(_quadro(fonte, c) - q).mean())


# ---------------- versão do ffmpeg (correção adiada da Tarefa 3) ----------------

@pytest.mark.parametrize("texto, maior", [
    ("ffmpeg version 9.0.2-full_build-www.gyan.dev Copyright (c) 2000-2026 the FFmpeg developers", 9),
    ("ffmpeg version n7.1.1 Copyright (c) 2000-2025 the FFmpeg developers", 7),
    ("ffmpeg version 6.1.1-3ubuntu5 Copyright (c) 2000-2023 the FFmpeg developers", 6),
    # versão de teste (git do BtbN, git do gyan): o número não diz nada; None = desconhecida (não é "velha")
    ("ffmpeg version N-110000-g1234abcd56-20250101 Copyright (c) 2000-2025", None),
    ("ffmpeg version 2025-01-01-git-abcdef1234-full_build-www.gyan.dev Copyright", None),
    ("", None),
])
def test_versao_maior_do_ffmpeg(texto, maior):
    assert midia.versao_maior(texto) == maior


@pytest.mark.parametrize("versao, ajuda, flag", [
    # versão desconhecida: pergunta ao próprio ffmpeg se ele ainda tem o -filter_complex_script (o 9 não tem mais)
    ("ffmpeg version N-110000-g1234abcd56-20250101 Copyright", "-filter_complex <graph>  create a complex filtergraph",
     "-/filter_complex"),
    ("ffmpeg version 2025-01-01-git-abcdef1234-full_build-www.gyan.dev", "-filter_complex_script <file>  deprecated",
     "-filter_complex_script"),
    ("ffmpeg version 6.1.1-3ubuntu5 Copyright", "", "-filter_complex_script"),
    ("ffmpeg version 9.0.2-full_build-www.gyan.dev Copyright", "", "-/filter_complex"),
])
def test_script_de_filtro_com_versao_desconhecida(monkeypatch, versao, ajuda, flag):
    chamadas = []

    def falso(cmd, **kw):
        chamadas.append([str(c) for c in cmd])
        return subprocess.CompletedProcess(cmd, 0, versao if "-version" in cmd else ajuda, "")

    monkeypatch.setattr(midia, "rodar", falso)
    midia.flag_script_filtro.cache_clear()
    try:
        assert midia.args_script_filtro("f.txt") == [flag, "f.txt"]
        assert midia.args_script_filtro("g.txt") == [flag, "g.txt"]
    finally:
        midia.flag_script_filtro.cache_clear()
    assert len(chamadas) == (2 if midia.versao_maior(versao) is None else 1)  # a resposta fica guardada
    assert any("-h" in c for c in chamadas) == (midia.versao_maior(versao) is None)


def test_script_de_filtro_no_ffmpeg_daqui_funciona(tmp_path):
    """O ffmpeg instalado aceita a forma escolhida (o 9 não tem mais o -filter_complex_script)."""
    midia.flag_script_filtro.cache_clear()
    script = tmp_path / "f.txt"
    script.write_text("[0:v]null[v]", encoding="utf-8")
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "color=s=32x32:d=0.1",
                        *midia.args_script_filtro(script), "-map", "[v]", "-f", "null", "-"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# ---------------- filtro (sem rodar o ffmpeg) ----------------

def test_montar_filtro_partes_e_ordem(tmp_path):
    p = _proj_falso(tmp_path, _info(),
                    _info(w=3840, h=2160, fps_num=30, fps_den=1, vfr=True, hdr=True, transfer="arib-std-b67"))
    segs = [Segmento("f1", 0, 60), Segmento("f1", 120, 240), Segmento("f2", 30, 90)]
    ass = tmp_path / "pasta Zé" / "legenda.ass"
    zp = "zoompan=z='1+0.12*gte(in_time,0.99)':x='0':y='0':d=1:s=1280x720:fps=60/1"
    fontes = tmp_path / "trabalho" / "fontes"
    f = render.montar_filtro(p, segs, zoom=zp, ass=ass, saida_wh=(1280, 720), previa=False, fontsdir=fontes)
    linhas = f.strip().split(";\n")
    # fps guardado em TODA fonte antes de contar quadros (R3b); tpad: até 0,1 s de quadro repetido se a lista pedir
    # um quadro além do fim; scale+pad sempre (não faz nada quando o tamanho já é o de saída)
    assert linhas[0] == ("[0:v:0]fps=60/1,tpad=stop_mode=clone:stop=6,"
                         "select='between(n,0,59)+between(n,120,239)',setpts=N/FRAME_RATE/TB,"
                         "scale=1280:720:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                         "pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[b0]")
    b1 = linhas[1]
    # VFR: fps guardado ANTES de contar quadros; depois do corte, o fps da 1ª fonte; HDR → SDR; no fim yuv420p
    assert b1.startswith("[1:v:0]fps=30/1,tpad=stop_mode=clone:stop=3,select='between(n,30,89)',"
                         "setpts=N/FRAME_RATE/TB,fps=60/1,")
    assert "scale=1280:720:force_original_aspect_ratio=decrease" in b1 and "pad=1280:720" in b1
    assert render.CADEIA_HDR in b1 and b1.endswith("format=yuv420p[b1]")
    assert b1.index("setsar=1") < b1.index(render.CADEIA_HDR)
    assert linhas[2] == "[b0][b1]concat=n=2:v=1:a=0[junto]"
    fim = linhas[3]
    assert fim.startswith("[junto]" + zp + ",subtitles=" + escapar_caminho_filtro(ass))
    assert f"subtitles={escapar_caminho_filtro(ass)}:fontsdir={escapar_caminho_filtro(fontes)}," in fim
    assert fim.endswith(",format=yuv420p," + render.TAG_BT709 + "[vout]")
    assert len(linhas) == 4
    # sem pasta de fontes do estilo: sem fontsdir (nunca a pasta inteira de fontes do sistema)
    f = render.montar_filtro(p, segs, zoom="", ass=ass, saida_wh=(1280, 720), previa=False)
    assert "fontsdir" not in f
    assert not _cita_pasta_de_fontes_do_sistema(f)


def test_montar_filtro_sem_zoom_sem_legenda_e_previa(tmp_path):
    p = _proj_falso(tmp_path, _info())
    segs = [Segmento("f1", 0, 600)]
    for z in ("", None):
        f = render.montar_filtro(p, segs, zoom=z, ass=None, saida_wh=(1280, 720), previa=False)
        assert "zoompan" not in f and "subtitles" not in f and "trim" not in f
        assert f.strip().endswith("[b0]concat=n=1:v=1:a=0[junto];\n[junto]format=yuv420p," + render.TAG_BT709 + "[vout]")
    f = render.montar_filtro(p, segs, zoom="", ass=None, saida_wh=(1280, 720), previa=True)
    assert f.strip().endswith("[junto]trim=0:60,setpts=PTS-STARTPTS,scale=960:540,format=yuv420p,"
                              + render.TAG_BT709 + "[vout]")
    # vertical: 540 de largura
    pv = _proj_falso(tmp_path, _info(w=1080, h=1920))
    f = render.montar_filtro(pv, segs, zoom="", ass=None, saida_wh=(1080, 1920), previa=True)
    assert "scale=540:960" in f


def test_montar_filtro_volta_na_mesma_fonte_vira_outra_entrada(tmp_path):
    p = _proj_falso(tmp_path, _info(), _info())
    segs = [Segmento("f1", 0, 10), Segmento("f2", 0, 10), Segmento("f1", 50, 60)]
    f = render.montar_filtro(p, segs, zoom="", ass=None, saida_wh=(1280, 720), previa=False)
    assert "[2:v:0]fps=60/1,tpad=stop_mode=clone:stop=6,select='between(n,50,59)'" in f and "concat=n=3:v=1:a=0" in f
    assert [b[0] for b in render.blocos(segs)] == ["f1", "f2", "f1"]


def _maior_corrente(expr: str) -> tuple[int, int]:
    """(maior número de termos somados num mesmo nível de parênteses, profundidade de parênteses)."""
    pilha, maior, fundo = [1], 1, 0
    for c in expr:
        if c == "(":
            pilha.append(1)
            fundo = max(fundo, len(pilha) - 1)
        elif c == ")":
            maior = max(maior, pilha.pop())
        elif c == "+":
            pilha[-1] += 1
    return max(maior, pilha[0]), fundo


def test_soma_em_arvore_fica_rasa():
    # o ffmpeg 9 recusa uma expressão com mais de ~100 níveis (101 between() somados em fila já falham)
    assert render.soma_em_arvore(["a", "b"]) == "a+b"
    termos = [f"t{i}" for i in range(1000)]
    expr = render.soma_em_arvore(termos)
    assert re.findall(r"t\d+", expr) == termos  # todos, uma vez, na ordem
    corrente, fundo = _maior_corrente(expr)
    assert corrente <= render.TERMOS_POR_NIVEL and fundo <= 4
    sel = render.montar_filtro(_proj_falso(Path("."), _info()), [Segmento("f1", 2 * i, 2 * i + 1) for i in range(300)],
                               zoom="", ass=None, saida_wh=(1280, 720), previa=False)
    so_select = re.search(r"select='(.*?)'", sel).group(1)
    assert _maior_corrente(re.sub(r"between\(n,\d+,\d+\)", "x", so_select))[0] <= render.TERMOS_POR_NIVEL


def test_ler_progresso(tmp_path):
    arq = tmp_path / "progresso.txt"
    assert render.porcentagem(arq, 10.0) is None
    arq.write_text("frame=1\nout_time_us=N/A\nprogress=continue\nframe=30\nout_time_us=2500000\n"
                   "out_time=00:00:02.500000\nprogress=continue\n", encoding="utf-8")
    assert render.porcentagem(arq, 10.0) == 25
    arq.write_text("out_time_us=12000000\nprogress=continue\n", encoding="utf-8")
    assert render.porcentagem(arq, 10.0) == 99  # 100% só quando o ffmpeg termina
    # arquivo grande (render longo): só o fim é lido, e o último número vale
    bloco = "frame=1\nfps=0.0\nout_time_us=1000000\nout_time=00:00:01.000000\nprogress=continue\n"
    arq.write_text(bloco * 3000 + "out_time_us=5000000\nprogress=continue\n", encoding="utf-8")
    assert render.porcentagem(arq, 10.0) == 50


# ---------------- render de verdade ----------------

def test_render_frames_exatos(bora_home_tmp, tmp_path):
    clipe = gerar_clipe(tmp_path / "clipe.mp4", fps="60/1", dur=5)
    p = _montar_projeto([clipe], [(0, 0, 60), (0, 120, 240)])
    saida = render.renderizar(p)
    assert saida == p.caminho("entrega/teste.mp4") and saida.exists()
    s = _streams(saida)
    assert int(s["video"]["nb_read_frames"]) == 180
    assert s["video"]["r_frame_rate"] == "60/1"
    assert abs(float(s["video"]["duration"]) - float(s["audio"]["duration"])) < 1 / 60
    assert int(s["audio"]["sample_rate"]) == 48000
    # o conteúdo é o quadro certo (não um vizinho) dos dois lados da junção
    assert _mais_parecido(saida, 59, clipe, [58, 59, 60]) == 59
    assert _mais_parecido(saida, 60, clipe, [119, 120, 121]) == 120
    assert _mais_parecido(saida, 179, clipe, [238, 239]) == 239
    assert p.caminho("trabalho/filtro.txt").exists() and p.caminho("trabalho/render.log").exists()
    assert "progress=end" in p.caminho("trabalho/progresso.txt").read_text(encoding="utf-8")
    assert (p.caminho("entrega/creditos.txt")).exists()
    assert projeto.carregar(p.pasta).etapas.get("final") == "feito"
    assert not list(p.caminho("entrega").glob("*.parcial.mp4"))


def test_render_hdr_vira_bt709(bora_home_tmp, tmp_path):
    clipe = gerar_clipe(tmp_path / "hdr.mp4", fps="30/1", dur=2, hdr=True)
    p = _montar_projeto([clipe], [(0, 0, 60)])
    assert p.fontes[0].info["hdr"]
    saida = render.renderizar(p)
    v = _streams(saida)["video"]
    # marcado de verdade (no ffmpeg 9 só as opções -color_trc/-color_primaries não chegam ao arquivo)
    assert (v.get("color_transfer"), v.get("color_primaries"), v.get("color_space")) == ("bt709", "bt709", "bt709")
    assert int(v["nb_read_frames"]) == 60
    assert render.CADEIA_HDR in p.caminho("trabalho/filtro.txt").read_text(encoding="utf-8")


def test_render_vfr_normaliza_fps(bora_home_tmp, tmp_path):
    clipe = gerar_clipe(tmp_path / "vfr.mp4", vfr=True, dur=4)
    i = dataclasses.asdict(midia.sondar(clipe))
    assert i["vfr"]
    total = int(round(i["dur"] * i["fps_num"] / i["fps_den"]))  # quadros no fps guardado (o mesmo da lista de cortes)
    p = _montar_projeto([clipe], [(0, 0, total // 2 - 5), (0, total // 2 + 5, total)])
    saida = render.renderizar(p)
    v = _streams(saida)["video"]
    assert v["r_frame_rate"] == f"{i['fps_num']}/{i['fps_den']}"
    assert v["avg_frame_rate"] == f"{i['fps_num']}/{i['fps_den']}"
    assert int(v["nb_read_frames"]) == total - 10


def test_render_mais_de_100_trechos(bora_home_tmp, tmp_path):
    """Lista de cortes de verdade tem centenas de trechos por fonte: o select tem que aceitar (C1)."""
    clipe = _clipe(tmp_path / "muitos.mp4", size="160x90", fps="60", dur=11)
    p = _montar_projeto([clipe], [(0, 2 * i, 2 * i + 1) for i in range(320)])
    saida = render.renderizar(p)
    s = _streams(saida)
    assert int(s["video"]["nb_read_frames"]) == 320
    assert abs(float(s["video"]["duration"]) - float(s["audio"]["duration"])) < 1 / 60
    assert _mais_parecido(saida, 300, clipe, [598, 599, 600, 601, 602]) == 600


def test_render_quadros_perdidos_nao_desalinham(bora_home_tmp, tmp_path):
    """Arquivo marcado como 60 fps constante, mas com quadros faltando (0,4%): o quadro N da saída é o do tempo N/60."""
    original = _clipe(tmp_path / "original.mp4", fps="60", dur=10)
    falhado = tmp_path / "falhado.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(original), "-vf", "select='not(eq(mod(n,250),249))'",
                    "-fps_mode", "passthrough", "-c:v", "libx264", "-qp", "0", "-preset", "ultrafast",
                    "-c:a", "copy", str(falhado)], check=True, capture_output=True)
    i = midia.sondar(falhado)
    assert not i.vfr and (i.fps_num, i.fps_den) == (60, 1)  # o sondar acha que é CFR
    p = _montar_projeto([falhado], [(0, 0, 600)])
    saida = render.renderizar(p)
    # 9,0 s: já passou por 2 quadros perdidos (249 e 499); sem fps= antes do select, sairia o quadro 542
    assert _mais_parecido(saida, 540, original, [538, 539, 540, 541, 542]) == 540
    assert abs(float(_streams(saida)["video"]["duration"]) - 10.0) < 1 / 60


def test_render_video_girado(bora_home_tmp, tmp_path):
    """Celular em pé: o arquivo é 320x180 com rotação 90; o ffmpeg desvira, então a saída é 180x320 (I3)."""
    deitado = _clipe(tmp_path / "deitado.mp4", fps="30", dur=1)
    girado = tmp_path / "girado.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-display_rotation", "90", "-i", str(deitado), "-c", "copy",
                    str(girado)], check=True, capture_output=True)
    p = _montar_projeto([girado, deitado], [(0, 0, 30), (1, 0, 30)])
    assert (p.fontes[0].info["w"], p.fontes[0].info["h"]) == (180, 320)
    saida = render.renderizar(p)
    s = _streams(saida)
    assert (s["video"]["width"], s["video"]["height"]) == (180, 320)
    assert int(s["video"]["nb_read_frames"]) == 60
    # o primeiro trecho não ficou espremido: é igual ao vídeo desvirado pelo próprio ffmpeg
    assert np.abs(_quadro(saida, 10) - _quadro(girado, 10)).mean() < 6


def test_render_fontes_com_fps_e_tamanho_diferentes(bora_home_tmp, tmp_path):
    """2ª fonte: 30 fps, 640x480 (4:3) e HDR → vira 60 fps, 1280x720 com barras e bt709 antes do concat."""
    a = gerar_clipe(tmp_path / "a.mp4", fps="60/1", dur=2)
    b = tmp_path / "b.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x480:rate=30:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=2",
                    "-vf", "setparams=color_trc=arib-std-b67:color_primaries=bt2020:colorspace=bt2020nc",
                    "-ac", "2", "-c:a", "aac", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(b)],
                   check=True, capture_output=True)
    p = _montar_projeto([a, b], [(0, 0, 60), (1, 0, 30)])
    saida = render.renderizar(p)
    s = _streams(saida)
    assert (s["video"]["width"], s["video"]["height"]) == (1280, 720)
    assert s["video"]["r_frame_rate"] == "60/1"
    assert int(s["video"]["nb_read_frames"]) == 120  # 1 s de cada, tudo a 60 fps
    assert abs(float(s["video"]["duration"]) - float(s["audio"]["duration"])) < 1 / 60


def test_render_caminho_com_acento(bora_home_tmp, tmp_path):
    import bora
    clipe = gerar_clipe(tmp_path / "vídeo do Zé.mp4", fps="30/1", dur=3)
    p = _montar_projeto([clipe], [(0, 0, 30), (0, 45, 90)], nome="Vídeo do Zé")
    assert "Zé" in str(p.pasta)
    est = estilo.carregar_preset("bora")
    palavras = [{"palavra": "ação", "ini": 0.1, "fim": 0.5}, {"palavra": "coração", "ini": 0.6, "fim": 1.1},
                {"palavra": "pão", "ini": 1.2, "fim": 1.8}]
    legenda.gerar_ass(palavras, est, 1280, 720, p.caminho("trabalho/legenda.ass"))
    plano = [{"ini": 0.0, "fim": 1.0, "z": 1.0}, {"ini": 1.0, "fim": 2.5, "z": 1.12}]
    p.caminho("trabalho/zoom.json").write_text(json.dumps({"plano": plano, "w": 1, "h": 1, "fps": [1, 1]}),
                                              encoding="utf-8")
    assert bora.main(["finalizar", "--projeto", "Vídeo do Zé"]) == 0
    saida = p.caminho("entrega/video-do-ze.mp4")
    s = _streams(saida)
    assert int(s["video"]["nb_read_frames"]) == 75
    # fonte SDR sem marcação + zoompan (que cria quadros novos): a saída continua marcada bt709
    v = s["video"]
    assert (v.get("color_transfer"), v.get("color_primaries"), v.get("color_space")) == ("bt709", "bt709", "bt709")
    filtro = p.caminho("trabalho/filtro.txt").read_text(encoding="utf-8")
    # o zoom é refeito com o tamanho e o fps daqui, não com os valores guardados no zoom.json
    assert "s=1280x720:fps=30/1" in filtro and filtro.index("zoompan") < filtro.index("subtitles")
    assert "Zé" in filtro
    assert p.caminho("entrega/creditos.txt").read_text(encoding="utf-8").strip()
    # só a fonte do estilo vai para a legenda, não a pasta inteira de fontes do sistema (R6)
    assert not _cita_pasta_de_fontes_do_sistema(filtro)
    assert re.findall(r"fontsdir=('[^']*')", filtro) in ([], [escapar_caminho_filtro(p.caminho("trabalho/fontes"))])
    if render.arquivos_da_fonte(est.legenda.fonte):
        assert f"fontsdir={escapar_caminho_filtro(p.caminho('trabalho/fontes'))}" in filtro
        assert [f.name.lower() for f in p.caminho("trabalho/fontes").iterdir()] == ["bahnschrift.ttf"]
    log = p.caminho("trabalho/render.log").read_text(encoding="utf-8", errors="replace")
    assert log.count("Loading font file") <= 4


def test_previa_540p_60s(bora_home_tmp, tmp_path, capsys):
    import bora
    # 62 s a 10 fps: passa de 1 minuto sem deixar o teste lento
    clipe = gerar_clipe(tmp_path / "longo.mp4", fps="10/1", dur=62)
    p = _montar_projeto([clipe], [(0, 0, 620)])
    p.caminho("trabalho/mix.wav").unlink()  # a prévia usa a voz, não precisa do som final
    assert bora.main(["--json", "previa", "--projeto", "teste"]) == 0
    saida = Path(json.loads(capsys.readouterr().out)["arquivo"])  # o progresso vai pro stderr, o JSON fica limpo
    assert saida == p.caminho("revisao/previa.mp4")
    s = _streams(saida)
    assert (s["video"]["width"], s["video"]["height"]) == (960, 540)
    assert int(s["video"]["nb_read_frames"]) == 600
    assert abs(float(s["audio"]["duration"]) - 60.0) < 0.05
    assert projeto.carregar(p.pasta).etapas.get("previa") == "feito"
    # R20.10: a prévia tem os próprios arquivos de trabalho (rodar junto com o finalizar não mistura nada)
    trab = p.caminho("trabalho")
    assert all((trab / n).exists() for n in ("filtro-previa.txt", "progresso-previa.txt", "render-previa.log"))
    assert not any((trab / n).exists() for n in ("filtro.txt", "progresso.txt", "render.log"))


# ---------------- problemas que a pessoa resolve ----------------

def test_render_sem_espaco_no_disco(bora_home_tmp, tmp_path, monkeypatch):
    clipe = gerar_clipe(tmp_path / "c.mp4", fps="30/1", dur=1)
    p = _montar_projeto([clipe], [(0, 0, 30)])
    monkeypatch.setattr(render, "espaco_livre", lambda pasta: 10 * 1024 * 1024)
    with pytest.raises(ErroBora) as e:
        render.renderizar(p)
    assert "espaço" in str(e.value)
    assert not p.caminho("entrega/teste.mp4").exists()


def test_estimativa_de_disco():
    mb = 1024 * 1024
    # 10 min de 1080p60 no CRF 18: pode passar de 15 Mbit/s em cena com muito movimento
    assert render.estimar_bytes(1920, 1080, 60, 600) > 1000 * mb
    assert render.estimar_bytes(1920, 1080, 30, 600) > 500 * mb
    assert render.estimar_bytes(960, 540, 60, 60, previa=True) < 60 * mb


def test_disco_cheio_no_meio_vira_mensagem(tmp_path):
    cmd = [sys.executable, "-c", "import sys; sys.stderr.write('x' * 2000 + '\\n[out#0/mp4] Error writing trailer: "
           "No space left on device\\n'); sys.exit(1)"]
    with pytest.raises(ErroBora) as e:
        render._executar(cmd, progresso=tmp_path / "p.txt", log=tmp_path / "render.log", total_s=10)
    assert "disco" in str(e.value) and "encheu" in str(e.value)


def test_erro_com_linha_enorme_e_cortado(tmp_path):
    cmd = [sys.executable, "-c", "import sys; sys.stderr.write('y' * 5000 + '\\nfalhou\\n'); sys.exit(1)"]
    with pytest.raises(ErroBora) as e:
        render._executar(cmd, progresso=tmp_path / "p.txt", log=tmp_path / "render.log", total_s=10)
    assert "falhou" in str(e.value)
    assert max(len(linha) for linha in str(e.value).splitlines()) <= 301


def test_fontes_do_estilo_vao_pra_pasta_do_trabalho(tmp_path):
    def ass(fonte):
        arq = tmp_path / "leg.ass"
        arq.write_text("[V4+ Styles]\nFormat: Name, Fontname, Fontsize\n"
                       f"Style: Padrao,{fonte},52,&H00FFFFFF,-1\n\n[Events]\n", encoding="utf-8")
        return arq
    destino = tmp_path / "trabalho" / "fontes"
    assert render.preparar_fontes(ass("Fonte Que Não Existe"), destino) is None
    if not render.arquivos_da_fonte("Segoe UI"):
        pytest.skip("sem as fontes do Windows nesta máquina")
    assert render.preparar_fontes(ass("Segoe UI"), destino) == destino
    assert sorted(f.name.lower() for f in destino.iterdir()) == ["segoeui.ttf", "segoeuib.ttf"]
    # troca de estilo: a pasta fica só com a fonte nova
    assert render.preparar_fontes(ass("Impact"), destino) == destino
    assert [f.name.lower() for f in destino.iterdir()] == ["impact.ttf"]
    # nome fora da lista conhecida: procura o arquivo pelo nome nas pastas de fontes
    if (Path(render.pastas_de_fontes()[0]) / "arial.ttf").exists():
        assert "arial.ttf" in [f.name.lower() for f in render.arquivos_da_fonte("Arial")]


def test_render_erro_do_ffmpeg_vira_mensagem(bora_home_tmp, tmp_path, monkeypatch):
    clipe = gerar_clipe(tmp_path / "c.mp4", fps="30/1", dur=1)
    p = _montar_projeto([clipe], [(0, 0, 30)])
    monkeypatch.setattr(render, "montar_filtro", lambda *a, **k: "[0:v:0]filtro_que_nao_existe[vout]\n")
    with pytest.raises(ErroBora) as e:
        render.renderizar(p)
    assert "render.log" in str(e.value) and "filtro_que_nao_existe" in str(e.value)
    assert not list(p.caminho("entrega").glob("*.mp4"))
    assert projeto.carregar(p.pasta).etapas.get("final") == "erro"


def test_finalizar_sem_som_avisa(bora_home_tmp, tmp_path):
    import bora
    clipe = gerar_clipe(tmp_path / "c.mp4", fps="30/1", dur=1)
    p = _montar_projeto([clipe], [(0, 0, 30)])
    p.caminho("trabalho/mix.wav").unlink()
    with pytest.raises(ErroBora) as e:
        render.renderizar(p)
    assert "som" in str(e.value)
    assert bora.main(["finalizar", "--projeto", "teste"]) == 2


# ---------------- planos velhos ou faltando (I3) ----------------

def _envelhecer(arq: Path, segundos: float = 60) -> None:
    import os
    st = arq.stat()
    os.utime(arq, (st.st_atime - segundos, st.st_mtime - segundos))


@pytest.mark.parametrize("arquivo, comando", [("trabalho/legenda.ass", "legendar"), ("trabalho/zoom.json", "zoom"),
                                               ("trabalho/mix.wav", "som")])
def test_render_exige_os_planos(bora_home_tmp, tmp_path, arquivo, comando):
    # sem a legenda o vídeo saía sem legenda, calado; sem o zoom, sem zoom
    clipe = gerar_clipe(tmp_path / "c.mp4", fps="30/1", dur=1)
    p = _montar_projeto([clipe], [(0, 0, 30)])
    p.caminho(arquivo).unlink()
    with pytest.raises(ErroBora) as e:
        render.renderizar(p)
    assert comando in str(e.value)
    assert not list(p.caminho("entrega").glob("*.mp4"))


@pytest.mark.parametrize("arquivo, comando", [("trabalho/legenda.ass", "legendar"), ("trabalho/zoom.json", "zoom"),
                                               ("trabalho/mix.wav", "som")])
def test_render_recusa_plano_mais_velho_que_os_cortes(bora_home_tmp, tmp_path, arquivo, comando):
    # aprovar + cortar de novo e o render usava a legenda, o zoom e o som do corte anterior
    clipe = gerar_clipe(tmp_path / "c.mp4", fps="30/1", dur=1)
    p = _montar_projeto([clipe], [(0, 0, 30)])
    _envelhecer(p.caminho(arquivo))
    with pytest.raises(ErroBora) as e:
        render.renderizar(p)
    assert comando in str(e.value) and "cortar" in str(e.value)


def test_render_recusa_som_de_outro_tamanho(bora_home_tmp, tmp_path):
    clipe = gerar_clipe(tmp_path / "c.mp4", fps="30/1", dur=2)
    p = _montar_projeto([clipe], [(0, 0, 30)])
    outro = _montar_projeto([clipe], [(0, 0, 45)], nome="outro")  # 1,5 s de som para 1,0 s de vídeo
    shutil.copyfile(outro.caminho("trabalho/mix.wav"), p.caminho("trabalho/mix.wav"))
    with pytest.raises(ErroBora) as e:
        render.renderizar(p)
    assert "som" in str(e.value)
    shutil.copyfile(outro.caminho("trabalho/voz.wav"), p.caminho("trabalho/voz.wav"))
    with pytest.raises(ErroBora) as e:
        render.renderizar(p, previa=True)
    assert "cortar" in str(e.value)


def test_creditos_de_musica_so_com_musica_misturada(bora_home_tmp, tmp_path):
    # R20.6: com um arquivo em musica/ o vídeo final dava crédito de música mesmo com o estilo sem música
    # (ou com a música posta depois do 'som', fora da mistura)
    clipe = gerar_clipe(tmp_path / "c.mp4", fps="30/1", dur=1)
    p = _montar_projeto([clipe], [(0, 0, 30)])
    estilo.salvar("canal", dataclasses.replace(estilo.carregar_preset("bora"), musica=False))
    p.caminho("musica/faixa.mp3").write_bytes(b"x")
    p.caminho("musica/creditos.txt").write_text("Música: Fulano - Canção\n", encoding="utf-8")
    render.renderizar(p)
    assert p.caminho("entrega/creditos.txt").read_text(encoding="utf-8").strip() == render.SEM_MUSICA
    # estilo com música, mas o som foi feito sem ela (som.json sem música): sem crédito
    estilo.salvar("canal", dataclasses.replace(estilo.carregar_preset("bora"), musica=True))
    p.caminho("trabalho/som.json").write_text(json.dumps({"musica": None}), encoding="utf-8")
    render.renderizar(p)
    assert p.caminho("entrega/creditos.txt").read_text(encoding="utf-8").strip() == render.SEM_MUSICA
    p.caminho("trabalho/som.json").write_text(json.dumps({"musica": "faixa.mp3"}), encoding="utf-8")
    render.renderizar(p)
    assert "Fulano" in p.caminho("entrega/creditos.txt").read_text(encoding="utf-8")


def _rgb_do_meio(arq) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(arq), "-frames:v", "1", "-vf",
                        "crop=32:32,scale=1:1:flags=area,format=rgb24", "-f", "rawvideo", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.uint8).astype(int)


@pytest.mark.parametrize("matriz, faixa, tamanho", [("bt601", "pc", "320x180"), ("bt601", "tv", "640x480"),
                                                    ("bt709", "pc", "320x180")])
def test_render_converte_cor_bt601_e_faixa_cheia(bora_home_tmp, tmp_path, matriz, faixa, tamanho):
    # R20.7: fonte SDR em bt601 (câmera, celular antigo) ou faixa cheia (webcam MJPEG) só era marcada bt709: as cores
    # e o contraste mudavam. Agora converte de verdade antes de marcar.
    clipe = tmp_path / f"cor {matriz} {faixa}.mp4"
    marca = ["-colorspace", "bt470bg" if matriz == "bt601" else "bt709", "-color_range", faixa]
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=0x2060C0:s={tamanho}:r=30:d=1",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
                    "-vf", f"scale=out_color_matrix={matriz}:out_range={faixa},format=yuv420p", *marca,
                    "-c:v", "libx264", "-qp", "0", "-preset", "ultrafast", "-ac", "2", "-c:a", "aac", str(clipe)],
                   check=True, capture_output=True)
    fonte = _rgb_do_meio(clipe)
    assert np.abs(fonte - [32, 96, 192]).max() <= 3  # a fonte decodificada pelas próprias marcas
    p = _montar_projeto([clipe], [(0, 0, 30)])
    assert p.fontes[0].info["faixa_cor"] == faixa
    saida = render.renderizar(p)
    v = _streams(saida)["video"]
    assert v.get("color_space") == "bt709"
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=color_range", "-select_streams", "v",
                        "-of", "csv=p=0", str(saida)], capture_output=True, text=True, check=True)
    assert r.stdout.strip() == "tv"
    assert np.abs(_rgb_do_meio(saida) - fonte).max() <= 3, (_rgb_do_meio(saida), fonte)


def test_legenda_some_enquanto_o_texto_grande_esta_na_tela(tmp_path):
    from bora_lib.render import legenda_sem_os_textos
    ass = tmp_path / "legenda.ass"
    ass.write_text("[Events]\nDialogue: 0,0:00:01.00,0:00:02.00,Leg,,0,0,0,,ANTES\n"
                   "Dialogue: 0,0:00:32.50,0:00:33.10,Leg,,0,0,0,,DE NOVEMBRO\n"
                   "Dialogue: 0,0:00:36.00,0:00:37.00,Leg,,0,0,0,,DEPOIS\n", encoding="utf-8")
    saida = legenda_sem_os_textos(ass, [(32.7, 35.2)], tmp_path / "com-textos.ass")
    texto = saida.read_text(encoding="utf-8")
    assert "ANTES" in texto and "DEPOIS" in texto and "NOVEMBRO" not in texto
    assert legenda_sem_os_textos(ass, [], tmp_path / "x.ass") == ass
