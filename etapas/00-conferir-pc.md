# Etapa 00: conferir o PC (primeira vez)

Objetivo: deixar o computador pronto pra editar. No fim existe o ambiente da skill em
`<pasta bora>\venv\Scripts\python.exe` e o `conferir` não reclama de nada importante.

Conte pra pessoa, em duas frases: "Antes de editar, vou ver se o seu computador tem os programas que eu uso.
Não instalo nada sem te perguntar."

## 1. Já tem o ambiente?

Se `<pasta bora>\venv\Scripts\python.exe` existe, rode `conferir` com ele e pule pro passo 4:

```
"<python do venv>" "<pasta da skill>/scripts/bora.py" --json conferir
```

## 2. Achar um Python pra começar

Sem o venv, você precisa de um Python do sistema só pra rodar `conferir`, `instalar` e `preparar-ambiente`.
Esse é o "Python inicial". Tente nesta ordem:

1. `py -3 --version`. Se responder "Python 3.x", o Python inicial é `py -3`.
2. `python --version`, mas antes veja onde ele está (`where.exe python` ou `Get-Command python`). Se o caminho
   tiver `\Microsoft\WindowsApps\`, é o atalho falso da Microsoft Store: não rode, ele só abre a loja.
3. Um `python.exe` numa das pastas padrão: `%LOCALAPPDATA%\Programs\Python\Python3*\`,
   `%LOCALAPPDATA%\Python\pythoncore-3*\` ou `%ProgramFiles%\Python3*\`. É o único jeito de achar um Python
   instalado agora há pouco, antes de o app do Claude ser reaberto. O `conferir` também olha essas pastas.
4. Se nenhum servir, o PC não tem Python. Vá pro passo 3.

Se achou, rode o `conferir` (no PowerShell, com `&` na frente quando o Python inicial é um caminho entre aspas):

```
<Python inicial> "<pasta da skill>/scripts/bora.py" --json conferir
```

## 3. Sem Python nenhum

O `bora.py` precisa de um Python pra rodar, então este caso é o único em que você instala direto com o winget
(o instalador de programas do Windows). Explique e peça autorização:

> "Seu computador não tem o Python, que é a base dos meus comandos. Posso instalar a versão 3.12, de graça,
> pelo instalador do próprio Windows? São uns 30 MB. A instalação aceita os termos de uso do Python."

Com o "pode", rode em segundo plano (é o mesmo que o comando `instalar python` faria):

```
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
```

- Se o Windows perguntar se o app pode fazer alterações, ela clica em "Sim".
- Se o `winget` não existir: peça pra ela atualizar o "Instalador de Aplicativo" na Microsoft Store, ou baixar
  o Python 3.12 em python.org e, na instalação, marcar "Add python.exe to PATH".
- O terminal desta conversa não enxerga o programa novo pelo nome (`py`, `python`) até o app ser reaberto.
  Não precisa esperar: use o caminho direto como Python inicial. Confira se ele responde:
  - PowerShell: `& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" --version`
  - Bash: `"$LOCALAPPDATA/Programs/Python/Python312/python.exe" --version`

  Se não estiver lá, procure nas outras pastas padrão do passo 2. Se não achar em nenhuma, peça pra ela fechar
  o app do Claude por completo, abrir de novo na mesma pasta e digitar `/bora`.

## 4. Ler o resultado do conferir

Mostre um resumo curto, sem jargão. O que importa nesta versão:

| Campo | O que fazer |
|---|---|
| `python.ok` falso, ou versão menor que 3.12 | Instalar o Python (peça autorização), como no passo 3 |
| `ffmpeg.ok` falso | Instalar o ffmpeg (o programa que mexe no vídeo, cerca de 200 MB) com `instalar ffmpeg` |
| `ffmpeg.filtros_faltando` com itens | Instalar a versão completa do ffmpeg com `instalar ffmpeg` |
| `avisos` sobre memória | Só avisar: funciona, mas devagar |
| `avisos` sobre disco | Mostrar a `pasta_bora` e o espaço livre. Pedir pra liberar espaço ou oferecer outra pasta num disco com mais espaço (veja "Pasta bora" no SKILL.md) |
| `node.ok` ou `git.ok` falso | Ignorar por enquanto: o modo 1 não usa |

O `conferir` não instala nada e não usa a internet. Pode rodar quantas vezes quiser.

**Instalou agora? Não instale de novo.** Se você instalou o Python ou o ffmpeg nesta conversa e o `conferir`
ainda diz que ele falta, é o esperado: o terminal só enxerga o programa novo depois que o app do Claude é
reaberto (passo 6). Siga com o Python inicial pelo caminho direto.

Pra instalar o que falta, liste tudo de uma vez (o que é, pra que serve e o tamanho), diga que a instalação
aceita os termos de uso dos programas (são todos grátis) e espere o "pode". Rode em segundo plano: o winget pode
levar alguns minutos sem mostrar nada.

```
<Python inicial> "<pasta da skill>/scripts/bora.py" instalar ffmpeg
```

## 5. Preparar o ambiente da skill

Explique e peça autorização:

> "Agora vou criar o ambiente da skill: uma pasta venv dentro da pasta bora, com o Python e as bibliotecas que eu uso pra
> transcrever e cortar. Baixa cerca de 200 MB e leva alguns minutos. Posso?"

Com o "pode", rode em segundo plano com o Python do campo `python.caminho` do `conferir` (versão 3.12 ou mais
nova). Se esse campo vier vazio, use o Python inicial, se ele for 3.12 ou mais novo:

```
"<python.caminho>" "<pasta da skill>/scripts/bora.py" preparar-ambiente
```

Termina com "Ambiente pronto: <caminho do python do venv>". A partir daqui, use sempre esse Python.

## 6. Reabrir o app (só se instalou algo nesta conversa)

Se você instalou o Python ou o ffmpeg agora, peça uma vez só:

> "Pronto. Pra eu enxergar os programas novos, feche o app do Claude por completo, abra de novo na pasta
> mesma pasta e digite /bora. Nada se perde."

Na volta, o venv já existe: rode o `conferir` com o Python do venv (passo 1). Tem que vir tudo certo. Se ainda
faltar o ffmpeg, aí sim mostre a mensagem pra ela.

Se não instalou nada, rode o `conferir` com o Python do venv agora, pra confirmar.

## 7. O modelo de transcrição (mais tarde)

O modelo que entende a fala (cerca de 460 MB, o "small") só é baixado na primeira transcrição. Peça
autorização nessa hora (etapa 02). Não baixe agora.

## Depois

Se o canal ainda não tem estilo, siga pra `etapas/01-estilo-do-canal.md`. Senão, mostre o menu de modos do
SKILL.md.
