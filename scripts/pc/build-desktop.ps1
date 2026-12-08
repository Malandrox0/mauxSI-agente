# Build de release do mauxSI desktop (P13.1).
#
# Requer Rust/MSVC (instalados com admin). Sem a toolchain, o script falha com
# mensagem clara em vez de tentar um build parcial.
[CmdletBinding()]
param(
    [switch]$SkipInstall,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ui = Join-Path $repo "apps\desktop\ui"

function Require-Command($nome, $mensagem) {
    $cmd = Get-Command $nome -ErrorAction SilentlyContinue
    if (-not $cmd) {
        throw $mensagem
    }
    return $cmd.Source
}

$python = Require-Command "python" "Python nao encontrado no PATH."
$npm = Require-Command "npm.cmd" "npm.cmd nao encontrado no PATH."
$rustc = Require-Command "rustc" "rustc ausente. Rode COM-PC-01 (instalar Rust + MSVC)."
$cargo = Require-Command "cargo" "cargo ausente. Rode COM-PC-01 (instalar Rust + MSVC)."

$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    throw "vswhere ausente: instale o MSVC Build Tools (COM-PC-01)."
}
$vsPath = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vsPath) {
    throw "MSVC C++ tools ausentes: instale o workload VCTools (COM-PC-01)."
}

Write-Host "Python: $python"
Write-Host "npm:    $npm"
Write-Host "rustc:  $rustc"
Write-Host "cargo:  $cargo"
Write-Host "MSVC:   $vsPath"

Push-Location $repo
try {
    if (-not $SkipTests) {
        $env:PYTHONDONTWRITEBYTECODE = "1"
        if (-not $env:PYTHONPYCACHEPREFIX) {
            $env:PYTHONPYCACHEPREFIX = Join-Path $env:TEMP "opencode\pcapp-pycache"
        }
        Write-Host "Testes core..."
        & $python "tests/test_core.py"
        if ($LASTEXITCODE -ne 0) { throw "testes core falharam" }
        Write-Host "Testes PC..."
        & $python -m unittest discover -s tests/pc
        if ($LASTEXITCODE -ne 0) { throw "testes PC falharam" }
    }

    Push-Location $ui
    try {
        if (-not $SkipInstall) {
            Write-Host "npm install..."
            & $npm install --no-audit --no-fund
            if ($LASTEXITCODE -ne 0) { throw "npm install falhou" }
        }
        Write-Host "Build da UI (tsc + vite)..."
        & $npm run build
        if ($LASTEXITCODE -ne 0) { throw "build da UI falhou" }
        Write-Host "Build Tauri (release + instalador)..."
        & $npm run tauri build
        if ($LASTEXITCODE -ne 0) { throw "tauri build falhou" }
    }
    finally {
        Pop-Location
    }
}
finally {
    Pop-Location
}

$target = Join-Path $ui "src-tauri\target\release"
Write-Host ""
Write-Host "Artefatos esperados:" -ForegroundColor Green
Write-Host "  $target\mauxSI.exe"
Write-Host "  $target\bundle\"
