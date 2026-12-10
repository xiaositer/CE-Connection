$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Push-Location $root
try {
    $zxing = Get-ChildItem android/.gradle/caches/modules-2/files-2.1/com.google.zxing/core/3.5.3 -Recurse -Filter core-3.5.3.jar | Select-Object -First 1
    if (-not $zxing) { throw 'Build once to resolve ZXing 3.5.3 before running offline QR checks' }
    $classpath = "android/.tools/gradle-8.9/lib/kotlin-stdlib-1.9.23.jar;android/.tools/json.jar;$($zxing.FullName)"
    $src = 'android/app/src/main/java/com/ceconnection/capture'
    & .\android\.tools\jdk-17\bin\java.exe -cp 'android/.tools/gradle-8.9/lib/*' org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect -classpath $classpath -jvm-target 17 -d android/.tools/qr-check "$src/M1Wire.kt" "$src/PairingQr.kt" android/tools/PairingQrCheck.kt
    if ($LASTEXITCODE -ne 0) { throw 'QR host compile failed' }
    & .\android\.tools\jdk-17\bin\java.exe -cp "android/.tools/qr-check;$classpath" com.ceconnection.capture.PairingQrCheckKt docs/pairing-qr-v1-golden.json
    if ($LASTEXITCODE -ne 0) { throw 'Offline QR checks failed' }
} finally { Pop-Location }
