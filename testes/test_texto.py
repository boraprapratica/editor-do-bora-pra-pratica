"""Comando 'texto': a transcrição em frases curtas, com tempo, pro Claude ler sem abrir o JSON inteiro."""
import json

import pytest

import bora
from bora_lib import transcricao
from bora_lib.caminhos import ErroBora, pasta_projeto
from bora_lib.projeto import Fonte, Projeto


def _w(palavra, ini, fim, fonte="f1"):
    return {"palavra": palavra, "ini": ini, "fim": fim, "prob": 0.9, "fonte": fonte}


PALAVRAS = [
    _w("Oi", 0.5, 0.7), _w("gente,", 0.75, 1.0), _w("tudo", 1.05, 1.3), _w("bem?", 1.35, 1.6),  # ? fecha a frase
    _w("Hoje", 1.8, 2.0), _w("eu", 2.05, 2.1), _w("vou", 2.15, 2.3),  # pausa de 1,2 s fecha a frase
    _w("mostrar", 3.5, 3.9), _w("o", 3.95, 4.0), _w("bolo.", 4.05, 4.5),
    _w("Segundo", 0.4, 0.8, "f2"), _w("arquivo", 0.85, 1.3, "f2"),  # outra fonte: frase nova
]


def test_frases_quebra_em_pontuacao_pausa_e_fonte():
    fr = transcricao.frases(PALAVRAS)
    assert [f["texto"] for f in fr] == ["Oi gente, tudo bem?", "Hoje eu vou", "mostrar o bolo.", "Segundo arquivo"]
    assert (fr[0]["ini"], fr[0]["fim"], fr[0]["fonte"]) == (0.5, 1.6, "f1")
    assert fr[3]["fonte"] == "f2"


def test_frases_longas_sem_pausa_sao_quebradas():
    longa = [_w(f"p{i}", i * 0.3, i * 0.3 + 0.25) for i in range(70)]
    fr = transcricao.frases(longa)
    assert len(fr) == 3 and all(len(f["texto"].split()) <= transcricao.PALAVRAS_POR_FRASE_MAX for f in fr)


def test_tempo_curto():
    assert transcricao.tempo_curto(65.34) == "1:05.3"
    assert transcricao.tempo_curto(0.0) == "0:00.0"
    assert transcricao.tempo_curto(59.96) == "1:00.0"
    assert transcricao.tempo_curto(65.347, casas=2) == "1:05.35"


@pytest.fixture
def projeto_texto(bora_home_tmp):
    p = Projeto(nome="Texto Zé", pasta=pasta_projeto("Texto Zé"), canal="c",
                fontes=[Fonte(id="f1", arquivo="C:/x/vídeo um.mp4", info={"dur": 10.0}),
                        Fonte(id="f2", arquivo="C:/x/vídeo dois.mp4", info={"dur": 5.0})])
    p.salvar()
    (p.pasta / "trabalho").mkdir()
    (p.pasta / "trabalho" / "palavras.json").write_text(json.dumps(PALAVRAS, ensure_ascii=False), encoding="utf-8")
    saida = [dict(w, ini=round(w["ini"] + 60, 3), fim=round(w["fim"] + 60, 3)) for w in PALAVRAS[:7]]  # 1 min depois
    (p.pasta / "trabalho" / "palavras-saida.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def _rodar(capsys, *args):
    assert bora.main(list(args)) == 0
    return capsys.readouterr().out


def test_texto_original_por_arquivo(projeto_texto, capsys):
    out = _rodar(capsys, "texto", "--projeto", "Texto Zé")
    linhas = out.strip().splitlines()
    assert linhas[0] == "Arquivo f1 (vídeo um.mp4), tempos do arquivo original:"
    assert "[0:00.5] Oi gente, tudo bem?" in linhas
    assert "[0:03.5] mostrar o bolo." in linhas
    assert linhas.index("Arquivo f2 (vídeo dois.mp4), tempos do arquivo original:") > linhas.index("[0:03.5] mostrar o bolo.")
    assert "[0:00.4] Segundo arquivo" in linhas


def test_texto_saida_final_e_recorte(projeto_texto, capsys):
    out = _rodar(capsys, "texto", "--projeto", "Texto Zé", "--saida-final")
    assert "tempos do vídeo cortado" in out and "[1:00.5] Oi gente, tudo bem?" in out and "Arquivo f" not in out
    out = _rodar(capsys, "texto", "--projeto", "Texto Zé", "--saida-final", "--de", "1:01.7", "--ate", "62.5")
    assert "Hoje eu vou" in out and "Oi gente" not in out


def test_texto_palavras_com_segundos(projeto_texto, capsys):
    out = _rodar(capsys, "texto", "--projeto", "Texto Zé", "--saida-final", "--palavras", "--de", "1:01", "--ate", "1:01.4")
    assert "[1:01.05 | 61.05 s] tudo" in out and "[1:01.35 | 61.35 s] bem?" in out and "gente" not in out


def test_texto_json(projeto_texto, capsys):
    d = json.loads(_rodar(capsys, "--json", "texto", "--projeto", "Texto Zé", "--de", "3", "--ate", "5"))
    assert d["linha_do_tempo"] == "original"
    assert [f["texto"] for f in d["frases"]] == ["mostrar o bolo."]


def test_texto_sem_transcricao(bora_home_tmp):
    p = Projeto(nome="Vazio", pasta=pasta_projeto("Vazio"), canal="c", fontes=[])
    p.salvar()
    with pytest.raises(ErroBora, match="transcrever"):
        transcricao.texto(p)
    with pytest.raises(ErroBora, match="cortar"):
        transcricao.texto(p, saida_final=True)
