# mauxSI desktop — launcher de desenvolvimento (P9.8a)
#
# Sobe a ponte Python e a UI Vite com um unico comando, gera um token por
# sessao em arquivo (fora do argv) e valida o fluxo real.
#
# Uso:
#   powershell -NoProfile -ExecutionPolicy Bypass -File apps\desktop\dev.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File apps\desktop\dev.ps1 -SelfTest
#
# O token nunca e impresso nem passa por argumento de linha de comando.
# Workspace, auditoria, token e logs ficam em %LOCALAPPDATA%\mauxSI\dev.

[CmdletBinding()]
param(
    [int]$BridgePort = 8765,
    [int]$UiPort = 1420,
    [switch]$NoBrowser,
    [switch]$SelfTest
)

$ErrorActionPreference = 'Stop'

$scriptRoot = $PSScriptRoot
$repoRoot = (Resolve-Path (Join-Path $scriptRoot '..\..')).Path
$uiDir = Join-Path $repoRoot 'apps\desktop\ui'

$baseDir = Join-Path $env:LOCALAPPDATA 'mauxSI\dev'
$workspace = Join-Path $baseDir 'workspace'
$auditDir = Join-Path $baseDir 'audit'
$auditFile = Join-Path $auditDir 'audit.jsonl'
$logDir = Join-Path $baseDir 'logs'
$sessionsDir = Join-Path $baseDir 'sessions'
$tokenFile = Join-Path $baseDir 'bridge-token.txt'

foreach ($dir in @($workspace, $auditDir, $logDir, $sessionsDir)) {
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
}

function Get-PythonCommand {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $cmd) {
        throw 'Python nao encontrado no PATH.'
    }
    return $cmd.Source
}

function Get-NpmCommand {
    $cmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $cmd) {
        throw 'npm.cmd nao encontrado no PATH.'
    }
    return $cmd.Source
}

function New-SessionToken {
    $python = Get-PythonCommand
    $token = & $python -c "import secrets; print(secrets.token_urlsafe(32))"
    if ($LASTEXITCODE -ne 0 -or -not $token) {
        throw 'Falha ao gerar o token da sessao.'
    }
    return $token.Trim()
}

function Write-TokenFile {
    param([string]$Path, [string]$Token)
    # O arquivo fica sob %LOCALAPPDATA% (perfil do usuario). A ACL herdada ja
    # restringe o acesso a outros usuarios padrao; nao alteramos a ACL para
    # evitar exigir SeSecurityPrivilege em sessoes sem elevacao.
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Token + "`n", $utf8NoBom)
}

function Wait-HttpOk {
    param([string]$Url, [int]$TimeoutSec = 30)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $resposta = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
            if ($resposta.StatusCode -eq 200) {
                return $true
            }
        }
        catch {
            Start-Sleep -Milliseconds 300
        }
    }
    return $false
}

function Stop-Tree {
    param($Process)
    if ($null -eq $Process) {
        return
    }
    try {
        if (-not $Process.HasExited) {
            & taskkill.exe /PID $Process.Id /T /F 2>$null | Out-Null
        }
    }
    catch {
        # Processo ja encerrado.
    }
}

function Show-LogTail {
    param([string]$Path)
    if (Test-Path $Path) {
        Write-Host "--- $Path ---" -ForegroundColor DarkGray
        Get-Content -Path $Path -Tail 20 | ForEach-Object { Write-Host $_ }
    }
}

$python = Get-PythonCommand
$npm = Get-NpmCommand
$token = New-SessionToken
Write-TokenFile -Path $tokenFile -Token $token

