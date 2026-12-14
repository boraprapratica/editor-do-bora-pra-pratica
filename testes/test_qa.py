import dataclasses
import json
import subprocess
from pathlib import Path

import pytest

from bora_lib import midia, projeto, qa, transcricao
from bora_lib.caminhos import ErroBora


def _ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True, capture_output=True)


def _clipe(caminho, dur=3, fps=25, vol=1.0, preto=None):
    """Clipe 320x180 com seno; preto=(ini, fim) pinta esse trecho de preto."""
    vf = "format=yuv420p" if not preto else f"drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,{preto[0]},{preto[1]})',format=yuv420p"
    _ff("-f", "lavfi", "-i", f"testsrc2=size=320x180:rate={fps}:duration={dur}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={dur}",
        "-af", f"volume={vol}", "-vf", vf, "-ac", "2", "-c:a", "aac", "-c:v", "libx264", "-preset", "ultrafast", caminho)
    return Path(caminho)


def _proj(tmp_path):
    return projeto.Projeto(nome="falso", pasta=tmp_path / "proj", canal="c")


def test_revisar_detecta_preto(tmp_path):
    mp4 = _clipe(tmp_path / "a.mp4", dur=4, vol=0.5, preto=(1, 2.2))
    r = qa.revisar(_proj(tmp_path), mp4, checar_juncoes=False)
    assert any("preto" in x.lower() for x in r["problemas"])
    assert (tmp_path / "proj" / "revisao" / "relatorio.md").exists()


def test_revisar_lufs_fora(tmp_path):
    mp4 = _clipe(tmp_path / "a.mp4", vol=0.01)
    r = qa.revisar(_proj(tmp_path), mp4, checar_juncoes=False)
    assert any("volume" in x.lower() for x in r["problemas"])
    assert r["lufs"] < -20


def test_revisar_video_ok_sem_problema_de_preto(tmp_path):
    mp4 = _clipe(tmp_path / "a.mp4", vol=0.5)
    r = qa.revisar(_proj(tmp_path), mp4, checar_juncoes=False)
    assert not any("preto" in x.lower() for x in r["problemas"])
    assert abs(r["dif_av_s"]) < 0.1


def _proj_com_juncao(tmp_path, monkeypatch, achadas):
    clipe = _clipe(tmp_path / "fonte.mp4", dur=6)
    info = dataclasses.asdict(midia.sondar(clipe))
    p = projeto.Projeto(nome="falso", pasta=tmp_path / "proj", canal="c",
                        fontes=[projeto.Fonte(id="f1", arquivo=str(clipe), info=info)])
    (p.pasta / "trabalho").mkdir(parents=True)
    # 1 s + 2 s coladas: a junção fica em 1,0 s
    (p.pasta / "trabalho" / "edl.json").write_text(json.dumps({"segmentos": [
        {"fonte": "f1", "q_ini": 0, "q_fim": 25}, {"fonte": "f1", "q_ini": 50, "q_fim": 100}]}), encoding="utf-8")
    pal = [{"palavra": "casa", "ini": 0.5, "fim": 0.9}, {"palavra": "Grande!", "ini": 1.1, "fim": 1.5},
           {"palavra": "longe", "ini": 2.5, "fim": 2.9}]
    (p.pasta / "trabalho" / "palavras-saida.json").write_text(json.dumps(pal), encoding="utf-8")
    chamadas = []

    def falso(wav, saida, **kw):
        chamadas.append((Path(wav), kw))
        assert Path(wav).exists()
        return [{"palavra": w, "ini": 0.0, "fim": 0.1, "prob": 1.0} for w in achadas]

    monkeypatch.setattr(transcricao, "carregar_modelo", lambda *a, **k: object())
    monkeypatch.setattr(transcricao, "transcrever_fonte", falso)
    final = _clipe(tmp_path / "final.mp4", dur=3, vol=0.5)  # 3 s: o tamanho do vídeo cortado (1 s + 2 s)
    return p, final, chamadas


def test_juncao_palavra_comida(tmp_path, monkeypatch):
    p, final, chamadas = _proj_com_juncao(tmp_path, monkeypatch, ["casa"])
    r = qa.revisar(p, final, checar_juncoes=True)
    comidas = [x for x in r["problemas"] if "palavra comida" in x]
    assert len(comidas) == 1 and "0:01" in comidas[0] and "grande" in comidas[0].lower()
    assert len(chamadas) == 2  # a emenda e o vídeo inteiro
    assert (p.pasta / "revisao" / "juncoes" / "j001.jpg").exists()
    assert "palavra comida" in (p.pasta / "revisao" / "relatorio.md").read_text(encoding="utf-8")


