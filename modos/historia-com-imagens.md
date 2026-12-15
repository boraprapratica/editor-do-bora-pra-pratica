# Modo 3: história com imagens

Voz contando uma história, com fotos que andam devagar na tela: documentário, curiosidade, biografia, história antiga,
história da família ou da empresa. Usa o mesmo comando do modo só voz (`cena nova --voz`), até 15 minutos.

## O caminho

1. **Voz.** Peça o áudio da narração. Tem que ser a voz da própria pessoa, ou uma que ela tem autorização pra usar
   (o que indicar está no passo 1 do `modos/so-voz.md`). Ela
   ainda não gravou? Ajude a escrever o texto: um fato por frase, começando pela parte mais forte. Fato, data e nome só
   entram depois de conferidos numa fonte, e você mostra a fonte pra ela.
2. **Imagens.** Pergunte o que ela já tem. De onde pode vir:
   - fotos dela, da família ou da empresa;
   - acervo em **domínio público** ou com licença livre (Wikimedia Commons, Biblioteca Nacional Digital, Library of Congress);
   - **fotos de banco grátis (Pexels)**, que liberam uso comercial. Na primeira vez, ela cria uma conta grátis em
     https://www.pexels.com/api/ e pede a chave. Rode `banco chave`: ele abre um arquivo no Bloco de Notas, ela cola a chave
     ali, salva e fecha. **Nunca peça a chave no chat** e não leia esse arquivo. Depois: `banco buscar --termo "old car"`
     (em inglês acha mais), mande a folha numerada, e com o número dela `banco baixar --numero 4 --pasta "<pasta imagens>"`.
     O crédito vai sozinho pro `creditos.txt`. Foto de banco é de outro lugar e outra época: não apresente como foto do fato;
   - imagens que ela mesma gerou com IA. Nunca apresente imagem de IA como foto de verdade: avise isso no vídeo.

   Foto tirada do Google, de jornal ou de filme **não** pode. Antes de baixar qualquer arquivo, mostre a lista (imagem,
   endereço, licença) e espere o ok. Anote autor e licença de cada uma em `creditos.txt`, na pasta do vídeo.
3. **Quantidade.** Uma imagem a cada 4 a 7 segundos: 1 minuto pede de 9 a 14. Com menos, use a mesma foto duas vezes, uma
   inteira e outra de perto num detalhe (`foco`).
4. **Criar.** Antes, mostre as imagens dos estilos e das fontes e deixe ela escolher pelo número (`etapas/01b-escolher-estilo.md`). Depois,
   `cena nova --nome "<nome>" --voz "<áudio>" --formato 16:9 --visual <número>`. Pra história antiga, sugira o 3 (Documentário) ou o
   4 (Jornal). Ponha as imagens na pasta `imagens` do vídeo, com nomes
   simples (`01-oficina.jpg`).
5. **Olhar cada imagem.** Abra uma por uma antes de usar: veja onde está o rosto ou o assunto, pra acertar o `foco`.
6. **Desenhar.** Siga a `etapas/05b-cenas.md` com as peças daqui de baixo. Mostre antes a lista: tempo, frase e imagem.
7. **Olhar, gerar, legenda, música e entregar**, igual ao modo só voz. Na entrega, junte o `creditos.txt` com a descrição.

## As peças

| Peça | Como chamar |
|---|---|
| Foto na tela toda | `B.foto("01-oficina.jpg", t0, t1, { mov: "entra", foco: [0.4, 0.3], antiga: true })` |
| Foto com moldura, em cima do fundo | a mesma, com `{ quadro: true, giro: -3 }` |
| Foto inteira, sem cortar | a mesma, com `{ inteira: true }`: sobra um fundo desfocado em volta. Foto em pé ou muito comprida já sai assim |
| Data e lugar | `B.lugar("Paris, 1906", t, ate)` |
| Cantos escuros e poeira de filme | `B.filme()`, uma vez, no começo |

- `mov`: `entra` (aproxima), `sai` (afasta), `esquerda`, `direita`, `cima`, `baixo`. Nunca duas iguais seguidas.
- `foco` é o ponto da foto que importa, de 0 a 1 (largura, altura): a aproximação vai pra lá e ele nunca é cortado.
- `t1` de uma foto é o `t0` da próxima: a troca é um esfumado curto. `{ corte: true }` troca seco, pra um susto ou virada.
- Crie as fotos na ordem em que aparecem.

## O que faz ficar bom

1. **A foto troca na palavra**, não no meio dela: `B.foto("02.jpg", B.em("avião"), B.em("queda"), ...)`.
2. **Comece pela imagem mais forte.** Aproxima devagar no que é importante (o rosto, o objeto) e afasta pra revelar.
3. **Misture.** A cada 3 ou 4 fotos, uma coisa diferente: duas fotos em moldura lado a lado, um mapa com `B.fio`, um
   número com `B.contador`, uma data grande com `B.enfase`.
4. **Só o que foi dito.** Data e lugar só aparecem se a pessoa falou ou confirmou. Foto que não é do fato contado (só
   parecida) leva `B.lugar("imagem ilustrativa", ...)`.
5. **Pessoa comum de hoje** só aparece com autorização dela.
