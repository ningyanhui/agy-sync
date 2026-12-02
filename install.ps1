param(
    [string]$TargetDir = (Join-Path $env:USERPROFILE ".gemini\config\plugins\agy-sync")
)

$ErrorActionPreference = "Stop"
$SourceDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Installing agy-sync from $SourceDir to $TargetDir ..." -ForegroundColor Cyan

$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $nodeCmd) {
    Write-Warning "Node.js was not found on PATH. Install Node.js LTS so MCP and hooks can run."
}

$pyFound = $false
foreach ($candidate in @("python", "python3", "py")) {
    $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($cmd) {
        try {
            $ver = if ($candidate -eq "py") { & $cmd.Source -3 --version 2>&1 } else { & $cmd.Source --version 2>&1 }
            if ($ver -match "Python 3\.") {
                $pyFound = $true
                break
            }
        } catch {}
    }
}
if (-not $pyFound) {
    Write-Warning "Python 3 was not found on PATH. Install Python 3.10+ (winget install Python.Python.3.12)."
}

if (-not (Test-Path $TargetDir)) {
    New-Item -ItemType Directory -Path $TargetDir -Force | Out-Null
}

$itemsToCopy = @(
    "plugin.json",
    "mcp_config.json",
    "hooks.json",
    "README.md",
    "assets",
    "rules",
    "skills",
    "scripts",
    "sidecars"
)

foreach ($item in $itemsToCopy) {
    $src = Join-Path $SourceDir $item
    if (Test-Path $src) {
        $dst = Join-Path $TargetDir $item
        if (Test-Path $src -PathType Container) {
            $nested = Join-Path $dst $item
            if (Test-Path $nested) {
                Remove-Item -Path $nested -Recurse -Force -ErrorAction SilentlyContinue
            }
            if (-not (Test-Path $dst)) {
                New-Item -ItemType Directory -Path $dst -Force | Out-Null
            }
            Copy-Item -Path (Join-Path $src "*") -Destination $dst -Recurse -Force
        } else {
            Copy-Item -Path $src -Destination $dst -Force
        }
    }
}

# Clean up any __pycache__ in installed copy
Get-ChildItem -Path $TargetDir -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "Installed agy-sync successfully!" -ForegroundColor Green
Write-Host "Next steps:"
Write-Host "  1. Ensure the official 'gdrive' plugin is enabled and signed in with your Google account."
Write-Host "  2. In Antigravity, ask: '开启多设备同步并检查当前同步状态'"
