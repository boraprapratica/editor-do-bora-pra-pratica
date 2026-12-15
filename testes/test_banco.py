"""Banco de fotos: sem chave explica o caminho; com chave busca, numera e baixa com crédito (sem internet no teste)."""
import json
import subprocess

import pytest

from bora_lib import banco
from bora_lib.caminhos import ErroBora


def test_sem_chave_ensina_e_nao_pede_no_chat(bora_home_tmp, monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    with pytest.raises(ErroBora, match="não vai pro chat"):
        banco.chave()


def test_buscar_e_baixar(bora_home_tmp, tmp_path, monkeypatch):
    img = tmp_path / "a.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=640x400", "-frames:v", "1", str(img)], check=True)
    pedidos = []

    def falso(url, cab=None):
        pedidos.append((url, cab))
        if url.startswith(banco.API):
            return json.dumps({"photos": [{"id": 7, "photographer": "Ana", "url": "https://p/7", "alt": "carro antigo",
                                           "src": {"large2x": "https://g/7", "medium": "https://m/7"}}] * 3}).encode()
        return img.read_bytes()
    monkeypatch.setattr(banco, "_get", falso)
    monkeypatch.setenv("PEXELS_API_KEY", "chave-de-teste")
    folha, fotos = banco.buscar("old car")
    assert folha.exists() and [f["numero"] for f in fotos] == [1, 2, 3]
    assert pedidos[0][1] == {"Authorization": "chave-de-teste"} and "query=old+car" in pedidos[0][0]
    arq = banco.baixar(2, tmp_path / "imagens")
    banco.baixar(2, tmp_path / "imagens")
    assert arq.exists() and (tmp_path / "imagens" / "creditos.txt").read_text(encoding="utf-8").count("Ana no Pexels") == 1
