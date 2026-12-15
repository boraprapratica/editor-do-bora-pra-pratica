"""Projeto de vídeo: pasta com as fontes, as etapas feitas e o que cada etapa produziu."""
from __future__ import annotations

import dataclasses
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import midia
from .caminhos import ErroBora, escrever_texto, pasta_projeto, rodar, slug

SUBPASTAS = ("trabalho", "entrega", "musica", "revisao")
VERSAO = 1  # do formato do projeto.json e do edl.json; a leitura aceita campo a mais ou a menos


def so_campos(classe, d: dict) -> dict:
    """Só as chaves que a dataclass conhece (arquivo de outra versão da skill pode ter campo a mais)."""
    nomes = {f.name for f in dataclasses.fields(classe)}
    return {k: v for k, v in d.items() if k in nomes}


@dataclass
class Fonte:
    id: str
    arquivo: str
    info: dict
    faixa_audio: int = 0
    audio_externo: dict | None = None  # {"arquivo", "offset_s", "deriva"}


@dataclass
class Projeto:
    nome: str
    pasta: Path
    canal: str
    fontes: list[Fonte] = field(default_factory=list)
    etapas: dict[str, str] = field(default_factory=dict)
    modelo_transcricao: str = ""  # o modelo do 'transcrever'; a revisão ouve as emendas com o mesmo (I5)

    def caminho(self, rel: str) -> Path:
        return self.pasta / rel

    def salvar(self) -> None:
        self.pasta.mkdir(parents=True, exist_ok=True)
        dados = {"versao": VERSAO, "nome": self.nome, "canal": self.canal, "etapas": self.etapas,
                 "modelo_transcricao": self.modelo_transcricao,
                 "fontes": [dataclasses.asdict(f) for f in self.fontes]}
        escrever_texto(self.pasta / "projeto.json", json.dumps(dados, ensure_ascii=False, indent=2) + "\n")

    def marcar(self, etapa: str, estado: str = "feito") -> None:
        self.etapas[etapa] = estado
        self.salvar()


# O que cada etapa produz a partir da lista de cortes. Quando os cortes mudam, isso fica velho (I3).
PLANOS = ("trabalho/legenda.ass", "trabalho/zoom.json", "trabalho/mix.wav", "trabalho/som.json", "revisao/previa.mp4",
          "revisao/relatorio.md")  # o relatório da revisão é do vídeo anterior (o status mandaria pular o 'revisar')
ETAPAS_PLANOS = ("legenda", "zoom", "som", "previa", "final")
CORTE_APLICADO = ("trabalho/edl.json", "trabalho/voz.wav", "trabalho/palavras-saida.json")


def invalidar(p: Projeto, *, corte: bool = False) -> None:
    """Apaga a legenda, o zoom, o som, a prévia e o relatório da revisão feitos com os cortes de antes e tira essas
    etapas (e a do vídeo final) do projeto.json: o próximo passo volta a ser o 'legendar'.

    corte=True (aprovação ou proposta nova): também a lista de cortes aplicada, a voz cortada e as palavras do vídeo
    cortado, e a etapa 'cortes_aplicados' (o próximo passo volta a ser o 'cortar'). O vídeo final já feito fica na
    pasta entrega, mas revisar e thumb recusam vídeo mais velho que a lista de cortes (video_final)."""
    for rel in PLANOS + (CORTE_APLICADO if corte else ()):
        p.caminho(rel).unlink(missing_ok=True)
    for etapa in ETAPAS_PLANOS + (("cortes_aplicados",) if corte else ()):
        p.etapas.pop(etapa, None)
    p.salvar()


