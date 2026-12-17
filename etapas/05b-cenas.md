# Etapa 05b: cenas animadas

**Escolheu um estilo do 13 ao 26?** Leia também a parte dele em `etapas/05c-estilos-de-animacao.md`: cada um tem peças próprias.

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

**Regras do vídeo inteiro** (reprovadas e corrigidas em 17/12):

- **Um estilo só, do começo ao fim:** as mesmas cores, a mesma fonte e o mesmo jeito de peça. Trocar de estilo a cada
  cena vira um "emaranhado de informação". Só misture se a pessoa pedir.
- **Ela não fica pequena no canto o vídeo todo.** O roteiro padrão: começa com ela em tela cheia; ela some e a
  animação fica com a tela toda (`B.sumir`); ela volta em tela cheia e fala mais um pouco; animação de novo; ela
  aparece junto com a animação (`B.encolhe`); só animação; e ela fecha o vídeo em tela cheia. Quando ela fala olhando
  pro computador ou lendo, ela não aparece: a tela é da animação.
- **Emenda não aparece com ela na tela.** Com ela em tela cheia, cada emenda da decupagem vira um pulo na imagem.
  `cena listar --projeto "<nome>"` mostra as emendas que estão com ela na tela: planeje as cenas pra cobrir essas
  emendas e ponha as voltas dela (`B.voltar`, `B.cresce`) em trechos sem emenda. Dentro de uma cena, o tempo da
  emenda é o tempo no vídeo menos o começo da cena. Decupagem e cena se planejam juntas.
- **Nada de ela voltar por 1 s entre duas cenas.** Entre uma cena e outra, ela fica pelo menos 3 s em tela cheia; se
  o vão é menor, junte as duas numa cena só. Cada cena tem pelo menos 4 s.
- **A música vem antes da primeira cena.** Escolha a trilha com ela (`musica ouvir`) antes de desenhar e mostre a
  primeira cena já com a música: `cena montar --projeto "<nome>" --nome "<cena>" --musica "<arquivo>"` gera também
  `cena-com-musica.mp4`, só pra conferir (no vídeo final a música vem do `som`). Cena mostrada sem trilha parece
  sem graça e a pessoa reprova por isso.
- **Peça cheia e letra grande:** no máximo 3 peças na tela, a palavra principal com pelo menos 60 px. Cartão
  vazio, ou com só um tracinho dentro, não entra.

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

- `--canal "<canal>"` usa as cores e a fonte do canal no lugar das três cores.
- `--visual 8` usa um dos estilos prontos de 1 a 26 (papel, giz, neon, quadrinhos, tipografia, mapa...), com cor, fundo, bordas e fonte de uma vez.
  O desenho é o mesmo em todos: não escreva `#fff` nem cor fixa no `cena.js`, senão a peça some num fundo claro.
- `--fonte "Bangers"` troca a fonte dos títulos e da legenda (sem ela, a do canal ou a Poppins). São 177 que já vêm com a
  skill: `fontes listar`. Escolha pelo assunto: terror, jogo, documentário, humor. Uma fonte só por vídeo.
- Até 15 minutos por áudio. Com mais de 75 segundos, o vídeo já nasce **dividido em partes** (veja abaixo).
- Sai em 60 quadros por segundo. Num PC fraco, ou num vídeo longo com pressa, ofereça `--fps 30`: gera na metade do tempo.

O comando mostra a fala, com o tempo antes de cada palavra (`[4.20] dinheiro` = "dinheiro" começa aos 4,20 s da cena),
e diz onde está o `cena.js`.

### Áudio longo: em partes

O comando corta nas pausas da fala, em partes de uns 45 segundos, e mostra a fala e o `cena.js` de cada uma
(`partes/01/cena.js`, `partes/02/cena.js`...). Como trabalhar:

1. Leia a fala **inteira** e escreva a história do vídeo em poucas linhas: o que cada parte mostra e o que se repete nelas
   (o mesmo personagem, o mesmo cartão). Mostre pra pessoa antes de desenhar.
