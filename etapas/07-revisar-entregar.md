# Etapa 07: vídeo final, revisão, thumb e entrega

## 1. Montar o vídeo final

Avise antes: é a etapa mais demorada. Num PC simples, a montagem leva de 1 a 4 vezes a duração do vídeo
(vídeo a 60 fps e com zoom demora mais). Ela pode deixar o PC trabalhando.

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json finalizar --projeto "<nome>"
```

- Rode em segundo plano. A saída mostra "x% feito"; conte de vez em quando. O `status` mostra
  `final: em andamento` enquanto monta.
- Sai na pasta `entrega\` do projeto (o caminho exato vem em `arquivo`), junto com `entrega\creditos.txt`
  (o texto pra colar na descrição).
- Erro de arquivo aberto em outro programa: peça pra ela fechar o vídeo no player e rode de novo.
- Erro de disco cheio: peça pra liberar espaço (lixeira, arquivos que ela não usa) e rode de novo.
- Erro dizendo que falta a legenda, o zoom ou o som, ou que um deles é de antes do último `cortar`: rode o
  comando que a mensagem diz (`legendar`, `zoom` ou `som`) e depois o `finalizar` de novo.

## 2. Entregar e, se ela pedir, checar

Assim que o `finalizar` acaba, mande o vídeo (o caminho vem em `arquivo`) e conte o que você já sabe que pode ter
ficado ruim. **Não rode o `revisar` sozinho**: revisar, refazer e revisar de novo gasta muito do limite do plano
dela. Pergunte: "Quer que eu faça uma checagem também, enquanto você assiste?" Só com o sim:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json revisar --projeto "<nome>"
```

Rode uma vez, em segundo plano. Ela procura quadro preto, imagem parada, flash nas emendas, volume fora do padrão, som
e imagem com tamanhos diferentes, queda de áudio no meio da fala e palavra comida nas emendas (ela ouve de novo cada emenda, por isso demora mais quando o
vídeo tem muitos cortes). Se ela estiver com pressa, `--sem-juncoes` pula a escuta das emendas.

O comando termina com código 0 mesmo quando acha problema. Leia o campo `"ok"`:

- **`"ok": true`:** "A checagem não achou problema."
- **`"ok": false`:** passe uma lista curta, com o segundo de cada item e o que dá pra fazer. Não refaça nada por
  conta própria: só com o ok dela (regra 9 do SKILL.md). Depois de refazer, não rode a checagem de novo; ela
  assiste e diz.

| Problema | O que fazer |
|---|---|
| palavra comida perto de um tempo | Veja a fala em volta com `texto --saida-final --de … --ate …`, ache o corte dessa emenda (veja abaixo), sugira manter ("c07 mantém") e refaça: `aprovar`, `cortar`, `legendar`, `zoom`, `som`, `finalizar` |
| trecho preto | Ver se o bruto tem preto ali; se não tem, rodar `finalizar` de novo |
| volume fora do padrão, ou pico alto | Rodar `som` e `finalizar` de novo |
| som e imagem com tamanhos diferentes | Rodar `finalizar` de novo; se repetir, mostrar a mensagem e sugerir `/bora atualizar` |
| queda de áudio perto de um tempo | Pedir pra ela ouvir ali. Se o som some no bruto também, é da gravação; se não, rodar `som` e `finalizar` de novo e, se repetir, sugerir `/bora atualizar` |

**Achar o corte de uma emenda.** Os tempos da revisão são do vídeo cortado; os de `revisao/cortes-aprovados.json`
são do vídeo original. A emenda número n (na ordem de `"tempos_juncoes"`) fica entre o segmento n e o n+1 de
`trabalho/edl.json`. O trecho tirado ali vai do `q_fim` do segmento n até o `q_ini` do seguinte, em quadros da
fonte (divida pelo fps da fonte, que está em `"fps"` no mesmo arquivo, pra ter segundos). O corte aprovado
que cai nesse intervalo é o da emenda (se os dois segmentos são de arquivos diferentes, a emenda é só a troca de
arquivo). Se nenhum cai, ali foi só uma pausa encurtada: mostre o problema pra ela ouvir e, se a palavra sumiu
mesmo, sugira `/bora atualizar` e conte que é um erro da skill.

