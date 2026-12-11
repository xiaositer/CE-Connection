# Build only. Does not install/run the App or invoke test/lint tasks.
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$legacyRoot = [System.IO.Path]::GetFullPath((Join-Path $projectRoot '..\..\android'))
$jdk = Join-Path $legacyRoot '.tools\jdk-17'
$sdk = Join-Path $legacyRoot '.tools\android-sdk'
$gradle = Join-Path $legacyRoot '.tools\gradle-8.9\bin\gradle.bat'
foreach ($required in @((Join-Path $jdk 'bin\java.exe'), (Join-Path $sdk 'platforms\android-34\android.jar'), $gradle, (Join-Path $legacyRoot '.user-home\debug.keystore'))) {
    if (-not (Test-Path -LiteralPath $required)) { throw "Missing existing prerequisite: $required (no installation performed)." }
}
$savedJava = $env:JAVA_HOME
$savedSdk = $env:ANDROID_HOME
$savedGradle = $env:GRADLE_USER_HOME
$savedAndroid = $env:ANDROID_USER_HOME
try {
    $env:JAVA_HOME = $jdk
    $env:ANDROID_HOME = $sdk
    # Shared dependency cache only. The v2 product sources/outputs are not build targets.
    $env:GRADLE_USER_HOME = Join-Path $legacyRoot '.gradle'
    $env:ANDROID_USER_HOME = Join-Path $projectRoot '.user-home'
    New-Item -ItemType Directory -Force -Path $env:ANDROID_USER_HOME | Out-Null
    & $gradle -p $projectRoot --no-daemon --offline ':app:assembleDebug'
    if ($LASTEXITCODE -ne 0) { throw "assembleDebug failed: $LASTEXITCODE" }
} finally {
    $env:JAVA_HOME = $savedJava
    $env:ANDROID_HOME = $savedSdk
    $env:GRADLE_USER_HOME = $savedGradle
    $env:ANDROID_USER_HOME = $savedAndroid
}