2. Desenhe uma parte por vez. Em cada uma, os tempos começam do **zero** e `B.em("palavra")` só enxerga a fala dela.
3. Olhe cada parte com `cena olhar --nome "<nome>" --parte 2`. A troca de uma parte pra outra é sozinha: o desenho sobe e o
   próximo entra por baixo. Deixe uns 0,4 s sem nada importante no começo e no fim de cada parte, e alguma peça já na tela
   no tempo 0.
4. Dentro da parte, troque de cenário a cada ideia com `B.troca`, como num vídeo curto. Varie: se a parte 1 foi de cartões, a
   2 pode ser um caminho, um gráfico, um palco cheio de gente.
5. O que fica parado o vídeo todo (título, logo) vai em `{ em: B.fixo }`, igual em todas as partes.
6. Mostre a parte 1 gerada (`cena montar --nome "<nome>" --parte 1`) e só depois do ok faça as outras.
7. `cena montar --nome "<nome>"` gera o que falta e junta tudo com a voz, os sons, a música e a legenda. Parte que não mudou
   não é feita de novo, e se o PC desligar no meio, é só rodar outra vez que ele continua.

Personagem ou cenário que se repete: escreva a função uma vez em `comum.js`, na pasta do vídeo (ao lado de `partes`), e chame
em todas as partes.

As imagens da pessoa ficam na pasta `imagens` do vídeo, e todas as partes usam a mesma.

## 3. Pense na história antes de escrever

Escreva pra você mesmo, em 3 a 6 linhas: "quando ela fala X, acontece Y". Regras que valem sempre:

1. **Mostre, não escreva.** A cena é a ideia acontecendo: o cadeado bate no dinheiro, as moedas saem, o personagem é
   barrado. Nunca repita a fala em texto. Texto só em etiqueta curta de objeto ("SALDO", "NOVO", "5 ANOS").
2. **Nada aparece antes da palavra.** Todo movimento com sentido usa `B.em("palavra")`. Número e nome, sobretudo.
3. **Uma ideia por vez, grande.** No máximo 3 ou 4 coisas na tela, e elas ocupam o espaço: a peça principal tem pelo
   menos 400 px (deitada) ou 350 px (em pé). Cartão é do tamanho do que vai dentro, nunca uma caixa grande e vazia. As
   peças ficam alinhadas entre si, com uns 40 a 60 px de respiro, e centralizadas na altura da tela.
4. **Nunca fica parado.** A cada 1 a 2 segundos alguma coisa muda. O fundo já se mexe sozinho.
5. **Texto grande de impacto.** Com a pessoa na tela, uma ênfase por cena no máximo (`B.enfase`): é um detalhe. Só com a voz,
   `B.impacto("437 MIL", t)` joga a palavra gigante no meio e some em 1 segundo. **Um a cada 8 a 12 segundos, nunca mais que
   isso**: demais cansa, vira um monte de batida e esconde a animação. Escolha só o que a pessoa precisa guardar: número, nome de quem aparece na história, a virada, a conclusão. De 1 a 3 palavras, as que foram
   ditas, alternando a cor.
6. **Só o que foi dito.** Não invente número, resultado, views nem nome. Gráfico vai sem números.
7. **Nada de rosto, nome ou @ de outra pessoa, nem logotipo de marca.** Use personagens e ícones.
8. **Efeito sonoro em tudo que entra, bate ou cai**, pelo menos um a cada 6 segundos. `B.surge`, `B.bate`, `B.impacto`,
   `B.voa`, `B.pulo`, `B.treme` e `B.faisca` já trazem o som delas; `B.aparece` e `B.desloca` não, então ponha um `B.som`
   junto. Cena quase muda fica sem graça. **Com critério:** um som por ação que importa, nunca dois colados, e varie: o
   mesmo "pop" o vídeo todo soa forçado. Use os da biblioteca que combinam com a fala (dinheiro quando fala de dinheiro,
   notificação, carimbo, acerto, erro, digitação; `efeitos baixar` uma vez). O `cena montar` avisa quando passa do ponto.
   **Sem som na troca de cena.**
