"""O caminho inteiro do modo 1 pela linha de comando, num clipe curto de mentira (R20.16).

novo → transcrever (modelo falso) → propor-cortes → aprovar "pode tudo" → cortar → legendar → zoom → som → previa →
finalizar → revisar --sem-juncoes → thumb --tempo. Confere os arquivos, a revisão sem problema e som e imagem do
mesmo tamanho (diferença de no máximo 1 quadro).
"""
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import bora
from bora_lib import projeto, transcricao
from bora_lib.caminhos import pasta_projeto

FPS = 30
# palavras (texto, início, fim) do clipe: um gaguejo ("no no") e uma pausa longa (3,5 s a 5,0 s)
FALA = [("oi", 0.6, 0.9), ("gente", 1.0, 1.5), ("eu", 1.6, 1.8), ("fui", 1.9, 2.2), ("no", 2.3, 2.5),
        ("no", 2.6, 2.8), ("mercado", 2.9, 3.5), ("hoje", 5.0, 5.4), ("comprei", 5.5, 6.1), ("pão.", 6.2, 6.7)]


class ModeloDeMentira:
    """Faz o papel do faster-whisper: devolve as palavras do clipe (o clipe cabe num pedaço só)."""

    def __init__(self, nome, **kw):
        pass

    def transcribe(self, audio, **kw):
        if len(audio) < 16000 * 5:  # trecho com voz sem texto: nada de novo
            return iter([]), SimpleNamespace()
        palavras = [SimpleNamespace(word=f" {t}", start=a, end=b, probability=0.9) for t, a, b in FALA]
        return iter([SimpleNamespace(words=palavras)]), SimpleNamespace()


def _clipe(caminho: Path) -> Path:
    voz = "+".join(f"between(t,{a},{b})" for _, a, b in FALA)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate={FPS}:duration=8",
                    "-f", "lavfi", "-i", f"aevalsrc='0.4*sin(2*PI*220*t)*({voz})':s=48000:d=8",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-ac", "2", "-c:a", "aac",
                    str(caminho)], check=True, capture_output=True)
    return caminho


def _duracoes(mp4: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "json", str(mp4)],
                       capture_output=True, text=True, check=True)
    return {s["codec_type"]: float(s["duration"]) for s in json.loads(r.stdout)["streams"]}


def test_caminho_inteiro_pela_linha_de_comando(bora_home_tmp, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(transcricao, "WhisperModel", ModeloDeMentira)
    monkeypatch.delenv("HF_HOME", raising=False)
    monkeypatch.delenv("HF_HUB_DISABLE_TELEMETRY", raising=False)
    (bora_home_tmp / "modelos" / "models--Systran--faster-whisper-small").mkdir(parents=True)
    clipe = _clipe(tmp_path / "gravação do Zé.mp4")

    def rodar(*args) -> dict:
        capsys.readouterr()
        codigo = bora.main(["--json", *args])
        saida = capsys.readouterr()
        assert codigo == 0, (args, saida.out, saida.err[-2000:])
        return json.loads(saida.out)

    rodar("estilo", "criar", "--canal", "Canal Teste", "--preset", "bora", "--fonte", "Arial", "--destaque", "#00FF00")
    rodar("novo", "--nome", "Integração Zé", "--canal", "Canal Teste", "--arquivos", str(clipe))
    assert rodar("transcrever", "--projeto", "Integração Zé")["palavras"] == len(FALA)
    assert rodar("propor-cortes", "--projeto", "Integração Zé")["cortar"] >= 1  # o "no no"
    assert rodar("aprovar", "--projeto", "Integração Zé", "pode tudo")["cortar"]
    cortado = rodar("cortar", "--projeto", "Integração Zé")
    assert cortado["cortes"] >= 2 and cortado["para_s"] < cortado["de_s"] - 1.5
    rodar("legendar", "--projeto", "Integração Zé")
    rodar("zoom", "--projeto", "Integração Zé")
    som = rodar("som", "--projeto", "Integração Zé")
    assert som["musica"] is None  # o estilo pede música, mas a pasta está vazia: segue só com a voz
    previa = Path(rodar("previa", "--projeto", "Integração Zé")["arquivo"])
    final = Path(rodar("finalizar", "--projeto", "Integração Zé")["arquivo"])
    revisao = rodar("revisar", "--projeto", "Integração Zé", "--sem-juncoes")
    thumb = Path(rodar("thumb", "--projeto", "Integração Zé", "--tempo", "0:01.0")["quadro"])

    p = projeto.carregar(pasta_projeto("Integração Zé"))
    for arq in (previa, final, thumb, p.caminho("entrega/creditos.txt"), p.caminho("revisao/relatorio.md"),
                p.caminho("trabalho/legenda.ass"), p.caminho("trabalho/zoom.json"), p.caminho("trabalho/mix.wav")):
        assert arq.exists() and arq.stat().st_size > 0, arq
    assert final.parent == p.caminho("entrega") and previa == p.caminho("revisao/previa.mp4")
    assert revisao["ok"] is True, revisao["problemas"]
    d = _duracoes(final)
    assert abs(d["video"] - d["audio"]) <= 1 / FPS, d
    assert d["video"] == pytest.approx(cortado["para_s"], abs=0.1)
    assert {"transcricao", "cortes_aplicados", "legenda", "zoom", "som", "previa", "final"} <= set(p.etapas)
    assert p.modelo_transcricao == "small"
