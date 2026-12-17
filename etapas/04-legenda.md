# Etapa 04: legenda

Objetivo: a legenda do vídeo cortado, no estilo do canal, com a palavra falada em destaque. O arquivo
(`trabalho\legenda.ass`) entra na prévia e no vídeo final. Ela não é queimada agora: a montagem é uma só, no fim.

## 1. Conferir as palavras (opcional, vale a pena com nomes)

A legenda usa o texto de `trabalho/palavras-saida.json` (a transcrição já na linha do tempo do vídeo cortado).
Se ela citou nomes, marcas ou termos difíceis, leia a fala do vídeo cortado com o comando `texto` (não abra o
JSON inteiro) e procure erros de grafia:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" texto --projeto "<nome>" --saida-final
```

Mostre o que achou ("no 2:10 saiu 'Bora pra pratica', o certo é 'Bora Pra Prática'?").

Com o "pode", ache cada entrada no `palavras-saida.json` com uma busca pelo texto da palavra errada (o arquivo
tem um campo por linha) e corrija só o valor de `"palavra"`, nunca os tempos. Se o `cortar` rodar de novo
depois, ele refaz esse arquivo e a correção precisa ser feita de novo. Pra próxima vez, os nomes certos vão no
`--nomes` da transcrição.

## 2. Gerar a legenda

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json legendar --projeto "<nome>"
```

É rápido. Mostra quantos trechos de legenda foram feitos.

- Ela só vai ver a legenda na prévia (etapa 05). Avise isso.
- No vídeo gravado a legenda sai 20% maior que o tamanho do estilo, e cada trecho entra com o som da fala (nunca
  antes). Linha comprida diminui sozinha pra não encostar na borda; vídeo em pé fica acima do rodapé e longe dos
  botões do Short.
- Tamanho, cor do texto, palavras por vez, fonte e cor de destaque vêm do estilo do canal. Pra mudar, refaça o
  estilo (veja "Mudar o estilo depois" em `etapas/01-estilo-do-canal.md`) e rode `legendar` de novo.
- Se ela gostou ou não gostou de algo que vale pros próximos vídeos ("legenda maior"), anote no caderno de
  aprendizados do canal.

## Depois

Siga pra `etapas/05-motion.md` (zoom e prévia).