9. **Short (em pé) tem headline.** `B.titulo("CIMA", "BAIXO")` fica fixo no alto do começo ao fim, com a frase que prende
   (de 2 a 6 palavras em cada faixa, ditas ou tiradas da ideia do vídeo). Deixe o alto da tela (o primeiro sexto) livre pra
   ela. O `cena montar` avisa se faltar.
10. **Em pé não é o deitado espremido.** Uma ideia por tela, peças maiores e empilhadas (uma embaixo da outra), menos coisa
   de cada vez. Desenhe as posições de novo pra 1080x1920: não copie as do deitado.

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

**Deitada, só com a voz (tela cheia):** vale de x = 100 a x = 1820. Quatro jeitos que funcionam: um herói grande no meio com
coisas chegando dos dois lados; personagem em x = 400 e o que acontece com ele em x = 1250; chão em y = 880 com gente e
objetos em cima; plateia embaixo e um telão em (960, 330). Mude de jeito a cada cenário.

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

Todas aceitam no fim um `{ em: grupo }`. As peças compostas (ranking, linha do tempo, antes e depois, barras) aparecem
assim que são criadas: ponha num grupo e faça ele entrar na hora certa (`B.entra(g, t)`). As cores são `"destaque"`, `"segunda"`, `"claro"`, `"escuro"` e `"cinza"`.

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
| Outro personagem | `B.amigo(x, y, larg, { tipo: "bone" })` (redondo, de boné) ou `"fone"` (comprido, de fone); o `B.humor` funciona neles |
| Robô da plataforma | `var r = B.robo(x, y, larg, { nome: "YOUTUBE" })`, e `r.roda(t, dur)` gira as engrenagens do peito |
| Engrenagem | `B.engrenagem(x, y, larg, { cor })` |
| Chão | `B.chao(y)` (y é a altura do piso) |
| Plateia em fileiras | `B.plateia(x, y, colunas, fileiras, larg)` devolve a lista de pessoas, a da frente primeiro |
| Pessoa do público | `B.pessoa(x, y, larg, { cor })` |
| Barreira listrada | `B.barreira(x, y, larg)` |
| Barra que enche | `B.barra(x, y, larg, "CONFIANÇA")`, `B.enche(barra, 0.6, t, dur)` |
| Linha ligando duas coisas | `B.fio(x1, y1, x2, y2, t, { cor })` |
| Gráfico de linha, sem número | `B.grafico(x, y, larg, alt, [0.1, 0.2, 0.9], t, dur)` |
| Ícone | `B.icone("foguete", x, y, larg, { cor })` |
| Ranking (top 3, top 5) | `var r = B.ranking(x, y, larg, ["Primeiro", "Segundo"], { ate: true })` e `B.linhaEntra(r, i, t)` pra cada linha, na palavra. `ate: true` conta de trás pra frente, com o 1 por último |
| Conversa de WhatsApp | `var c = B.conversa(x, y, larg, { nome: "Cliente" })` e `B.mensagem(c, "texto", t, { meu: true })`. Nunca nome, número ou foto de gente de verdade |
| Notificação que desce do alto | `B.notificacao("Novo inscrito", "Mais um no canal", t, { icone: "pessoas", dur: 2.4 })` |
| Linha do tempo | `var l = B.linhaTempo(x, y, larg, ["1906", "1910"], { textos: ["Primeiro voo", "Fábrica"] })` e `B.marco(l, i, t)` |
| Antes e depois | `B.antesDepois(x, y, larg, alt, "3 views", "30 mil views", t)`: o depois entra em t. No lugar do texto, pode ser `function (g, w, h) { ... }` desenhando dentro |
| Barras que crescem | `B.barras(x, y, larg, alt, [["Jan", 0.2], ["Mar", 0.9]], t, { forte: 1, valores: ["2 mil", "40 mil"] })`. Altura de 0 a 1; `forte` pinta uma na cor de destaque |
| Comentário | `B.comentario(x, y, larg, "texto", { curtidas: 120 })`: sai sem nome nem foto, de propósito |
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
| Aparecer com um pulinho e som | `B.surge(peca, t)` (`{ som: false }` tira o som; vale pro `B.pulo`, `B.treme` e `B.faisca` também) |
| Entrar de fora da tela | `B.entra(peca, t, "baixo")` (esquerda, direita, cima, baixo) |
| Sair da tela | `B.sai(peca, t, "cima")` |
| Bater na tela com impacto | `B.bate(peca, t)` (cadeado, selo, carimbo) |
| Sumir, ou aparecer sem pulinho | `B.some(peca, t)`, `B.aparece(peca, t)` |
| Deslocar (dx, dy) do lugar onde foi criada, ou um grupo | `B.desloca(peca, dx, dy, t, dur)` |
| Crescer ou diminuir | `B.tamanho(peca, 0.5, t, dur)` |
| Andar até um ponto | `B.move(peca, x, y, t, dur)` |
| Voar em arco, com som de moeda | `B.voa(peca, x, y, t, dur)` |
| Pular, tremer, pulsar | `B.pulo(peca, t, altura)`, `B.treme(peca, t)`, `B.pulsa(peca, t)` |
| Girar | `B.gira(peca, t, dur, voltas)` |
| Ir pulando até um ponto | `B.anda(peca, x, y, t, dur, pulos)` |
| Balançar de leve | `B.flutua(peca, t, dur)` |
| Virar uma coisa em outra | `B.vira(velha, nova, t)` |
| Faíscas | `B.faisca(x, y, t)` |
| Trocar de cenário | `B.troca(grupoA, grupoB, t)` |
| A pessoa sai de cena e volta | `B.sumir(t, "direita")` e `B.voltar(t2, "direita")`, depois do `B.encolhe`. Enquanto ela está fora, a animação usa a tela toda (x de 100 a 1820) |
| Headline fixa no alto do Short | `B.titulo("ESSE VÍDEO", "EU NÃO EDITEI")` (a de cima na cor do canal) |
| Palavra de ênfase, com impacto | `B.enfase("COMIGO", t, ate)` |
| Palavra gigante que escurece o resto por 1 segundo | `B.impacto("RETENÇÃO", t, { cor: "destaque", dur: 1 })` |
| Um som sozinho | `B.som("impacto", t, 0.5)` (impacto, pop, moeda, tique) |
| Efeito da biblioteca | `B.som("risada", t, 0.6)`: aplausos, risada, porta, dinheiro, acerto, erro, digitacao, camera, notificacao, carimbo, papel, coracao, trovao, suspense, glitch, rewind, clique, batida, estouro, whoosh. `"risada3"` é a terceira. Precisa do `efeitos baixar` uma vez. Whoosh nunca na troca de cena. Whoosh de peça saindo: `B.som("whoosh", t, 0.5, { saida: true })`, e aí o editor não deixa outro whoosh colar logo depois |

