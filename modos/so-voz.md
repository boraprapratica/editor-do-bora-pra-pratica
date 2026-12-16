# Modo 2: só a sua voz, com animação

Pra quem não quer aparecer, tem canal de animação ou quer aproveitar um áudio (de live, de podcast próprio, do
celular). Um áudio de até 15 minutos vira um vídeo animado, em pé (9:16) ou deitado (16:9).

## O caminho

1. **Áudio.** Peça o arquivo com a fala. Tem que ser a voz da própria pessoa, ou uma que ela tem autorização pra usar.
   **Qual voz usar:** a melhor é a dela mesma, gravada no celular num lugar quieto: tem jeito de gente e ninguém mais tem
   igual. Se ela não quer gravar, indique o ElevenLabs (https://elevenlabs.io), com uma voz que fale português do Brasil
   sem sotaque. Avise que é um serviço à parte, com plano pago, e que ela confira se o plano libera uso comercial. Esta
   skill não gera voz.
   **Tem erro, repetição ou pausa longa?** Corte antes, do mesmo jeito do vídeo gravado (a pessoa ouve e aprova cada corte):
   `novo --nome "<nome>" --arquivos "<áudio>" --canal "<canal>"`, depois `transcrever`, `propor-cortes`, `aprovar` e `cortar`
   (veja `etapas/02-transcrever.md` e `etapas/03-cortes.md`). O áudio limpo fica em `<pasta do projeto>\trabalho\voz.wav`,
   com as palavras em `trabalho\palavras-saida.json`. Use os dois no `cena nova`: `--voz ".../voz.wav" --palavras
   ".../palavras-saida.json"`. Repetição de propósito (de ênfase) fica: na dúvida, mantenha.
2. **Dá pra entender sozinho?** Leia a fala antes de desenhar. Quem vê um vídeo curto não viu o resto da conversa. Se
   faltar a causa, o começo da história ou o que fazer no fim, diga o que falta e sugira a frase pra ela gravar. Nunca
   invente o que ela não falou.
3. **Cores e formato.** Use `--canal "<canal>"` se ela já tem estilo, ou `--visual <número>` com o que ela escolher. Pergunte se é em pé (Shorts),
   deitado (vídeo longo) **ou os dois**. Nos dois, é a mesma voz e a mesma história em duas cenas: `--nome "<nome> deitado"
   --formato 16:9` e `--nome "<nome> em pe" --formato 9:16`. Faça o deitado primeiro e mande; depois o em pé, com as
   mesmas ideias redesenhadas pra tela em pé (não é cortar o deitado: headline fixa no alto, as peças uma embaixo da outra,
   maiores, uma ideia por tela).
   Corte o áudio uma vez só e use o mesmo `voz.wav` nas duas. Mostre as imagens dos estilos e das fontes e deixe ela escolher pelo número (`etapas/01b-escolher-estilo.md`).
4. **História.** Siga a `etapas/05b-cenas.md` (e a `etapas/05c-estilos-de-animacao.md`, se o estilo é do 13 ao 26, ou a `etapas/05d-estilos-de-filme.md`, se ela escolheu um estilo de filme da pasta `estilos-filme/`). Conte a história inteira em 3 a 6 ideias, uma por vez na tela, e mostre
   pra ela em poucas linhas antes de desenhar. Um personagem que aparece do começo ao fim ajuda a prender.
5. **Gerar.** `cena nova` com `--voz`, escrever o `cena.js`, `cena montar` e olhar a folha de quadros. No Short, a headline
   (`B.titulo`) vai sempre. Leia os avisos do `cena montar` (cena muda, sons repetidos, headline, checagem do som) e acerte
   antes de mandar: é uma conta, não gasta o seu limite. O áudio já começa no primeiro quadro: o `cena nova` tira o
   silêncio do começo sozinho.
6. **Legenda.** Escreva a `legenda.txt` frase por frase (`cena legenda`), sempre uma linha na tela. Veja a etapa 05b.
7. **Música.** Pergunte se ela quer e mostre a biblioteca (`musica ouvir`, veja a `etapas/06-som.md`). Efeitos como risada,
   porta e aplauso estão na `etapas/05b-cenas.md`. Se a música pedir crédito, lembre de pôr na descrição.
8. **Entregar.** Escreva os títulos e a descrição como na `etapas/07-revisar-entregar.md` (parte 4b), com `descricao --cena
   "<nome>"`. O `cena.mp4` é o vídeo pronto (nos dois formatos, um em cada pasta). Fica em `<pasta bora>\so-voz\<nome>\`.
