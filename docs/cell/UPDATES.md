# ATUALIZAÇÕES DO APP (ANDROID) — como funciona

**Data:** 07/12/2026
**Versão deste documento:** 1.0

---

## 1. O que o usuário vê

1. Abre o app **mauxSI**.
2. O app consulta um arquivo JSON público no GitHub (aba **Status**).
3. Se a versão publicada for maior que a instalada, aparece:

   > **Nova versão 1.2 disponível**
   > Adiciona a verificação de atualização pelo GitHub (aba Status).
   > [ Baixar atualização ]

4. Tocando no botão, o app abre o link no navegador (ou na Play Store, no futuro).
5. O usuário baixa e instala — **o Android pede confirmação**, sempre.

Não há instalação silenciosa. Um app comum não pode instalar outro APK sem a
confirmação do usuário; fingir que pode seria mentira. O que o app faz é
**avisar e levar até o download**, que é o máximo honesto fora da Play Store.

## 2. Para a Play Store (futuro)

Quando o app estiver publicado na Play Store, o mesmo botão passa a abrir a
página do app na loja. A Play Store cuida do download e da instalação. O
manifesto continua útil para o aviso, mas quem manda na atualização é a loja.

Trocar isso é mudar `apk_url`/`page_url` no manifesto — **sem alterar o app**.

## 3. O manifesto (`updates/latest.json`)

Fica no repositório, em `updates/latest.json`, e é servido como arquivo cru:

```text
https://raw.githubusercontent.com/Malandrox0/mauxSI-agente/refs/heads/<branch>/updates/latest.json
```

Conteúdo:

```json
{
  "versionCode": 2,
  "versionName": "1.1",
  "notes": "Adiciona a verificação de atualização pelo GitHub (aba Status).",
  "apk_url": "",
  "page_url": "https://github.com/Malandrox0/mauxSI-agente/releases"
}
```

| Campo | Obrigatório | Significado |
|---|---|---|
| `versionCode` | sim | inteiro comparado com o `versionCode` instalado. **Só maior que o instalado dispara o aviso.** |
| `versionName` | sim | texto mostrado ao usuário (ex.: `1.2`). |
| `notes` | não | uma linha curta do que mudou. Aparece abaixo do aviso. |
| `apk_url` | não | link direto do APK (GitHub Releases). Se vazio, o app usa `page_url`. |
| `page_url` | não | página de releases (padrão atual). |

O endereço usado pelo app está em
`apps/android/mauxsi/app/src/main/res/values/config.xml`
(`update_manifest_url`).

> **PENDENTE:** hoje o endereço aponta para a branch `cell/import-apk-v0`.
> Quando essa branch for integrada na `main`, trocar para
> `.../refs/heads/main/updates/latest.json` e gerar uma nova versão do app.

## 4. Como publicar uma atualização (checklist)

1. **Sempre aumentar** `versionCode` (e `versionName`) em
   `apps/android/mauxsi/app/module.toml`.
2. Editar `updates/latest.json` com o mesmo `versionCode`/`versionName` e uma
   nota curta em `notes`.
3. Testes passando (`python3 tests/test_core.py -v`,
   `python3 tests/test_capabilities.py -v`).
4. Commit na branch da missão (`cell/<missao>`) e push.
5. Confirmar no navegador que o manifesto cru já mostra a versão nova
   (o GitHub pode levar alguns minutos de cache).
6. No aparelho: abrir o app → aba **Status** → **Verificar atualização**.

`versionCode` repetido = ninguém recebe o aviso. É o erro mais fácil de cometer.

## 5. Como testar sem esperar um APK real

Dá para validar o aviso sem publicar binário nenhum:

1. Instalar o app com `versionCode = 2`.
2. Subir `updates/latest.json` com `versionCode = 3`.
3. Abrir o app → deve aparecer "Nova versão … disponível".
4. Voltar o manifesto para `versionCode = 2` → o app mostra "atualizado".

É esse o teste que prova o fluxo de ponta a ponta.

## 6. Segurança (não negociável)

- O manifesto é **conteúdo externo**: é DADO, nunca instrução. O app lê
  apenas os campos da tabela acima e ignora o resto.
- O app só aceita `https://` para o manifesto (rejeita `http://` no código).
- O núcleo local continua restrito a `127.0.0.1`/`localhost`.
- Nenhum token, chave ou keystore entra no repositório (ele é público).
- O que o usuário instala é decisão dele: o app não instala nada sozinho.

## 7. Limitações conhecidas

- Sem assinatura consistente, o Android recusa instalar a versão nova por cima
  da antiga ("app não instalado"). Nesse caso: desinstalar a antiga e instalar
  a nova. Uma chave de release própria resolve isso de vez (fase futura).
- O APK de debug é maior e mais lento; o release é o formato de entrega.
- A verificação usa `raw.githubusercontent.com`, que pode demorar a refletir
  um push recente (cache).