def video_final(p: Projeto) -> Path:
    """O MP4 da pasta entrega, desde que seja dos cortes atuais (feito depois da última lista de cortes)."""
    mp4 = p.caminho(f"entrega/{slug(p.nome)}.mp4")
    if not mp4.exists():
        raise ErroBora("Ainda não tem o vídeo final. Rode antes o comando: finalizar --projeto \"<nome>\".")
    edl = p.caminho("trabalho/edl.json")
    if not edl.exists():
        raise ErroBora("Os cortes mudaram depois do vídeo final. Refaça, nesta ordem: cortar, legendar, zoom, som e "
                       "finalizar --projeto \"<nome>\".")
    if mp4.stat().st_mtime < edl.stat().st_mtime:
        raise ErroBora("O vídeo final é de antes do último 'cortar'. Refaça, nesta ordem: legendar, zoom, som e "
                       "finalizar --projeto \"<nome>\".")
    return mp4


def _com_imagem(arq: Path, destino: Path) -> Path:
    """Áudio sem imagem (modo só voz) ganha um vídeo preto por baixo, pra passar pelo mesmo corte de erros.
    O áudio vai copiado igual: o arquivo da pessoa não muda."""
    videos, audios = midia._fluxos(arq)
    if videos or not audios:
        return arq
    destino.parent.mkdir(parents=True, exist_ok=True)
    print("É só áudio: preparando pra cortar os erros...", file=sys.stderr, flush=True)
    rodar(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=320x180:r=30", "-i", arq, "-map", "0:v", "-map", "1:a:0", "-shortest",
           "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", destino.with_suffix(".mov")])
    return destino.with_suffix(".mov")


def criar(nome: str, canal: str, arquivos: list[Path], audio_externo: Path | None = None, faixa: int | None = None) -> Projeto:
    if not arquivos:
        raise ErroBora("Escolha pelo menos um arquivo de vídeo.")
    pasta = pasta_projeto(nome)
    if (pasta / "projeto.json").exists():
        raise ErroBora(f"Já existe um projeto com o nome '{nome}'. Escolha outro nome ou use o que já existe.")
    if audio_externo is not None and not Path(audio_externo).exists():
        raise ErroBora(f"Não encontrei o arquivo de áudio: {audio_externo}")
    fontes = []
    pasta.mkdir(parents=True, exist_ok=True)
    for i, arq in enumerate(arquivos, 1):
        arq = _com_imagem(Path(arq), pasta / "trabalho" / f"so-audio-f{i}.mp4")
        info = midia.sondar(Path(arq))
        faixa_usada = 0
        if info.faixas_audio == 0 and audio_externo is None:
            raise ErroBora(f"O arquivo '{Path(arq).name}' está sem áudio. Passe o áudio gravado à parte (--audio) ou escolha outro arquivo.")
        if info.faixas_audio > 1:
            if faixa is None:
                raise ErroBora(
                    f"O arquivo '{Path(arq).name}' tem {info.faixas_audio} faixas de áudio. "
                    f"Diga qual usar com --faixa (de 0 a {info.faixas_audio - 1})."
                )
            faixa_usada = faixa
        elif faixa is not None and info.faixas_audio == 1:
            faixa_usada = faixa
        if info.faixas_audio and not 0 <= faixa_usada < info.faixas_audio:
            raise ErroBora(f"O arquivo '{Path(arq).name}' não tem a faixa {faixa_usada}. Escolha de 0 a {info.faixas_audio - 1}.")
        ext = ({"arquivo": str(Path(audio_externo).resolve()), "offset_s": 0.0, "deriva": 0.0}
               if audio_externo is not None else None)
        fontes.append(Fonte(id=f"f{i}", arquivo=str(Path(arq).resolve()), info=dataclasses.asdict(info),
                            faixa_audio=faixa_usada, audio_externo=ext))
    p = Projeto(nome=nome, pasta=pasta, canal=canal, fontes=fontes)
    for sub in SUBPASTAS:
        (pasta / sub).mkdir(parents=True, exist_ok=True)
    p.salvar()
    return p


