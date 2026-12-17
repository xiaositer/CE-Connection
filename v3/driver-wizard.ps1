param(
    [ValidateSet('check','install','restore','verify')]
    [string]$Mode = 'check',
    [string]$ZadigPath
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$wizard = Join-Path $PSScriptRoot 'tools\driver_wizard.py'
if ($Mode -eq 'install') {
    if (-not $ZadigPath) { throw 'Specify -ZadigPath with the full local path to official Zadig 2.9.' }
    & $python -I $wizard $Mode --zadig $ZadigPath
} else {
    & $python -I $wizard $Mode
}
exit $LASTEXITCODE
