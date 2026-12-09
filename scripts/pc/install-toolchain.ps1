# Instala a toolchain Rust + MSVC para o build Tauri (COM-PC-01).
#
# Uso (terminal normal; o script pede elevacao via UAC):
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\install-toolchain.ps1
#
# Tambem pode ser executado ja elevado. O progresso vai para o console e para
# %LOCALAPPDATA%\mauxSI\dev\logs\toolchain-install.log.
[CmdletBinding()]
param(
    [switch]$AlreadyElevated,
    [string]$LogPath
)

$ErrorActionPreference = 'Continue'

if (-not $LogPath) {
    $base = Join-Path $env:LOCALAPPDATA 'mauxSI\dev\logs'
    New-Item -ItemType Directory -Force -Path $base | Out-Null
    $LogPath = Join-Path $base 'toolchain-install.log'
}
New-Item -ItemType Directory -Force -Path (Split-Path $LogPath) | Out-Null

function Write-Log {
    param(
        [string]$Message,
        [string]$Color = 'Gray'
    )
    $line = '{0} {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message
    Write-Host $line -ForegroundColor $Color
    Add-Content -Path $LogPath -Value $line -Encoding utf8
}

function Test-Admin {
    $identidade = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identidade)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Invoke-Logged {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    & $Exe @Arguments 2>&1 | ForEach-Object {
        $texto = [string]$_
        Write-Host $texto
        Add-Content -Path $LogPath -Value $texto -Encoding utf8
    }
    return $LASTEXITCODE
}

if (-not (Test-Admin)) {
    if ($AlreadyElevated) {
        Write-Log 'ERRO: elevacao nao ocorreu.' Red
        exit 2
    }
    Write-Log 'Solicitando elevacao (aceite o UAC)...' Yellow
    $argList = @(
        '-NoProfile',
        '-ExecutionPolicy', 'Bypass',
        '-File', ('"{0}"' -f $PSCommandPath),
        '-AlreadyElevated',
        '-LogPath', ('"{0}"' -f $LogPath)
    )
    try {
        $proc = Start-Process -FilePath 'powershell.exe' -Verb RunAs `
            -ArgumentList $argList -Wait -PassThru
    }
    catch {
        Write-Log "ERRO ao elevar: $($_.Exception.Message)" Red
        exit 2
    }
    exit $proc.ExitCode
}

Write-Log "Inicio da instalacao. Log: $LogPath" Cyan
$failed = $false

function Get-VsWherePath {
    return (Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe')
}

function Test-Msvc {
    $vswhere = Get-VsWherePath
    if (Test-Path $vswhere) {
        $path = & $vswhere -latest -products * `
            -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
            -property installationPath 2>$null
        if ($path -and $path.Trim()) {
            return $true
        }
    }
    $candidatos = @(
        (Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\2022\BuildTools'),
        (Join-Path $env:ProgramFiles 'Microsoft Visual Studio\2022\BuildTools')
    )
    foreach ($base in $candidatos) {
        if (Test-Path (Join-Path $base 'VC\Auxiliary\Build\vcvars64.bat')) {
            return $true
        }
    }
    return $false
}

function Get-MsvcPath {
    $vswhere = Get-VsWherePath
    if (Test-Path $vswhere) {
        $path = & $vswhere -latest -products * `
            -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
            -property installationPath 2>$null
        if ($path -and $path.Trim()) {
            return $path.Trim()
        }
    }
    $candidatos = @(
        (Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\2022\BuildTools'),
        (Join-Path $env:ProgramFiles 'Microsoft Visual Studio\2022\BuildTools')
    )
    return ($candidatos | Where-Object {
        Test-Path (Join-Path $_ 'VC\Auxiliary\Build\vcvars64.bat')
    } | Select-Object -First 1)
}

function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $cargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
    $env:Path = (@($machine, $user, $cargoBin) -join ';')
}

function Test-Rust {
    Refresh-Path
    $rustc = Get-Command rustc.exe -ErrorAction SilentlyContinue
    $cargo = Get-Command cargo.exe -ErrorAction SilentlyContinue
    return [bool]($rustc -and $cargo)
}

$winget = Get-Command winget.exe -ErrorAction SilentlyContinue
if (-not $winget) {
    Write-Log 'ERRO: winget.exe ausente.' Red
    exit 3
}

if (-not (Test-Msvc)) {
    Write-Log 'Instalando MSVC Build Tools (download grande; pode demorar)...' Yellow
    $wingetArgs = @(
        'install',
        '--id', 'Microsoft.VisualStudio.2022.BuildTools',
        '-e',
        '--accept-source-agreements',
        '--accept-package-agreements',
        '--disable-interactivity',
        '--override', '--quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended'
    )
    $codigo = Invoke-Logged -Exe $winget.Source -Arguments $wingetArgs
    Write-Log "winget BuildTools exit=$codigo"
}
else {
    Write-Log 'MSVC Build Tools ja presente.' Green
}

if (-not (Test-Rust)) {
    Write-Log 'Instalando Rustup...' Yellow
    $codigo = Invoke-Logged -Exe $winget.Source -Arguments @(
        'install', '--id', 'Rustlang.Rustup', '-e',
        '--accept-source-agreements', '--accept-package-agreements',
        '--disable-interactivity'
    )
    Write-Log "winget Rustup exit=$codigo"
}
else {
    Write-Log 'Rust ja presente.' Green
}

Refresh-Path
$rustup = Get-Command rustup.exe -ErrorAction SilentlyContinue
if (-not $rustup) {
    Write-Log 'ERRO: rustup nao encontrado apos a instalacao.' Red
    $failed = $true
}
else {
    Write-Log 'Configurando toolchain stable-msvc...' Yellow
    & $rustup.Source default stable-msvc 2>&1 |
        Tee-Object -FilePath $LogPath -Append |
        ForEach-Object { Write-Host $_ }
    Write-Log "rustup default exit=$LASTEXITCODE"
}

Refresh-Path
if (Test-Rust) {
    $rustcInfo = (& rustc.exe -Vv 2>&1 | Out-String).Trim()
    $cargoInfo = (& cargo.exe -V 2>&1 | Out-String).Trim()
    Write-Log "rustc: $rustcInfo" Green
    Write-Log "cargo: $cargoInfo" Green
    if ($rustcInfo -notmatch 'host:\s+x86_64-pc-windows-msvc') {
        Write-Log 'AVISO: host do rustc nao e x86_64-pc-windows-msvc.' Yellow
    }
}
else {
    Write-Log 'ERRO: rustc/cargo continuam ausentes.' Red
    $failed = $true
}

if (Test-Msvc) {
    $vsPath = Get-MsvcPath
    Write-Log "MSVC: $vsPath" Green
}
else {
    Write-Log 'ERRO: MSVC (VC.Tools.x86.x64) nao encontrado.' Red
    $failed = $true
}

if ($failed) {
    Write-Log 'TOOLCHAIN FALHOU' Red
    exit 1
}

Write-Log 'TOOLCHAIN OK' Green
exit 0
