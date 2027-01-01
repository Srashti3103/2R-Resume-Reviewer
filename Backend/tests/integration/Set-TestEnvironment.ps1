Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function ConvertFrom-SecureInput([string] $Prompt) {
    $secure = Read-Host -Prompt $Prompt -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
        $secure.Dispose()
    }
}

$port = 0
$client = [System.Net.Sockets.TcpClient]::new()
try {
    $client.Connect('127.0.0.1', 3306)
    $port = 3306
}
catch {
    $portText = Read-Host -Prompt 'Could not identify a local listener on port 3306. Enter the dedicated MySQL test port once'
    if (-not [int]::TryParse($portText, [ref] $port) -or $port -lt 1 -or $port -gt 65535) {
        throw 'A valid TCP port from 1 through 65535 is required.'
    }
}
finally {
    $client.Dispose()
}

$password = ConvertFrom-SecureInput 'Dedicated MySQL test-user password'
$secretBytes = [byte[]]::new(48)
$random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $random.GetBytes($secretBytes)
    $jwtSecret = [Convert]::ToBase64String($secretBytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}
finally {
    $random.Dispose()
    [Array]::Clear($secretBytes, 0, $secretBytes.Length)
}

$env:SMARTHIRE_RUN_MYSQL_INTEGRATION = '1'
$env:SMARTHIRE_TEST_MYSQL_HOST = '127.0.0.1'
$env:SMARTHIRE_TEST_MYSQL_PORT = [string] $port
$env:SMARTHIRE_TEST_MYSQL_DATABASE = 'smarthire_test_local'
$env:SMARTHIRE_TEST_MYSQL_EXPECTED_DATABASE = 'smarthire_test_local'
$env:SMARTHIRE_TEST_MYSQL_USER = 'smarthire_test_user'
$env:SMARTHIRE_TEST_MYSQL_PASSWORD = $password
$env:SMARTHIRE_TEST_MYSQL_JWT_SECRET = $jwtSecret

$password = $null
$jwtSecret = $null
Write-Host 'Test-only environment variables are set for this PowerShell process.'
Write-Host 'Dot-source .\tests\integration\Set-TestEnvironment.ps1 if needed, then run .\tests\integration\Verify-TestDatabase.ps1 before any integration test.'
