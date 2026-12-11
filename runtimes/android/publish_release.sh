#!/usr/bin/env bash
# publish_release.sh — publica um APK como Release do GitHub e atualiza
# updates/latest.json, sem nenhum segredo dentro do repositório ou do app.
#
# O token NUNCA é escrito no projeto: ele fica em ~/.mauxsi/token (chmod 600)
# ou na variável de ambiente GITHUB_TOKEN. Use um token fine-grained com apenas
# "Contents: Read and write" neste repositório.
#
# Uso:
#   bash runtimes/android/publish_release.sh <apk> [opções]
#
# Opções:
#   --version 1.2        sobrescreve a versão (padrão: module.toml)
#   --code 3             sobrescreve o versionCode (padrão: module.toml)
#   --notes "texto"      nota curta mostrada no app
#   --branch BRANCH      branch onde o manifesto é gravado
#                        (padrão: cell/import-apk-v0)
#   --repo O/R           repositório (padrão: Malandrox0/mauxSI-agente)
#   --no-manifest        só publica a Release, não mexe no manifesto
#   --force              publica mesmo se o versionCode for menor que o publicado
#   --dry-run            mostra o que faria, sem chamar a API
#   -h, --help           esta ajuda
#
# Variável: MAUXSI_RETRIES (padrão 3) = tentativas quando a rede/DNS falha.
#           MAUXSI_RESOLVE=0 desliga a resolução via python (curl resolve sozinho).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

REPO="${MAUXSI_REPO:-Malandrox0/mauxSI-agente}"
BRANCH="${MAUXSI_BRANCH:-cell/import-apk-v0}"
TOKEN_FILE="${MAUXSI_TOKEN_FILE:-$HOME/.mauxsi/token}"
MANIFEST_PATH="updates/latest.json"
MODULE_TOML="$REPO_ROOT/apps/android/mauxsi/app/module.toml"

APK=""
VERSION=""
CODE=""
NOTES=""
DRY_RUN=0
UPDATE_MANIFEST=1
FORCE=0

die() { printf 'erro: %s\n' "$*" >&2; exit 1; }
info() { printf '• %s\n' "$*"; }
warn() { printf 'aviso: %s\n' "$*" >&2; }

usage() { awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "${BASH_SOURCE[0]}"; }

need() { command -v "$1" >/dev/null 2>&1 || die "falta o comando '$1'"; }

# ---------------------------------------------------------------- argumentos
while [ $# -gt 0 ]; do
  case "$1" in
    --version) VERSION="${2:-}"; shift 2 ;;
    --code)    CODE="${2:-}";    shift 2 ;;
    --notes)   NOTES="${2:-}";   shift 2 ;;
    --branch)  BRANCH="${2:-}";  shift 2 ;;
    --repo)    REPO="${2:-}";    shift 2 ;;
    --no-manifest) UPDATE_MANIFEST=0; shift ;;
    --force)   FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    -*) die "opção desconhecida: $1 (use --help)" ;;
    *) [ -z "$APK" ] || die "informe só um APK"; APK="$1"; shift ;;
  esac
done

[ -n "$APK" ] || { usage; echo; die "informe o caminho do APK"; }
[ -f "$APK" ] || die "APK não encontrado: $APK"
[ -f "$MODULE_TOML" ] || die "module.toml não encontrado em $MODULE_TOML"

need curl
need python3

