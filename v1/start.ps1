$ErrorActionPreference = 'Stop'
$package = Join-Path $PSScriptRoot 'scrcpy'
$scrcpy = Join-Path $package 'scrcpy.exe'
$adb = Join-Path $package 'adb.exe'
$server = Join-Path $package 'scrcpy-server'
foreach ($file in @($scrcpy, $adb, $server)) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        throw "Missing v1 runtime file: $file"
    }
}
$previousAdb = $env:ADB
$previousServer = $env:SCRCPY_SERVER_PATH
$exitCode = 1
Push-Location -LiteralPath $package
try {
    $env:ADB = $adb
    $env:SCRCPY_SERVER_PATH = $server
    & $scrcpy '--serial=6723adef' '--max-size=1920' '--max-fps=30' '--video-bit-rate=8M' '--no-audio' '--window-title=CE-Connection-v1'
    $exitCode = $LASTEXITCODE
}
finally {
    $env:ADB = $previousAdb
    $env:SCRCPY_SERVER_PATH = $previousServer
    Pop-Location
}
exit $exitCode
