import dataclasses

from bora_lib import estilo


def test_preset_bora_valores():
    e = estilo.carregar_preset("bora")
    assert e.ritmo == "enxuto" and e.formato == "rosto"
    assert e.legenda.fonte == "Bahnschrift" and e.legenda.tamanho == 78
    assert e.legenda.cor_texto == "#FFFFFF" and e.legenda.cor_destaque == "#FFD400"
    assert e.legenda.borda == "contorno" and e.legenda.posicao == "baixo"
    assert e.legenda.palavras_por_vez == 2 and e.legenda.maiusculas is True
    assert e.zoom == "leve" and e.musica is True and e.musica_db == -14
    assert estilo.RITMOS["enxuto"] == (0.20, 0.30)


def test_outros_presets():
    assert estilo.carregar_preset("limpo").legenda.fonte == "Segoe UI"
    ex = estilo.carregar_preset("explosivo")
    assert ex.legenda.fonte == "Impact" and ex.zoom == "dinamico" and ex.musica_db == -12


def test_validar_exige_trocar_fonte_e_cor():
    e = estilo.carregar_preset("bora")
    problemas = estilo.validar(e)
    assert len(problemas) == 1 and "fonte" in problemas[0] and "cor" in problemas[0]
    e2 = dataclasses.replace(e, legenda=dataclasses.replace(e.legenda, fonte="Arial", cor_destaque="#00FF00"))
    assert estilo.validar(e2) == []


def test_salvar_e_carregar_ida_e_volta(bora_home_tmp):
    e = estilo.carregar_preset("limpo")
    caminho = estilo.salvar("Meu Canal", e)
    assert caminho.exists() and (caminho.parent / "estilo-do-canal.md").exists()
    assert estilo.carregar("Meu Canal") == e