# ------------------------------------------------------------ versão do APK
toml_value() {
  # pega o último "chave = valor" da seção [android]
  awk -v key="$1" '
    /^\[/ { sec = $0 }
    sec == "[android]" && $0 ~ "^[[:space:]]*" key "[[:space:]]*=" {
      line = $0
    }
    END {
      if (line == "") exit 1
      sub(/^[^=]*=[[:space:]]*/, "", line)
      gsub(/"/, "", line)
      print line
    }
  ' "$MODULE_TOML"
}

if [ -n "$CODE" ] && [ -n "$VERSION" ]; then
  VERSION_SOURCE="argumentos (--code/--version)"
else
  VERSION_SOURCE="$MODULE_TOML"
fi

[ -n "$CODE" ]    || CODE="$(toml_value versionCode || true)"
[ -n "$VERSION" ] || VERSION="$(toml_value versionName || true)"
[ -n "$CODE" ]    || die "não achei versionCode em $MODULE_TOML (use --code)"
[ -n "$VERSION" ] || die "não achei versionName em $MODULE_TOML (use --version)"
[[ "$CODE" =~ ^[0-9]+$ ]] || die "versionCode precisa ser inteiro: $CODE"

info "versão lida de: ${VERSION_SOURCE}"

TAG="v$VERSION"
ASSET="mauxsi-$VERSION.apk"

# ------------------------------------------------------------------ sanidade
SIZE=$(wc -c < "$APK" | tr -d ' ')
[ "$SIZE" -gt 100000 ] || die "arquivo pequeno demais ($SIZE bytes); é mesmo um APK?"
MAGIC=$(python3 - "$APK" <<'PY'
import sys
with open(sys.argv[1], "rb") as f:
    print(f.read(4).hex())
PY
)
[ "${MAGIC:0:4}" = "504b" ] || die "não parece um APK/ZIP (magic $MAGIC)"

SHA="$(python3 - "$APK" <<'PY'
import hashlib, sys
h = hashlib.sha256()
with open(sys.argv[1], "rb") as f:
    for chunk in iter(lambda: f.read(1024 * 1024), b""):
        h.update(chunk)
print(h.hexdigest())
PY
)"

info "repositório: $REPO"
info "branch:      $BRANCH"
info "release:     $TAG  (versionCode $CODE, versionName $VERSION)"
info "APK:         $APK  ($((SIZE / 1024)) KB)"
info "sha256:      $SHA"

if [ "$DRY_RUN" -eq 1 ]; then
  echo
  info "--dry-run: nada foi enviado."
  exit 0
fi

# --------------------------------------------------------------------- token
if [ -n "${GITHUB_TOKEN:-}" ]; then
  TOKEN="$GITHUB_TOKEN"
elif [ -f "$TOKEN_FILE" ]; then
  TOKEN="$(tr -d '\r\n' < "$TOKEN_FILE")"
  PERMS="$(stat -c %a "$TOKEN_FILE" 2>/dev/null || echo 600)"
  case "$PERMS" in
    600|400) ;;
    *) warn "permissões do token são $PERMS; use: chmod 600 $TOKEN_FILE" ;;
  esac
else
  die "sem token: crie $TOKEN_FILE com chmod 600 (veja docs/cell/UPDATES.md)"
fi
[ -n "$TOKEN" ] || die "token vazio"

TMP_BODY="$(mktemp)"
trap 'rm -f "$TMP_BODY"' EXIT

RETRIES="${MAUXSI_RETRIES:-3}"

# O DNS do Termux é instável: o resolvedor do curl (c-ares) falha mesmo quando o
# sistema resolve. Resolvemos uma vez com python e fixamos o IP no curl.
API_HOST_IP=""
UPLOAD_HOST_IP=""
RESOLVE_ARGS=()
if [ "${MAUXSI_RESOLVE:-1}" = "1" ]; then
  API_HOST_IP="$(python3 -c 'import socket; print(socket.gethostbyname("api.github.com"))' 2>/dev/null || true)"
  UPLOAD_HOST_IP="$(python3 -c 'import socket; print(socket.gethostbyname("uploads.github.com"))' 2>/dev/null || true)"
  if [ -n "$API_HOST_IP" ]; then
    RESOLVE_ARGS+=(--resolve "api.github.com:443:$API_HOST_IP")
    info "api.github.com -> $API_HOST_IP (via python)"
  fi
  [ -z "$UPLOAD_HOST_IP" ] || info "uploads.github.com -> $UPLOAD_HOST_IP (via python)"
fi

# Faz a chamada e deixa o corpo em $TMP_BODY. NUNCA use em $(...) sem redirecionar,
# senão o HTTP_CODE se perde no subshell. HTTP 000 (DNS/queda) é repetido.
api() {
  local method="$1" path="$2" data="${3:-}"
  local args=(-sS -X "$method"
              -H "Authorization: Bearer $TOKEN"
              -H "Accept: application/vnd.github+json"
              -H "X-GitHub-Api-Version: 2022-11-28")
  if [ "${#RESOLVE_ARGS[@]}" -gt 0 ]; then
    args+=("${RESOLVE_ARGS[@]}")
  fi
  if [ -n "$data" ]; then
    args+=(-H "Content-Type: application/json" --data-binary "$data")
  fi
  local attempt=1
  while :; do
    HTTP_CODE="$(curl "${args[@]}" -o "$TMP_BODY" -w '%{http_code}' "https://api.github.com$path")" || true
    [ "$HTTP_CODE" = "000" ] || break
    [ "$attempt" -lt "$RETRIES" ] || break
    attempt=$((attempt + 1))
    warn "sem resposta do GitHub (DNS/rede); tentativa $attempt de $RETRIES…"
    sleep 3
  done
}

