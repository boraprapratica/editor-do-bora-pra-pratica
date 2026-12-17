# Etapa 05c: estilos de animação (13 a 26)

Os visuais de 1 a 12 só mudam a cor e o fundo, e a cena usa as peças comuns (`etapas/05b-cenas.md`). Do 13 ao 26, cada
estilo é um **jeito diferente de animar**, com peças próprias e sem os bonequinhos. Escolha pelo número no `cena nova`
(`--visual 13`), igual aos outros. As regras da 05b continuam valendo: só o que foi dito, efeito sonoro com critério,
headline no Short e a faixa de baixo livre pra legenda.

**O que vai escrito na tela tem que estar certo.** A transcrição erra palavra parecida (no teste de 16/12 ela ouviu
"utilizações" onde a pessoa disse "visualizações"). Antes de pôr um número ou uma frase na tela, leia a fala em volta e,
se não fizer sentido, pergunte.

**Movimento com peso.** Use as curvas com nome da 05b (`B.curva("chegada")`, `"partida"`, `"suave"`, `"estalo"`):
entrada freia, saída acelera, travessia é reta. Peça de apoio chega 2 a 4 quadros (0,05 s) depois da principal, nunca
tudo junto; chegada em 0,4 a 0,6 s. Número, barra e arco que contam a mesma coisa andam com o mesmo tempo e a mesma
curva.

Abra só a parte do estilo escolhido. A imagem com todos é `cenas/visuais/mostruario-animacao.jpg`.

## 13. Tipografia animada (só a voz)

Só palavras grandes, cada uma entrando na hora em que é dita. Use `--legenda nao`, porque o texto na tela já é a fala.

```js
B.tipo(["ESSE VÍDEO QUE", "VOCÊ ESTÁ=está VENDO"], { ate: 1.38 });
B.tipo(["EU *NÃO*", "~EDITEI~"], { desde: 1.36, ate: 2.36, tam: 260 });
```

- Cada `B.tipo` é uma tela, com 1 a 3 linhas. `*palavra*` sai na cor do canal, bate com som, ganha um risco embaixo e uma
  versão gigante e apagada no fundo. `~palavra~` sai só com o contorno.
- `TEXTO=fala` serve quando o que aparece é diferente do que foi dito (`PRA=para`, `R$30=trinta`).
- `desde` é onde começar a procurar as palavras, e `ate` é quando a tela sai pra cima. Encadeie: o `ate` de uma é o
  `desde` da próxima.

## 14. Tela de celular e PC (só a voz)

A história contada em telas.

- `B.janela(x, y, w, h, { titulo })` ou `{ url }`: janela de programa ou navegador. Ponha as peças dentro com
  `{ em: j.pagina }`.
- `B.celular(x, y, w, { app: "gravador" })` e `B.grava(c, t, ate)`: o gravador de voz.
- `B.cursor(x, y)` e `B.clica(cur, x, y, t)`: a seta do mouse indo até um ponto e clicando.
- `B.digita(peça, "texto", t, dur)`: o texto vai sendo digitado.
- `B.conversa`, `B.mensagem` e `B.notificacao` (da 05b) combinam com esse estilo.

## 15. Infográfico (só a voz)

Fundo claro, etapas numeradas e setas. **Nunca invente número**: gráfico só com o que foi dito.

- `B.cabecalho("COMO ESTE VÍDEO FOI FEITO", t)`: título no alto, com um risco.
- `B.etapa(x, y, w, "icone", "RÓTULO\nEM DUAS LINHAS", numero)`: círculo com ícone. Entra com `B.surge`. Com
  `{ cor: "destaque" }`, sai escuro (bom pro resultado final).
- `B.seta(x1, y1, x2, y2, t)`: seta que se desenha de uma etapa até a outra.
- `B.barras`, `B.grafico` e `B.contador` (da 05b) servem quando a fala tem os números.

## 16. Colagem com fotos (só a voz)

Fotos de verdade com moldura e fita, e letras de bilhete recortado. As fotos vêm do banco grátis (`banco buscar` e
`banco baixar`, na 05b) e vão pra pasta `imagens` da cena.

- `B.polaroid("foto.jpg", x, y, w, { giro, legenda })` + `B.cai(foto, t)`: a foto cai na mesa.
- `B.recorte("NÃO EDITEI", x, y, tam, t)`: cada letra num papel diferente.

## 17. Quadro branco (só a voz)

Traço preto desenhado à mão, com a caneta indo junto, e letra de mão.

- `B.desenha('<path d="..."/><path d="..."/>', x, y, w, h, "0 0 200 150", t, dur)`: desenhe com traços simples
  (retângulo, seta, nuvem, celular). `{ cor: "destaque" }` desenha em vermelho, bom pra riscar com um X.
- `B.escreve("texto", x, y, tam, t, dur)`: escrita à mão da esquerda pra direita.
- `B.solta(t)`: a caneta sai de cena no fim.

## 18. Mapa e linha do tempo (só a voz)

- `var m = B.mapa(W / 2, H / 2, 1500)` e `m.ponto(longitude, latitude)`: devolve onde o lugar fica na tela. Exemplos:
  Brasil `(-47, -15)`, Estados Unidos `(-100, 40)`, Portugal `(-8, 39)`, Japão `(138, 36)`.
