# TEMAS DO mauxSI CELL (app 1.5)

Um tema e um **JSON de dados**, nunca codigo. O app valida, mostra uma previa e
so entao aplica. Tema invalido e recusado.

## Onde ficam

- Embutidos: **Aurora** (padrao), **Noite azul**, **Papel suave**, **Alto contraste**.
- Importados: `files/themes/` na area privada do app (o usuario nao precisa
  acessar).
- Para importar: **Mais → Temas → Importar JSON** (seletor de arquivos) ou
  **Colar tema**.
- A pasta `Download/mauxsi/themes` e a convencao para a comunidade compartilhar
  arquivos; o app importa pelo seletor do Android (sem pedir acesso amplo ao
  armazenamento).

## Formato

```json
{
  "name": "Aurora",
  "background": "#070B14",
  "surface": "#111827",
  "text": "#E8ECF8",
  "muted": "#9AA6C4",
  "colorA": "#6C5CE7",
  "colorB": "#00E5C0",
  "danger": "#FF5C7A",
  "warning": "#FFB020",
  "corner": 20,
  "gradient": 0.9,
  "speed": 1.0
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
