# Build e assinatura do APK do mauxSI no PC (sem Gradle).
#
# Complementa o CodeAssist: aapt2 + kotlinc + d8 + zipalign + apksigner.
# Empacota tambem o motor nativo (jniLibs/<abi>/*.so), que o CodeAssist
# nao compila — gere-o antes com app/src/main/cpp/build-so.ps1.
#
# Uso:
#   pwsh apps/android/mauxsi/build-apk.ps1 -Sdk C:\android-sdk -Kotlin C:\kotlin

param(
    [Parameter(Mandatory = $true)][string]$Sdk,
    [Parameter(Mandatory = $true)][string]$Kotlin,
    [string]$Out = "$env:TEMP\opencode",
    [int]$VersionCode = 13,
    [string]$VersionName = "1.12",
    [string]$Keystore = "$env:USERPROFILE\.mauxsi\mauxsi-debug.keystore",
    [switch]$Debuggable
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$appDir = Join-Path $here "app"
$bt = Join-Path $Sdk "build-tools\35.0.0"
$androidJar = Join-Path $Sdk "platforms\android-36\android.jar"
$res = Join-Path $appDir "src\main\res"
$assets = Join-Path $appDir "src\main\assets"
$manifest = Join-Path $appDir "src\main\AndroidManifest.xml"
$srcDir = Join-Path $appDir "src\main\kotlin"
$jniLibs = Join-Path $appDir "src\main\jniLibs"

$build = Join-Path $Out "build"
$flat = Join-Path $build "res"
$gen = Join-Path $build "gen"
$classes = Join-Path $build "classes"
$dex = Join-Path $build "dex"

Remove-Item -Recurse -Force $flat, $gen, $classes, $dex -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $flat, $gen, $classes, $dex | Out-Null

Write-Output "== aapt2 =="
& "$bt\aapt2.exe" compile -o $flat --dir $res
$flats = Get-ChildItem $flat -Recurse -Filter *.flat | ForEach-Object { $_.FullName }
$debugFlag = @()
if ($Debuggable) { $debugFlag = @("--debug-mode") }
$assetFlag = @()
if (Test-Path $assets) { $assetFlag = @("-A", $assets) }
& "$bt\aapt2.exe" link -o "$build\base.apk" -I $androidJar --manifest $manifest `
    --java $gen --min-sdk-version 21 --target-sdk-version 36 `
    --version-code $VersionCode --version-name $VersionName @debugFlag @assetFlag $flats
if ($LASTEXITCODE -ne 0) { throw "aapt2 link falhou" }

Write-Output "== R.java =="
& javac -source 1.8 -target 1.8 -bootclasspath $androidJar -d $classes "$gen\ravi\maueve\mauxsi\R.java"

Write-Output "== kotlin =="
$jars = Get-ChildItem $Kotlin -Filter *.jar | ForEach-Object { $_.FullName }
$cp = $jars -join ";"
$sources = Get-ChildItem $srcDir -Recurse -Filter *.kt | ForEach-Object { $_.FullName }
$log = & java -Xmx1024m -cp $cp org.jetbrains.kotlin.cli.jvm.K2JVMCompiler `
    -jvm-target 1.8 -no-stdlib -no-reflect `
    -cp "$androidJar;$classes;$Kotlin\kotlin-stdlib-1.9.24.jar" -d $classes $sources 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { Write-Output $log; throw "Kotlin falhou (exit $LASTEXITCODE)" }
Write-Output "kotlin ok"

Write-Output "== dex =="
& jar cf "$build\app-classes.jar" -C $classes .
& "$bt\d8.bat" --release --min-api 21 --lib $androidJar --output $dex `
    "$build\app-classes.jar" "$Kotlin\kotlin-stdlib-1.9.24.jar"
if (-not (Test-Path "$dex\classes.dex")) { throw "dex falhou" }

Write-Output "== apk =="
$apk = "$build\mauxsi-unsigned.apk"
Copy-Item "$build\base.apk" $apk -Force
Push-Location $dex
& jar uf $apk classes.dex
$jarCode = $LASTEXITCODE
Pop-Location
if ($jarCode -ne 0) { throw "falha ao inserir classes.dex no APK" }

# Motor nativo: lib/<abi>/*.so dentro do APK.
if (Test-Path $jniLibs) {
    $abis = Get-ChildItem $jniLibs -Directory
    foreach ($abi in $abis) {
        $sos = Get-ChildItem $abi.FullName -Filter *.so -ErrorAction SilentlyContinue
        if (-not $sos) { continue }
        Write-Output ("nativo: " + $abi.Name + " -> " + ($sos.Name -join ", "))
        $stage = Join-Path $build "libstage\lib\$($abi.Name)"
        Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
        New-Item -ItemType Directory -Force $stage | Out-Null
        $sos | ForEach-Object { Copy-Item $_.FullName $stage -Force }
        Push-Location (Join-Path $build "libstage")
        & jar uf $apk "lib\$($abi.Name)"
        $libCode = $LASTEXITCODE
        Pop-Location
        if ($libCode -ne 0) { throw "falha ao inserir lib/$($abi.Name) no APK" }
    }
} else {
    Write-Output "AVISO: sem jniLibs — o APK sai SEM motor GGUF offline"
}

$aligned = "$build\mauxsi-aligned.apk"
& "$bt\zipalign.exe" -p -f 4 $apk $aligned

Write-Output "== assinatura =="
if (-not (Test-Path $Keystore)) {
    New-Item -ItemType Directory -Force (Split-Path $Keystore) | Out-Null
    & keytool -genkeypair -keystore $Keystore -storepass android -alias androiddebugkey `
        -keypass android -dname "CN=Android Debug,O=Android,C=US" `
        -keyalg RSA -keysize 2048 -validity 10000 | Out-Null
}
$signed = Join-Path $Out "mauxsi-$VersionName.apk"
if (Test-Path $signed) { Remove-Item $signed }
& "$bt\apksigner.bat" sign --ks $Keystore --ks-pass pass:android --key-pass pass:android --out $signed $aligned
& "$bt\apksigner.bat" verify $signed
& "$bt\aapt2.exe" dump badging $signed | Select-String "package:|minSdk|targetSdk|application-label"

Write-Output "APK: $signed"
Write-Output "BYTES: $((Get-Item $signed).Length)"
Write-Output "SHA256: $((Get-FileHash $signed -Algorithm SHA256).Hash)"
