# Captura a janela principal do mauxSI para evidencia de teste visual.
#
# Uso:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\capture-window.ps1
#   ... -ProcessName mauxSI -OutPath C:\temp\mauxsi.png
[CmdletBinding()]
param(
    [string]$ProcessName = 'mauxSI',
    [string]$OutPath
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class MauxsiWin32 {
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
    [DllImport("user32.dll")]
    public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")]
    public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")]
    public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
}
"@

$proc = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowHandle -ne 0 } |
    Select-Object -First 1
if (-not $proc) {
    throw "Janela do processo '$ProcessName' nao encontrada."
}

$handle = $proc.MainWindowHandle
[void][MauxsiWin32]::ShowWindow($handle, 9)   # SW_RESTORE
[void][MauxsiWin32]::SetForegroundWindow($handle)
Start-Sleep -Milliseconds 600

$rect = New-Object MauxsiWin32+RECT
if (-not [MauxsiWin32]::GetWindowRect($handle, [ref]$rect)) {
    throw 'GetWindowRect falhou.'
}
$largura = $rect.Right - $rect.Left
$altura = $rect.Bottom - $rect.Top
if ($largura -le 0 -or $altura -le 0) {
    throw "Dimensoes invalidas: ${largura}x${altura}"
}

if (-not $OutPath) {
    $OutPath = Join-Path $env:TEMP ('mauxsi-window-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.png')
}
$bitmap = New-Object System.Drawing.Bitmap $largura, $altura
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
try {
    $graphics.CopyFromScreen($rect.Left, $rect.Top, 0, 0, $bitmap.Size)
}
finally {
    $graphics.Dispose()
}
$bitmap.Save($OutPath, [System.Drawing.Imaging.ImageFormat]::Png)
$bitmap.Dispose()

Write-Host "SCREENSHOT: $OutPath" -ForegroundColor Green