- `"avisos"` são coisas pra conferir, não erros (por exemplo, imagem parada enquanto ela não fala, ou flash
  numa emenda: um quadro bem mais claro ou escuro que os vizinhos; olhe a folha da emenda).
- Aviso de que falta o modelo de transcrição: as emendas são ouvidas com o mesmo modelo do `transcrever`. Se
  ele foi apagado, peça a autorização pro download e rode de novo com `--permitir-download`:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json revisar --projeto "<nome>" --permitir-download
```

- As folhas `revisao/juncoes/j001.jpg`… (na pasta `"pasta_juncoes"`) mostram os quadros em volta de cada emenda:
  a da emenda n é `j` mais o n com 3 dígitos (a 7ª é `j007.jpg`). Olhe as das emendas perto de um problema (são
  imagens, dá pra abrir) antes de sugerir o que fazer.
- O relatório completo fica em `revisao/relatorio.md`.

## 3. Thumb

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json thumb --projeto "<nome>"
```

Faz folhas com 20 quadros do vídeo cada, com o tempo exato escrito em cada um (como `2:17.3`), em
`revisao/folhas/`. Mostre o caminho, olhe você também e, se quiser, sugira 2 ou 3 quadros (rosto com expressão
forte, olhos abertos, sem borrão). Quem escolhe é ela. Com o tempo escrito no quadro escolhido, igualzinho (com
o décimo), sai o mesmo quadro:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json thumb --projeto "<nome>" --tempo 4:37.5
```

Sai `entrega\thumb.jpg` em 1280x720, o quadro puro: sem a legenda (as folhas mostram a legenda, a thumb não),
tirado do vídeo original com a mesma cor e o mesmo zoom. Texto e arte em cima ficam com ela, se quiser. Se der
erro dizendo que não achou o vídeo original, ele precisa estar no mesmo lugar de quando o projeto foi criado:
peça pra ela conectar de novo o pendrive ou HD (ou pôr o arquivo de volta lá, com o mesmo nome) e rode de novo.

## 4. Entrega

Mostre o que ficou pronto, com os caminhos:

- o vídeo: o `.mp4` da pasta `entrega\`;
- os títulos e a descrição pronta: `entrega\descricao.txt` (com capítulos e créditos);
- a thumb: `entrega\thumb.jpg`.

A skill não publica nada. Quem sobe o vídeo no YouTube é ela.

## 4b. Título, descrição e capítulos

Leia a fala do vídeo pronto com `texto --projeto "<nome>" --saida-final` (os tempos já são os do vídeo cortado) e escreva:

- **3 títulos** pra ela escolher: até 60 letras, com a promessa ou a dúvida que o vídeo responde, sem tudo em maiúscula e sem
  prometer o que o vídeo não entrega. Use as palavras que ela fala.
- **O texto da descrição:** 2 ou 3 frases no jeito dela, a primeira já dizendo do que é o vídeo (é o que aparece na busca), e
  no fim até 3 hashtags. Salve num `.txt` na pasta `entrega`.
- **Os capítulos** (vídeo com mais de 2 minutos): um por mudança de assunto, no tempo em que ela começa a falar dele, num
  `.txt` com uma linha por capítulo: `0:00 Começo`. Nomes curtos, que digam o que vem.

Depois junte tudo:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" descricao --projeto "<nome>" --texto "<arquivo do texto>" --capitulos "<arquivo dos capítulos>"
```

Ele confere as regras do YouTube (o primeiro em 0:00, pelo menos 3, 10 s entre eles), põe os créditos da música e das imagens
no fim e salva `entrega\descricao.txt`. Se disser "ARRUME", acerte e rode de novo. No vídeo só de voz, use `--cena "<nome>"`.
Mostre os títulos e a descrição pra ela aprovar.

## 5. Caderno de aprendizados

Durante as revisões, anote no caderno do canal (`<pasta bora>\canais\<canal>\aprendizados.md`, modelo em
`modelos/aprendizados.md`) o que vale pros próximos vídeos. No fim, diga quantas linhas novas ficaram.

Se ela pedir pra aplicar ("aplica os aprendizados"), proponha a mudança de cada linha no estilo do canal
(veja "Mudar o estilo depois" em `etapas/01-estilo-do-canal.md`), espere ela escolher, aplique só o que ela
aprovou e marque as linhas.

## Depois

Sugira `/clear`. No próximo vídeo, a pessoa digita `/bora` e começa da etapa 02.
