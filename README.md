# Editor do Bora Pra Prática

Editor de vídeo grátis, em português, que roda dentro do Claude Code, no seu computador. Você grava, conversa
com o Claude e ele edita com você: corta os erros e as pausas, põe legenda, zoom e música, acerta o volume e
ajuda a escolher a thumb.

Feito pelo canal Bora Pra Prática. O comando é `/bora`.

## Pra quem é

- Quem nunca editou e quer começar um canal, melhorar os próprios vídeos ou editar pra outras pessoas.
- Quem tem um PC com Windows, mesmo simples, sem placa de vídeo.

## O que ele faz

Nesta versão, o modo **vídeo gravado** (você falando pra câmera ou gravação de tela):

- transcreve a sua fala no seu PC (o áudio não vai pra internet);
- lê o que você falou e propõe cortar os erros, as repetições, as muletas ("éé", "hum") e até o "vou fazer de novo", e
  você ouve cada corte antes de aprovar;
- encurta as pausas longas no ritmo que você escolher;
- faz a legenda com a palavra falada em destaque, na fonte e na cor do seu canal;
- cria cenas animadas: você encolhe pra dentro de um quadro e a animação mostra o que você está explicando;
- dá zoom nos cortes, põe a música baixinha por baixo da voz e deixa o volume no padrão do YouTube;
- revisa o vídeo final sozinho e mostra quadros pra você escolher a thumb.

No modo **só a sua voz**, um áudio de até 15 minutos vira um vídeo de animação com legenda, em pé (Shorts) ou
deitado, sem você aparecer. Antes, ele corta os erros e as pausas do áudio, com a sua aprovação.

No modo **história com imagens**, a sua narração vira um documentário com fotos que andam devagar na tela.

No modo **Shorts de um vídeo longo**, uma live ou um vídeo do canal vira vários cortes em pé, com título, legenda, pausas
cortadas e animação onde ajuda.

E em todos os modos:

- **voz mais limpa**, sem o chiado do fundo;
- **animações prontas**: personagens, ranking, conversa de WhatsApp, notificação, linha do tempo, antes e depois, gráfico;
- **vários Shorts de uma vez**, todos no mesmo estilo;
- **título, descrição e capítulos** prontos pra colar, já com os créditos;
- **fotos de banco grátis** (Pexels) pras histórias, com uma conta grátis sua.

## O que você precisa

- Windows 10 ou 11.
- Um plano pago do Claude, que inclui o Claude Code. Você usa o app do Claude no computador, na aba **Code**.
- Pelo menos 20 GB livres no disco (o bora avisa se tiver menos).
- Internet na primeira vez, pra baixar os programas.

O resto o bora confere e instala com a sua permissão: Python, ffmpeg (o programa que mexe no vídeo), as
bibliotecas da skill (cerca de 200 MB) e o modelo de transcrição (cerca de 460 MB). Pras cenas animadas, também o Node
e o HyperFrames (cerca de 110 MB).

## Os estilos

Vêm **12 estilos prontos**. Cada um muda fundo, cores, caixas, bordas e fonte de uma vez. Antes de editar, o Claude mostra
esta imagem e você responde só o número. Também pode mandar um **print ou um vídeo** de que você gosta, e ele monta um
estilo parecido pra você.

![Os 12 estilos prontos](cenas/visuais/mostruario.jpg)

## As fontes

Vêm **177 fontes** junto, todas do Google Fonts, livres pra usar em vídeo e com os acentos do português. Não precisa
instalar nenhuma. Antes de editar, o Claude mostra esta imagem e você responde só o número da que gostou.

![As fontes que vêm junto](fontes/mostruario.jpg)

## Músicas e efeitos

Uma biblioteca com **1.282 músicas** e **193 efeitos sonoros** (risada, aplauso, porta, dinheiro, trovão...), todos
liberados pra vídeo monetizado. Você ouve numa página com play e escolhe pelo número. As do Kevin MacLeod pedem o crédito
na descrição, e o bora escreve ele pra você. 65 músicas e todos os efeitos não pedem nada.

## Quanto custa

Tudo grátis, fora o plano do Claude. Os programas que o bora usa são gratuitos e as músicas e os efeitos da
biblioteca são de uso livre. Editar um vídeo gasta parte do limite de uso do seu plano.

## Como instalar

1. Crie a pasta `C:\bora`. No Explorador de Arquivos: Este Computador, Disco Local (C:), botão direito, Novo,
   Pasta, e dê o nome `bora`.
2. Abra o app do Claude, vá na aba **Code** e escolha a pasta `C:\bora`.
3. Cole esta frase e envie:

   ```
   Instala esta skill pra mim: https://github.com/boraprapratica/editor-do-bora-pra-pratica
   ```

4. Quando o Claude pedir pra rodar um comando, clique em **Permitir**. O bora não libera nada sozinho: você vê
   cada comando antes de ele rodar.
5. Depois de instalada, comece uma conversa nova (ainda na pasta `C:\bora`) e digite `/bora`.