- Peça sem movimento de entrada já está na tela desde o começo. `surge`, `bate`, `entra` e `aparece` escondem a peça até
  a hora deles. `fio`, `grafico` e `enfase` já nascem escondidos e entram no `t` que você passa.
- Pra mover, girar ou fazer surgir várias peças juntas, use `var g = B.grupoEm(x, y)` e crie as peças com `{ em: g }`: ele tem
  centro próprio. O `B.grupo()` comum é só pra cenário inteiro.
- `voa` sobe antes de descer e passa por cima do que está no caminho; `{ arco: 20 }` deixa quase reto.
- `bate` começa bem maior que a peça. Em ícone grande dentro de cartão, use `surge`.
- `B.em("muito", 3)` é a terceira vez que "muito" aparece na cena: a linha "Fala:" já mostra a vez, assim: `muito(3)`. Se a palavra não existir, o `cena montar` avisa.
- Não use dois movimentos do mesmo tipo na mesma peça ao mesmo tempo (dois `move`, ou `surge` com `pulsa`).
- `pulo`, `treme`, `move` e `voa` mexem na posição; `surge`, `bate` e `pulsa` mexem no tamanho.
- **Curvas com nome.** O que entra freia no fim (`chegada`), o que sai começa devagar e acelera (`partida`), o que
  atravessa a tela vai reto (`reto`), e o que vai de um lugar a outro dentro da tela usa o `suave` (em S). As peças já
  vêm assim. Pra trocar, passe a curva: `B.move(peca, x, y, t, 0.6, { ease: B.curva("estalo") })`. Existem: chegada,
  chegadaForte, freada, partida, partidaForte, arrancada, suave, suave5050, voo, estalo, camera, mao e reto.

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

