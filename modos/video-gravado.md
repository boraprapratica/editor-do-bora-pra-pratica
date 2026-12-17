# Modo 1: vídeo gravado

Pra quem gravou um vídeo falando pra câmera (celular, webcam) ou uma gravação de tela (OBS), e quer o vídeo
pronto pro YouTube: sem os erros e as pausas, com cenas animadas, legenda, zoom, música baixinha e volume no padrão.

## O caminho

Cada passo é um comando. O estado fica no `projeto.json`, então dá pra parar a qualquer hora e continuar em
outra conversa. Abra o arquivo de cada etapa só quando chegar nela.

| # | Passo | Comando | Etapa | Aprovação da pessoa |
|---|---|---|---|---|
| 0 | Escolher o estilo e a fonte olhando as imagens | `visual mostrar`, `visual usar` | `etapas/01b-escolher-estilo.md` | o número do estilo e da fonte |
| 1 | Criar o projeto | `novo` | `etapas/02-transcrever.md` | nome e arquivos |
| 2 | Ver o que tem no vídeo | `inventario` | `etapas/02-transcrever.md` | |
| 3 | Sincronizar o áudio à parte (se tiver) | `sincronizar` | `etapas/02-transcrever.md` | |
| 4 | Transcrever | `transcrever` | `etapas/02-transcrever.md` | download do modelo (1ª vez) |
| 5 | Propor os cortes | `propor-cortes` | `etapas/03-cortes.md` | |
| 6 | Aprovar os cortes | `aprovar` | `etapas/03-cortes.md` | a resposta dela: "pode tudo" ou "c03 mantém, c07 corta" |
| 7 | Cortar | `cortar` | `etapas/03-cortes.md` | |
| 7a | Escolher a música (antes das cenas) | `musica ouvir`, `musica baixar` | `etapas/06-som.md` | o número da música |
| 7b | Cenas animadas (ofereça sempre) | `cena nova`, `cena montar --musica`, `cena aprovar` | `etapas/05b-cenas.md` | a lista de momentos, e depois cada cena |
| 8 | Legenda | `legendar` | `etapas/04-legenda.md` | correção de nomes (opcional) |
| 9 | Zoom | `zoom` | `etapas/05-motion.md` | ênfases (só zoom dinâmico) |
| 10 | Prévia do 1º minuto | `previa` | `etapas/05-motion.md` | ela assiste e aprova |
| 11 | Som | `som` | `etapas/06-som.md` | a música é ela que escolhe |
| 12 | Vídeo final | `finalizar` | `etapas/07-revisar-entregar.md` | |
| 13 | Entregar e, se ela pedir, checar | `revisar` (só com o sim dela) | `etapas/07-revisar-entregar.md` | ela assiste |
| 14 | Thumb | `thumb` | `etapas/07-revisar-entregar.md` | ela escolhe o quadro |

Antes de cada passo demorado (4, 10, 12 e a checagem do 13, se ela pedir), diga quanto tempo deve levar e rode em segundo plano.

## Onde parou

O `status` lista as etapas feitas do projeto. O próximo passo é o primeiro que falta:

| Falta no `status` | Próximo passo |
|---|---|
| `sincronia` (só se o projeto tem áudio à parte) | 3, `sincronizar` |
| `transcricao` | 4, `transcrever` |
| `cortes_propostos` | 5, `propor-cortes` |
| `cortes_aprovados` | 6, mostrar os cortes e pedir a aprovação |
| `cortes_aplicados` | 7, `cortar` |
| `legenda` | 8, `legendar` |
| `zoom` | 9, `zoom` |
| `previa` | 10, `previa` |
| `som` | 11, `som` |
| `final` | 12, `finalizar` |
| nada (tudo feito) e não existe `entrega\thumb.jpg` | 13, entregar e perguntar se ela quer a checagem; depois 14, `thumb` |
| nada, com thumb | o vídeo está pronto: mostre a entrega (etapa 07) |

- `em andamento` em `previa` ou `final` com nenhum comando rodando quer dizer que a montagem foi interrompida:
  rode de novo.
- `erro`: rode de novo e, se repetir, mostre a mensagem pra ela.
- Quando os cortes mudam, o que veio deles sai do `status` sozinho. Um `aprovar` (ou `propor-cortes`) novo apaga
  o corte aplicado e tira `cortes_aplicados`; um `cortar` novo apaga a legenda, o zoom, o som, a prévia e o
  relatório da revisão do corte anterior e tira `legenda`, `zoom`, `som`, `previa` e `final`. É só seguir a
  tabela de novo.

## Quando algo muda, o que refazer

| Mudou | Refazer, nesta ordem |
|---|---|
| a aprovação dos cortes, ou o ritmo do estilo | `cortar`, `legendar`, `zoom`, `som`, `previa` ou `finalizar` (aprovação: `aprovar` antes) |
| a legenda no estilo, ou os nomes na legenda | `legendar`, `previa` ou `finalizar` |
| o zoom no estilo, ou as ênfases | `zoom`, `previa` ou `finalizar` |
| a música (arquivo, ou ter ou não ter) | `som` e `finalizar` |
| uma cena (aprovada, refeita ou tirada) | `legendar`, `zoom`, `som` e `finalizar` |

Depois de um `finalizar` novo, não rode o `revisar` sozinho: mande o vídeo e ela assiste. A `previa` e o `finalizar` param com uma mensagem se
faltar a legenda, o zoom ou o som, ou se um deles for de antes do último `cortar`: rode o comando que a mensagem
diz. O `revisar` e o `thumb` recusam um vídeo final de antes do último `cortar`.

## Gravação de tela

- O estilo do canal precisa estar com `--formato tela` (zoom automático que segue a ação, legenda mais embaixo). Se o
  canal grava os dois tipos, faça dois estilos, um pra cada (por exemplo "Meu Canal" e "Meu Canal Tela").
- O que deixa o tutorial bom de assistir: o zoom automático (já vem) e de 3 a 6 **destaques** nos momentos mais
  importantes (etapa 05, "Destaques"). Prefira isso a muitas cenas animadas: cena demais esconde a tela, que é o
  que a pessoa veio ver. Uma cena na abertura e uma no fim já bastam.
- OBS com várias faixas de áudio: o `novo` pede `--faixa` (etapa 02).

## Limites desta versão

- Até 30 minutos de bruto (passa disso, funciona, mas fica bem lento num PC simples).
- Saída em até 1080p, no fps da gravação (60 fps se gravou em 60).
- O zoom mira o rosto (o editor acha o rosto sozinho, sem baixar nada). Se não achar, mira o meio da tela, na altura dos olhos.
- Sem exportar pro Premiere ou CapCut: sai o vídeo pronto.
