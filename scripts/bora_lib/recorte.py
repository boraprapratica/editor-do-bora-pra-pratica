"""Recorte da pessoa (estilo 26, "recortado na cena"): o fundo do vídeo some e ela fica na frente da animação.

Com fundo verde atrás da pessoa, recorta pela cor (chroma key): fica perfeito e não baixa nada. Sem fundo verde, usa o modelo u2net_human_seg (U^2-Net, licença Apache 2.0, do projeto rembg) com o onnxruntime, que já vem com a
transcrição. O modelo (176 MB) baixa uma vez, só com a autorização da pessoa (--permitir-download).
Sai uma imagem PNG com fundo transparente por quadro, em <pasta da cena>/recorte/, refeita só quando o vídeo muda."""
from __future__ import annotations

import subprocess
import sys
import urllib.request
from pathlib import Path

from .caminhos import ErroBora, bora_home, rodar, trocar

URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net_human_seg.onnx"
TAMANHO_MB = 176
LADO = 320  # o modelo olha a imagem em 320 x 320
SUAVE = 0.55  # mistura com o quadro anterior: o contorno não treme


def arquivo_modelo() -> Path:
    return bora_home() / "modelos" / "recorte" / "u2net_human_seg.onnx"


def baixar_modelo(permitir_download: bool) -> Path:
    arq = arquivo_modelo()
    if arq.exists() and arq.stat().st_size > 100 << 20:
        return arq
    if not permitir_download:
        raise ErroBora(f"Pra recortar a pessoa eu preciso baixar o modelo que separa ela do fundo ({TAMANHO_MB} MB, uma vez só, "
                       "do projeto rembg no GitHub). Peça a autorização e rode de novo com --permitir-download.")
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_name(arq.name + ".baixando")
    print(f"Baixando o modelo do recorte ({TAMANHO_MB} MB)...", file=sys.stderr, flush=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "bora"}), timeout=120) as r, open(tmp, "wb") as f:
            while bloco := r.read(1 << 20):
                f.write(bloco)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise ErroBora(f"Não consegui baixar o modelo do recorte ({e}). Confira a internet e tente de novo.") from None
    if tmp.stat().st_size < 100 << 20:
        tmp.unlink(missing_ok=True)
        raise ErroBora("O modelo do recorte veio incompleto. Tente de novo.")
    trocar(tmp, arq)
    return arq


def _tamanho(video: Path) -> tuple[int, int]:
    r = rodar(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", video])
    w, h = r.stdout.strip().split(",")[:2]
    return int(w), int(h)


def mascaras(video: Path, modelo: Path) -> bytes:
    """Uma máscara 320x320 (0 a 255) por quadro do vídeo, já suavizada no tempo."""
    import numpy as np
    import onnxruntime as ort
    s = ort.InferenceSession(str(modelo), providers=["CPUExecutionProvider"])
    entrada = s.get_inputs()[0].name
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", str(video), "-fps_mode", "passthrough", "-vf", f"scale={LADO}:{LADO}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    media, desvio = np.array([0.485, 0.456, 0.406], np.float32), np.array([0.229, 0.224, 0.225], np.float32)
    saida, antes, n = bytearray(), None, LADO * LADO * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        x = np.frombuffer(b, np.uint8).reshape(LADO, LADO, 3).astype(np.float32) / 255.0
        x = ((x - media) / desvio).transpose(2, 0, 1)[None]
        m = s.run(None, {entrada: x})[0][0, 0]
        m = (m - m.min()) / max(1e-6, m.max() - m.min())
        m = np.clip((m - 0.3) / 0.55, 0, 1) ** 1.4  # bordas mais firmes: não sobra pedaço da parede em volta do cabelo
        antes = m if antes is None else SUAVE * m + (1 - SUAVE) * antes
        saida += (antes * 255).astype(np.uint8).tobytes()
        if len(saida) // (LADO * LADO) % 30 == 0:
            print(f"Recortando a pessoa: {len(saida) // (LADO * LADO)} quadros", file=sys.stderr, flush=True)
    p.wait()
    if not saida:
        raise ErroBora("Não consegui ler o vídeo da pessoa pra recortar.")
    return bytes(saida)


def fundo_verde(video: Path) -> str | None:
    """A cor do fundo (0xRRGGBB) se o vídeo foi gravado na frente de um pano verde; None se não. Olha as bordas de 3
    quadros: se quase tudo ali é verde, dá pra recortar pela cor, que fica perfeito e rápido (sem IA e sem baixar nada)."""
    import numpy as np
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(video), "-vf", "fps=1,scale=160:90", "-frames:v", "3",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if r.returncode or len(r.stdout) < 160 * 90 * 3:
        return None
    q = np.frombuffer(r.stdout[:len(r.stdout) // (160 * 90 * 3) * 160 * 90 * 3], np.uint8).reshape(-1, 90, 160, 3).astype(np.int32)
    borda = np.concatenate([q[:, :, :12].reshape(-1, 3), q[:, :, -12:].reshape(-1, 3), q[:, :10].reshape(-1, 3)])
    verde = (borda[:, 1] > 70) & (borda[:, 1] > borda[:, 0] * 1.35) & (borda[:, 1] > borda[:, 2] * 1.35)
    if verde.mean() < 0.7:
        return None
    c = np.median(borda[verde], axis=0).astype(int)
    return f"0x{c[0]:02X}{c[1]:02X}{c[2]:02X}"


def preparar(pasta: Path, permitir_download: bool = False) -> Path:
    """Gera <pasta>/recorte/000001.png... (a pessoa com fundo transparente) a partir do eu.mp4 da cena."""
    pasta = Path(pasta)
    video, destino = pasta / "eu.mp4", pasta / "recorte"
    marca = destino / "feito.txt"
    selo = f"{video.stat().st_size} {video.stat().st_mtime_ns}"
    if marca.exists() and marca.read_text(encoding="utf-8") == selo:
        return destino
    verde = fundo_verde(video)
    if verde:
        import shutil
        print("Fundo verde: recortando pela cor...", file=sys.stderr, flush=True)
        shutil.rmtree(destino, ignore_errors=True)
        destino.mkdir(parents=True)
        rodar(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", f"chromakey=color={verde}:similarity=0.14:blend=0.06,despill=type=green,format=rgba",
               "-fps_mode", "passthrough", destino / "%06d.png"])
        marca.write_text(selo, encoding="utf-8")
        return destino
    modelo = baixar_modelo(permitir_download)
    print("Recortando a pessoa do fundo (leva perto de 1 minuto por 10 segundos de vídeo)...", file=sys.stderr, flush=True)
    m = mascaras(video, modelo)
    import shutil
    shutil.rmtree(destino, ignore_errors=True)
    destino.mkdir(parents=True)
    w, h = _tamanho(video)
    bruto = pasta / "mascaras.raw"
    bruto.write_bytes(m)
    try:
        rodar(["ffmpeg", "-v", "error", "-y", "-i", video, "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{LADO}x{LADO}", "-i", bruto,
               "-filter_complex", f"[1]scale={w}:{h}:flags=bicubic,gblur=sigma=1.5[m];[0]format=rgb24[v];[v][m]alphamerge,format=rgba",
               "-fps_mode", "passthrough", destino / "%06d.png"])
    finally:
        bruto.unlink(missing_ok=True)
    marca.write_text(selo, encoding="utf-8")
    return destino