Demora de 2 a 6 segundos por segundo de cena, conforme o PC (1 minuto de animação = de 2 a 6 minutos). O comando diz a
previsão: avise a pessoa e rode em segundo plano. Ele confere o desenho antes e diz a
linha do erro. No vídeo só de voz, tire o `--projeto` e, se a pessoa tiver uma música, passe `--musica "<arquivo>"`.

**Olhe a folha de quadros antes de mostrar.** A que ele gera tem 12 quadros espaçados por igual. Tire outra com os
instantes que importam, uns 0,3 s depois de cada palavra:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" cena folha --projeto "<nome>" --nome "calendario" --tempos 4.0,6.5,9.4
```

**Legenda (só com a voz).** Já vem ligada: muita gente vê sem som ou na rua. Ela tem que ser **perfeita**:

1. Rode `cena legenda --nome "<nome>"`. Ele escreve um rascunho em `legenda.txt`, na pasta do vídeo, uma legenda por linha.
2. **Reescreva tudo**, frase por frase, como um bom legendador: português certo, pontuação, nomes e números certos, sem "né" e
   repetição que só atrapalham. O sentido é o que a pessoa falou, sem inventar.
3. É sempre **uma linha só na tela**. Cada legenda é um pedaço que faz sentido sozinho ("o primeiro vídeo já veio com muita
   qualidade,"). Nunca corte no meio de uma ideia, nem deixe palavra solta ("novo", "que", "vídeo") sozinha.
4. Marque com asteriscos o que importa, de 1 a 2 por frase: `umas *500 pessoas*` sai na cor do canal.
5. Rode `cena legenda` de novo: ele encaixa cada linha no tempo da fala e diz o que ficou comprido, rápido ou mal cortado.
   Arrume até aparecer "Legenda certa".

Pra trocar só legenda ou música sem gerar a imagem, use `cena montar` com `--reusar` (e o `--musica` outra vez). Pra desligar,
`--legenda nao`. Na tela deitada a legenda fica abaixo de y = 950: nada importante ali.

Antes de gerar, confira com o `olhar` se aparece alguma destas coisas, e acerte. Se só aparecer na folha depois de
gerar, **não gere de novo por conta própria** (regra 9 do SKILL.md). Mande o vídeo, conte o que viu e pergunte se pode
refazer. O que procurar:

- legenda em cima de alguma peça, ou com palavra errada;
- texto cortado, encostado na borda ou em cima de outra peça;
- peça tapando a pessoa, ou escondida atrás dela;
- tela vazia ou parada por mais de 2 segundos, ou cartão grande com quase nada dentro;
- letra pequena demais pra ler no celular;
- alguma coisa que aparece antes da palavra;
- a pessoa cortada errado no quadro (acerte o `--rosto` e refaça a cena).

Aí mande o `cena.mp4` pra pessoa e espere a resposta dela. Diga que você não escuta o som e peça pra ela conferir.

## 7. Ponha no vídeo

Só depois do ok dela:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" cena aprovar --projeto "<nome>" --nome "calendario"
```

Depois refaça, nesta ordem: `legendar`, `zoom`, `som` e `finalizar`. A legenda do vídeo continua por cima da cena: deixe
livre a faixa de baixo da tela (o último quinto), sem peça nem texto ali. Dentro da cena não tem zoom, e os sons entram
sozinhos na mistura. `cena listar` mostra as cenas e `cena tirar` tira uma do vídeo.

Se os cortes mudarem, as cenas ficam no tempo errado e o `finalizar` avisa. Rode `cena nova` de novo com o tempo novo:
o desenho de antes fica guardado em `cena-anterior.js`.

No vídeo só de voz não tem essa parte: o `cena.mp4` já é o vídeo pronto.
