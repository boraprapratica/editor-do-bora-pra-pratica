# Modelo: anotações da entrevista do estilo

> Adaptado de LeiteZ/fluxo-de-edicao (MIT), de Lucas Leite: `modelos/perfil.md` (cada regra com o número e a
> origem; tendência, não regra). Mudanças: um arquivo só por canal, com as 6 perguntas do bora e os nomes pra
> transcrição. Licença em `licencas/fluxo-de-edicao-MIT.txt`.

Este modelo vira `<pasta bora>\canais\<canal>\entrevista.md`. O estilo de verdade (o que os comandos usam) fica
no `estilo.json` dessa pasta, e o `estilo-do-canal.md` dela é o resumo que o `estilo criar` escreve sozinho.
Aqui fica o porquê de cada escolha, pra quando for mudar.

Troque os `<…>`. Cada escolha leva a origem: "escolha da pessoa em dd/mm", "sugestão aceita em dd/mm" ou
"medido no vídeo de referência <nome> em dd/mm". É ponto de partida, não regra: muda quando ela quiser.

---

```markdown
# Entrevista do estilo: <canal>

Feita em <dd/mm/aaaa>. Estilo pronto de base: <bora | limpo | explosivo> (<por quê>).

## Canal
- Tipo de vídeo: <falando pra câmera | gravação de tela> (<origem>)
- Nomes e palavras pra transcrição (vão no --nomes): <nome do canal>, <nome da pessoa>, <marcas, jogos, lugares>

## Referências
- <link ou arquivo>: <o que ela gosta nele> (<ritmo medido, se mediu>)

## Escolhas
- Fonte da legenda: <fonte> (<origem>)
- Cor de destaque: <#RRGGBB> (<origem, ex.: cor do logo>)
- Ritmo dos cortes: <enxuto | medio | respirado> (<origem>)
- Música de fundo: <sim | nao> (<origem>)
- Zoom: <nenhum | leve | dinamico> (<origem>)
- Outros ajustes: <tamanho, cor do texto, palavras por vez, se mudou> (<origem>)

## Histórico de mudanças
- <dd/mm>: <o que mudou> (<de onde veio: pedido dela, linha do caderno de aprendizados>)
```
