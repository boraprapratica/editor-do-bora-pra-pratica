# Etapa 05: zoom e prévia

No modo 1, o movimento do vídeo é o zoom. Animação e texto por cima do vídeo são do modo 3 (motion e
tipografia), que ainda vai chegar.

## 1. Zoom

O zoom segue o estilo do canal:

- **leve:** alterna entre o quadro normal e um pouco mais perto a cada corte, o que disfarça o pulo da emenda;
- **dinâmico:** igual, mas aproxima mais, e ainda dá um zoom rápido nas palavras de ênfase;
- **nenhum**, ou formato **tela**: sem zoom (o comando grava um plano vazio, tudo bem).

### Ênfases (só com zoom dinâmico)

Uma ênfase é uma aproximação rápida numa palavra forte. Leia a fala do vídeo cortado em frases e escolha de 3
a 8 momentos: o gancho do começo, um número, uma revelação, a palavra mais forte de uma
frase importante. Evite duas ênfases a menos de 2 segundos uma da outra. Mostre a lista pra ela:

> "Vou dar um zoom rápido nestas palavras: 0:12 'nunca', 1:05 'três vezes', 3:40 'de graça'. Pode ser?"

Pra ler as frases (tempos do vídeo cortado):

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" texto --projeto "<nome>" --saida-final
```

O `--enfase` precisa do tempo exato da palavra, em segundos. Peça as palavras de um trecho curto em volta de
cada frase escolhida; cada linha sai como `[1:05.34 | 65.34 s] três`, e o número antes do "s" é o que vai no
`--enfase`:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" texto --projeto "<nome>" --saida-final --palavras --de 1:04 --ate 1:08
```

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json zoom --projeto "<nome>" --enfase 12.4,65.2,220.0
```

Com zoom leve, ou sem ênfase, rode sem o `--enfase`. O resultado diz quantos trechos ficaram com zoom.

## 2. Prévia

Antes do vídeo final (que demora), faça a prévia: o primeiro minuto, pequeno (540p), com os cortes, a legenda
e o zoom, e só a voz (a música entra no final).

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json previa --projeto "<nome>"
```

- Rode em segundo plano. Costuma levar de 1 a 3 minutos; a saída mostra "x% feito".
- Sai em `revisao\previa.mp4`. Peça pra ela assistir e dizer o que achou: legenda (tamanho, cor, posição),
  zoom, e os cortes que ficaram estranhos (principalmente os de `cortes_reduzidos`).
- Ajuste e rode de novo o que precisar: estilo e `legendar`, `zoom`, ou `aprovar` e `cortar` (aí refaça
  `legendar` e `zoom` também).
- Se der erro dizendo que o arquivo está aberto em outro programa, peça pra ela fechar o player e rode de novo.

## Depois

Sugira `/clear` e siga pra `etapas/06-som.md`.