def test_criar_com_formato_tela_e_sem_musica(bora_home_tmp):
    """A entrevista do estilo decide se é gravação de tela e se tem música: o comando aceita as duas respostas."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    bora_py = Path(__file__).resolve().parent.parent / "scripts" / "bora.py"
    r = subprocess.run([sys.executable, str(bora_py), "--json", "estilo", "criar", "--canal", "Canal da Zé",
                        "--preset", "limpo", "--fonte", "Verdana", "--destaque", "#a3e635",
                        "--formato", "tela", "--musica", "nao"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout)["problemas"] == []
    e = estilo.carregar("Canal da Zé")
    assert e.formato == "tela" and e.musica is False
    assert e.legenda.fonte == "Verdana" and e.legenda.cor_destaque == "#A3E635"
    texto = (bora_home_tmp / "canais" / "canal-da-ze" / "estilo-do-canal.md").read_text(encoding="utf-8")
    assert "gravação de tela" in texto and "Música de fundo: não" in texto
    r = subprocess.run([sys.executable, str(bora_py), "estilo", "criar", "--canal", "Canal da Zé",
                        "--fonte", "Verdana", "--destaque", "#A3E635", "--formato", "rosto", "--musica", "sim"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    e = estilo.carregar("Canal da Zé")
    assert e.formato == "rosto" and e.musica is True


def _pasta_de_fontes(tmp_path, monkeypatch, *arquivos):
    """Pasta de fontes de mentira no lugar das do Windows (não carrega a pasta inteira do sistema)."""
    pasta = tmp_path / "fontes do sistema"
    pasta.mkdir()
    for nome in arquivos:
        (pasta / nome).write_bytes(b"fonte")
    monkeypatch.setattr(estilo, "pastas_de_fontes", lambda: [pasta])
    return pasta


def test_criar_avisa_fonte_que_nao_esta_no_windows(bora_home_tmp, tmp_path, monkeypatch, capsys):
    # R20.11: fonte digitada errado (ou não instalada) passava calada e a legenda saía com outra fonte
    import json

    import bora
    _pasta_de_fontes(tmp_path, monkeypatch, "MinhaFonte-Bold.ttf", "minhafonte.ttf")
    assert bora.main(["--json", "estilo", "criar", "--canal", "Zé", "--fonte", "Fonte Inventada", "--destaque", "#00FF00"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert any("Fonte Inventada" in a and "não achei" in a.lower() for a in r["avisos"])
    assert bora.main(["estilo", "criar", "--canal", "Zé", "--fonte", "Minha Fonte", "--destaque", "#00FF00"]) == 0
    assert "não achei" not in capsys.readouterr().out.lower()
    assert estilo.arquivos_da_fonte("Minha Fonte")


def test_criar_recusa_cor_fora_do_formato(bora_home_tmp, capsys):
    # R20.11: cor fora do formato #RRGGBB era salva e a legenda saía com cor errada
    import bora
    assert bora.main(["estilo", "criar", "--canal", "Zé", "--fonte", "Arial", "--destaque", "amarelo"]) == 2
    assert "#RRGGBB" in capsys.readouterr().out
    assert bora.main(["estilo", "criar", "--canal", "Zé", "--fonte", "Arial", "--destaque", "#00FF00",
                      "--cor-texto", "#FFF"]) == 2
    assert not (bora_home_tmp / "canais" / "ze" / "estilo.json").exists()


def test_presets_tem_efeitos():
    esperado = {
        "bora": ("medio", ["titulos", "palavra", "numeros", "tarjas", "listas", "chamada"], "#111111"),
        "limpo": ("pouco", ["palavra", "tarjas", "setas"], "#0E1A24"),
        "explosivo": ("muito", ["titulos", "transicoes", "numeros", "palavra"], "#000000"),
    }
    for nome, (densidade, familia, cor) in esperado.items():
        ef = estilo.carregar_preset(nome).efeitos
        assert ef.densidade == densidade and ef.familia == familia and ef.cor_fundo == cor
        assert ef.sons is True and ef.fonte_titulo is None and ef.pessoa == "" and ef.canal == ""
    assert estilo.POR_MINUTO == {"nenhum": (0, 0), "pouco": (1, 2), "medio": (4, 6), "muito": (6, 8)}
    assert estilo.GRUPOS == ("titulos", "tarjas", "palavra", "numeros", "listas", "cartoes", "setas",
                             "tela_cheia", "transicoes", "chamada")


def test_estilo_antigo_sem_efeitos(bora_home_tmp):
    import json
    e = estilo.carregar_preset("limpo")
    dados = dataclasses.asdict(e)
    del dados["efeitos"]
    dados["base"] = "limpo"
    pasta = estilo.pasta_canal("Canal Velho")
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "estilo.json").write_text(json.dumps(dados), encoding="utf-8")
    assert estilo.carregar("Canal Velho").efeitos.densidade == "pouco"


def test_validar_efeitos():
    e = estilo.carregar_preset("bora")
    e = dataclasses.replace(e, legenda=dataclasses.replace(e.legenda, fonte="Arial", cor_destaque="#00FF00"))
    assert estilo.validar(e) == []
    ruim = dataclasses.replace(e, efeitos=dataclasses.replace(e.efeitos, cor_fundo="azul"))
    p = estilo.validar(ruim)
    assert len(p) == 1 and "#RRGGBB" in p[0]
    ruim = dataclasses.replace(e, efeitos=dataclasses.replace(e.efeitos, densidade="demais"))
    assert len(estilo.validar(ruim)) == 1
    ruim = dataclasses.replace(e, efeitos=dataclasses.replace(e.efeitos, familia=["titulos", "balao"]))
    assert len(estilo.validar(ruim)) == 1


def test_texto_legivel_mostra_efeitos():
    texto = estilo._texto_legivel(estilo.carregar_preset("bora"))
    linha = [l for l in texto.splitlines() if "efeitos por minuto" in l]
    assert linha and "medio" in linha[0]


def test_criar_grava_pessoa_e_nome_do_canal(bora_home_tmp):
    import bora
    assert bora.main(["estilo", "criar", "--canal", "zeca", "--fonte", "Arial", "--destaque", "#00FF00",
                      "--pessoa", "Zeca Silva", "--nome-canal", "Canal do Zeca"]) == 0
    ef = estilo.carregar("zeca").efeitos
    assert ef.pessoa == "Zeca Silva" and ef.canal == "Canal do Zeca"