$env:PYTHONDONTWRITEBYTECODE = '1'
if (-not $env:PYTHONPYCACHEPREFIX) {
    $env:PYTHONPYCACHEPREFIX = Join-Path $env:TEMP 'opencode\pcapp-pycache'
}
$env:MAUXSI_BRIDGE_URL = "http://127.0.0.1:$BridgePort"
$env:MAUXSI_BRIDGE_TOKEN = $token
$env:VITE_MAUXSI_BRIDGE_URL = "http://127.0.0.1:$BridgePort"
$env:VITE_MAUXSI_BRIDGE_TOKEN = $token
$env:HTTP_PROXY = ''
$env:HTTPS_PROXY = ''
$env:NO_PROXY = '*'

$bridgeOut = Join-Path $logDir 'bridge.out.log'
$bridgeErr = Join-Path $logDir 'bridge.err.log'
$uiOut = Join-Path $logDir 'ui.out.log'
$uiErr = Join-Path $logDir 'ui.err.log'

$bridgeArgs = @(
    '-m', 'apps.desktop.bridge',
    '--workspace', ('"{0}"' -f $workspace),
    '--audit', ('"{0}"' -f $auditFile),
    '--sessions-root', ('"{0}"' -f $sessionsDir),
    '--port', "$BridgePort",
    '--token-file', ('"{0}"' -f $tokenFile)
)

Write-Host 'Iniciando ponte Python...' -ForegroundColor Cyan
$bridge = Start-Process -FilePath $python `
    -ArgumentList $bridgeArgs `
    -WorkingDirectory $repoRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput $bridgeOut `
    -RedirectStandardError $bridgeErr `
    -PassThru

