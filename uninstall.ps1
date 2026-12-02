param(
    [string]$TargetDir = (Join-Path $env:USERPROFILE ".gemini\config\plugins\agy-sync"),
    [switch]$PurgeData
)

$ErrorActionPreference = "Stop"

if (Test-Path $TargetDir) {
    Remove-Item -Path $TargetDir -Recurse -Force
    Write-Host "Removed plugin directory: $TargetDir" -ForegroundColor Green
} else {
    Write-Host "Plugin directory not found (already uninstalled): $TargetDir" -ForegroundColor Yellow
}

if ($PurgeData) {
    $DataDir = Join-Path $env:USERPROFILE ".gemini\antigravity\plugin_data\agy-sync"
    if (Test-Path $DataDir) {
        Remove-Item -Path $DataDir -Recurse -Force
        Write-Host "Purged plugin data and snapshots: $DataDir" -ForegroundColor Yellow
    }
} else {
    Write-Host "Local sync config & snapshots were preserved (pass -PurgeData to remove them)."
}