def test_juncao_tudo_certo_e_tolera_erro_de_grafia(tmp_path, monkeypatch):
    p, final, _ = _proj_com_juncao(tmp_path, monkeypatch, ["casa", "grandi"])
    r = qa.revisar(p, final, checar_juncoes=True)
    assert not [x for x in r["problemas"] if "palavra comida" in x]


def test_juncao_sem_modelo_vira_aviso(tmp_path, monkeypatch):
    p, final, chamadas = _proj_com_juncao(tmp_path, monkeypatch, [])

    def sem_modelo(*a, **k):
        raise ErroBora("Preciso baixar o modelo ... --permitir-download.")

    monkeypatch.setattr(transcricao, "carregar_modelo", sem_modelo)
    r = qa.revisar(p, final, checar_juncoes=True)
    assert not chamadas
    assert any("permitir-download" in x for x in r["avisos"])
    assert (p.pasta / "revisao" / "juncoes" / "j001.jpg").exists()


def test_distancia_e_comparacao():
    assert qa._achou("grande", ["grandi"])
    assert not qa._achou("sim", ["som"])  # curta: só igual
    assert qa._achou("sim", ["sim"])


def test_forma_falada_e_a_mesma_palavra():
    # caso real (teste de ponta a ponta): a transcrição do vídeo inteiro escreveu "estou" e a da janela da junção,
    # com o mesmo áudio, escreveu "tô"; a revisão acusou "palavra comida" sem nada comido
    n = qa.normalizar
    assert qa._achou(n("estou"), [n(w) for w in "o que eu tô falando".split()])
    assert qa._achou(n("tava"), [n("estava")])
    assert qa._achou(n("está"), [n("tá")])
    assert qa._achou(n("você"), [n("cê")])
    assert not qa._achou(n("estou"), [n("tá")])  # forma falada de outra palavra não vale


def test_palavra_fraca_nao_conta_mas_de_conteudo_sim(tmp_path, monkeypatch):
    p, final, _ = _proj_com_juncao(tmp_path, monkeypatch, [])
    pal = [{"palavra": "é", "ini": 0.8, "fim": 0.95}, {"palavra": "Grande!", "ini": 1.1, "fim": 1.5}]
    (p.pasta / "trabalho" / "palavras-saida.json").write_text(json.dumps(pal), encoding="utf-8")
    r = qa.revisar(p, final, checar_juncoes=True)
    comidas = [x for x in r["problemas"] if "palavra comida" in x]
    assert len(comidas) == 1 and "rande" in comidas[0]


def test_ok_e_veredito(tmp_path, monkeypatch):
    monkeypatch.setattr(qa, "medir_lufs", lambda a: (-14.0, -2.0))
    (tmp_path / "b").mkdir()
    p, final, _ = _proj_com_juncao(tmp_path, monkeypatch, ["casa", "grande"])
    r = qa.revisar(p, final, checar_juncoes=True)
    assert r["ok"] is True
    assert (p.pasta / "revisao" / "relatorio.md").read_text(encoding="utf-8").splitlines()[2] == "Tudo certo."
    p2, final2, _ = _proj_com_juncao(tmp_path / "b", monkeypatch, ["casa"])
    r2 = qa.revisar(p2, final2, checar_juncoes=True)
    assert r2["ok"] is False


def test_cli_veredito(tmp_path, monkeypatch, bora_home_tmp, capsys):
    from bora_lib.caminhos import pasta_projeto
    monkeypatch.setattr(qa, "medir_lufs", lambda a: (-14.0, -2.0))
    p, final, _ = _proj_com_juncao(tmp_path, monkeypatch, ["casa"])
    p2 = projeto.Projeto(nome="Meu video", pasta=pasta_projeto("Meu video"), canal="c", fontes=p.fontes)
    p2.salvar()
    (p2.pasta / "trabalho").mkdir(exist_ok=True)
    for n in ("edl.json", "palavras-saida.json"):
        (p2.pasta / "trabalho" / n).write_text((p.pasta / "trabalho" / n).read_text(encoding="utf-8"), encoding="utf-8")
    (p2.pasta / "entrega").mkdir()
    (p2.pasta / "entrega" / "meu-video.mp4").write_bytes(final.read_bytes())
    import argparse
    ap = argparse.ArgumentParser()
    qa.registrar(ap.add_subparsers())
    args = ap.parse_args(["revisar", "--projeto", "Meu video"])
    args.json = False
    out = qa._cmd_revisar(args)
    assert out.splitlines()[0] == "1 problema — veja revisao/relatorio.md"
    # --json curto: sem a lista de folhas (uma por emenda; vídeo longo tem centenas e gasta o limite) e com tempos
    # arredondados; as folhas ficam em pasta_juncoes, uma por emenda, na ordem de tempos_juncoes (j001.jpg, ...)
    args.json = True
    r = qa._cmd_revisar(args)
    assert "folhas_juncoes" not in r and r["ok"] is False
    assert r["pasta_juncoes"].endswith("juncoes") and (Path(r["pasta_juncoes"]) / "j001.jpg").exists()
    assert all(t == round(t, 3) for t in r["tempos_juncoes"]) and len(r["tempos_juncoes"]) == 1


