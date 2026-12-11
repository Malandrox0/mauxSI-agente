# TEMAS DO mauxSI CELL (app 1.9)

Um tema e um **JSON de dados**, nunca codigo. O app valida, mostra uma previa e
so entao aplica. Tema invalido e recusado.

## Onde ficam

- Embutidos: **Nano (padrao)**, **Aurora**, **Noite azul**, **Papel suave**, **Alto contraste**.
- Importados: `files/themes/` na area privada do app (o usuario nao precisa
  acessar).
- Para importar: **Mais → Temas → Importar JSON** (seletor de arquivos) ou
  **Colar tema**.
- A pasta `Download/mauxsi/themes` e a convencao para a comunidade compartilhar
  arquivos; o app importa pelo seletor do Android (sem pedir acesso amplo ao
  armazenamento).

## Tema padrao — Nano (esfera de nanotecnologia)

O tema padrao e o **Nano**, no estilo da esfera de nanotecnologia:
**verde com azul se fundindo**. Atualizado em 09/12/2026 pelo Coiso
(branch `coiso/orbe-nano`, PR #2) e **publicado na versao 1.9**.

- `colorA`: `#00E676` (verde)
- `colorB`: `#2196FF` (azul)
- `background`: `#04050E`
- `surface`: `#0A1024`

Antes o Nano era violeta (`#7C5CFF`) com verde-agua (`#20F2D2`), que nao
era o que o Mauricio pediu. O app que estava em **Alto contraste**
(amarelo `#FFD400` + ciano `#00E5FF`) mostrava a esfera verde com
amarelo, por isso ficava esquisito. Depois de atualizar, escolher
**Nano** em Mais → Temas.

A esfera (`NanoOrbView.kt`) e um **gradiente colorido animado**: verde
`#00E676` → agua → ciano → azul `#2196FF` → violeta → rosa, girando
devagar (o gradiente se move, nao e duas cores chapadas). O tema Nano e
o padrao, entao a esfera ja aparece certa sem o usuario trocar nada;
trocar de tema nao apaga o gradiente da esfera. Na versao 1.18 os
recursos nativos (cursor, ripple, barra de status) tambem usam o verde +
azul do Nano, sem amarelo/ciano.

## Formato

```json
{
  "name": "Nano",
  "background": "#04050E",
  "surface": "#0A1024",
  "text": "#EEF3FF",
  "muted": "#8D9BC2",
  "colorA": "#00E676",
  "colorB": "#2196FF",
  "danger": "#FF4D6D",
  "warning": "#FFC24B",
  "corner": 22,
  "gradient": 1.0,
  "speed": 1.15
}
```

| Campo | Regra |
|---|---|
| `name` | 1 a 60 caracteres |
| cores | `#RRGGBB` ou `#AARRGGBB` |
| `corner` | 4 a 40 (raio em dp) |
| `gradient` | 0 a 1 (intensidade das duas cores) |
| `speed` | 0,2 a 2 (velocidade da animacao; 1 = normal) |

O app deriva automaticamente contraste de texto e estado da barra do sistema.
Temas claros usam uma aurora mais suave.

## Seguranca

- Nada de script, HTML ou URL no tema: apenas os campos acima.
- O arquivo e lido como dado. Se falhar a validacao, nada muda.
- Temas importados podem ser removidos em **Mais → Temas**.
- O tema padrao nunca depende de arquivo externo.

## Exemplo pronto

`docs/cell/exemplos/tema-comunidade.json`.
