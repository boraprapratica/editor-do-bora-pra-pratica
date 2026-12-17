"""Descrição com capítulos nas regras do YouTube e os créditos no fim."""
from bora_lib import publicar


def test_capitulos_certos_e_errados():
    caps, prob = publicar.ler_capitulos("0:00 Começo\n1:20 O erro\n2:05 - Como resolver\n", 300)
    assert caps == [(0, "Começo"), (80, "O erro"), (125, "Como resolver")] and prob == []
    _, prob = publicar.ler_capitulos("0:05 A\n0:10 B\nsem tempo\n9:00 C", 300)
    texto = " ".join(prob)
    assert "0:00" in texto and "menos de 10 s" in texto and "linha 3" in texto and "depois do fim" in texto


def test_descricao_junta_tudo_sem_repetir_credito(tmp_path):
    (tmp_path / "creditos.txt").write_text('"Carefree" by Kevin MacLeod\n\n"Carefree" by Kevin MacLeod\n', encoding="utf-8")
    arq, prob = publicar.montar(tmp_path, None, [tmp_path / "creditos.txt", tmp_path / "nao-existe.txt"], "Texto do vídeo. #dica",
                                "0:00 A\n1:00 B\n2:00 C\n1:00:05 D")
    t = arq.read_text(encoding="utf-8")
    assert t.startswith("Texto do vídeo.") and "Capítulos:\n0:00 A" in t and "1:00:05 D" in t and t.count("Carefree") == 1 and prob == []


def test_descricao_do_filme_tem_o_credito_do_estilo_e_so_a_musica_usada(bora_home_tmp):
    import json
    from pathlib import Path
    pasta = bora_home_tmp / "so-voz" / "teste-filme"
    pasta.mkdir(parents=True)
    musicas = bora_home_tmp / "musicas"
    musicas.mkdir()
    (musicas / "creditos.txt").write_text('"Chill lofi" by Fulano\n\n"Modern Jazz Samba" by Kevin MacLeod (incompetech.com)\n', encoding="utf-8")
    (pasta / "cena.json").write_text(json.dumps({"filme": "gibi-da-rua", "musica": str(musicas / "0743 Modern Jazz Samba.mp3")}), encoding="utf-8")
    class A:
        projeto, cena, texto, capitulos, json = None, "teste-filme", None, None, True
    r = publicar._cmd_descricao(A())
    txt = Path(r["arquivo"]).read_text(encoding="utf-8")
    assert "gsartori.com/skills/gibi-da-rua" in txt and "CC BY 4.0" in txt
    assert "Modern Jazz Samba" in txt and "Chill lofi" not in txt
