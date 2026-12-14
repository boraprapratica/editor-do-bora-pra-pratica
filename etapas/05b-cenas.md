# Etapa 05b: cenas animadas

É o que faz o vídeo parecer editado de verdade. Tem dois jeitos:

- **Com a pessoa na tela:** ela está falando, encolhe pra dentro de um quadro, abre uma animação que mostra o que
  ela está dizendo, ela continua falando ali dentro e depois volta pra tela cheia.
- **Só com a voz:** o áudio inteiro vira uma história animada, em pé (Shorts) ou deitada. Serve pra quem não quer
  aparecer, pra canal de animação e pra aproveitar áudio de live.

Quem desenha a cena é você. As peças e os movimentos já estão prontos: você só escreve o arquivo `cena.js` da cena.

## Antes da primeira cena

Precisa do HyperFrames (uns 111 MB) e do Node. Rode `conferir` e olhe a linha de efeitos. Se faltar algo, mostre
pra pessoa, espere o "pode" e só então rode `instalar node` ou `instalar hyperframes`.

## 1. Escolha os momentos

Leia a fala com `texto --projeto "<nome>" --saida-final`. Procure trechos de 8 a 20 segundos em que ela **explica
alguma coisa que dá pra ver**: um processo com passos, uma comparação, um dinheiro que entra e sai, um prazo, uma
história com personagem. Opinião, conversa e emoção ficam melhores com ela em tela cheia.

Num vídeo de 10 minutos, de 4 a 8 cenas já mudam tudo. Deixe ela em tela cheia entre uma cena e outra.

Mostre a lista antes de desenhar: o tempo, a frase e, numa linha, o que vai aparecer. Comece por **uma** cena, mande
pra pessoa e só faça as outras depois do ok dela.

## 2. Crie a cena

Com a pessoa na tela (os tempos são do vídeo cortado):

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" cena nova --projeto "<nome>" --nome "calendario" --de 19.3 --ate 31.8 --rosto 0.48,0.38
```

- Leia a fala que o comando mostra: se a primeira ou a última palavra cair no meio de uma frase, rode de novo com outro tempo.
- Comece uns 2 a 4 segundos antes da explicação e termine uns 2 depois, pra ela aparecer inteira no começo e no fim.
- `--rosto` é o centro do rosto na tela, de 0 a 1 (largura,altura). Pra acertar, rode
  `cena quadro --projeto "<nome>" --em 19.3` e abra a imagem: ela vem com uma régua.

Só com a voz:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" cena nova --nome "canal novo" --voz "<áudio>" --formato 9:16 --destaque "#E5121D" --segunda "#FFFFFF" --fundo "#0D0D0E"
```

- `--canal "<canal>"` usa as cores do canal no lugar das três cores.
- Até 90 segundos por áudio.

O comando mostra a fala, com o tempo antes de cada palavra (`[4.20] dinheiro` = "dinheiro" começa aos 4,20 s da cena),
e diz onde está o `cena.js`.

## 3. Pense na história antes de escrever

Escreva pra você mesmo, em 3 a 6 linhas: "quando ela fala X, acontece Y". Regras que valem sempre:

1. **Mostre, não escreva.** A cena é a ideia acontecendo: o cadeado bate no dinheiro, as moedas saem, o personagem é
   barrado. Nunca repita a fala em texto. Texto só em etiqueta curta de objeto ("SALDO", "NOVO", "5 ANOS").
2. **Nada aparece antes da palavra.** Todo movimento com sentido usa `B.em("palavra")`. Número e nome, sobretudo.
3. **Uma ideia por vez, grande.** No máximo 3 ou 4 coisas na tela, e elas ocupam o espaço: a peça principal tem pelo
   menos 400 px (deitada) ou 350 px (em pé). Cartão é do tamanho do que vai dentro, nunca uma caixa grande e vazia. As
   peças ficam alinhadas entre si, com uns 40 a 60 px de respiro, e centralizadas na altura da tela.
4. **Nunca fica parado.** A cada 1 a 2 segundos alguma coisa muda. O fundo já se mexe sozinho.
5. **Uma ênfase só por cena, ou nenhuma.** `B.enfase` põe uma palavra forte batendo na tela com som. É um detalhe.
6. **Só o que foi dito.** Não invente número, resultado, views nem nome. Gráfico vai sem números.
7. **Nada de rosto, nome ou @ de outra pessoa, nem logotipo de marca.** Use personagens e ícones.
8. **Sem som na troca de cena.** Som é de coisa batendo, surgindo ou caindo, e as peças já trazem o delas.

## 4. Escreva o `cena.js`

