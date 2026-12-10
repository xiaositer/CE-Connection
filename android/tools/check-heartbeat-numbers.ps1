$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Push-Location $root
try {
    $dir = Join-Path $root 'android/.tools/aosp-json'
    New-Item -ItemType Directory -Force $dir | Out-Null
    foreach ($name in @('JSON','JSONObject','JSONArray','JSONException','JSONStringer','JSONTokener')) {
        $file = Join-Path $dir "$name.java"
        if (-not (Test-Path -LiteralPath $file)) {
            $response = Invoke-WebRequest "https://android.googlesource.com/platform/libcore/+/refs/heads/android13-release/json/src/main/java/org/json/$name.java?format=TEXT" -TimeoutSec 30
            $body = $response.Content
            if ($body -is [byte[]]) { $body = [Text.Encoding]::UTF8.GetString($body) }
            [IO.File]::WriteAllText($file, [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($body)))
        }
    }
    # Host-only annotation declarations; no JSON implementation logic is modified.
    [IO.File]::WriteAllText((Join-Path $dir 'NonNull.java'),'package libcore.util; import java.lang.annotation.*; @Target({ElementType.TYPE_USE,ElementType.METHOD,ElementType.PARAMETER,ElementType.FIELD}) public @interface NonNull {}')
    [IO.File]::WriteAllText((Join-Path $dir 'Nullable.java'),'package libcore.util; import java.lang.annotation.*; @Target({ElementType.TYPE_USE,ElementType.METHOD,ElementType.PARAMETER,ElementType.FIELD}) public @interface Nullable {}')
    [IO.File]::WriteAllText((Join-Path $dir 'UnsupportedAppUsage.java'),'package android.compat.annotation; public @interface UnsupportedAppUsage {}')
    [IO.File]::WriteAllText((Join-Path $dir 'SystemApi.java'),'package android.annotation; public @interface SystemApi { Client client(); enum Client { MODULE_LIBRARIES } }')
    $java = Get-ChildItem $dir -Filter '*.java' | ForEach-Object FullName
    & .\android\.tools\jdk-17\bin\javac.exe -d android/.tools/aosp-json-classes @java
    if ($LASTEXITCODE -ne 0) { throw 'Android13 JSON host compilation failed' }
    $classpath = 'android/.tools/aosp-json-classes;android/.tools/gradle-8.9/lib/kotlin-stdlib-1.9.23.jar;android/.tools/android-sdk/platforms/android-34/android.jar'
    $src = 'android/app/src/main/java/com/ceconnection/capture'
    & .\android\.tools\jdk-17\bin\java.exe -cp 'android/.tools/gradle-8.9/lib/*' org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect -classpath $classpath -jvm-target 17 -d android/.tools/heartbeat-numbers "$src/M1Wire.kt" "$src/M1Client.kt" "$src/PinnedTls.kt" android/tools/HeartbeatNumbersCheck.kt
    if ($LASTEXITCODE -ne 0) { throw 'Production receive check compilation failed' }
    & .\android\.tools\jdk-17\bin\java.exe -cp "android/.tools/heartbeat-numbers;$classpath" com.ceconnection.capture.HeartbeatNumbersCheckKt
    if ($LASTEXITCODE -ne 0) { throw 'Production receive check failed' }
} finally { Pop-Location }