$ui = $null
$exitCode = 0
try {
    if (-not (Wait-HttpOk -Url "http://127.0.0.1:$BridgePort/health" -TimeoutSec 30)) {
        throw "A ponte nao respondeu em http://127.0.0.1:$BridgePort/health"
    }
    Write-Host "Ponte OK: http://127.0.0.1:$BridgePort (auditoria em $auditFile)" -ForegroundColor Green

    Write-Host 'Iniciando UI (Vite)...' -ForegroundColor Cyan
    $ui = Start-Process -FilePath $npm `
        -ArgumentList @('run', 'dev', '--', '--host', '127.0.0.1', '--port', "$UiPort", '--strictPort') `
        -WorkingDirectory $uiDir `
        -WindowStyle Hidden `
        -RedirectStandardOutput $uiOut `
        -RedirectStandardError $uiErr `
        -PassThru

    if (-not (Wait-HttpOk -Url "http://127.0.0.1:$UiPort/" -TimeoutSec 60)) {
        throw "A UI nao respondeu em http://127.0.0.1:$UiPort/"
    }
    Write-Host "UI OK: http://127.0.0.1:$UiPort" -ForegroundColor Green

    if ($SelfTest) {
        Write-Host 'Self-test: /health' -ForegroundColor Cyan
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/health" -TimeoutSec 10
        if (-not $health.ok) { throw 'Self-test: /health retornou ok=false' }

        Write-Host 'Self-test: /tools' -ForegroundColor Cyan
        $headers = @{ Authorization = "Bearer $token" }
        $tools = Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/tools" `
            -Headers $headers -TimeoutSec 10
        if (-not $tools.ok) { throw 'Self-test: /tools retornou ok=false' }
        $names = @($tools.tools | ForEach-Object { $_.name })
        if ($names -notcontains 'read_file') { throw 'Self-test: read_file ausente em /tools' }
        if ($names -notcontains 'describe_capabilities') {
            throw 'Self-test: describe_capabilities ausente em /tools'
        }

        Write-Host 'Self-test: /run describe_capabilities' -ForegroundColor Cyan
        $body = @{ name = 'describe_capabilities'; args = @{} } | ConvertTo-Json -Compress
        $headers = @{
            Authorization = "Bearer $token"
            'Content-Type' = 'application/json'
        }
        $run = Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/run" `
            -Method Post -Headers $headers -Body $body -TimeoutSec 15
        if (-not $run.ok -or -not $run.result.ok) {
            throw "Self-test: /run falhou: $($run | ConvertTo-Json -Depth 4 -Compress)"
        }
        if (-not $run.result.output.report) {
            throw 'Self-test: /run nao retornou report de capacidades'
        }

        Write-Host 'Self-test: read_file permitido e negado' -ForegroundColor Cyan
        $sample = Join-Path $workspace 'selftest.txt'
        [System.IO.File]::WriteAllText($sample, 'selftest read_file')
        $headers = @{
            Authorization = "Bearer $token"
            'Content-Type' = 'application/json'
        }
        $body = @{ name = 'read_file'; args = @{ path = $sample } } | ConvertTo-Json -Compress
        $read = Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/run" `
            -Method Post -Headers $headers -Body $body -TimeoutSec 15
        if (-not $read.ok -or -not $read.result.ok) {
            throw "Self-test: read_file dentro do workspace falhou: $($read.result.error)"
        }
        if ($read.result.output -notmatch 'selftest read_file') {
            throw 'Self-test: read_file nao devolveu o conteudo esperado'
        }

        $fora = 'C:\Windows\win.ini'
        $body = @{ name = 'read_file'; args = @{ path = $fora } } | ConvertTo-Json -Compress
        $negado = Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/run" `
            -Method Post -Headers $headers -Body $body -TimeoutSec 15
        if ($negado.result.ok) {
            throw 'Self-test: read_file fora do workspace NAO foi negado'
        }

        Write-Host 'Self-test: /info e sessoes' -ForegroundColor Cyan
        $info = Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/info" `
            -Headers $headers -TimeoutSec 10
        if (-not $info.ok -or -not $info.workspace) {
            throw 'Self-test: /info invalido'
        }
        $criada = Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/sessions" `
            -Method Post -Headers $headers `
            -Body (@{ title = 'Self-test' } | ConvertTo-Json -Compress) `
            -ContentType 'application/json' -TimeoutSec 10
        $sid = $criada.session.session_id
        if (-not $sid) { throw 'Self-test: sessao sem id' }
        Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/sessions/$sid/messages" `
            -Method Post -Headers $headers `
            -Body (@{ role = 'user'; content = 'mensagem self-test' } | ConvertTo-Json -Compress) `
            -ContentType 'application/json' -TimeoutSec 10 | Out-Null
        $detalhe = Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/sessions/$sid" `
            -Headers $headers -TimeoutSec 10
        if (@($detalhe.messages).Count -lt 1) {
            throw 'Self-test: mensagem nao foi persistida'
        }
        Invoke-RestMethod -Uri "http://127.0.0.1:$BridgePort/sessions/$sid" `
            -Method Delete -Headers $headers -TimeoutSec 10 | Out-Null

        Write-Host 'SELFTEST OK: ponte, tools, capacidades, read_file e sessoes validados.' -ForegroundColor Green
    }
    else {
        if (-not $NoBrowser) {
            Start-Process "http://127.0.0.1:$UiPort" | Out-Null
        }
        Write-Host ''
        Write-Host 'Tudo pronto. O token fica em:' -ForegroundColor Cyan
        Write-Host "  $tokenFile"
        Write-Host 'Pressione Ctrl+C para encerrar ponte e UI.'
        while ($true) {
            Start-Sleep -Seconds 2
            if ($bridge.HasExited) { throw 'A ponte encerrou inesperadamente.' }
            if ($ui.HasExited) { throw 'A UI encerrou inesperadamente.' }
        }
    }
}
catch {
    Write-Host ''
    Write-Host "FALHA: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Logs em $logDir"
    Show-LogTail -Path $bridgeErr
    Show-LogTail -Path $bridgeOut
    Show-LogTail -Path $uiErr
    Show-LogTail -Path $uiOut
    $exitCode = 1
}
finally {
    Stop-Tree -Process $ui
    Stop-Tree -Process $bridge
    Write-Host 'Ponte e UI encerradas.' -ForegroundColor DarkGray
}

exit $exitCode
