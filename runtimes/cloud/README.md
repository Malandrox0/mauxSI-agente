# mauxSI MCP na nuvem

Adaptacao do servidor MCP local para rodar online na Manufact, sem expor
o servidor do celular/PC.

## O que mudou em relacao ao servidor local

| Local (`127.0.0.1:8766`) | Nuvem (Manufact) |
| --- | --- |
| Escuta so no proprio aparelho | Escuta em `0.0.0.0:$PORT` (padrao 3000) — a protecao fica no gateway da Manufact + token |
| Token gerado e salvo em arquivo se nao houver | Token **obrigatorio** em `MAUXSI_MCP_TOKEN` (min. 32 caracteres); sem ele o processo nem sobe |
| 14 ferramentas, incluindo `run_command`, `apk_sign`, `delete` | So leitura por padrao: `list_dir`, `read_file`, `search_text` |
| Escrita/execucao com aprovacao no app | Escrita so com `MAUXSI_CLOUD_ALLOW_WRITES=1`, e cada escrita pede `approve: true`. `run_command`, `apk_sign`, `delete`, `copy` e `move` **nao existem** aqui |
| Acesso a pasta do projeto no aparelho | Tudo dentro de `MAUXSI_CLOUD_ROOT` (padrao `/data/workspace`); fuga por `..` ou link simbolico e recusada |

## Deploy na Manufact

- Repositorio: `Malandrox0/mauxSI-agente`
- Branch: `cell/import-apk-v0` (o PR #13 foi fundido e trazido por cherry-pick)
- `dockerfilePath`: `runtimes/cloud/Dockerfile`
- `startCommand`: `python3 runtimes/cloud/mcp_server_cloud.py`
- `port`: `3000`
- Variavel secreta: `MAUXSI_MCP_TOKEN` — token forte, nunca no codigo nem no chat

Depois de subir, no gateway da Manufact:

- Ativar IP allowlist (so os IPs que voce usa)
- Ativar rate limiting (ex.: 60 requisicoes/min por chamador)
- Criar alerta de erro e de uso anormal

## Teste

```sh
curl https://<url-da-manufact>/health
# {"status":"ok","name":"mauxsi-mcp-cloud",...}

curl https://<url-da-manufact>/mcp \
  -H "Authorization: Bearer <token>"
```

Sem token, `/mcp` responde 401. `/health` nao pede token e nao expoe nada
sensivel.

## Teste local (antes de subir)

```sh
PORT=3000 MAUXSI_MCP_TOKEN=$(python3 -c "import secrets; print(secrets.token_hex(32))") \
  MAUXSI_CLOUD_ROOT=/tmp/mauxsi-cloud-test \
  python3 runtimes/cloud/mcp_server_cloud.py
```

Nao rode com `MAUXSI_CLOUD_ALLOW_WRITES=1` fora de um teste controlado.

## Testes automatizados

```sh
python tests/cell/test_mcp_cloud.py
# ou a suite inteira
python -m pytest tests/cell tests -q
```

Os testes sobem o servidor em 127.0.0.1 (porta efemera) e conferem token
ausente/curto, 401 sem token, as 3 ferramentas de leitura, escrita
desligada por padrao, recusa de fuga da raiz e escrita com `approve`.
