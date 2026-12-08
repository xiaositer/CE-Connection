param([string[]]$Tasks = @(':app:assembleDebug', ':app:lintDebug'))
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$jdk = Join-Path $projectRoot '.tools\jdk-17'
$sdk = Join-Path $projectRoot '.tools\android-sdk'
$gradle = Join-Path $projectRoot '.tools\gradle-8.9\bin\gradle.bat'
foreach ($required in @((Join-Path $jdk 'bin\java.exe'), (Join-Path $sdk 'platforms\android-34\android.jar'), $gradle)) {
    if (-not (Test-Path -LiteralPath $required)) { throw "Missing local build prerequisite: $required. See docs/android-development.md" }
}
$savedJava = $env:JAVA_HOME
$savedSdk = $env:ANDROID_HOME
$savedGradle = $env:GRADLE_USER_HOME
$savedAndroid = $env:ANDROID_USER_HOME
try {
    $env:JAVA_HOME = $jdk
    $env:ANDROID_HOME = $sdk
    $env:GRADLE_USER_HOME = Join-Path $projectRoot '.gradle'
    $env:ANDROID_USER_HOME = Join-Path $projectRoot '.user-home'
    New-Item -ItemType Directory -Force -Path $env:ANDROID_USER_HOME | Out-Null
    & $gradle -p $projectRoot --no-daemon @Tasks
    if ($LASTEXITCODE -ne 0) { throw "Gradle failed with exit code $LASTEXITCODE" }
} finally {
    $env:JAVA_HOME = $savedJava
    $env:ANDROID_HOME = $savedSdk
    $env:GRADLE_USER_HOME = $savedGradle
    $env:ANDROID_USER_HOME = $savedAndroid
}
