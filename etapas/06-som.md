# Etapa 06: som

Objetivo: a voz limpa, a música baixinha por baixo (se o estilo tem música) e o volume final no padrão do
YouTube (-14 LUFS). O resultado (`trabalho\mix.wav`) entra no vídeo final.

## 1. A música (se o estilo tem música)

A skill não baixa música. A pessoa escolhe e coloca **um arquivo** (mp3, wav, m4a, ogg ou flac) na pasta
`musica\` do projeto. Se tiver mais de um, vale o primeiro em ordem alfabética.

Como pegar música grátis, sem problema de direitos no YouTube:

1. Entrar no YouTube Studio e abrir "Biblioteca de áudio" (no menu da esquerda).
2. Filtrar por "Atribuição não necessária" e ouvir algumas.
3. Baixar uma e colocar o arquivo em `<pasta bora>\projetos\<nome>\musica\`.

Se a música pedir crédito (licença com atribuição, como as de Kevin MacLeod no incompetech.com), escreva o texto
do crédito num arquivo `creditos.txt` dentro da mesma pasta `musica\`. Ele vai pro texto da descrição no fim.

Sugira uma música calma e sem voz pra conversa e tutorial. A música não pode brigar com a fala.

## 2. Mixar

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json som --projeto "<nome>"
```

Leva de alguns segundos a poucos minutos. Ele:

- limpa a voz de leve (tira o ronco grave de fundo e deixa o volume da fala mais por igual);
- põe a música abaixo da voz e abaixa mais quando ela fala. Música curta é repetida; a música só termina
  depois da última palavra;
- deixa o volume em -14 LUFS, sem passar do pico de -1,5 dB.

Conte o resultado (`lufs`, `pico_dbtp`, se teve música). Se vier algo em `avisos`, explique: normalmente é
"ouça antes de publicar".

- Se o estilo tem música e a pasta está vazia, o comando avisa e segue só com a voz. Se ela não quer música
  neste vídeo, tudo bem. Se quer, ela coloca o arquivo e você roda `som` de novo.
- Se a música ficou alta ou baixa demais no vídeo final, anote no caderno de aprendizados do canal.

## Depois

Siga pra `etapas/07-revisar-entregar.md`.
