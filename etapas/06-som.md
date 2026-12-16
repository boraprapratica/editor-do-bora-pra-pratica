# Etapa 06: som

Objetivo: a voz limpa, a música baixinha por baixo (se o estilo tem música) e o volume final no padrão do
YouTube (-14 LUFS). O resultado (`trabalho\mix.wav`) entra no vídeo final.

## A música

A skill tem uma biblioteca com **1.282 músicas** que liberam vídeo monetizado: 1.217 do Kevin MacLeod (pedem o crédito na
descrição) e 65 que não pedem nada. Os arquivos não vêm junto: a pessoa ouve, escolhe e só a escolhida é baixada.

1. Rode `musica ouvir` e mande pra ela a página que ele cria (ou rode com `--abrir`). Tem play em todas, filtro por clima
   e o botão "só sem crédito". Sugira o clima pelo assunto: `musica listar --clima misteriosa` mostra as de um clima.
2. Ela diz o número. Peça o ok pra baixar (de 2 a 10 MB) e rode `musica baixar --numero <n> --projeto "<nome>"` (num vídeo
   só de voz, `--pasta` e depois `cena montar --musica "<arquivo>"`).
3. O crédito fica em `musica/creditos.txt` e aparece no fim. **Lembre ela de colar na descrição**: sem isso, o YouTube
   pode reivindicar o vídeo. Ela também pode usar uma música dela, posta na pasta `musica`.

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

## 2. Limpeza da voz com IA (uma vez só)

Gravação com o microfone da câmera ou do celular longe pega o fundo da sala: um ronco grave na mesma faixa da voz. O
redutor comum não tira isso sem estragar a fala. A limpeza com IA (Demucs) separa a voz do fundo e fica bem melhor.

Se o `conferir` mostrou `limpeza_ia` desligada, pergunte uma vez: "Quer a limpeza de voz com IA? Baixa perto de 1 GB uma
vez só, e o som passa a levar mais ou menos o tempo do vídeo pra ficar pronto." Se ela topar:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" preparar-ambiente --limpeza-ia
```

Depois disso o `som` usa a IA sozinho quando a gravação tem fundo (se já está limpa, não mexe). Se ela não quiser, tudo
segue com a limpeza comum.

Se ela gravou o áudio à parte (gravador do celular perto da boca), esse áudio é sempre melhor que o da câmera: use ele
no `novo` (veja a etapa 02).

## 3. Mixar

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json som --projeto "<nome>"
```

Leva de alguns segundos a poucos minutos. Ele:

- limpa a voz: mede o fundo da gravação e tira só o que precisa (se já está limpa, não mexe; com a limpeza com IA
  instalada, separa a voz do fundo), tira o ronco grave e deixa o volume da fala mais por igual;
- põe a música abaixo da voz e abaixa mais quando ela fala. Música curta é repetida; a música só termina
  depois da última palavra;
- avisa quando tem música ou barulho alto junto da voz. Sem a limpeza com IA ele não tira, porque estragaria a fala:
  conte pra ela e sugira a limpeza com IA, ou gravar de novo num lugar quieto, com o celular a um palmo da boca;
- deixa o volume em -14 LUFS, sem passar do pico de -1,5 dB.

Conte o resultado (`lufs`, `pico_dbtp`, se teve música). Se vier algo em `avisos`, explique: normalmente é
"ouça antes de publicar".

- Se o estilo tem música e a pasta está vazia, o comando avisa e segue só com a voz. Se ela não quer música
  neste vídeo, tudo bem. Se quer, ela coloca o arquivo e você roda `som` de novo.
- Se a música ficou alta ou baixa demais no vídeo final, anote no caderno de aprendizados do canal.

## Música mais baixa ou mais alta só num trecho

Quando a pessoa pede algo como "abaixa a música 12% nos primeiros 15 segundos" ou "aumenta a música no fim", use o
comando pronto. Não use outra ferramenta de áudio:

```
musica volume --projeto "<nome>" --de 0 --ate 15 --volume 88
```

- `--volume` é a porcentagem do volume normal: 88 = 12% mais baixa, 50 = metade, 0 = muda no trecho, 120 = 20% mais alta.
- A música desce e volta devagar (0,6 s), e a voz não muda.
- Os tempos são do vídeo já cortado. Vários trechos valem juntos. Um trecho novo por cima de outro troca o antigo.
- `musica volume --projeto "<nome>"` mostra os trechos, e `--limpar` tira todos.
- Depois, rode o `som` de novo pra valer no vídeo.

## Depois

Siga pra `etapas/07-revisar-entregar.md`.