def test_duas_juncoes_proximas_nao_duplicam(tmp_path, monkeypatch):
    p, final, chamadas = _proj_com_juncao(tmp_path, monkeypatch, [])
    # 3 trechos: junções em 1,0 s e 1,8 s; "Grande" fica entre as duas
    (p.pasta / "trabalho" / "edl.json").write_text(json.dumps({"segmentos": [
        {"fonte": "f1", "q_ini": 0, "q_fim": 25}, {"fonte": "f1", "q_ini": 50, "q_fim": 70},
        {"fonte": "f1", "q_ini": 100, "q_fim": 125}]}), encoding="utf-8")
    pal = [{"palavra": "Grande!", "ini": 1.2, "fim": 1.6}]
    (p.pasta / "trabalho" / "palavras-saida.json").write_text(json.dumps(pal), encoding="utf-8")
    r = qa.revisar(p, final, checar_juncoes=True)
    assert len(chamadas) >= 1
    assert len([x for x in r["problemas"] if "palavra comida" in x]) == 1


def test_revisar_e_thumb_recusam_video_mais_velho_que_os_cortes(tmp_path, monkeypatch, bora_home_tmp):
    # I3: depois de cortar de novo, revisar e thumb mapeavam a lista de cortes nova num MP4 do corte anterior
    import os

    import bora
    from bora_lib.caminhos import pasta_projeto
    p, final, _ = _proj_com_juncao(tmp_path, monkeypatch, ["casa", "grande"])
    p2 = projeto.Projeto(nome="Meu video", pasta=pasta_projeto("Meu video"), canal="c", fontes=p.fontes)
    p2.salvar()
    (p2.pasta / "trabalho").mkdir(exist_ok=True)
    (p2.pasta / "entrega").mkdir()
    mp4 = p2.pasta / "entrega" / "meu-video.mp4"
    mp4.write_bytes(final.read_bytes())
    for n in ("edl.json", "palavras-saida.json"):
        (p2.pasta / "trabalho" / n).write_text((p.pasta / "trabalho" / n).read_text(encoding="utf-8"), encoding="utf-8")
    st = mp4.stat()
    os.utime(mp4, (st.st_atime - 60, st.st_mtime - 60))  # o MP4 ficou de antes da lista de cortes
    for cmd in (["revisar", "--projeto", "Meu video", "--sem-juncoes"], ["thumb", "--projeto", "Meu video"],
                ["thumb", "--projeto", "Meu video", "--tempo", "0:01.0"]):
        assert bora.main(cmd) == 2, cmd
    assert not (p2.pasta / "revisao" / "relatorio.md").exists()


def test_juncao_usa_o_modelo_da_transcricao(tmp_path, monkeypatch, bora_home_tmp):
    # I5: a revisão sempre abria o 'small', mesmo com o projeto transcrito no 'medium' (e só ele baixado)
    p, final, _ = _proj_com_juncao(tmp_path, monkeypatch, ["casa", "grande"])
    p.modelo_transcricao = "medium"
    (bora_home_tmp / "modelos" / "models--Systran--faster-whisper-medium").mkdir(parents=True)
    pedidos = []
    monkeypatch.setattr(transcricao, "carregar_modelo", lambda nome="small", permitir=False: pedidos.append((nome, permitir)) or object())
    qa.revisar(p, final, checar_juncoes=True)
    assert pedidos == [("medium", False)]
    # sem o modelo gravado, usa o que estiver no disco
    p.modelo_transcricao = ""
    pedidos.clear()
    qa.revisar(p, final, checar_juncoes=True)
    assert pedidos == [("medium", False)]


def test_sem_modelo_o_aviso_cita_um_comando_que_existe(tmp_path, monkeypatch, bora_home_tmp):
    # I5: o aviso mandava rodar com --permitir-download, que o revisar não tinha
    import bora
    p, final, _ = _proj_com_juncao(tmp_path, monkeypatch, [])

    def sem_modelo(*a, **k):
        raise ErroBora("falta o modelo")

    monkeypatch.setattr(transcricao, "carregar_modelo", sem_modelo)
    r = qa.revisar(p, final, checar_juncoes=True)
    aviso = next(a for a in r["avisos"] if "modelo" in a)
    assert "revisar" in aviso and "--permitir-download" in aviso
    args = bora.criar_parser().parse_args(["revisar", "--projeto", "x", "--permitir-download"])
    assert args.permitir_download is True


# ---------------- queda de áudio e flash (I7, passo 13 do desenho) ----------------