- `B.pino(x, y, t, { nome })`: o pino cai no lugar com o nome ao lado.
- `B.rota(x1, y1, x2, y2, t, dur)`: arco tracejado com uma bolinha andando.
- `B.linhaTempo` e `B.marco` (da 05b) mostram as datas no alto.

## 19. Minimalista (só a voz)

Pouco na tela, tudo com calma, muito espaço vazio.

- `B.objeto(x, y, w, { tipo: "esfera" | "moeda" | "pilula", cor })`: um objeto liso, com luz e sombra.
- `B.fino("TEXTO", x, y, tam, t, { ate })`: texto fino que entra fechando o espaço entre as letras.
- Um objeto e uma frase por vez. Prefira `B.move`, `B.tamanho` e `B.flutua`, com movimento lento.

## 20. Hacker / terminal (só a voz)

- `var t = B.terminal(x, y, w, h, { titulo, tam })` e `B.comando(t, "> texto", tempo, { cor, na, grande })`: cada
  comando vira a próxima linha. Com `na: true`, a linha aparece de uma vez, sem digitar.
- `B.glitch(peça, t)`: a peça treme, e a cor separa em vermelho e azul.

## 21. Pessoas em flat (só a voz)

Gente desenhada, sem rosto, com cor chapada.

- `B.gente(x, y, w, { pose: "pe" | "celular" | "aponta", roupa, pele, cabelo, cabeloTipo })`.
- Pra trocar de pose, desenhe a outra no mesmo lugar e use `B.vira(antes, depois, t)`.
- Ícones dentro de um cartão vão com `{ em: cartao }`, com a posição de dentro dele.

## 22. Documentário com fotos (só a voz)

- `B.foto("foto.jpg", t0, t1, { antiga, foco })` (da 05b): foto em tela cheia andando devagar. Com `antiga: true`, sai
  em sépia.
- `B.capitulo("CAPÍTULO 1", "O COMEÇO", t)`: título de capítulo no meio da tela.
- `B.lugar("Rio de Janeiro, 1950", t, ate)` (da 05b): a etiqueta de lugar e data.

## 23 a 26: pra quem aparece com o rosto

Nesses três, a pessoa **fica em tela cheia** e as peças entram por cima. Não precisa de `B.encolhe`. Use na cena de um
vídeo gravado (`cena nova --projeto`, veja a 05b), com `--visual 23`, `24`, `25` ou `26`.

- **23 Notícia (jeito Vox e Johnny Harris):** `B.tarjaVox("NOME", "o que ela faz", t, ate)` é uma tarja pequena, que
  se monta em etapas (primeiro a barra, depois o texto). `B.print("título com as palavras dela", "pedaço marcado", t,
  tMarca, ate)` é um print de notícia de papel, com o marca-texto amarelo passando no pedaço importante na hora em que
  ele é dito. A pessoa vai pro lado sozinha. O título é feito com as palavras que ela falou, sem inventar manchete.
  `B.rodape` e `B.manchete` (faixa URGENTE) existem, mas são de telejornal: use só se ela pedir.
- **24 Viral (jeito Hormozi):** `B.viral({ fortes: ["437", "48"], troca: { "palavra errada": "palavra certa" } })` faz
  a cena inteira. A legenda é grande, palavra por palavra, com as `fortes` em amarelo. O enquadramento muda a cada frase,
  como corte seco, e dá um zoom forte nas palavras fortes. **Desligue a legenda corrida do vídeo** nesse trecho, porque
  essa já é a legenda. `B.mostra(t, ate, { icone, texto: "437 MIL", lado })` põe um cartão branco que pula com o que foi
  dito. Círculo, seta e emoji (`B.circulo`, `B.setao`, `B.emoji`) só entram quando apontam pra algo que importa:
  enfeite sem motivo fica forçado.
- **25 Limpo:** `B.lado("ETIQUETA", "frase curta", t, ate, { x })` põe o cartão branco ao lado do rosto. A pessoa vai
  pro outro lado sozinha. Com `{ volta: true }` no último cartão, ela volta pro meio no `ate`.
- **26 Recortado na cena:** `B.recortado(t0, t1)` faz o fundo do vídeo sumir de `t0` a `t1`: a pessoa fica na frente de
  tudo o que está no palco, com um contorno branco (`{ contorno: false }` tira). Desenhe um fundo de tela cheia (por
  exemplo, uma `B.caixa` com degradê) e as peças **dos lados** dela, nunca atrás do rosto. **Fundo verde:** se ela
  gravou na frente de um pano verde, a skill percebe sozinha e recorta pela cor. Fica perfeito e não baixa nada. Vale
  sugerir: um pano verde liso, bem esticado e com luz por igual. Sem fundo verde, na primeira vez, o recorte
  precisa de um modelo de 176 MB: peça a autorização e rode `cena montar ... --permitir-download`. Ele leva perto de
  1 minuto por 10 segundos de vídeo, e só refaz quando o vídeo muda. Parede escura perto do cabelo pode deixar uma
  sombra: com fundo claro ou liso atrás da pessoa, o recorte fica melhor.
