$ErrorActionPreference = 'Stop'
& "$PSScriptRoot\.venv\Scripts\python.exe" -X utf8 -B "$PSScriptRoot\tools\auto_benchmark.py" @args
exit $LASTEXITCODE