def _final_com_buraco(caminho, buraco):
    """3 s de imagem e de um tom contínuo, com silêncio total no intervalo `buraco`."""
    a, b = buraco
    _ff("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=3", "-f", "lavfi", "-i",
        f"aevalsrc='0.3*sin(2*PI*300*t)*not(between(t,{a},{b}))':s=48000:d=3",
        "-ac", "2", "-c:a", "aac", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", caminho)
    return Path(caminho)


def _proj_com_palavras(tmp_path, palavras):
    p = _proj(tmp_path)
    (p.pasta / "trabalho").mkdir(parents=True)
    (p.pasta / "trabalho" / "palavras-saida.json").write_text(json.dumps(palavras), encoding="utf-8")
    return p


def test_queda_de_audio_dentro_de_palavra(tmp_path):
    mp4 = _final_com_buraco(tmp_path / "queda.mp4", (1.2, 1.5))
    p = _proj_com_palavras(tmp_path, [{"palavra": "oi", "ini": 0.2, "fim": 0.6},
                                      {"palavra": "palavra", "ini": 1.0, "fim": 1.8}])
    r = qa.revisar(p, mp4, checar_juncoes=False)
    quedas = [x for x in r["problemas"] if "queda de áudio" in x]
    assert len(quedas) == 1 and "0:01" in quedas[0] and "palavra" in quedas[0]
    # palavra inteira dentro do silêncio também é queda (o som dela sumiu)
    p = _proj_com_palavras(tmp_path / "b", [{"palavra": "sumiu", "ini": 1.25, "fim": 1.45}])
    assert [x for x in qa.revisar(p, mp4, checar_juncoes=False)["problemas"] if "queda de áudio" in x]


def test_silencio_entre_palavras_nao_e_queda(tmp_path):
    mp4 = _final_com_buraco(tmp_path / "pausa.mp4", (1.2, 1.5))
    p = _proj_com_palavras(tmp_path, [{"palavra": "antes", "ini": 0.6, "fim": 1.15},
                                      {"palavra": "depois", "ini": 1.55, "fim": 2.2}])
    r = qa.revisar(p, mp4, checar_juncoes=False)
    assert not [x for x in r["problemas"] if "queda" in x]


def _proj_com_juncao_em_1s(tmp_path, final):
    """Projeto de mentira com uma emenda em 1,0 s (30 fps)."""
    info = dataclasses.asdict(midia.sondar(final))
    p = projeto.Projeto(nome="falso", pasta=tmp_path / "proj", canal="c",
                        fontes=[projeto.Fonte(id="f1", arquivo=str(final), info=info)])
    (p.pasta / "trabalho").mkdir(parents=True)
    (p.pasta / "trabalho" / "edl.json").write_text(json.dumps({"segmentos": [
        {"fonte": "f1", "q_ini": 0, "q_fim": 30}, {"fonte": "f1", "q_ini": 30, "q_fim": 60}]}), encoding="utf-8")
    return p


def _final_cinza(caminho, branco: str):
    """2 s cinza a 30 fps (com som); `branco` diz onde a imagem fica branca (expressão do enable)."""
    _ff("-f", "lavfi", "-i", "color=c=gray:s=320x180:r=30:d=2", "-f", "lavfi", "-i",
        "sine=frequency=440:sample_rate=48000:duration=2",
        "-vf", f"drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='{branco}',format=yuv420p",
        "-ac", "2", "-c:a", "aac", "-c:v", "libx264", "-preset", "ultrafast", caminho)
    return Path(caminho)


def test_flash_na_emenda_vira_aviso(tmp_path):
    final = _final_cinza(tmp_path / "flash.mp4", "between(t,0.99,1.01)")  # só o quadro 30 (a emenda) é branco
    r = qa.revisar(_proj_com_juncao_em_1s(tmp_path, final), final, checar_juncoes=False)
    flashes = [x for x in r["avisos"] if "flash" in x]
    assert len(flashes) == 1 and "0:01" in flashes[0]


def test_troca_de_cena_na_emenda_nao_e_flash(tmp_path):
    final = _final_cinza(tmp_path / "cena.mp4", "gte(t,0.99)")  # do quadro 30 em diante, branco: não volta
    r = qa.revisar(_proj_com_juncao_em_1s(tmp_path, final), final, checar_juncoes=False)
    assert not [x for x in r["avisos"] if "flash" in x]


def test_recado_que_sobrou_no_video_vira_problema(tmp_path, monkeypatch):
    p, final, _ = _proj_com_juncao(tmp_path, monkeypatch, "casa grande vou fazer de novo".split())
    r = qa.revisar(p, final, checar_juncoes=True)
    assert [x for x in r["problemas"] if "sobrou recado" in x and "fazer de novo" in x]
    assert "fazer de novo" in (p.pasta / "revisao" / "texto-final.txt").read_text(encoding="utf-8")
