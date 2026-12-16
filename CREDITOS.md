# Créditos

A skill `/bora` usa e adapta trechos de projetos abertos. Cada trecho adaptado está listado aqui, e o arquivo
adaptado traz no topo a linha "Adaptado de".

| Fonte | Licença | O que veio | Mudanças |
|---|---|---|---|
| kajisho5/ffmpeg-skill | MIT (texto em `licencas/ffmpeg-skill-MIT.txt`) | Regra de escape de caminhos em filtros do ffmpeg (`scripts/_common/decision.py`, `escape_filter_path`), em `scripts/bora_lib/caminhos.py` | Simplificada para Windows e adaptada ao formato com aspas simples |
| nateherkai/herk-edit-kit | MIT e Herk Edit Kit Use Permission (textos em `licencas/herk-edit-kit-MIT.txt` e `licencas/herk-edit-kit-PIPELINE-USE-PERMISSION.txt`) | Detector de gaguejo, repetição e começo falso por Jaccard (`.claude/skills/cut-mistakes/scripts/find-cut-candidates.mjs`), em `scripts/bora_lib/cortes.py` | Portado para Python; palavras sem acento, lista de palavras comuns em português, limiares recalibrados, repetição colada de várias palavras, fica a última tentativa completa; nenhum material da marca AIS |
| LeiteZ/fluxo-de-edicao (Lucas Leite) | MIT (texto em `licencas/fluxo-de-edicao-MIT.txt`) | Entrevista com sugestão pronta (`guias/decisoes.md`, seções 1 a 6 e 10), perfil com número e origem (`modelos/perfil.md`), princípios do fluxo e caderno de aprendizados, "anotar não é mudar" (`guias/principios-do-fluxo.md`, `modelos/regras-comuns.md`), em `etapas/01-estilo-do-canal.md`, `modelos/estilo-do-canal.md` e `modelos/aprendizados.md` | Texto reescrito para quem nunca editou: 6 perguntas com as opções dos comandos do bora, trava de fonte e cor, um caderno por canal, aplicar aprendizado vira mudar o estilo do canal |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `headline-slam` (`registry/components/headline-slam/headline-slam.html`), em `blocos/headline-slam/headline-slam.html` | Campos em português (texto e destaque), cores e fontes do estilo, entrada encurtada pra bater em 0,05 s, duração lida da caixa |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `lt-kicker-name` (`registry/blocks/lt-kicker-name/lt-kicker-name.html`), em `blocos/lt-kicker-name/lt-kicker-name.html` | Elástico (cqw/cqh), campos etiqueta e nome, cores e fontes do estilo, entrada encurtada pra bater em 0,05 s, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `per-word-rise` (`registry/components/per-word-rise/per-word-rise.html`), em `blocos/per-word-rise/per-word-rise.html` | Campo texto em português, cor e fonte do estilo, primeira palavra já na tela e assentando em 0,05 s, cues (segundos separados por vírgula) mandam nas outras palavras, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `kinetic-center-build` (`registry/components/kinetic-center-build/kinetic-center-build.html`), em `blocos/kinetic-center-build/kinetic-center-build.html` | Campo texto em português, cor e fonte do estilo, elástico (sem medir texto, cada palavra abre a própria largura), sem fonte da internet e sem CustomEase, primeira palavra assentando em 0,05 s, saída presa na duração. O código original é do Remocn (MIT, Copyright 2026 Remocn); o aviso dele continua no arquivo |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `char-slam-explode` (`registry/components/char-slam-explode/char-slam-explode.html`), em `blocos/char-slam-explode/char-slam-explode.html` | Campo texto em português, cor e fonte do estilo, a ordem virou bate e explode (letras na tela no quadro 0, batem em 0,05 s, a explosão é a saída), saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `titlecard-lockup` (`registry/components/titlecard-lockup/titlecard-lockup.html`), em `blocos/titlecard-lockup/titlecard-lockup.html` | Campos titulo e etiqueta em português, fundo e cores do estilo, título assentando já no começo, sem rótulo de baixo, segura até o fim da duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `lt-bold-block` (`registry/blocks/lt-bold-block/lt-bold-block.html`), em `blocos/lt-bold-block/lt-bold-block.html` | Elástico (cqw/cqh), campos etiqueta e nome, bloco em preto translúcido, etiqueta na cor de destaque, fontes do estilo, entrada encurtada pra bater em 0,05 s, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `lt-color-block` (`registry/blocks/lt-color-block/lt-color-block.html`), em `blocos/lt-color-block/lt-color-block.html` | Elástico (cqw/cqh), campos etiqueta e nome, bloco na cor de destaque, fontes do estilo, entrada encurtada pra bater em 0,05 s, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `marker-highlight` (`registry/components/marker-highlight/marker-highlight.html`), em `blocos/marker-highlight/marker-highlight.html` | Campos texto e destaque (a própria palavra) em português, cada palavra aparece no seu cue (início da palavra falada), marcador embaixo da palavra de destaque na cor do estilo, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `vox-annotate` (`registry/components/vox-annotate/vox-annotate.html`), em `blocos/vox-annotate/vox-annotate.html` | Campos texto, destaque e nota em português, palavras nos cues, círculo + linha + nota juntos, anotação que vira de lado e de baixo conforme a palavra, sem fonte mono, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `spring-pop` (`registry/components/spring-pop/spring-pop.html`), em `blocos/spring-pop/spring-pop.html` | Campo texto em português, selo na cor de destaque do estilo, pulo encurtado pra assentar em 0,25 s, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `mk-callout-highlight` (`registry/blocks/mk-callout-highlight/mk-callout-highlight.html`), em `blocos/mk-callout-highlight/mk-callout-highlight.html` | Elástico (cqw/cqh), campos texto e destaque em português, frase em cartão preto escrita nos cues, bloco de cor na parte de destaque, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `count-up` (`registry/components/count-up/count-up.html`), em `blocos/count-up/count-up.html` | Campos de, ate, prefixo e sufixo em português, número no formato brasileiro (milhar com ponto, decimal com vírgula), contagem do quadro 0 até min(1,2 s; duração menos 1 s) e depois o valor final parado, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `number-pop-in` (`registry/components/number-pop-in/number-pop-in.html`), em `blocos/number-pop-in/number-pop-in.html` | Trecho solto virou subcomposição elástica com campos numero, prefixo e sufixo em português, dígitos subindo mais depressa, cor do estilo, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `mk-progress-stat` (`registry/blocks/mk-progress-stat/mk-progress-stat.html`), em `blocos/mk-progress-stat/mk-progress-stat.html` | Elástico (cqw/cqh), campos numero, sufixo, legenda e porcento em português, número no formato brasileiro, contagem e barra juntas em 1,2 s, cores e fonte do estilo, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `marker-checklist-card` (`registry/components/marker-checklist-card/marker-checklist-card.html`), em `blocos/marker-checklist-card/marker-checklist-card.html` | Campos titulo e itens (texto JSON) em português, cartão elástico, até 3 itens que aparecem no seu t, papel e tinta em rgba branco e preto, vistos na cor do estilo, saída presa na duração. Traz as fontes Permanent Marker (Apache-2.0, coberta pelo mesmo texto em `licencas/hyperframes-APACHE-2.0.txt`) e Courier Prime (SIL OFL 1.1, texto em `licencas/OFL-1.1.txt`), em `blocos/marker-checklist-card/assets/fonts/` |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `mk-specs-list` (`registry/blocks/mk-specs-list/mk-specs-list.html`), em `blocos/mk-specs-list/mk-specs-list.html` | Elástico (cqw/cqh), campos titulo e itens (texto JSON) em português, até 4 linhas "Nome: valor" que aparecem no seu t, painel em rgba preto, cores e fonte do estilo, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `testimonial-card` (`registry/components/testimonial-card/testimonial-card.html`), em `blocos/testimonial-card/testimonial-card.html` | Campo comentario em português com o rótulo fixo "Comentário", sem autor, @, foto e estrelas, cartão em rgba branco, cores e fonte do estilo, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `notification-stack` (`registry/components/notification-stack/notification-stack.html`), em `blocos/notification-stack/notification-stack.html` | Elástico (cqw/cqh), campo titulo e itens (texto JSON) em português, até 3 avisos que aparecem no seu t, sem logo, cartão em rgba branco, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `hw-arrow` (`registry/components/hw-arrow/hw-arrow.html`), em `blocos/hw-arrow/hw-arrow.html` | Bloco próprio sem os ajudantes soltos, seta com a ponta no campo ponto e o rabo no canto mais longe, traço na cor de destaque, sem fonte, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `hw-callout-circle` (`registry/components/hw-callout-circle/hw-callout-circle.html`), em `blocos/hw-callout-circle/hw-callout-circle.html` | Bloco próprio sem os ajudantes soltos, círculo à mão centrado no campo ponto, traço na cor de destaque, sem fonte, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `hw-underline` (`registry/components/hw-underline/hw-underline.html`), em `blocos/hw-underline/hw-underline.html` | Bloco próprio sem os ajudantes soltos, sublinhado ondulado centrado no campo ponto, traço na cor de destaque, sem fonte, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `yt-feather-highlight` (`registry/components/yt-feather-highlight/yt-feather-highlight.html`), em `blocos/yt-feather-highlight/yt-feather-highlight.html` | Bloco próprio, holofote preto a 55% com oval de borda suave no campo ponto (quadro inteiro), sem cena de exemplo, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `comparison-split` (`registry/components/comparison-split/comparison-split.html`), em `blocos/comparison-split/comparison-split.html` | Duas metades de texto (campos rotulo_a, rotulo_b, texto_a, texto_b) sobre o fundo do estilo no lugar das duas cenas de vídeo, sempre dividido no meio |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `editorial-flash-overlay` (`registry/blocks/editorial-flash-overlay/editorial-flash-overlay.html`), em `blocos/editorial-flash-overlay/editorial-flash-overlay.html` | Elástico, clarão na cor de destaque com no máximo 60% de opacidade (sem branco), auge em 0,2 s, some na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `hw-scribble-transition` (`registry/blocks/hw-scribble-transition/hw-scribble-transition.html`), em `blocos/hw-scribble-transition/hw-scribble-transition.html` | Elástico (SVG em pixels da caixa), rabiscos na cor de destaque que cobrem a tela em 0,4 s e limpam até o fim da duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `torn-paper-rip` (`registry/components/torn-paper-rip/torn-paper-rip.html`), em `blocos/torn-paper-rip/torn-paper-rip.html` | Folha rasgada na cor de destaque no lugar das duas cenas de vídeo, bordas por recorte (polygon) pintado a cada quadro pelo onUpdate da linha do tempo, cobre a tela em 0,35 s e sai, sem texto |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `cta-lockup` (`registry/components/cta-lockup/cta-lockup.html`), em `blocos/cta-lockup/cta-lockup.html` | Campos acao, botao e micro em português, botão na cor de destaque com var(--on-brand), elástico, saída presa na duração |
| heygen-com/hyperframes | Apache-2.0 (texto em `licencas/hyperframes-APACHE-2.0.txt`) | Bloco `yt-lower-third` (`registry/blocks/yt-lower-third/yt-lower-third.html`), em `blocos/yt-lower-third/yt-lower-third.html` | Campo canal e rótulos fixos "Inscreva-se" e "Inscrito", sem avatar nem número de inscritos (círculo com a inicial do canal), cartão em rgba branco, elástico, saída presa na duração |

