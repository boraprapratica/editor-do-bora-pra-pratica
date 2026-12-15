import pytest

from bora_lib import projeto
from bora_lib.caminhos import ErroBora
from conftest import gerar_clipe


def test_projeto_cria_pastas_e_ids(bora_home_tmp, tmp_path):
    a = gerar_clipe(tmp_path / "a b.mp4", dur=2)
    b = gerar_clipe(tmp_path / "ç.mp4", dur=2)
    p = projeto.criar("Meu Vídeo", "canal", [a, b])
    assert [f.id for f in p.fontes] == ["f1", "f2"]
    for sub in ("trabalho", "entrega", "musica", "revisao"):
        assert (p.pasta / sub).is_dir()
    p2 = projeto.carregar(p.pasta)
    assert p2.fontes[1].info["w"] == 1280 and p2.canal == "canal"
    p2.marcar("cortes")
    assert projeto.carregar(p.pasta).etapas["cortes"] == "feito"


def test_projeto_exige_escolha_de_faixa(bora_home_tmp, tmp_path):
    duas = gerar_clipe(tmp_path / "duas.mp4", dur=2, faixas_audio=2)
    with pytest.raises(ErroBora, match="faixa"):
        projeto.criar("x", "c", [duas])
    p = projeto.criar("x", "c", [duas], faixa=1)
    assert p.fontes[0].faixa_audio == 1
    muda = gerar_clipe(tmp_path / "muda.mp4", dur=2, faixas_audio=0)
    with pytest.raises(ErroBora, match="sem áudio"):
        projeto.criar("y", "c", [muda])


def test_projeto_e_edl_tem_versao_e_aceitam_campos_novos(bora_home_tmp, tmp_path):
    # R20.12: projeto.json de outra versão da skill (campo a mais ou a menos) não pode quebrar a leitura
    import json

    from bora_lib import edl
    from bora_lib.midia import Info
    p = projeto.criar("Versão", "canal", [gerar_clipe(tmp_path / "a.mp4", dur=2)])
    dados = json.loads((p.pasta / "projeto.json").read_text(encoding="utf-8"))
    assert dados["versao"] == 1
    dados["coisa_nova"] = {"x": 1}
    dados["fontes"][0]["campo_novo"] = 3
    dados["fontes"][0]["info"]["outro_campo"] = "y"
    del dados["fontes"][0]["info"]["ini_video"]  # projeto de antes deste campo
    (p.pasta / "projeto.json").write_text(json.dumps(dados), encoding="utf-8")
    p2 = projeto.carregar(p.pasta)
    i = Info.de_dict(p2.fontes[0].info)
    assert i.ini_video == 0.0 and i.w == 1280
    (p.pasta / "trabalho" / "edl.json").write_text(json.dumps({"versao": 1, "novo": True, "segmentos": [
        {"fonte": "f1", "q_ini": 0, "q_fim": 30, "extra": 1}]}), encoding="utf-8")
    assert edl.carregar_segmentos(p2) == [edl.Segmento("f1", 0, 30)]
    p2.salvar()
    assert json.loads((p.pasta / "projeto.json").read_text(encoding="utf-8"))["versao"] == 1


def test_audio_a_parte_guarda_caminho_completo(bora_home_tmp, tmp_path, monkeypatch):
    # R20.17: o caminho do áudio à parte ficava relativo à pasta de onde o comando rodou
    import shutil
    clipe = gerar_clipe(tmp_path / "v.mp4", dur=2)
    pasta = tmp_path / "gravações"
    pasta.mkdir()
    shutil.copyfile(clipe, pasta / "mic.mp4")
    monkeypatch.chdir(pasta)
    p = projeto.criar("relativo", "c", [clipe], audio_externo="mic.mp4")
    assert p.fontes[0].audio_externo["arquivo"] == str((pasta / "mic.mp4").resolve())


def _espiar_replace(monkeypatch) -> list[str]:
    """Nomes dos arquivos trocados com os.replace (gravação de uma vez: temporário ao lado, depois troca)."""
    import os
    feitos, original = [], os.replace

    def espia(a, b, *args, **kw):
        feitos.append(os.path.basename(str(b)))
        return original(a, b, *args, **kw)

    monkeypatch.setattr(os, "replace", espia)
    return feitos


def test_projeto_json_gravado_de_uma_vez(bora_home_tmp, tmp_path, monkeypatch):
    # R20.2: se o PC desliga no meio da gravação, o projeto.json antigo continua inteiro
    import json
    import os
    p = projeto.criar("Atômico", "canal", [gerar_clipe(tmp_path / "a.mp4", dur=1)])
    antes = (p.pasta / "projeto.json").read_text(encoding="utf-8")

    def falha(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", falha)
    p.etapas["nova"] = "feito"
    with pytest.raises(OSError):
        p.salvar()
    assert (p.pasta / "projeto.json").read_text(encoding="utf-8") == antes
    assert json.loads(antes)["nome"] == "Atômico"
    assert sorted(x.name for x in p.pasta.iterdir() if x.is_file()) == ["projeto.json"]  # sem temporário largado


def test_cortar_grava_edl_voz_e_palavras_de_uma_vez(bora_home_tmp, monkeypatch):
    import bora
    from test_edl import _projeto_cli
    _projeto_cli(bora_home_tmp)
    trocados = _espiar_replace(monkeypatch)
    assert bora.main(["cortar", "--projeto", "Cortar Zé"]) == 0
    assert {"edl.json", "voz.wav", "palavras-saida.json", "projeto.json"} <= set(trocados)


def test_som_grava_mix_de_uma_vez(bora_home_tmp, monkeypatch):
    from bora_lib import som
    from test_som import _projeto as projeto_som
    p = projeto_som(bora_home_tmp, musica_flag=False)
    trocados = _espiar_replace(monkeypatch)
    som.processar(p)
    assert "mix.wav" in trocados
    assert not [x.name for x in p.caminho("trabalho").iterdir() if "parcial" in x.name or x.suffix == ".tmp"]


def test_audio_sozinho_vira_projeto_pra_cortar(bora_home_tmp, tmp_path):
    import subprocess
    from bora_lib import projeto
    a = tmp_path / "fala.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=300:d=3", str(a)], check=True)
    p = projeto.criar("so voz", "c", [a])
    f = p.fontes[0]
    assert f.arquivo.endswith(".mov") and f.info["faixas_audio"] == 1 and abs(f.info["dur"] - 3) < .1
    assert a.exists()  # o da pessoa fica como estava
