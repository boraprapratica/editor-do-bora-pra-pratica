from bora_lib import focos


def _linha(texto, x, y, altura=22):
    ps, cx = [], x
    for p in texto.split():
        w = len(p) * 11
        ps.append({"p": p, "x": cx, "y": y, "w": w, "h": altura})
        cx += w + 8
    return {"texto": texto, "palavras": ps}


TELA = {f"q{k:05d}.png": [
    _linha("Conferi seu computador.", 720, 580),
    _linha("Python, Node.js e Git instalados.", 770, 615),
    _linha("16 GB de memória RAM.", 770, 640),
    _linha("Baixar skill de edição de vídeo", 20, 615),  # menu do lado: mesma altura, outra coluna
] for k in range(10)}
TEMPOS = [k + 0.5 for k in range(10)]


def _fala(texto, ini=2.0, passo=0.35):
    return [{"palavra": p, "ini": ini + i * passo, "fim": ini + i * passo + 0.3} for i, p in enumerate(texto.split())]


def test_acha_a_linha_que_ela_esta_lendo():
    fs = focos.casar(_fala("Python, FFmpeg, Node, Git instalados"), TEMPOS, TELA)
    assert len(fs) == 1
    f = fs[0]
    assert f["linhas"] == ["Python, Node.js e Git instalados."]
    assert [m["ini"] for m in f["marcas"]] == sorted(m["ini"] for m in f["marcas"])
    assert len(f["marcas"]) >= 3
    x0, y0, x1, y1 = f["caixa"]
    assert x0 > 600 and y1 < 640  # não pega o menu do lado nem a linha de baixo inteira


def test_fala_que_nao_esta_na_tela_nao_vira_foco():
    assert focos.casar(_fala("hoje eu vou mostrar uma coisa diferente pra vocês"), TEMPOS, TELA) == []


def test_duas_palavras_soltas_nao_bastam():
    assert focos.casar(_fala("o Python e depois"), TEMPOS, TELA) == []


def test_dentro_da_cena_nao_tem_foco():
    assert focos.casar(_fala("Python, Node, Git instalados"), TEMPOS, TELA, cenas=[(0.0, 10.0)]) == []


def test_palavra_parecida_casa():
    assert focos.iguais("instalado", "instalados")
    assert not focos.iguais("git", "gitlab")
    assert focos.normal("Memória,") == "memoria"