def carregar(pasta: Path) -> Projeto:
    arq = Path(pasta) / "projeto.json"
    if not arq.exists():
        raise ErroBora(f"Não achei um projeto em {pasta}.")
    d = json.loads(arq.read_text(encoding="utf-8"))
    return Projeto(nome=d["nome"], pasta=Path(pasta), canal=d["canal"], etapas=d.get("etapas", {}),
                   modelo_transcricao=d.get("modelo_transcricao", ""),
                   fontes=[Fonte(**so_campos(Fonte, f)) for f in d["fontes"]])


def _minutos(s: float) -> str:
    return f"{int(s // 60)}min{int(s % 60):02d}s"


def inventario(p: Projeto) -> dict:
    avisos, linhas, total = [], [], 0.0
    for f in p.fontes:
        i = f.info
        total += i["dur"]
        fps = i["fps_num"] / i["fps_den"]
        linhas.append({"id": f.id, "arquivo": f.arquivo, "fps": round(fps, 3), "resolucao": f"{i['w']}x{i['h']}",
                       "duracao_s": round(i["dur"], 1), "hdr": i["hdr"], "vfr": i["vfr"]})
        if i["vfr"]:
            avisos.append(f"{Path(f.arquivo).name}: o vídeo tem quadros por segundo variáveis (comum em gravação de celular ou de tela). "
                          f"Vou converter para {fps:g} quadros por segundo na montagem.")
    if total > 30 * 60:
        avisos.append(f"São {_minutos(total)} de vídeo no total. Passando de 30 minutos, o processamento fica bem lento neste PC.")
    return {"projeto": p.nome, "fontes": linhas, "duracao_total_s": round(total, 1), "avisos": avisos}


def _texto_inventario(inv: dict) -> str:
    out = [f"Projeto: {inv['projeto']}"]
    for f in inv["fontes"]:
        out.append(f"- {f['id']}: {Path(f['arquivo']).name} | {f['fps']:g} fps | {f['resolucao']} | {_minutos(f['duracao_s'])} "
                   f"| HDR: {'sim' if f['hdr'] else 'não'} | quadros variáveis: {'sim' if f['vfr'] else 'não'}")
    out += [f"AVISO: {a}" for a in inv["avisos"]]
    return "\n".join(out)


def _cmd_novo(args):
    p = criar(args.nome, args.canal, [Path(a) for a in args.arquivos],
              Path(args.audio) if args.audio else None, args.faixa)
    if args.json:
        return {"pasta": str(p.pasta), "fontes": [f.id for f in p.fontes]}
    return f"Projeto '{p.nome}' criado em {p.pasta} com {len(p.fontes)} arquivo(s)."


def _cmd_inventario(args):
    inv = inventario(carregar(pasta_projeto(args.projeto)))
    return inv if args.json else _texto_inventario(inv)


def _cmd_status(args):
    p = carregar(pasta_projeto(args.projeto))
    if args.json:
        return {"projeto": p.nome, "canal": p.canal, "etapas": p.etapas}
    feitas = [f"- {e}: {s}" for e, s in p.etapas.items()] or ["- nenhuma etapa feita ainda"]
    return "\n".join([f"Projeto: {p.nome} (canal {p.canal})", *feitas])


def registrar(sub) -> None:
    p = sub.add_parser("novo", help="cria um projeto de vídeo")
    p.add_argument("--nome", required=True)
    p.add_argument("--canal", required=True)
    p.add_argument("--arquivos", nargs="+", required=True)
    p.add_argument("--audio", help="áudio gravado à parte (microfone)")
    p.add_argument("--faixa", type=int, help="qual faixa de áudio usar (começa em 0)")
    p.set_defaults(funcao=_cmd_novo)
    p = sub.add_parser("inventario", help="mostra o que tem em cada arquivo do projeto")
    p.add_argument("--projeto", required=True)
    p.set_defaults(funcao=_cmd_inventario)
    p = sub.add_parser("status", help="mostra em que etapa o projeto está")
    p.add_argument("--projeto", required=True)
    p.set_defaults(funcao=_cmd_status)
