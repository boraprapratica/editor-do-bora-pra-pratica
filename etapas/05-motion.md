# Etapa 05: zoom e prévia

No modo 1, o movimento do vídeo é o zoom e o texto grande ao lado de quem fala. Animação por cima do vídeo é das
cenas (etapa 05b).

## 1. Zoom

O zoom segue o estilo do canal:

- **leve:** alterna entre o quadro normal e um pouco mais perto a cada corte, o que disfarça o pulo da emenda;
- **dinâmico:** igual, mas aproxima mais, e ainda dá um zoom rápido nas palavras de ênfase;
- **nenhum:** sem zoom (o comando grava um plano vazio, tudo bem);
- **no rosto (automático):** quem fala pra câmera tem o rosto achado sozinho (a primeira vez leva uns 10 segundos por
  minuto de vídeo). O zoom aproxima do rosto, segura o topo da cabeça (nunca corta o cabelo) e acompanha a pessoa
  devagar se ela se mexe. O resultado diz "mirando o rosto". Se disser "mirando o meio da tela", não achou rosto
  (ou falta o opencv): o vídeo sai igual, só sem essa mira;
- **formato tela** (gravação de tela): o zoom é automático. O `zoom` acha onde a ação acontece (texto aparecendo,
  janela que abre, rolagem) e aproxima ali pra dar pra ler, e volta pra tela inteira quando troca de janela. Não
  precisa escolher nada. Se ela não quiser, use `--tela parado`.
- **Foco na fala** (também automático, no mesmo `zoom`): o comando lê o texto da tela com o leitor que já vem no
  Windows e, quando ela fala uma frase que está escrita na tela, mostra só essa linha (ou duas), grande no meio,
  com o resto desfocado, e acende cada palavra na hora em que ela fala. É o que deixa o tutorial bom de assistir
  sem pausar. Leva uns minutos a mais (um quadro por segundo de vídeo). Conte pra ela quantos focos saíram.

### Texto grande (quem fala pra câmera)

Um texto grande ao lado da pessoa, na palavra que ela precisa guardar: um número, uma promessa, a virada. Ele entra
junto com o som da palavra, fica na altura dos olhos dela, do lado livre, e a pessoa ganha um zoom leve por baixo
(e vai um pouco pro outro lado, abrindo espaço). É o que tira o vídeo de "ficou só naquilo". Escolha de 4 a 8 no
vídeo (um a cada 20 a 40 segundos), de 1 a 4 palavras, as que ela disse, e mostre a lista antes:

> "Vou pôr texto grande em: 0:12 'NUNCA MAIS', 1:05 '3 VEZES', 2:40 'DE GRAÇA'. Pode ser?"

1. Ache o tempo exato da palavra com `texto --saida-final --palavras --de <início> --ate <fim>` (o número antes do "s").
2. `destaque --projeto "<nome>" --de 65.34 --texto "3 VEZES"`. O texto fica o tempo de ler (de 1,6 a 4 s); pra
   mudar, use `--ate`. `|` quebra a linha (`"FEITO|EM 1 DIA"`: a segunda linha entra logo depois) e `*palavra*`
   sai na cor do canal (`"*3* VEZES"`).
3. Lista, tira e limpa como os outros destaques (`destaque --projeto "<nome>"`, `--tirar`, `--limpar`). Entra na
   `previa` e no `finalizar`.
4. Cada texto grande entra com um pop baixinho (no `som`, junto com os sons das cenas), e a legenda some enquanto ele
   está na tela. No vídeo gravado, os outros efeitos sonoros vêm das cenas animadas (05b): sem cena, o som é só esse pop.

### Destaques (gravação de tela e print)

Na gravação de tela, o que mais ajuda quem assiste é o **destaque**: o pedaço importante (a frase da resposta, o
comando, o botão) aumentado num quadro, com o resto da tela desfocado e mais escuro. Escolha de 3 a 6 momentos, os
mais importantes do vídeo, de 3 a 6 segundos cada, e mostre a lista pra ela antes:

> "Vou destacar: 0:42 o comando de instalar, 1:50 o aviso de pouco espaço, 2:46 a lista do que ele faz. Pode ser?"

1. Pra achar a área, tire um quadro com régua no meio do trecho: `cena quadro --projeto "<nome>" --em <segundos>`.
   A tela vem dividida em décimos. A área é esquerda,cima,direita,baixo de 0 a 1.
2. `destaque --projeto "<nome>" --de 166 --ate 171.5 --area 0.37,0.43,0.72,0.79`. Sem `--area`, ele usa sozinho
   a área onde a tela mais mudou naquele momento (precisa do `zoom` rodado antes): bom pra texto aparecendo.
3. `destaque --projeto "<nome>"` lista, `--tirar <número>` tira um e `--limpar` tira todos.
4. Os destaques entram na `previa` e no `finalizar`. Se os cortes mudarem, confira os tempos de novo.
5. Nunca destaque e-mail, senha, chave ou nome de outra pessoa.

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
