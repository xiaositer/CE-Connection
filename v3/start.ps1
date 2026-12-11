# AOA v3 only. Existing v3-local environment; no installation or v2 fallback.
$ErrorActionPreference = 'Stop'
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    throw 'AOA v3 environment missing. From the project root prepare separately: py -3.12 -m venv v3/.venv; ./v3/.venv/Scripts/python.exe -m pip install -r v3/desktop/requirements.txt . This launcher installs nothing and never uses the v2 environment.'
}
$previousPythonPath = $env:PYTHONPATH
$previousQtPlatform = $env:QT_QPA_PLATFORM
try {
    $env:PYTHONPATH = Join-Path $PSScriptRoot 'desktop'
    Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
    & $projectPython -m ce_connection_v3
    $appExitCode = $LASTEXITCODE
} finally {
    $env:PYTHONPATH = $previousPythonPath
    $env:QT_QPA_PLATFORM = $previousQtPlatform
}
exit $appExitCode
