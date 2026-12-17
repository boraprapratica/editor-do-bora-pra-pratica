"""O pack de fontes: índice completo, licenças, e a fonte certa na legenda e no título."""
import pytest

from bora_lib import estilo, fontes, frases
from bora_lib.caminhos import ErroBora


def test_indice_arquivos_e_licencas():
    p = fontes.pack()
    assert len(p) >= 170 and {f["grupo"] for f in p.values()} == set(fontes.GRUPOS)
    usados = {f[k] for f in p.values() for k in ("texto", "titulo")}
    assert usados == {a.name for a in fontes.PASTA.glob("*.ttf")}
    licencas = {a.stem for a in (fontes.PASTA / "licencas").glob("*.txt")}
    assert {"".join(x for x in n.lower() if x.isalnum()) for n in p} == licencas


def test_achar_e_exigir():
    assert fontes.achar("bebasneue")[0] == "Bebas Neue" and fontes.achar("Saira Condensed Condensed")[0] == "Saira Condensed"
    assert fontes.achar(None) is None and fontes.achar("Bahnschrift") is None
    with pytest.raises(ErroBora, match="Montserrat"):
        fontes.exigir("Monserrat")


def test_escolher_pelo_numero():
    assert sorted(f["numero"] for f in fontes.pack().values()) == list(range(1, len(fontes.pack()) + 1))
    n = fontes.pack()["Anton"]["numero"]
    assert fontes.exigir(str(n)) == "Anton" == fontes.exigir(f"nº {n}")
    with pytest.raises(ErroBora):
        fontes.exigir("999")


def test_usar_troca_so_a_fonte_do_canal(bora_home_tmp):
    antes = estilo.carregar_preset("bora")
    estilo.salvar("c", antes)
    fontes.usar("c", "Creepster")
    e = estilo.carregar("c")
    assert (e.efeitos.fonte_titulo, e.legenda.fonte) == ("Creepster", "Poppins")
    assert (e.ritmo, e.legenda.cor_destaque, e.zoom) == (antes.ritmo, antes.legenda.cor_destaque, antes.zoom)


def test_fonte_de_enfeite_so_no_titulo():
    c = {"fonte": "Creepster"}
    assert fontes.da_cena(c)[0] == "Creepster" and fontes.da_legenda(c)[0] == "Poppins"
    assert fontes.da_cena({})[0] == "Poppins" and "size-adjust" not in fontes.css_titulo({})
    assert "size-adjust" in fontes.css_titulo(c)


def test_legenda_usa_o_nome_de_dentro_do_arquivo_e_encolhe_a_larga(tmp_path):
    def estilo_ass(nome):
        a = frases.ass(["oi"], [(0, 1)], 1080, 1920, "&H0000FF", tmp_path / "l.ass", fontes.pack()[nome])
        return next(x for x in a.read_text(encoding="utf-8").splitlines() if x.startswith("Style")).split(",")
    assert estilo_ass("Poppins")[1:3] == ["Poppins", "125"]
    assert estilo_ass("Saira Condensed")[1] == "Saira Condensed Condensed"
    assert int(estilo_ass("Orbitron")[2]) < 125


def test_estilo_acha_a_fonte_do_pack():
    assert [a.name for a in estilo.arquivos_da_fonte("Montserrat")] == ["Montserrat-Bold.ttf"]


def test_estilo_criar_aceita_o_numero(bora_home_tmp):
    import bora
    n = fontes.pack()["Montserrat"]["numero"]
    assert bora.main(["estilo", "criar", "--canal", "d", "--fonte", str(n), "--destaque", "#A3E635"]) == 0
    e = estilo.carregar("d")
    assert e.legenda.fonte == e.efeitos.fonte_titulo == "Montserrat"


def test_legenda_comprida_diminui_pra_caber_nas_margens(tmp_path):
    larga = fontes.pack()["Poppins"]
    a = frases.ass(["Mesmo áudio, mesmo pedido, tudo igual.", "oi"], [(0, 1), (1, 2)], 1080, 1920, "&H0000FF", tmp_path / "l.ass", larga)
    falas = [x for x in a.read_text(encoding="utf-8").splitlines() if x.startswith("Dialogue")]
    import re
    assert re.search(r"\\fs\d", falas[0]) and not re.search(r"\\fs\d", falas[1])


def test_aviso_nao_manda_juntar_quando_a_linha_junta_nao_cabe():
    from bora_lib.frases import avisos
    linhas = ["UMA FRASE BEM COMPRIDA AQUI", "OUTRA", "TERCEIRA LINHA BEM GRANDE"]
    ts = [(0.0, 1.5), (1.5, 2.0), (2.0, 3.5)]
    a = avisos(linhas, ts, [], True)
    assert not any("linha 2" in x and "Junte" in x for x in a)
    a = avisos(["OI", "TUDO BEM", "CERTO"], [(0.0, 1.0), (1.0, 1.4), (1.4, 2.4)], [], True)
    assert any("linha 2" in x and "Junte" in x for x in a)