Antes da primeira, leia um exemplo inteiro que já foi aprovado e veja como ele usa o espaço e a fala:
`cenas/exemplos/com-a-pessoa.js` (o dinheiro que é retido e devolvido) ou `cenas/exemplos/so-voz.js` (a história do
canal novo, em pé). É pra aprender o jeito, não pra copiar a cena.

```js
function desenhar(B, W, H) {
  var t = B.em("ganho");
  B.encolhe(t, { forma: "quadro" });               // a pessoa vira um quadro à direita
  var cal = B.calendario(430, 540, 680, { titulo: "TODO MÊS" });
  B.entra(cal, t + 0.12, "baixo", { fica: -1.5 }); B.diasEntram(cal, t + 0.45);
  var saldo = B.cartao(985, 335, 310, 340, { titulo: "SALDO" });
  B.surge(saldo, B.em("saldo"));
  for (var d = 7; d <= 12; d++) {
    var quando = B.em("7") + (d - 7) * 0.14, p = B.diaDe(cal, d), m = B.moeda(p.x, p.y);
    B.acende(cal, d, quando); B.surge(m, quando, { dur: 0.1, som: false });
    B.voa(m, 903 + ((d - 7) % 3) * 82, 330 + Math.floor((d - 7) / 3) * 92, quando + 0.1);
  }
  B.cresce(B.em("exatamente") - 0.3);              // ela volta pra tela cheia
}
```

Todas as posições são do **centro** da peça. A tela deitada tem 1920x1080 e a em pé tem 1080x1920.

**O que é criado depois fica na frente.** Crie na ordem: fundo, cartões, linhas, o que vai dentro deles e, por último, o
que voa por cima. É a causa de quase toda peça tapada.

**Com a pessoa na tela:** `B.encolhe` e `B.cresce` são obrigatórios. Ela fica à direita: use de x = 60 a x = 1180 pras
peças. `forma: "quadro"` (600x750, centro em 1536,540) ou `"circulo"` (540x540). O `B.cresce` leva 0,7 s e precisa
acabar antes do fim da cena.

**Comece de um layout pronto** (deitada, com a pessoa à direita). São as medidas das cenas aprovadas: escolha o que combina
com a ideia e só troque o conteúdo. Tudo fica centrado em y = 540, a altura da pessoa.

| Ideia | Peças (x, y, larg, alt) |
|---|---|
| Uma coisa acontece com alguém | personagem em (250, 560), larg 330; cartão em (790, 540, 640, 640) |
| Vai de um lugar pra dois | cartão em (270, 540, 430, 450); cartões em (1000, 350, 390, 320) e (1000, 730, 390, 320); fios de (490, 480) a (800, 350) e de (490, 600) a (800, 730) |
| Prazo, mês, dia certo | calendário em (430, 540), larg 680; cartão em (985, 335, 310, 340); outra peça em (985, 745), larg 300 |
| Antes e depois, isso ou aquilo | cartões em (330, 540, 500, 600) e (900, 540, 500, 600) |
| Três passos | cartões em (225, 540, 340, 420), (620, 540, 340, 420) e (1015, 540, 340, 420), com fios entre eles |

Dentro de um cartão com título, use da altura 110 até 40 antes do fim, e **preencha**: 6 moedas em 2 fileiras de 3, com
larg 150, enchem um cartão de 640; um ícone sozinho vai com 45% da largura do cartão, no meio. Se duas coisas dividem o
cartão em momentos diferentes (moedas, depois um gráfico), a primeira sai antes de a outra entrar, e cada uma usa o
espaço todo. Guarde os números numa variável no começo do desenho e calcule as posições a partir deles.

**Em pé, só com a voz:** deixe o importante entre y = 200 e y = 1420 e longe dos 150 px da direita embaixo, por causa
dos botões do aplicativo. A faixa de y = 1430 a y = 1570 é da legenda: nenhuma peça nem `B.enfase` fica ali. A primeira imagem já tem que estar na tela no tempo 0: crie a peça sem movimento de entrada.
Troque de cenário a cada ideia com grupos: `var a = B.grupo(), b = B.grupo()`, crie as peças com `{ em: a }` e
`{ em: b }`, e faça `B.troca(a, b, t)` (a primeira sobe e a segunda entra por baixo, em 0,5 s; não mova o grupo `b`
antes disso).

### Tempo

| Chame | O que faz |
|---|---|
| `B.em("palavra", vez)` | o segundo em que a palavra começa; `vez` = 2 pra segunda vez que ela é dita |
| `B.dur` | quanto a cena dura |

Escreva a palavra como aparece na fala que o comando mostrou (acento e pontuação não importam).

### Peças

