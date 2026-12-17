"""Biblioteca de músicas e efeitos: catálogo, página com play, baixar com crédito e efeito na faixa das cenas."""
import subprocess

import pytest

from bora_lib import biblioteca, sons
from bora_lib.caminhos import ErroBora


def test_catalogo_so_com_licenca_livre():
    ms = biblioteca.musicas()
    assert len(ms) > 1200 and [m["numero"] for m in ms] == list(range(1, len(ms) + 1))
    assert {m["licenca"] for m in ms} == {"CC0", "CC BY 4.0"}
    assert all(m["credito"].startswith(f'"{m["titulo"]}" by Kevin MacLeod') for m in ms if m["licenca"] == "CC BY 4.0")
    assert all(m["url"].startswith("https://") and m["climas"] for m in ms)
    assert sum(len(v) for v in biblioteca.efeitos().values()) >= 190


def test_pagina_tem_play_que_funciona(bora_home_tmp):
    t = biblioteca.pagina("assustadora").read_text(encoding="utf-8")
    assert "toca(this,&quot;https://" in t and 'onclick="toca(this,"' not in t  # aspas do endereço não quebram o botão


def test_baixar_anota_o_credito(bora_home_tmp, tmp_path, monkeypatch):
    def falso(url, destino):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=1", "-f", "mp3", str(destino)], check=True)
        return destino
    monkeypatch.setattr(biblioteca, "_baixar", falso)
    n = next(m["numero"] for m in biblioteca.musicas() if m["licenca"] != "CC0")
    arq, cred = biblioteca.baixar_musica(n, tmp_path / "m")
    biblioteca.baixar_musica(n, tmp_path / "m")
    assert arq.exists() and (tmp_path / "m" / "creditos.txt").read_text(encoding="utf-8").count("Kevin MacLeod") == 1
    with pytest.raises(ErroBora):
        biblioteca.musica(99999)


def test_efeito_da_biblioteca_entra_na_faixa(bora_home_tmp, tmp_path):
    import numpy as np
    pasta = biblioteca.pasta_efeitos()
    pasta.mkdir(parents=True)
    url = biblioteca.efeitos()["risada"][1]["url"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=500:d=4", str(pasta / ("risada2" + url[url.rfind("."):]))], check=True)
    sons.faixa([{"tipo": "risada2", "t": .5, "vol": 1}], 48000 * 4, tmp_path / "s.wav")
    with open(tmp_path / "s.wav", "rb") as f:
        x = np.frombuffer(f.read()[44:], "<i2") / 32768
    assert abs(np.abs(x).max() - 10 ** (sons.FAMILIAS["longo"][1] / 20)) < .01 and np.abs(x[:20000]).max() == 0 and np.abs(x[int(3.2 * 48000):]).max() == 0
    with pytest.raises(ErroBora, match="efeitos baixar"):
        biblioteca.arquivo_do_efeito("porta")
