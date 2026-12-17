# Etapa 05d: estilos de filme (pasta `estilos-filme/`)

São 29 estilos de filme animado de **Gabriel Sartori** (licença CC BY 4.0), como vaporwave, ukiyo-e, gibi da rua,
mangá, mapa de metrô, quadrinho de super-herói, VHS e Windows 95. Cada um tem um `prompt.md` em inglês, de umas 2.000
linhas, com o visual, um motor de animação de referência e o jeito de contar a história. Servem pro modo 2 (só a voz).
Eles têm os números de 27 a 55, com as capas no mostruário `cenas/visuais/mostruario-filmes.jpg` (vem no `visual mostrar`). Os números estão em `estilos-filme/numeros.json`, e o `README.md` de cada pasta diz pra que ele serve.

**Crédito obrigatório.** Todo vídeo feito com um deles leva na descrição: "Estilo de Gabriel Sartori
(https://gsartori.com/skills/<pasta-do-estilo>), licença CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/deed.pt_BR)."

## 1. Crie a cena

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json cena nova --nome "<nome>" --voz "<áudio>" --formato 16:9 --filme <número de 27 a 55, ou a pasta do estilo>
```

Sai igual a uma cena só de voz, com o áudio sem o silêncio do começo e a fala com os tempos. A diferença é que você
escreve um `filme.html` na pasta da cena, e não um `cena.js`. O filme é feito a 30 quadros por segundo.

## 2. Leia o estilo inteiro

Leia o `estilos-filme/<pasta-do-estilo>/prompt.md` todo e siga o visual dele à risca. O código de referência que vem
junto (`Motion`, o kit de som e a implementação) é só um esboço: às vezes é de outro tamanho (1280x720), usa fontes da
internet ou traz pedaços de outros estilos. No piloto (vaporwave, 16/12), escrever o filme do zero, a 1920x1080, seguindo
o texto do estilo, deu melhor resultado. Se aproveitar o código, tire o player (`mount`, que usa `performance.now`) e o
kit de som.

## 3. O que muda pra caber no bora

O texto do estilo foi feito pra um roteiro escrito, de 10 a 16 segundos. Aqui a história é a **voz da pessoa**:

1. **O tempo vem da fala.** A página recebe `window.C` com `w`, `h`, `dur` (a duração exata, em segundos) e
   `palavras` (`[{p, t, f}]`: a palavra, o começo e o fim). Cada coisa entra na hora em que é dita. O filme dura
   exatamente `C.dur`, nem mais nem menos. Pra vídeo mais longo, divida a fala em blocos de ideia, como na etapa 05b.
2. **Sem som na página.** Não use Web Audio. A skill põe a voz, a música e os efeitos. Os efeitos vão num `sons.json`
   ao lado do `filme.html`: `[{"tipo": "impacto", "t": 1.2, "vol": 0.6}, ...]`, com os tipos de sempre (impacto,
   pop, moeda, tique e os da biblioteca, veja a 05b) e as regras de critério da 05b.
3. **Sem botão de play e sem internet.** O filme não toca sozinho: a skill desenha cada quadro chamando o `seek`.
   Nada de Google Fonts, imagem ou script de fora. A fonte do texto é a `Titulo`, que a skill carrega antes do primeiro quadro.
4. **Exponha o `window.film`**, como o estilo pede, mas sem o `renderAudio`:
   `window.film = { canvas, width: C.w, height: C.h, fps: 30, duration: C.dur, ready, seek(t) }`. O `seek(t)`
   desenha exatamente aquele instante, em menos de 50 ms. O `ready` é uma Promise que resolve quando tudo está pronto.
5. **Formato.** O canvas tem `C.w` x `C.h`. No Short (1080x1920), recomponha a cena em pé, sem esticar.
6. **Cada quadro depende só do tempo.** Nada de `Math.random`, `Date.now` ou `performance.now`: use um gerador com
   semente, como o estilo ensina. O `cena montar` recusa o filme que usa esses.
7. **Legenda.** Ela vem ligada e fica no último quinto da tela: deixe essa faixa sem texto do filme. Se o filme já
   escreve a fala inteira, desligue com `--legenda nao`.
8. **Só o que foi dito.** Texto e número na tela saem da fala. Confira se a transcrição ouviu certo. Letreiro de
   enfeite que o estilo pede (como "PLAY", "CH-01" ou um relógio de fita) vira ícone sem palavra (▶, ⏺).
9. **Bichos da casa.** A capivara e a preguiça que o estilo traz podem ficar pequenas no fundo, como enfeite, sem roubar a
   cena.
10. **Sons que combinam.** Nos estilos de fita e tela antiga, use os da biblioteca `rewind` e `glitch` (precisam do
   `efeitos baixar` uma vez), além de impacto, pop e tique.
11. **A cena muda a cada ideia.** Cada ideia da fala vai pra outro lugar ou outra câmera: a rua, a padaria, o quarto,
   um close no celular, o céu. Troque com um movimento contínuo (a câmera anda, sobe, entra), como o estilo ensina.
   Um cenário fixo com objetos trocando no meio não serve (teste de 16/12: "ficou só naquilo").
12. **Nada encosta.** Placas e nomes ficam longe dos personagens e uns dos outros, e nada importante fica atrás da legenda
   (a faixa de baixo). No Short, confira de novo depois de recompor: o teste de 16/12 teve placa encostando em robô.
13. **Os personagens atuam.** Eles andam, apontam, levam susto, pegam o celular, correm, comemoram, sempre no tempo da
   palavra. Personagem parado acenando o vídeo inteiro não vale.

## 4. Gere e confira

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" cena montar --nome "<nome>"
```

Olhe a folha de quadros (uma imagem só). **Se o mesmo enquadramento aparece em mais da metade dos quadros, o filme
está parado: refaça antes de mandar** (regras 11 e 13). Se der erro "o filme não abriu", abra o `filme.html` no navegador com
`window.C` de teste, procure o erro no console e corrija. Mande o `cena.mp4` pra pessoa e lembre do crédito na
descrição.
