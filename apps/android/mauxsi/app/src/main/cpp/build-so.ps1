# Build do motor GGUF nativo no PC (NDK + llama.cpp -> libllama-android.so).
#
# Uso:
#   pwsh apps/android/mauxsi/app/src/main/cpp/build-so.ps1 `
#     -NdkPath C:\ndk\android-ndk-r27c `
#     -LlamaCppDir C:\src\llama.cpp
#
# Saida: app/src/main/jniLibs/<abi>/libllama-android.so (entra no APK).
# Nao precisa rodar de novo a cada build do Kotlin: so quando muda o
# llama-android.cpp ou a versao do llama.cpp.

param(
    [Parameter(Mandatory = $true)][string]$NdkPath,
    [Parameter(Mandatory = $true)][string]$LlamaCppDir,
    [string]$Abi = "arm64-v8a",
    [string]$Platform = "android-24",
    [string]$Cmake = "cmake",
    [string]$Ninja = "ninja"
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
# cpp -> main: jniLibs fica em app/src/main/jniLibs/<abi>
$out = Resolve-Path "$here\.." | ForEach-Object { Join-Path $_ "jniLibs\$Abi" }
$build = Join-Path $env:TEMP "mauxsi-native-$Abi"

if (-not (Test-Path "$NdkPath\build\cmake\android.toolchain.cmake")) {
    throw "NDK invalido: $NdkPath"
}
if (-not (Test-Path "$LlamaCppDir\include\llama.h")) {
    throw "llama.cpp invalido: $LlamaCppDir"
}

Write-Output "== configure ($Abi, $Platform) =="
& $Cmake -S $here -B $build -G Ninja `
    "-DCMAKE_TOOLCHAIN_FILE=$NdkPath\build\cmake\android.toolchain.cmake" `
    "-DANDROID_ABI=$Abi" `
    "-DANDROID_PLATFORM=$Platform" `
    "-DCMAKE_BUILD_TYPE=Release" `
    "-DCMAKE_MAKE_PROGRAM=$Ninja" `
    "-DLLAMA_CPP_DIR=$LlamaCppDir"
if ($LASTEXITCODE -ne 0) { throw "cmake configure falhou" }

Write-Output "== build =="
& $Cmake --build $build --target llama-android
if ($LASTEXITCODE -ne 0) { throw "cmake build falhou" }

$so = Get-ChildItem $build -Recurse -Filter "libllama-android.so" | Select-Object -First 1
if (-not $so) { throw "libllama-android.so nao foi gerado" }

New-Item -ItemType Directory -Force $out | Out-Null
Copy-Item $so.FullName (Join-Path $out "libllama-android.so") -Force
$final = Get-Item (Join-Path $out "libllama-android.so")
$hash = (Get-FileHash $final.FullName -Algorithm SHA256).Hash

Write-Output ""
Write-Output "SO:     $($final.FullName)"
Write-Output "BYTES:  $($final.Length)"
Write-Output "SHA256: $hash"
Write-Output "llama.cpp: $(git -C $LlamaCppDir rev-parse --short HEAD 2>$null)"
