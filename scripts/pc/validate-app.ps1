# Valida o app desktop ja compilado: sidecar, ponte, token, diretorios e limpeza.
#
# Uso:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\validate-app.ps1
#   ... -ExePath "C:\...\mauxSI.exe" -KeepRunning
#
# Sai com 0 se tudo passar; 1 caso contrario.
[CmdletBinding()]
param(
    [string]$ExePath,
    [string]$AppDataDir,
    [switch]$KeepRunning,
    [int]$StartTimeoutSec = 40
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$falhas = New-Object System.Collections.Generic.List[string]

function Check {
    param([bool]$Condition, [string]$Message)
    if ($Condition) {
        Write-Host "[OK] $Message" -ForegroundColor Green
        return
    }
    Write-Host "[FALHA] $Message" -ForegroundColor Red
    $falhas.Add($Message)
}

function Find-Exe {
    if ($ExePath) {
        return (Resolve-Path $ExePath).Path
    }
    $candidatos = @(
        (Join-Path $repo 'apps\desktop\ui\src-tauri\target\release\mauxSI.exe'),
        (Join-Path $env:LOCALAPPDATA 'mauxSI\mauxSI.exe'),
        (Join-Path $env:ProgramFiles 'mauxSI\mauxSI.exe'),
        (Join-Path ${env:ProgramFiles(x86)} 'mauxSI\mauxSI.exe')
    )
    foreach ($c in $candidatos) {
        if (Test-Path $c) { return $c }
    }
    throw 'mauxSI.exe nao encontrado; informe -ExePath.'
}

function Get-SidecarProcesses {
    return @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*apps.desktop.sidecar*' })
}

$exe = Find-Exe
Write-Host "App: $exe"
if (-not $AppDataDir) {
    $AppDataDir = Join-Path $env:LOCALAPPDATA 'com.mauxsi.desktop'
}

$existente = @(Get-SidecarProcesses)
if ($existente.Count -gt 0) {
    throw "Ja existe sidecar rodando (pid $($existente[0].ProcessId)); feche o app antes."
}

$runtime = Join-Path $AppDataDir 'runtime'
$workspace = Join-Path $AppDataDir 'workspace'
$audit = Join-Path $AppDataDir 'audit'
$sessions = Join-Path $AppDataDir 'sessions'

$proc = Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe) -PassThru
Write-Host "Processo: pid $($proc.Id); aguardando handshake..."

$handshake = $null
$deadline = (Get-Date).AddSeconds($StartTimeoutSec)
while ((Get-Date) -lt $deadline) {
    $handshake = Get-ChildItem $runtime -Filter 'handshake-*.json' -File -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($handshake) { break }
    if ($proc.HasExited) { throw "O app encerrou antes do handshake (exit $($proc.ExitCode))." }
    Start-Sleep -Milliseconds 300
}
if (-not $handshake) {
    throw "Handshake nao apareceu em $runtime (timeout ${StartTimeoutSec}s)."
}

$dados = Get-Content $handshake.FullName -Raw | ConvertFrom-Json
Check ([bool]$dados.url) "handshake contem url ($($dados.url))"
Check ([bool]$dados.pid) "handshake contem pid ($($dados.pid))"
Check ($dados.service -eq 'mauxsi-desktop-sidecar') 'handshake tem service correto'
$hashToken = $dados.token_file
Check ([bool]$hashToken -and (Test-Path $hashToken)) "arquivo de token existe ($hashToken)"
$token = (Get-Content $hashToken -Raw).Trim()
Check ($token.Length -ge 16) 'token tem tamanho minimo'

# O pid do handshake e a fonte de verdade: o Windows pode demorar a expor o
# CommandLine para queries WMI, o que ja gerou falso negativo aqui.
$sidecarPid = [int]$dados.pid
$sidecarProc = Get-Process -Id $sidecarPid -ErrorAction SilentlyContinue
Check ([bool]$sidecarProc) "processo Python do sidecar ativo (pid $sidecarPid)"
$sidecarCim = Get-CimInstance Win32_Process -Filter "ProcessId = $sidecarPid" -ErrorAction SilentlyContinue
Check ([bool]($sidecarCim -and $sidecarCim.CommandLine -like '*apps.desktop.sidecar*')) 'processo do pid corresponde ao sidecar'

Check (Test-Path $workspace) "workspace criado ($workspace)"
Check (Test-Path $audit) "auditoria criada ($audit)"
Check (Test-Path $sessions) "sessoes criadas ($sessions)"

$headers = @{ Authorization = "Bearer $token" }
$health = Invoke-RestMethod -Uri "$($dados.url)/health" -TimeoutSec 10
Check ($health.ok -eq $true) '/health responde ok'
$info = Invoke-RestMethod -Uri "$($dados.url)/info" -Headers $headers -TimeoutSec 10
Check ($info.ok -eq $true) '/info autenticado responde ok'
Check ([bool]$info.workspace) "/info informa workspace ($($info.workspace))"
$tools = Invoke-RestMethod -Uri "$($dados.url)/tools" -Headers $headers -TimeoutSec 10
$nomes = @($tools.tools | ForEach-Object { $_.name })
Check ($nomes -contains 'read_file') '/tools lista read_file'
Check ($nomes -contains 'list_dir') '/tools lista list_dir'

if ($KeepRunning) {
    Write-Host ''
    Write-Host 'App mantido aberto (-KeepRunning).' -ForegroundColor Yellow
    if ($falhas.Count -gt 0) { exit 1 }
    exit 0
}

Write-Host 'Fechando a janela...'
$fechou = $proc.CloseMainWindow()
if (-not $fechou) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
}
if (-not $proc.WaitForExit(15000)) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    $proc.WaitForExit(5000) | Out-Null
}
Check ($proc.HasExited) 'processo principal encerrou'

$deadline = (Get-Date).AddSeconds(10)
do {
    Start-Sleep -Milliseconds 250
    $restante = Get-Process -Id $sidecarPid -ErrorAction SilentlyContinue
} while ($restante -and (Get-Date) -lt $deadline)
Check (-not $restante) 'sidecar Python encerrou junto com o app'

Check (-not (Test-Path $hashToken)) 'token removido ao encerrar'
Check (-not (Test-Path $handshake.FullName)) 'handshake removido ao encerrar'

Write-Host ''
if ($falhas.Count -gt 0) {
    Write-Host "VALIDACAO FALHOU: $($falhas.Count) item(ns)." -ForegroundColor Red
    exit 1
}
Write-Host 'VALIDACAO OK: sidecar, ponte, token e limpeza.' -ForegroundColor Green
exit 0
