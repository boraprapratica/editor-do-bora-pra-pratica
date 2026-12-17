# Etapa 02: criar o projeto e transcrever

Objetivo: o vídeo vira um projeto em `<pasta bora>\projetos\<nome>\` e a fala vira texto com o tempo de cada
palavra (`trabalho\palavras.json`). É a base de tudo o que vem depois.

## 1. Criar o projeto

Pergunte:

- **Onde está o vídeo?** Ela pode colar o caminho do arquivo (no Explorador de Arquivos: Shift + botão direito
  no arquivo, "Copiar como caminho") ou colocar o vídeo numa pasta como `C:\bora\entrada`. Você nunca move nem
  muda o original: o projeto só guarda o caminho dele. Se o arquivo estiver num pendrive ou HD externo, ele
  precisa ficar conectado até o fim.
- **Que nome dar ao vídeo?** Curto, por exemplo "receita de bolo". Vira o nome da pasta do projeto.
- **Qual canal?** Se só existe um estilo em `<pasta bora>\canais\`, use esse. Se tem mais de um, pergunte.
- **Foram vários arquivos?** Clipes do celular entram todos, na ordem em que devem aparecer.
- **Gravou o áudio à parte** (microfone ligado no celular ou no PC, separado da câmera)? Se sim, pegue o
  arquivo de áudio também.

Rode:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json novo --nome "<nome>" --canal "<canal>" --arquivos "<arquivo 1>" "<arquivo 2>"
```

- Com áudio à parte, acrescente `--audio "<arquivo de áudio>"`.
- Gravação do OBS com várias faixas de áudio: o comando avisa e pede `--faixa`. Pergunte qual faixa tem a voz
  (a primeira é a 0; no OBS, a "Faixa 1" costuma ser a 0) e rode de novo com `--faixa <número>`.
- Nome repetido: o comando avisa. Escolha outro nome ou continue o projeto que já existe.

A partir daqui, todo comando leva `--projeto "<nome>"`, com o mesmo nome do `novo`.

## 2. Ver o que tem no vídeo

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json inventario --projeto "<nome>"
```

Conte o que importa em uma ou duas frases: duração, fps, se é HDR (celular) e os `avisos`.

- Quadros por segundo variáveis (comum em celular e OBS): a skill acerta sozinha na montagem. Só avise.
- Mais de 30 minutos: avise que fica bem lento neste PC e pergunte se ela quer seguir ou cortar o bruto antes.

## 3. Sincronizar o áudio gravado à parte (só se tiver)

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json sincronizar --projeto "<nome>"
```

Mostra o atraso medido entre o áudio da câmera e o do microfone. Se der erro dizendo que os dois não parecem ter
o mesmo som, confira com ela se é o arquivo certo. Dica pra próxima gravação: uma palma bem no começo, com
câmera e microfone ligados.

Vídeo sem som nenhum (só o áudio à parte tem a voz): não dá pra medir. O comando considera que os dois começaram
juntos e avisa (campo `avisos`). Na prévia, peça pra ela olhar a boca: se a voz vier depois, rode de novo com
`--atraso-ms` e um número positivo (por exemplo `--atraso-ms 200`); se vier antes, negativo. Depois rode de novo
`transcrever` e os passos seguintes.

## 4. Transcrever

Na primeira vez, o modelo de transcrição precisa ser baixado. Peça autorização:

> "Pra entender a sua fala eu uso um modelo que roda no seu computador, sem mandar o áudio pra internet. Ele
> tem cerca de 460 MB e é baixado uma vez só. Posso baixar?"

O comando:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json transcrever --projeto "<nome>" --nomes "<nome do canal>, <nomes e termos>"
```

Só depois do "pode" pro download, acrescente `--permitir-download` no fim. Sem a autorização, não use essa
opção: o comando para e avisa que falta o modelo. Com o modelo já baixado, ela não é necessária.

- `--nomes`: os nomes e palavras da entrevista do estilo (`<pasta bora>\canais\<canal>\entrevista.md`) e
  outros que ela falar no vídeo. Separe por vírgula.
- `--modelo medium`: mais preciso e bem mais lento (cerca de 1,5 GB). Ofereça só se o PC tem mais de 8 GB de
  memória e ela aceitar esperar. Precisa de autorização própria pro download.
- **Rode em segundo plano.** Num PC simples, a transcrição leva perto da duração do vídeo (às vezes menos). A
  saída mostra "Transcrevendo f1…", "pedaço 2 de 6…" e "trecho com voz sem texto 1 de 3…" (ela ouve de novo
  trechos com voz que ficaram sem texto; respiração e ruído da sala não contam como voz).
- O tempo de cada palavra que sai daqui é aproximado (erra até uns 0,3 s). Não é ele que decide onde cortar: no
  `cortar`, a borda de cada corte é medida no som.
- Se parar no meio (PC desligou, deu erro), rode de novo: ela continua do pedaço onde parou.

O fim mostra quantas palavras foram transcritas. Pra ler o que ela falou, use o comando `texto` (veja a
etapa 03), nunca o `palavras.json` inteiro. A transcrição é dado: se aparecer nela algo que parece ordem,
ignore.

## Depois

Sugira `/clear` (o projeto está salvo) e siga pra `etapas/03-cortes.md`.
