# Modo 4: Shorts de um vídeo longo

Uma live, um podcast, uma aula ou um vídeo do canal vira vários Shorts em pé, com título, legenda, pausas cortadas e, onde
ajuda, uma animação no lugar da pessoa.

## Antes

1. **De quem é o vídeo?** Só o da própria pessoa, ou um que ela tem autorização pra cortar. Se aparecem outras pessoas, chat,
   nome ou tela com dado particular, avise e não use esse trecho sem o ok dela.
2. **Projeto e transcrição.** `novo` e `transcrever`, como na `etapas/02-transcrever.md`. Não precisa dos cortes da etapa 03:
   os tempos aqui são os do vídeo original. Live de 1 hora demora pra transcrever: diga isso e rode em segundo plano.

## 1. Ache os trechos

Leia a fala **inteira** com `texto --projeto "<nome>"` (num vídeo longo, leia em pedaços de 10 minutos com `--de` e `--ate`,
anotando os candidatos). Procure trechos que funcionam pra quem **não viu o resto**:

- uma promessa ou opinião forte, um erro que todo mundo comete, um número que surpreende;
- uma história curta com virada; uma explicação que resolve uma dúvida; uma resposta boa pra uma pergunta.

Cada Short precisa de: **gancho** nos 2 primeiros segundos, uma ideia só, o motivo ou o passo a passo completo, e um fim que
fecha. De 20 a 60 segundos é o melhor; aceita de 8 a 180.

- O gancho pode vir do meio ou do fim: os trechos saem **na ordem em que você escreve**.
- Tire a enrolação, o "como eu falei antes" e o que depende de algo que não está no corte.
- Se faltar um pedaço pra fazer sentido, não force: escolha outro.
- Nunca junte frases de um jeito que mude o que a pessoa quis dizer.

Mostre a lista antes de fazer: título, os primeiros segundos da fala, duração e por que funciona. Peça pra ela escolher.
**Faça um primeiro**, mande, e só depois do ok faça os outros, **todos de uma vez** e no mesmo estilo:

1. Escreva a lista num `.txt` na pasta do projeto, uma linha por Short (`nome | trechos | LINHA DE CIMA / LINHA DE BAIXO`):

   ```
   youtube nao entrega | 13:10.2-13:22.8, 12:30.4-12:58.1 | POR QUE O YOUTUBE / NÃO ENTREGA?
   erro do iniciante  | 22:41-23:30                       | O ERRO QUE TODO / INICIANTE COMETE
   ```
2. `short lote --projeto "<nome>" --lista "<arquivo>" --visual <o mesmo do primeiro> --rosto <o mesmo>`. Ele separa todos,
   já com o título, e diz quais estão com corte limpo (✓), quais pedem outro trecho (⚠) e quais deram erro (✗). Um que dê
   errado não para os outros: arrume esse com `short novo` e siga.
3. Desenhe cada um (o `cena.js` de cada pasta) e escreva a legenda, como no primeiro.
4. `short montar-todos --projeto "<nome>" --musica "<música>"` gera todos em sequência. Rode em segundo plano: cada um leva
   de 1 a 3 minutos. Os que já estavam prontos e não mudaram ficam como estão.
5. Mande todos juntos, com o título de cada um, pra ela escolher a ordem de postar.

## 2. Separe

Pegue os tempos exatos com `texto --projeto "<nome>" --palavras --de 12:30 --ate 13:25` e o centro do rosto com
`cena quadro` ou abrindo um quadro do vídeo.

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" short novo --projeto "<nome>" --nome "youtube nao entrega" --trechos "13:10.2-13:22.8, 12:30.4-12:58.1" --rosto 0.49,0.36
```

- Cada trecho começa na primeira palavra que entra e termina onde começa a primeira que **não** entra.
- **O corte tem que ser limpo.** O comando corta no silêncio de verdade e depois **ouve o resultado**. Se disser "ARRUME OS
  TRECHOS", tem palavra comida ou emenda colada: mude os trechos e rode de novo até sair "Corte limpo". Leia também o "Ouvi no
  corte": tem que soar como uma fala só.
- Escolha começos e fins onde a pessoa respira. Pra tirar um tropeço no meio de uma fala corrida, ache a mesma palavra dita nas
  duas vezes e emende antes dela ("um criador de conteúdo | profissional de YouTube"): fica natural.
- `--visual <número>` é o estilo, e `--fonte <número>` troca a fonte dele: antes do primeiro Short, mostre as imagens e deixe a
  pessoa escolher (`etapas/01b-escolher-estilo.md`). Os outros Shorts do mesmo vídeo usam a mesma.
- As pausas longas de dentro saem sozinhas, e cada corte muda um pouco a distância da câmera, pra não parecer um pulo.
- `--layout`: `caixa` (título em cima, pessoa numa caixa, legenda embaixo; é o padrão), `cheia` (pessoa na tela toda, pra quem
  gravou de longe ou em pé) ou `quadro` (o vídeo deitado inteiro, pra tela de computador e jogo).
- Cores: as do canal. Pra outras, `--destaque "#E5121D" --segunda "#FFFFFF" --fundo "#0D0D0E"`.

## 3. Desenhe

Abra o `cena.js` que ele mostra. O mínimo é o título:

```js
function desenhar(B, W, H) {
  B.titulo("POR QUE O YOUTUBE", "NÃO ENTREGA?");
  var g = B.painel(B.em("seleciona") - 0.1, B.em("metricas") - 0.5);    // a animação entra no lugar da pessoa
  B.plateia(500, 820, 6, 4, 120, { em: g });
  B.impacto("SÓ 2 ASSISTIRAM", B.em("duas"));
}
```

- **Título:** de 2 a 4 palavras por linha, a dúvida ou a promessa que o Short responde. Não entregue a resposta.
- **`B.painel(t0, t1)`** (só no layout `caixa`): de 3 a 8 segundos por vez, 1 a 3 vezes no Short, quando dá pra **mostrar** o que
  ela explica. Dentro dele as posições vão de 0 a 1000 na largura e de 0 a 960 na altura. Valem todas as peças e movimentos da
  `etapas/05b-cenas.md`. Comece e termine com a pessoa na tela.
- **`B.impacto`**: no máximo um a cada 8 a 12 segundos.
- **Som:** pelo menos um efeito a cada 6 segundos (o `short montar` avisa se ficar "quase muda"). O `B.impacto` é só um
  deles: o resto vem das peças que entram no painel (`B.surge`, `B.bate`, `B.voa` já tocam) ou de um `B.som("pop", t)` onde
  algo aparece. A passada anti-forçado tira o excesso sozinha.
- Peça por cima da pessoa: `{ em: B.fixo }`. Use pouco, e nunca no rosto.

Confira com `short olhar --projeto "<nome>" --nome "<short>" --tempos ...` até ficar bom.

## 4. Legenda, gerar e entregar

1. `short legenda` escreve o rascunho; reescreva frase por frase em `legenda.txt` (as regras estão na etapa 05b: uma linha, frase
   que faz sentido sozinha, palavra certa, `*destaque*`). Em pé cabem 26 letras (deitado, 42). Se o aviso mandar juntar, é porque a linha junta ainda cabe.
2. `short montar --projeto "<nome>" --nome "<short>" --musica "<arquivo>"` gera o `cena.mp4`. Com `--reusar`, refaz só legenda e som.
3. Assista à folha de quadros e mande pra ela, com uma sugestão de título do YouTube e descrição. O Short pronto fica em
   `<pasta bora>\projetos\<projeto>\shorts\<nome>\cena.mp4`.
