[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$ProjectPath)
$ErrorActionPreference = 'Stop'
$destination = (Resolve-Path -LiteralPath $ProjectPath).Path
if (-not (Test-Path -LiteralPath (Join-Path $destination 'compose.yaml') -PathType Leaf) -or
    -not (Test-Path -LiteralPath (Join-Path $destination 'dags\de01_transform.py') -PathType Leaf)) {
    throw 'Choose the existing DE-01 project containing compose.yaml and dags/de01_transform.py.'
}
if ($destination.TrimEnd('\') -eq $PSScriptRoot.TrimEnd('\')) {
    throw 'Extract this documentation pack separately from the project, then install using -ProjectPath.'
}
$relativeFiles = @('README.md', 'Refresh-DataHubArtifacts.ps1')
foreach ($subdir in @('docs', 'datahub', 'evidence')) {
    Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot $subdir) -File -Recurse | ForEach-Object {
        $relativeFiles += $_.FullName.Substring($PSScriptRoot.Length).TrimStart('\')
    }
}
# Validate every packaged input before changing the destination.
foreach ($relative in $relativeFiles) {
    if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $relative) -PathType Leaf)) {
        throw "Missing packaged file: $relative"
    }
}
$backupDir = Join-Path $destination ('backups\documentation-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
foreach ($relative in $relativeFiles) {
    $target = Join-Path $destination $relative
    if (Test-Path -LiteralPath $target -PathType Leaf) {
        $backupFile = Join-Path $backupDir $relative
        New-Item -ItemType Directory -Path (Split-Path -Parent $backupFile) -Force | Out-Null
        Copy-Item -LiteralPath $target -Destination $backupFile
    }
}
$ignorePath = Join-Path $destination '.gitignore'
if (Test-Path -LiteralPath $ignorePath) {
    Copy-Item -LiteralPath $ignorePath -Destination (Join-Path $backupDir '.gitignore')
}
foreach ($relative in $relativeFiles) {
    $target = Join-Path $destination $relative
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $relative) -Destination $target -Force
}
$existingIgnore = if (Test-Path -LiteralPath $ignorePath) { [System.IO.File]::ReadAllText($ignorePath) } else { '' }
if (-not $existingIgnore.Contains('# DE01 final documentation privacy exclusions')) {
    $ignoreBlock = @'

# DE01 final documentation privacy exclusions
alert_settings.local.json
.env
.venv*/
dbt/target/
dbt/logs/
dbt/.user.yml
dbt-run.lock
backups/
datahub/artifacts/
evidence/*
!evidence/public/
'@
    [System.IO.File]::WriteAllText($ignorePath, $existingIgnore + "`r`n" + $ignoreBlock + "`r`n", [System.Text.UTF8Encoding]::new($false))
}
New-Item -ItemType Directory -Path (Join-Path $destination 'evidence\public') -Force | Out-Null
Write-Host "Documentation installed in: $destination"
Write-Host "Previous versions backed up in: $backupDir"
Write-Host 'No services restarted; application code, databases and credentials were not changed.'
Write-Host 'Review README.md and docs/SUBMISSION_CHECKLIST.md before publishing.'
