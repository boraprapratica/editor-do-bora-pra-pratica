"""Os visuais prontos, os criados de uma referência e a leitura da referência."""
import subprocess

import pytest

from bora_lib import cenas, estilo, fontes, visuais
from bora_lib.caminhos import ErroBora


def test_indice_completo():
    p = visuais.prontos()
    assert [v["numero"] for v in p.values()] == list(range(1, len(p) + 1))
    for k, v in p.items():
        assert fontes.achar(v["fonte"]) and (v.get("base", k) == "classico" or (visuais.PASTA / f"{v.get('base', k)}.css").exists())
        cenas.tema(v["destaque"], v["segunda"], v["fundo"])
    assert (visuais.PASTA / "mostruario.jpg").exists()


def test_escolher_pelo_numero_ou_nome(bora_home_tmp):
    assert visuais.exigir("8")[0] == visuais.exigir("Quadrinhos")[0] == visuais.exigir("nº 8")[0] == "quadrinhos"
    with pytest.raises(ErroBora, match="quadrinhos"):
        visuais.exigir("quadrinho")


def test_cena_sem_visual_fica_como_era():
    a = cenas.aparencia(None, None)
    assert "visual" not in a and a["fonte"] == "Poppins" and visuais.css(a) == ""


def test_visual_com_cor_e_fonte_trocadas(bora_home_tmp):
    a = cenas.aparencia("8", None, ("#00A86B", None, None), "Anton")
    assert a["visual"] == "quadrinhos" and a["cores"]["destaque"] == "#00A86B" and a["cores"]["fundo"] == "#FFD400" and a["fonte"] == "Anton"
    with pytest.raises(ErroBora, match="fundo claro"):
        cenas.aparencia("8", None, (None, None, "#101010"))


def test_criar_de_uma_referencia_e_usar(bora_home_tmp):
    visuais.criar("Meu Canal", "2", ("#0b8f5a", None, "#F4F1E8"), "Anton")
    a = cenas.aparencia("meu canal", None)
    assert a["visual"] == "meu-canal" and a["cores"]["destaque"] == "#0B8F5A" and a["fonte"] == "Anton"
    assert "--papel:radial-gradient" in visuais.css(a).rsplit("\n", 1)[-1]  # o papel segue o fundo novo
    with pytest.raises(ErroBora):
        visuais.criar("Neon", "2", (None, None, None))


def test_canal_usa_o_visual(bora_home_tmp):
    import bora
    estilo.salvar("c", estilo.carregar_preset("bora"))
    assert bora.main(["visual", "usar", "--canal", "c", "--visual", "12"]) == 0
    e = estilo.carregar("c")
    assert e.efeitos.fonte_titulo == "Creepster" and e.legenda.fonte == "Poppins"  # a de enfeite não vai pra legenda
    a = cenas.aparencia(None, "c")
    assert a["visual"] == "terror" and a["fonte"] == "Creepster"
    assert "terror" in estilo._texto_legivel(e)


def test_referencia_le_cores_e_cortes(bora_home_tmp, tmp_path):
    v = tmp_path / "ref.mp4"
    f = "".join(f"color={c}:s=320x180:r=15:d=2[v{i}];" for i, c in enumerate(("0x102040", "0xF0C010", "0x102040", "0xF0C010")))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-filter_complex", f + "[v0][v1][v2][v3]concat=n=4[o]", "-map", "[o]", str(v)], check=True)
    r = visuais.referencia(v)
    assert r["tipo"] == "video" and 20 <= r["cortes_por_minuto"] <= 25
    vivas = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c, _ in r["cores"][:3]]
    assert any(a > 200 and 160 < b < 220 and c < 60 for a, b, c in vivas)


def test_pecas_sem_branco_fixo_no_texto():
    js = (cenas.RAIZ / "bora.js").read_text(encoding="utf-8")
    assert "letter-spacing:-.025em" not in js and "0 14px 30px rgba" not in js


def test_instalar_pack_extra_com_desenho_proprio(bora_home_tmp, tmp_path):
    import json
    import zipfile
    z = tmp_path / "pack.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("pack/cinema.json", json.dumps({"numero": 100, "nome": "Cinema", "pra_que": "filme", "base": "classico",
                                                   "destaque": "#E8C547", "segunda": "#FFFFFF", "fundo": "#0A0A0A", "fonte": "Bebas Neue"}))
        f.writestr("pack/cinema.css", ":root{--curva:.1}")
        f.writestr("pack/ruim.json", json.dumps({"nome": "Sem base"}))
        f.writestr("../fora.json", "{}")
    assert visuais.instalar(z) == ["Cinema"]
    a = cenas.aparencia("100", None)
    assert a["visual"] == "cinema" and a["fonte"] == "Bebas Neue" and visuais.css(a) == ":root{--curva:.1}"
    assert not (bora_home_tmp.parent / "fora.json").exists()