jget() { python3 -c 'import json,sys; d=json.load(sys.stdin); v=d.get(sys.argv[1], ""); print(v if v is not None else "")' "$1"; }

# -------------------------------------- trava: versão publicada não retrocede
PUBLISHED_CODE=""
api GET "/repos/$REPO/contents/$MANIFEST_PATH?ref=$BRANCH"
if [ "$HTTP_CODE" = "200" ]; then
  PUBLISHED_CODE="$(python3 -c '
import base64, json, sys
d = json.load(sys.stdin)
try:
    print(json.loads(base64.b64decode(d["content"])).get("versionCode", 0))
except Exception:
    print(0)
' < "$TMP_BODY")"
fi
if [ -n "$PUBLISHED_CODE" ] && [ "$PUBLISHED_CODE" != "0" ]; then
  info "manifesto publicado: versionCode $PUBLISHED_CODE"
  if [ "$CODE" -lt "$PUBLISHED_CODE" ] && [ "$FORCE" -ne 1 ]; then
    die "versionCode $CODE é MENOR que o publicado ($PUBLISHED_CODE).
     Provável clone desatualizado: $MODULE_TOML está velho.
     Ajuste a versão ou use --force se for intencional."
  fi
fi

# ------------------------------------------------------------ achar a release
api GET "/repos/$REPO/releases/tags/$TAG"
case "$HTTP_CODE" in
  200)
    RELEASE_ID="$(jget id < "$TMP_BODY")"
    info "release $TAG já existe (id $RELEASE_ID)"
    ;;
  404)
    BODY="$(python3 -c 'import json,sys; print(json.dumps({"tag_name":sys.argv[1],"name":"mauxSI "+sys.argv[2],"body":sys.argv[3],"draft":False,"prerelease":False}))' "$TAG" "$VERSION" "$NOTES")"
    api POST "/repos/$REPO/releases" "$BODY"
    [ "$HTTP_CODE" = "201" ] || die "falha ao criar release (HTTP $HTTP_CODE): $(cat "$TMP_BODY")"
    RELEASE_ID="$(jget id < "$TMP_BODY")"
    info "release $TAG criada (id $RELEASE_ID)"
    ;;
  *)
    [ "$HTTP_CODE" = "000" ] && die "sem conexão com api.github.com (DNS, proxy ou rede)."
    die "falha ao consultar release (HTTP $HTTP_CODE): $(cat "$TMP_BODY")"
    ;;
esac

# ------------------------------------------------------- remover asset antigo
api GET "/repos/$REPO/releases/$RELEASE_ID/assets"
[ "$HTTP_CODE" = "200" ] || die "falha ao listar assets (HTTP $HTTP_CODE): $(cat "$TMP_BODY")"
OLD_ASSET_ID="$(python3 -c '
import json,sys
name = sys.argv[1]
for a in json.load(sys.stdin):
    if a.get("name") == name:
        print(a.get("id"))
        break
' "$ASSET" < "$TMP_BODY")"
if [ -n "$OLD_ASSET_ID" ]; then
  api DELETE "/repos/$REPO/releases/assets/$OLD_ASSET_ID"
  [ "$HTTP_CODE" = "204" ] || die "falha ao remover asset antigo (HTTP $HTTP_CODE)"
  info "asset antigo $ASSET removido"
fi

