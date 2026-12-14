# Modo 2: só a sua voz, com animação

Pra quem não quer aparecer, tem canal de animação ou quer aproveitar um áudio (de live, de podcast próprio, do
celular). Um áudio de até 15 minutos vira um vídeo animado, em pé (9:16) ou deitado (16:9).

## O caminho

1. **Áudio.** Peça o arquivo com a fala. Tem que ser a voz da própria pessoa, ou uma que ela tem autorização pra usar.
   **Qual voz usar:** a melhor é a dela mesma, gravada no celular num lugar quieto: tem jeito de gente e ninguém mais tem
   igual. Se ela não quer gravar, indique o ElevenLabs (https://elevenlabs.io), com uma voz que fale português do Brasil
   sem sotaque. Avise que é um serviço à parte, com plano pago, e que ela confira se o plano libera uso comercial. Esta
   skill não gera voz.
   Se tiver erro ou pausa longa, ela precisa cortar antes: esse modo ainda não corta a fala.
2. **Dá pra entender sozinho?** Leia a fala antes de desenhar. Quem vê um vídeo curto não viu o resto da conversa. Se
   faltar a causa, o começo da história ou o que fazer no fim, diga o que falta e sugira a frase pra ela gravar. Nunca
   invente o que ela não falou.
3. **Cores e formato.** Use `--canal "<canal>"` se ela já tem estilo, ou pergunte as três cores. Pergunte se é em pé ou
   deitado. Mostre a imagem das fontes e deixe ela escolher pelo número (`etapas/01b-fonte.md`).
4. **História.** Siga a `etapas/05b-cenas.md`. Conte a história inteira em 3 a 6 ideias, uma por vez na tela, e mostre
   pra ela em poucas linhas antes de desenhar. Um personagem que aparece do começo ao fim ajuda a prender.
5. **Gerar.** `cena nova` com `--voz`, escrever o `cena.js`, `cena montar` e olhar a folha de quadros.
6. **Legenda.** Escreva a `legenda.txt` frase por frase (`cena legenda`), sempre uma linha na tela. Veja a etapa 05b.
7. **Música.** Pergunte se ela quer. Se o arquivo pedir crédito, lembre de pôr na descrição.
8. **Entregar.** O `cena.mp4` é o vídeo pronto. Fica em `<pasta bora>\so-voz\<nome>\`.
