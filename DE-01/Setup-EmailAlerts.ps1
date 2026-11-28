$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$settingsPath = Join-Path $PSScriptRoot 'alert_settings.local.json'
if (-not (Test-Path -LiteralPath $settingsPath)) { throw 'Run Install-Alerts.ps1 first.' }
$config = Get-Content -LiteralPath $settingsPath -Raw | ConvertFrom-Json
Write-Host 'Recipient: akhilesh.vanaparthy@gmail.com'
Write-Host 'Sender: akhilesh.vanaparthy@gmail.com via smtp.gmail.com:587 with STARTTLS.'
Write-Host 'Enter a Google App Password, not your normal Google password.'
Write-Host 'It will be saved in alert_settings.local.json, excluded from Git. Do not share that file.'
$securePassword = Read-Host 'Google App Password (hidden input)' -AsSecureString
$pointer = [IntPtr]::Zero
try {
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
    $password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) -replace '\s',''
    if ($password.Length -ne 16) { throw 'Expected a 16-character Google App Password. Settings were not changed.' }
    $config.mode = 'email'
    $config.email.host = 'smtp.gmail.com'
    $config.email.port = 587
    $config.email.username = 'akhilesh.vanaparthy@gmail.com'
    $config.email.password = $password
    $config.email.from = 'akhilesh.vanaparthy@gmail.com'
    $config.email.to = 'akhilesh.vanaparthy@gmail.com'
    $config | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $settingsPath -Encoding UTF8
} finally {
    $password = $null
    if ($pointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
    $securePassword.Dispose()
}
Write-Host 'Email mode configured locally. No email has been sent by this script.'
Write-Host 'Trigger de01_alert_test from Airflow to verify real email delivery.'