Todas aceitam no fim um `{ em: grupo }`. As cores são `"destaque"`, `"segunda"`, `"claro"`, `"escuro"` e `"cinza"`.

| Peça | Como chamar |
|---|---|
| Cartão de vidro | `B.cartao(x, y, larg, alt, { titulo: "SALDO" })` |
| Plaquinha | `B.selo("NOVO", x, y, { tam: 54, cor: "claro" })` |
| Texto solto (pouco!) | `B.texto("30", x, y, tam, { cor: "destaque" })` |
| Número que corre | `B.contador(x, y, tam, de, ate, t0, t1, { antes: "R$ ", depois: "%" })` |
| Calendário | `B.calendario(x, y, larg, { titulo })`, `B.diasEntram(cal, t)`, `B.acende(cal, dia, t, cor)`, `B.diaDe(cal, dia)` |
| Moeda | `B.moeda(x, y, larg)` |
| Cadeado | `B.cadeado(x, y, larg)` |
| Vídeo (retângulo com play) | `B.video(x, y, larg, { cor: "cinza" })`; com `pe: true` fica em pé, como um Short |
| Personagem (tevezinha com rosto) | `B.personagem(x, y, larg, { cor, velho: true })`, `B.humor(p, "triste", t)` (só no que não é velho) |
| Segurança de óculos | `B.seguranca(x, y, larg)` |
| Pessoa do público | `B.pessoa(x, y, larg, { cor })` |
| Barreira listrada | `B.barreira(x, y, larg)` |
| Barra que enche | `B.barra(x, y, larg, "CONFIANÇA")`, `B.enche(barra, 0.6, t, dur)` |
| Linha ligando duas coisas | `B.fio(x1, y1, x2, y2, t, { cor })` |
| Gráfico de linha, sem número | `B.grafico(x, y, larg, alt, [0.1, 0.2, 0.9], t, dur)` |
| Ícone | `B.icone("foguete", x, y, larg, { cor })` |
| Imagem da pessoa (PNG, JPG) | ponha o arquivo em `imagens\` na pasta da cena e use `B.imagem("logo.png", x, y, larg)` |
| Desenho seu | `B.svg(x, y, larg, alt, "0 0 100 100", '<path .../>')` |
| Caixa livre | `B.caixa(x, y, larg, alt, { estilo: "css", texto, tam })` |

Ícones: megafone, pessoas, lampada, foguete, alvo, relogio, check, xis, coracao, documento, celular, lupa, estrela,
play, sacola, casa, livro, camera, computador, seta, alerta, trofeu, microfone, balao.

Faltou alguma coisa? Desenhe com `B.svg`, em formas simples e cheias, do mesmo jeito dos ícones. Nas cores, use
`style="fill:var(--destaque)"` ou `var(--segunda)`, pra seguir o canal.

Peça dentro de peça: `{ em: cartao }` usa posições contadas do canto de cima do cartão, e ela anda junto com ele. Peça que vai sair de um cartão e ir pra outro (moeda que voa) **não** leva
`{ em: cartao }`: crie solta, com a posição na tela.

### Movimentos

| Movimento | Como chamar |
|---|---|
| Aparecer com um pulinho e som | `B.surge(peca, t)` (`{ som: false }` tira o som) |
| Entrar de fora da tela | `B.entra(peca, t, "baixo")` (esquerda, direita, cima, baixo) |
| Sair da tela | `B.sai(peca, t, "cima")` |
| Bater na tela com impacto | `B.bate(peca, t)` (cadeado, selo, carimbo) |
| Sumir, ou aparecer sem pulinho | `B.some(peca, t)`, `B.aparece(peca, t)` |
| Deslocar (dx, dy) do lugar onde foi criada, ou um grupo | `B.desloca(peca, dx, dy, t, dur)` |
| Crescer ou diminuir | `B.tamanho(peca, 0.5, t, dur)` |
| Andar até um ponto | `B.move(peca, x, y, t, dur)` |
| Voar em arco, com som de moeda | `B.voa(peca, x, y, t, dur)` |
| Pular, tremer, pulsar | `B.pulo(peca, t, altura)`, `B.treme(peca, t)`, `B.pulsa(peca, t)` |
| Balançar de leve | `B.flutua(peca, t, dur)` |
| Virar uma coisa em outra | `B.vira(velha, nova, t)` |
| Faíscas | `B.faisca(x, y, t)` |
| Trocar de cenário | `B.troca(grupoA, grupoB, t)` |
| Palavra de ênfase, com impacto | `B.enfase("COMIGO", t, ate)` |
| Um som sozinho | `B.som("impacto", t, 0.5)` (impacto, pop, moeda, tique) |

- Peça sem movimento de entrada já está na tela desde o começo. `surge`, `bate`, `entra` e `aparece` escondem a peça até
  a hora deles. `fio`, `grafico` e `enfase` já nascem escondidos e entram no `t` que você passa.
- `bate` começa bem maior que a peça. Em ícone grande dentro de cartão, use `surge`.
- `B.em("muito", 3)` é a terceira vez que "muito" aparece na cena (conte na linha "Fala:" do `cena nova`). Se a palavra não existir, o `cena montar` avisa.
- Não use dois movimentos do mesmo tipo na mesma peça ao mesmo tempo (dois `move`, ou `surge` com `pulsa`).
- `pulo`, `treme`, `move` e `voa` mexem na posição; `surge`, `bate` e `pulsa` mexem no tamanho.

## 5. Olhe antes de gerar (sempre)

Leva uns 10 segundos e mostra a cena de verdade, quadro a quadro:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" cena olhar --projeto "<nome>" --nome "calendario" --tempos 4.0,6.5,9.4
```