### Pro Claude: onde instalar

A skill fica em `C:\Users\<nome>\.claude\skills\bora` (a raiz deste repositório é a skill). No PowerShell:

```powershell
git clone https://github.com/boraprapratica/editor-do-bora-pra-pratica "$env:USERPROFILE\.claude\skills\bora"
```

Sem Git, baixe o ZIP numa pasta temporária nova, extraia e mova a pasta da skill pro lugar:

```powershell
$tmp = Join-Path $env:TEMP ("bora-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory $tmp | Out-Null
$zip = Join-Path $tmp "bora.zip"
Invoke-WebRequest "https://github.com/boraprapratica/editor-do-bora-pra-pratica/archive/refs/heads/main.zip" -OutFile $zip
Expand-Archive $zip -DestinationPath $tmp
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills" | Out-Null
Move-Item (Join-Path $tmp "editor-do-bora-pra-pratica-main") "$env:USERPROFILE\.claude\skills\bora"
```

Se a pasta `bora` já existir lá, é uma atualização: use `/bora atualizar`.

### No ChatGPT (Codex) ou no Antigravity

O bora foi feito e testado no Claude Code. Como ele usa o formato aberto de skills (`SKILL.md`), o Codex, da OpenAI, e o
Antigravity, do Google, também conseguem ler. **Ainda em teste nesses dois.** Precisa ser o programa instalado no computador:
no site do ChatGPT não funciona, porque ele não mexe nos seus arquivos.

1. Crie a pasta `C:\bora` e abra ela no programa.
2. Cole esta frase e envie:

   ```
   Baixe https://github.com/boraprapratica/editor-do-bora-pra-pratica na pasta C:\bora\.agents\skills\bora e leia o SKILL.md. É uma skill de edição de vídeo.
   ```

3. Abra uma conversa nova na mesma pasta e escreva `$bora` (Codex) ou "use a skill bora" (Antigravity).

## Primeiros passos

Na primeira vez, o `/bora`:

1. confere o seu computador e instala o que falta, sempre pedindo permissão antes;
2. faz até 6 perguntas pra montar o estilo do seu canal: tipo de vídeo, referências, fonte e cor da legenda,
   ritmo dos cortes, música e zoom. Você precisa trocar pelo menos a fonte e a cor de destaque do estilo
   pronto, pro seu canal não ficar com a mesma cara dos outros;
3. pergunta onde está o seu vídeo e começa.

Tudo o que o bora cria fica em `C:\bora`. O seu vídeo original nunca é alterado.

Entre uma etapa e outra, o Claude pode sugerir `/clear` (limpar a conversa). Nada se perde: é só digitar
`/bora` de novo e ele continua de onde parou.

## Atualizar

Digite `/bora atualizar`. O Claude pede permissão e baixa a versão nova. Seus vídeos e estilos ficam como estão.

## Privacidade

- O vídeo e o áudio não saem do seu computador: a transcrição roda no seu PC.
- Sem telemetria. A internet só é usada pra baixar programas, bibliotecas e o modelo, com a sua permissão.
- O Claude lê o texto da transcrição e os resumos pra conversar com você, como em qualquer conversa com ele.

## Quer mais? Editor Viral

O Editor do Bora Pra Prática edita o que **você** traz: a sua gravação, a sua voz, as suas fotos. É grátis e completo, sem
nada travado.

O **Editor Viral** cuida do canal inteiro. É a skill dos alunos da Ilha dos Criadores:

| | Editor do Bora (grátis) | Editor Viral (Ilha) |
|---|---|---|
| Cortes, legenda, animação e música no seu vídeo | ✅ | 🔜 3.0 |
| Shorts de um vídeo longo | ✅ | 🔜 3.0 |
| Estilos prontos, mais o que você criar por referência | 12 | 🔜 3.0, uns 30 |
| História com as suas imagens | ✅ | 🔜 3.0 |
| Achar vídeos virais e temas que estão estourando no seu nicho | | ✅ |
| Roteiro pronto, no tom do seu canal | | ✅ |
| Vídeo com vídeo, usando cenas de outros vídeos com narração | | ✅ |
| Thumb feita a partir de capas que já estouraram | | ✅ |
| Nome, foto, banner e cara do canal | | ✅ |
| Animação 3D pra contar história, sem precisar do Blender | | 🔜 3.0 |
| História inteira com imagens criadas pra você | | 🔜 3.0 |
| Personagem fixo do canal | | 🔜 3.0 |

✅ já tem. 🔜 3.0 ainda vai sair: o Editor Viral 3.0 junta tudo o que tem aqui com o que tem lá.

Conheça a Ilha: https://ilhadoscriadores.tech

## Créditos e licença

- O bora é software livre, com licença MIT (veja `LICENSE`).
- Algumas partes foram adaptadas de projetos abertos. Os créditos estão em [CREDITOS.md](CREDITOS.md) e as
  licenças deles, em `licencas/`.
