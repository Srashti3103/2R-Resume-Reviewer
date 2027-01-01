Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..\..')
$previousPythonPath = $env:PYTHONPATH
try {
    if (-not $env:SMARTHIRE_RUN_MYSQL_INTEGRATION) {
        throw 'Integration test environment is not configured. Run Set-TestEnvironment.ps1 in this PowerShell process first.'
    }
    $testsPath = (Resolve-Path '.\tests').Path
    if ($previousPythonPath) {
        $env:PYTHONPATH = "$testsPath$([System.IO.Path]::PathSeparator)$previousPythonPath"
    }
    else {
        $env:PYTHONPATH = $testsPath
    }
    & .\.venv\Scripts\python.exe -m integration.verify_database
    if ($LASTEXITCODE -ne 0) {
        throw 'Database identity verification failed; integration tests must not run.'
    }
}
finally {
    if ($null -eq $previousPythonPath) {
        Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    }
    else {
        $env:PYTHONPATH = $previousPythonPath
    }
    Pop-Location
}