Escolha um tempo 0,3 s depois de cada palavra importante e um no meio de cada troca. Sem `--tempos`, sai uma folha com 20
quadros. Abra a imagem e seja chato. Se um estranho batesse o olho, acharia bem arrumado?

- As peças e a pessoa estão **na mesma altura** (centro em y = 540, deitada)? Nada jogado no canto?
- Sobra o mesmo espaço dos dois lados? Alguma peça encostada, cortada ou em cima de outra?
- O cartão está cheio? O que está dentro dele está no meio?
- Toda linha liga uma coisa na outra, de borda a borda? Se não liga em nada, tire.
- Dá pra ler tudo num celular?

Se aparecer "ATENÇÃO: nada se mexe", tem trecho parado por mais de 2 segundos. Traga a peça só quando a fala chegar nela,
ou dê um movimento à que já está lá (`pulsa`, `pulo`, mais uma moeda). Cartão vazio esperando a vez também é parado.

Arrume o `cena.js` e olhe de novo até ficar bom. Só então gere.

## 6. Gere e confira

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" cena montar --projeto "<nome>" --nome "calendario"
```

Demora uns 10 a 15 segundos por segundo de cena (15 s de cena = uns 3 minutos), então rode em segundo plano. Ele confere o desenho antes e diz a
linha do erro. No vídeo só de voz, tire o `--projeto` e, se a pessoa tiver uma música, passe `--musica "<arquivo>"`.

**Olhe a folha de quadros antes de mostrar.** A que ele gera tem 12 quadros espaçados por igual. Tire outra com os
instantes que importam, uns 0,3 s depois de cada palavra:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" cena folha --projeto "<nome>" --nome "calendario" --tempos 4.0,6.5,9.4
```

**Legenda (só com a voz).** Em pé ela já vem ligada, porque muita gente vê sem som ou na rua. É uma linha branca e curta
logo abaixo da animação. Passe `--fortes "novo,30,dias"` no `cena montar` pra pôr de 4 a 8 palavras importantes na cor do
canal. Pra desligar, `--legenda nao`. Pra mudar só legenda ou música sem gerar a imagem de novo, junte `--reusar` (passe o
`--musica` outra vez). Confira a legenda palavra por palavra: transcrição erra nome e número.

Corrija e gere de novo se achar:

- legenda em cima de alguma peça, ou com palavra errada;
- texto cortado, encostado na borda ou em cima de outra peça;
- peça tapando a pessoa, ou escondida atrás dela;
- tela vazia ou parada por mais de 2 segundos, ou cartão grande com quase nada dentro;
- letra pequena demais pra ler no celular;
- alguma coisa que aparece antes da palavra;
- a pessoa cortada errado no quadro (acerte o `--rosto` e refaça a cena).

Aí mande o `cena.mp4` pra pessoa. Diga que você não escuta o som e peça pra ela conferir.

## 7. Ponha no vídeo

Só depois do ok dela:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" cena aprovar --projeto "<nome>" --nome "calendario"
```

Depois refaça, nesta ordem: `legendar`, `zoom`, `som` e `finalizar`. Dentro da cena não tem legenda nem zoom, e os
sons entram sozinhos na mistura. `cena listar` mostra as cenas e `cena tirar` tira uma do vídeo.

Se os cortes mudarem, as cenas ficam no tempo errado e o `finalizar` avisa. Rode `cena nova` de novo com o tempo novo:
o desenho de antes fica guardado em `cena-anterior.js`.

No vídeo só de voz não tem essa parte: o `cena.mp4` já é o vídeo pronto.
