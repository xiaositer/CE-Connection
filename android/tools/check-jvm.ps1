param([string]$IdentityDirectory = $env:CE_ANDROID_JVM_IDENTITY_DIRECTORY)
$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Push-Location $root
try {
    $src = 'android/app/src/main/java/com/ceconnection/capture'
    if (-not (Test-Path android/.tools/json.jar)) { throw 'Missing test-only org.json 20240303 jar; see android-development.md' }
    & .\android\.tools\jdk-17\bin\java.exe -cp 'android/.tools/gradle-8.9/lib/*' org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect -classpath 'android/.tools/gradle-8.9/lib/kotlin-stdlib-1.9.23.jar;android/.tools/android-sdk/platforms/android-34/android.jar;android/.tools/json.jar' -jvm-target 17 -d android/.tools/simulation-classes "$src/M1Wire.kt" "$src/M1Client.kt" "$src/PinnedTls.kt" "$src/AnnexB.kt" android/tools/M1JvmCheck.kt
    if ($LASTEXITCODE -ne 0) { throw 'JVM simulation compile failed' }
    $simulationArguments = @('android/tools/simulate_m1.py')
    if (-not [string]::IsNullOrWhiteSpace($IdentityDirectory)) {
        $simulationArguments += @('--identity-directory', $IdentityDirectory)
    }
    & .\.venv\Scripts\python.exe @simulationArguments
    if ($LASTEXITCODE -ne 0) { throw 'JVM simulation failed' }
} finally { Pop-Location }
