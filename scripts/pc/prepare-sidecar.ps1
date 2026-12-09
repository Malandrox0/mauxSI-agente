# Prepara o runtime Python embutido e o codigo do sidecar para o app Tauri.
#
# O sidecar usa somente a biblioteca padrao do Python, entao o pacote
# "embeddable" oficial do python.org e suficiente: nao precisa de pip, venv nem
# PyInstaller. O resultado vai para src-tauri/resources/sidecar (gitignored).
#
# Uso:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\prepare-sidecar.ps1
#   ... -Force    # baixa/extrai de novo mesmo se ja existir
[CmdletBinding()]
param(
    [string]$PythonVersion = '3.14.7',
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$resources = Join-Path $repo 'apps\desktop\ui\src-tauri\resources\sidecar'
$pythonExe = Join-Path $resources 'python.exe'

function Write-Step([string]$Message) {
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Test-PythonPronto {
    if (-not (Test-Path $pythonExe)) {
        return $false
    }
    try {
        $versao = (& $pythonExe -c "import sys; print('.'.join(map(str, sys.version_info[:3])))" 2>$null)
        return ($versao.Trim() -eq $PythonVersion)
    }
    catch {
        return $false
    }
}

if ($Force -or -not (Test-PythonPronto)) {
    Write-Step "Baixando Python $PythonVersion (embeddable amd64)"
    $zip = Join-Path $env:TEMP "mauxsi-python-$PythonVersion-embed-amd64.zip"
    $url = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
    $env:HTTP_PROXY = ''
    $env:HTTPS_PROXY = ''
    $env:NO_PROXY = '*'
    Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing

    if (Test-Path $resources) {
        Get-ChildItem -Path $resources -Force | Remove-Item -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $resources | Out-Null
    Expand-Archive -Path $zip -DestinationPath $resources -Force
    Remove-Item -Path $zip -Force
}
else {
    Write-Step "Python $PythonVersion ja preparado"
}

# O ._pth do pacote embeddable desliga PYTHONPATH; declaramos o diretorio app.
$pth = Get-ChildItem -Path $resources -Filter 'python*._pth' -File | Select-Object -First 1
if (-not $pth) {
    throw "Arquivo python*._pth nao encontrado em $resources"
}
$zipName = ($pth.Name -replace '\._pth$', '.zip')
$pthLines = @($zipName, '.', 'app')
Set-Content -Path $pth.FullName -Value $pthLines -Encoding ascii
Write-Step "Ajustado $($pth.Name) para incluir app/"

Write-Step 'Copiando codigo do sidecar'
$app = Join-Path $resources 'app'
if (Test-Path $app) {
    Remove-Item -Path $app -Recurse -Force
}
New-Item -ItemType Directory -Force -Path (Join-Path $app 'apps\desktop') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $app 'packages') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $app 'runtimes') | Out-Null

Copy-Item -Path (Join-Path $repo 'apps\__init__.py') -Destination (Join-Path $app 'apps\__init__.py') -Force
Copy-Item -Path (Join-Path $repo 'apps\desktop\*.py') -Destination (Join-Path $app 'apps\desktop') -Force
Copy-Item -Path (Join-Path $repo 'apps\desktop\handshake.schema.json') `
    -Destination (Join-Path $app 'apps\desktop\handshake.schema.json') -Force

foreach ($pacote in @('contracts', 'security', 'tools', 'agent_core')) {
    $origem = Join-Path $repo "packages\$pacote"
    if (-not (Test-Path $origem)) {
        throw "Pacote ausente: $origem"
    }
    Copy-Item -Path $origem -Destination (Join-Path $app 'packages') -Recurse -Force
}

$runtimeOrigem = Join-Path $repo 'runtimes\desktop'
if (-not (Test-Path $runtimeOrigem)) {
    throw "Runtime ausente: $runtimeOrigem"
}
Copy-Item -Path $runtimeOrigem -Destination (Join-Path $app 'runtimes') -Recurse -Force

# Remove caches que tenham vazado na copia.
Get-ChildItem -Path $app -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force
Get-ChildItem -Path $app -Recurse -Filter '*.pyc' -ErrorAction SilentlyContinue |
    Remove-Item -Force

Write-Step 'Validando imports no runtime embutido'
Push-Location $resources
try {
    & $pythonExe -c "import sys; print('python', sys.version.split()[0]); import apps.desktop.sidecar, contracts, security, tools, agent_core, runtimes.desktop; print('IMPORTS OK')"
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao importar o sidecar no Python embutido (exit $LASTEXITCODE)"
    }
}
finally {
    Pop-Location
}

Write-Step 'Smoke test do sidecar embutido'
$teste = Join-Path $env:TEMP ("mauxsi-sidecar-smoke-" + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path (Join-Path $teste 'workspace') | Out-Null
try {
    Push-Location $resources
    try {
        $saida = & $pythonExe -m apps.desktop.sidecar `
            --workspace (Join-Path $teste 'workspace') `
            --audit (Join-Path $teste 'audit\audit.jsonl') `
            --sessions-root (Join-Path $teste 'sessions') `
            --token-file (Join-Path $teste 'token.txt') `
            --handshake-file (Join-Path $teste 'handshake.json') `
            --print-handshake --stop-after 1 2>&1
        $codigo = $LASTEXITCODE
        $saida | ForEach-Object { Write-Host $_ }
        if ($codigo -ne 0) {
            throw "Sidecar embutido falhou (exit $codigo)"
        }
        $linha = @($saida | Where-Object { $_ -match 'mauxsi-desktop-sidecar' })
        if ($linha.Count -lt 1) {
            throw 'Handshake nao foi emitido pelo sidecar embutido'
        }
    }
    finally {
        Pop-Location
    }
}
finally {
    if (Test-Path $teste) {
        Remove-Item -Path $teste -Recurse -Force
    }
}

$versaoArquivo = Join-Path $resources 'VERSION.txt'
Set-Content -Path $versaoArquivo -Value @(
    "python=$PythonVersion",
    "prepared_at=$((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))"
) -Encoding utf8

Write-Host ''
Write-Host "SIDECAR PRONTO: $resources" -ForegroundColor Green
