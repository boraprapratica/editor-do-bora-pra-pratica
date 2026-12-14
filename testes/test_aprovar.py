import dataclasses
import json

import pytest

from bora_lib import cortes
from bora_lib.caminhos import ErroBora, pasta_projeto
from bora_lib.cortes import Corte, aprovar
from bora_lib.projeto import Fonte, Projeto

MARCADOS = {"c002", "c007"}


@pytest.fixture
def proj(bora_home_tmp):
    p = Projeto(nome="Aprovar Zé", pasta=pasta_projeto("Aprovar Zé"), canal="c",
                fontes=[Fonte(id="f1", arquivo="C:/x/a.mp4", info={"dur": 60.0})])
    (p.pasta / "revisao").mkdir(parents=True)
    p.salvar()
    lista = [Corte(id=f"c{i:03d}", tipo="gaguejo", fonte="f1", ini=i * 2.0, fim=i * 2.0 + 0.3, texto="no",
                   motivo="palavra repetida", padrao="marcar" if f"c{i:03d}" in MARCADOS else "cortar")
             for i in range(1, 9)]
    dados = {"ritmo": "enxuto", "pausas": {"quantidade": 0, "segundos": 0.0},
             "cortes": [dataclasses.asdict(c) for c in lista]}
    (p.pasta / "revisao" / "cortes-propostos.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return p


def _ids(*nums):
    return [f"c{n:03d}" for n in nums]


def test_aprovar_variacoes(proj):
    assert aprovar(proj, "pode tudo") == _ids(1, 3, 4, 5, 6, 8)
    assert aprovar(proj, "Pode tudo!") == _ids(1, 3, 4, 5, 6, 8)
    assert aprovar(proj, "c03 mantém, c07 corta") == _ids(1, 4, 5, 6, 7, 8)
    assert aprovar(proj, "c3 mantem c7 cortar") == _ids(1, 4, 5, 6, 7, 8)
    assert aprovar(proj, "tudo menos c05") == _ids(1, 3, 4, 6, 8)
    assert aprovar(proj, "tudo menos c5 e c06") == _ids(1, 3, 4, 8)
    assert aprovar(proj, "C2 CORTA") == _ids(1, 2, 3, 4, 5, 6, 8)
    assert aprovar(proj, "mantém c01, corta c002 e c7") == _ids(2, 3, 4, 5, 6, 7, 8)
    assert aprovar(proj, "c01 e c03 deixa") == _ids(4, 5, 6, 8)
    assert aprovar(proj, "c04 não corta") == _ids(1, 3, 5, 6, 8)
    assert aprovar(proj, "mantém tudo") == []
    assert aprovar(proj, "mantém tudo menos c02") == _ids(2)
    assert aprovar(proj, "não corta nada") == []


def test_aprovar_grava_json(proj):
    aprovar(proj, "c03 mantém, c07 corta")
    d = json.loads((proj.pasta / "revisao" / "cortes-aprovados.json").read_text(encoding="utf-8"))
    assert d["ids"] == _ids(1, 4, 5, 6, 7, 8)
    assert [c["id"] for c in d["cortes"]] == d["ids"]
    assert d["cortes"][0]["ini"] == 2.0 and d["cortes"][0]["fonte"] == "f1"
    assert d["resposta"] == "c03 mantém, c07 corta"
    assert proj.etapas.get("cortes_aprovados") == "feito"


def test_aprovar_id_desconhecido(proj):
    with pytest.raises(ErroBora, match=r"c099.*c001 a c008"):
        aprovar(proj, "c99 corta")
    with pytest.raises(ErroBora, match="c001 a c008"):
        aprovar(proj, "c0 mantém")
    assert not (proj.pasta / "revisao" / "cortes-aprovados.json").exists()


def test_aprovar_resposta_que_nao_entende(proj):
    with pytest.raises(ErroBora, match="c003"):
        aprovar(proj, "c03")  # sem dizer se corta ou mantém
    with pytest.raises(ErroBora, match="pode tudo"):
        aprovar(proj, "acho que sim")
    with pytest.raises(ErroBora, match="pode tudo"):
        aprovar(proj, "")
    with pytest.raises(ErroBora, match="não"):
        aprovar(proj, "não pode tudo")
    with pytest.raises(ErroBora, match="não"):
        aprovar(proj, "Nao pode tudo, c03 corta")


def test_aprovar_sem_proposta(bora_home_tmp):
    p = Projeto(nome="vazio", pasta=pasta_projeto("vazio"), canal="c", fontes=[])
    p.salvar()
    with pytest.raises(ErroBora, match="propor-cortes"):
        aprovar(p, "pode tudo")


def test_cli_aprovar(proj, capsys):
    import bora
    assert bora.main(["--json", "aprovar", "--projeto", "Aprovar Zé", "c03 mantém, c07 corta"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["cortar"] == _ids(1, 4, 5, 6, 7, 8) and r["manter"] == _ids(2, 3)
    assert bora.main(["aprovar", "--projeto", "Aprovar Zé", "pode tudo"]) == 0
    assert "6 cortes" in capsys.readouterr().out
    assert bora.main(["aprovar", "--projeto", "Aprovar Zé", "c42 corta"]) == 2
    assert "c001 a c008" in capsys.readouterr().out
    assert isinstance(cortes.carregar_propostos(proj)[0], Corte)


def test_aprovar_de_novo_invalida_o_corte_e_os_planos(proj):
    # I3: aprovação nova deixa velhos a lista de cortes aplicada e tudo o que veio dela
    from bora_lib import projeto
    (proj.pasta / "trabalho").mkdir()
    feitos = ("trabalho/edl.json", "trabalho/voz.wav", "trabalho/palavras-saida.json", "trabalho/legenda.ass",
              "trabalho/zoom.json", "trabalho/mix.wav", "revisao/previa.mp4")
    for rel in feitos:
        proj.caminho(rel).write_bytes(b"velho")
    for etapa in ("cortes_aplicados", "legenda", "zoom", "som", "previa", "final"):
        proj.etapas[etapa] = "feito"
    proj.salvar()
    aprovar(proj, "pode tudo")
    assert not [rel for rel in feitos if proj.caminho(rel).exists()]
    etapas = projeto.carregar(proj.pasta).etapas
    assert etapas.get("cortes_aprovados") == "feito"
    assert not {"cortes_aplicados", "legenda", "zoom", "som", "previa", "final"} & set(etapas)