# --------------------------------------------------------------- subir o APK
info "enviando APK…"
UPLOAD_URL="https://uploads.github.com/repos/$REPO/releases/$RELEASE_ID/assets?name=$ASSET"
UPLOAD_RESOLVE=()
[ -z "$UPLOAD_HOST_IP" ] || UPLOAD_RESOLVE=(--resolve "uploads.github.com:443:$UPLOAD_HOST_IP")
attempt=1
while :; do
  HTTP_CODE="$(curl -sS -X POST \
    -H "Authorization: Bearer $TOKEN" \
    -H "Accept: application/vnd.github+json" \
    -H "Content-Type: application/vnd.android.package-archive" \
    "${UPLOAD_RESOLVE[@]}" \
    --data-binary "@$APK" \
    -o "$TMP_BODY" -w '%{http_code}' "$UPLOAD_URL")" || true
  [ "$HTTP_CODE" = "000" ] || break
  [ "$attempt" -lt "$RETRIES" ] || break
  attempt=$((attempt + 1))
  warn "upload sem resposta (DNS/rede); tentativa $attempt de $RETRIES…"
  sleep 3
done
[ "$HTTP_CODE" = "201" ] || die "falha no upload (HTTP $HTTP_CODE): $(cat "$TMP_BODY")"
ASSET_URL="$(jget browser_download_url < "$TMP_BODY")"
[ -n "$ASSET_URL" ] || die "upload sem browser_download_url"
info "asset publicado: $ASSET_URL"

# ------------------------------------------------------------- atualizar manifesto
if [ "$UPDATE_MANIFEST" -eq 0 ]; then
  info "--no-manifest: manifesto não foi alterado."
  exit 0
fi

MANIFEST_FILE="$REPO_ROOT/$MANIFEST_PATH"
[ -d "$(dirname "$MANIFEST_FILE")" ] || die "pasta do manifesto não existe: $(dirname "$MANIFEST_FILE")"

python3 - "$VERSION" "$CODE" "$NOTES" "$ASSET_URL" "$SHA" "$REPO" "$MANIFEST_FILE" <<'PY'
import json, sys
version, code, notes, apk_url, sha, repo, path = sys.argv[1:8]
data = {
    "versionCode": int(code),
    "versionName": version,
    "notes": notes,
    "apk_url": apk_url,
    "apk_sha256": sha,
    "page_url": "https://github.com/%s/releases" % repo,
}
with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
    f.write("\n")
PY
info "manifesto local atualizado: $MANIFEST_PATH"

manifest_body() {
  # manifest_body <sha-atual|"">
  python3 - "$MANIFEST_FILE" "$1" "$BRANCH" "$VERSION" <<'PY'
import base64, json, sys
path, sha, branch, version = sys.argv[1:5]
with open(path, "rb") as f:
    content = base64.b64encode(f.read()).decode()
payload = {
    "message": "Cell: publica a versao %s (manifesto de atualizacao)" % version,
    "content": content,
    "branch": branch,
}
if sha:
    payload["sha"] = sha
print(json.dumps(payload))
PY
}

api GET "/repos/$REPO/contents/$MANIFEST_PATH?ref=$BRANCH"
CURRENT_SHA=""
case "$HTTP_CODE" in
  200) CURRENT_SHA="$(jget sha < "$TMP_BODY")" ;;
  404) CURRENT_SHA="" ;;
  *) die "falha ao ler o manifesto no GitHub (HTTP $HTTP_CODE): $(cat "$TMP_BODY")" ;;
esac

api PUT "/repos/$REPO/contents/$MANIFEST_PATH" "$(manifest_body "$CURRENT_SHA")"
if [ "$HTTP_CODE" = "409" ]; then
  warn "manifesto mudou no GitHub durante a publicação; tentando de novo…"
  api GET "/repos/$REPO/contents/$MANIFEST_PATH?ref=$BRANCH"
  CURRENT_SHA="$(jget sha < "$TMP_BODY")"
  api PUT "/repos/$REPO/contents/$MANIFEST_PATH" "$(manifest_body "$CURRENT_SHA")"
fi
case "$HTTP_CODE" in
  200|201) ;;
  *) die "falha ao atualizar o manifesto (HTTP $HTTP_CODE): $(cat "$TMP_BODY")" ;;
esac

cat <<EOF

pronto.

  release:  https://github.com/$REPO/releases/tag/$TAG
  APK:      $ASSET_URL
  manifesto: https://raw.githubusercontent.com/$REPO/refs/heads/$BRANCH/$MANIFEST_PATH

O app da versão $VERSION agora vê "atualizado". Aparelhos com versionCode menor
que $CODE recebem o aviso e o botão "Baixar e instalar".

Se o manifesto cru ainda mostrar a versão antiga, espere 1–2 minutos (cache do
raw.githubusercontent.com) e toque em "Verificar atualização" de novo.
EOF
