"""Efeitos sonoros das cenas: golpe no quadro certo, volume por família e a passada anti-forçado."""
import json
import subprocess
import wave

import numpy as np

from bora_lib import biblioteca, sons


def _faixa(eventos, tmp_path, dur=4.0):
    arq = sons.faixa(eventos, int(dur * 48000), tmp_path / "s.wav")
    with wave.open(str(arq)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768


def _efeito(nome, lavfi):
    pasta = biblioteca.pasta_efeitos()
    pasta.mkdir(parents=True, exist_ok=True)
    m = __import__("re").fullmatch(r"([a-z]+)(\d*)", nome)
    k = int(m[2] or 1)
    url = biblioteca.efeitos()[m[1]][k - 1]["url"]
    arq = pasta / f"{m[1]}{k}{url[url.rfind('.'):]}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", lavfi, str(arq)], check=True)
    return arq


def test_golpe_cai_no_tempo_pedido_e_fica_guardado(bora_home_tmp, tmp_path):
    # 0,6 s de silêncio e depois a pancada: sem adiantar, o som cairia 0,6 s atrasado
    _efeito("batida2", "aevalsrc='0.8*sin(2*PI*120*t)*gt(t,0.6)*exp(-(t-0.6)*20)':s=48000:d=1.2")
    x = _faixa([{"tipo": "batida2", "t": 1.0, "vol": 1}], tmp_path)
    golpe = np.argmax(np.abs(x) > .5 * np.abs(x).max()) / 48000
    assert abs(golpe - 1.0) < .01
    cache = json.loads((biblioteca.pasta_efeitos() / "ataques.json").read_text(encoding="utf-8"))
    assert abs(next(iter(cache.values()))["ataque"] - .6) < .01


def test_volume_por_familia_curto_mais_alto_que_longo(bora_home_tmp, tmp_path):
    _efeito("risada", "sine=f=500:d=4")
    x = _faixa([{"tipo": "risada", "t": .5, "vol": 1}], tmp_path)
    assert abs(20 * np.log10(np.abs(x).max()) - sons.FAMILIAS["longo"][1]) < .3
    assert np.abs(x[:int(.49 * 48000)]).max() == 0 and np.abs(x[int(3.1 * 48000):]).max() == 0  # até 2,5 s depois do golpe
    pop = _faixa([{"tipo": "pop", "t": .5, "vol": 1}], tmp_path)
    assert abs(20 * np.log10(np.abs(pop).max()) - sons.FAMILIAS["pop"][1]) < .3
    assert sons.FAMILIAS["pop"][1] > sons.FAMILIAS["longo"][1] and sons.FAMILIAS["clique"][1] > sons.FAMILIAS["tecla"][1]


def _tipos(lista):
    return [(e["tipo"], round(e["t"], 2)) for e in lista]


def test_lista_repetida_fica_so_com_o_primeiro_e_o_ultimo():
    pops = [{"tipo": "pop", "t": 2 + .1 * k, "vol": 1} for k in range(7)]  # sete pops em 0,6 s (caso real, teste-tres-minutos)
    ficam, r = sons.afinar(pops + [{"tipo": "moeda", "t": 5.0}])
    assert _tipos(ficam) == [("pop", 2.0), ("pop", 2.6), ("moeda", 5.0)]
    assert r["tirados"] == {"lista": 5} and r["antes"] == 8 and r["depois"] == 3


def test_mesma_familia_colada_sai_e_familias_diferentes_ficam():
    ficam, r = sons.afinar([{"tipo": "tique", "t": 1.0}, {"tipo": "clique3", "t": 1.15}, {"tipo": "pop", "t": 1.05},
                            {"tipo": "tique", "t": 1.3}])
    assert _tipos(ficam) == [("tique", 1.0), ("pop", 1.05), ("tique", 1.3)]
    assert r["tirados"] == {"colado": 1}


def test_whoosh_perto_de_outro_ou_depois_de_saida_sai():
    ficam, r = sons.afinar([{"tipo": "whoosh", "t": 1.0}, {"tipo": "whoosh3", "t": 1.6}, {"tipo": "rewind", "t": 2.2},
                            {"tipo": "pop", "t": 4.0, "saida": True}, {"tipo": "whoosh", "t": 4.3}, {"tipo": "whoosh", "t": 6.0}])
    assert _tipos(ficam) == [("whoosh", 1.0), ("rewind", 2.2), ("pop", 4.0), ("whoosh", 6.0)]
    assert r["tirados"] == {"whoosh": 1, "saida": 1}


def test_um_brilho_por_trecho_e_pop_com_um_timbre_por_trecho():
    ev = [{"tipo": "acerto", "t": 1.0}, {"tipo": "pop", "t": 1.5}, {"tipo": "notificacao", "t": 2.0}, {"tipo": "pop", "t": 3.0},
          {"tipo": "pop", "t": 8.0}, {"tipo": "acerto2", "t": 8.5}, {"tipo": "pop", "t": 20.0, "cena": "b"}]
    ficam, r = sons.afinar(ev)
    assert [e["tipo"] for e in ficam].count("notificacao") == 0 and r["tirados"] == {"brilho": 1}
    timbres = [e["timbre"] for e in ficam if e["tipo"] == "pop"]
    assert timbres[0] == timbres[1] and len(set(timbres[1:])) == 3


def test_som_que_repete_demais_desce_5_db_e_o_resumo_conta():
    ev = [{"tipo": "pop", "t": 3.0 * k, "vol": 1} for k in range(10)] + [{"tipo": "moeda", "t": 1.5, "vol": 1}]
    ficam, r = sons.afinar(ev)
    assert r["mais_baixos"] == {"pop": 10}
    assert all(abs(e["vol"] - 10 ** (-5 / 20)) < 1e-3 for e in ficam if e["tipo"] == "pop")
    assert next(e for e in ficam if e["tipo"] == "moeda")["vol"] == 1
    assert "5 dB" in sons.texto_afinar(r)
    assert sons.texto_afinar(sons.afinar([{"tipo": "pop", "t": 1.0}])[1]) == ""
    _, r2 = sons.afinar([{"tipo": "pop", "t": 2 + .1 * k} for k in range(7)])
    assert "tirei 5 de 7" in sons.texto_afinar(r2)


def test_aviso_da_cena_conta_o_que_a_passada_tirou():
    from bora_lib import cenas
    pops = [{"tipo": "pop", "t": 1 + .1 * k, "vol": 1} for k in range(7)]
    assert "tirei 5 de 7" in cenas.aviso_sem_som({"sons": pops}, {"dur": 5})
    assert "tirei" not in cenas.aviso_sem_som({"sons": [{"tipo": "pop", "t": 1}]}, {"dur": 5})