## Ideias sem código copiado

- A página de revisão dos cortes (`scripts/bora_lib/revisao_html.py`) teve a ideia em
  `scripts/build-edl-review.mjs` do nateherkai/herk-edit-kit e foi refeita do zero.

## Programas que o bora usa (não vêm junto)

- **ffmpeg**, instalado pelo winget (`Gyan.FFmpeg`), com licença própria (GPL na versão completa).
- **faster-whisper** (MIT) e **numpy** (BSD), instalados pelo `preparar-ambiente` a partir do PyPI.
- **Modelo de transcrição** Whisper (MIT), na versão convertida Systran/faster-whisper, baixado uma vez com
  a permissão da pessoa.
- **HyperFrames** (Apache-2.0, HeyGen), que gera os efeitos, instalado na versão travada pelo `npm ci` com a
  permissão da pessoa. Ele traz o **GSAP** 3.14.2 (GSAP Standard License), que não vai no repositório.

## Cenas animadas

As peças e os movimentos de `cenas/` e os sons de `scripts/bora_lib/sons.py` foram feitos para o bora (MIT).

## Estilos de filme

Os 29 estilos da pasta `estilos-filme/` são de **Gabriel Sartori** (https://gsartori.com/skills), licença
**CC BY 4.0** (https://creativecommons.org/licenses/by/4.0/deed.pt_BR), copiados de https://github.com/gssartori/skills
sem alteração. Pode usar e adaptar, até em trabalho pago, dando o crédito: o nome dele, o link do estilo e o link da
licença. As mudanças que a gente fizer ficam anotadas em `estilos-filme/LEIA.md`.

O kit `estilos-filme/_terceiros/claude-animation-base/` é de **John Heibel** (https://github.com/JohnHeibel/ClaudeAnimationBase),
licença **MIT**, sem alteração. O personagem Clawd é o mascote do Claude, da Anthropic.

Os recortes da pessoa no estilo 26 usam o modelo **U^2-Net** (`u2net_human_seg`, Apache 2.0), distribuído pelo projeto
rembg (MIT), baixado uma vez com a permissão da pessoa.

## Fontes

As 177 fontes da pasta `fontes/` vieram do Google Fonts (https://github.com/google/fonts), sem alteração nos arquivos. Cada uma é
dos seus autores e tem a licença dela em `fontes/licencas/` (SIL OFL 1.1 ou Apache 2.0): pode usar em vídeo, thumb e logo, até
em trabalho pago, e pode repassar junto com um programa. Não pode vender a fonte sozinha.

## Músicas e efeitos

A skill traz só a lista (`audio/`), sem os arquivos: a música ou o efeito escolhido é baixado direto do site do autor.

- Músicas de Kevin MacLeod (incompetech.com), licença Creative Commons Atribuição 4.0: o crédito vai na descrição do vídeo.
- Músicas em CC0 (domínio público) do OpenGameArt e do Free Music Archive.
- Efeitos em CC0 do Freesound, cada um com a página do autor em `audio/efeitos.json`.
