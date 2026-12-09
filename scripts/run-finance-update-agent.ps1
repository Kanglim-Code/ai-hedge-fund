param(
    [string]$ProjectRoot = "F:\TRMT\ai-hedge-fund",
    [string]$AgentEnvFile = "$env:LOCALAPPDATA\TRMT\credentials\ai-finance-agent.env",
    [switch]$QueueUpdate
)

$ErrorActionPreference = "Stop"
$lockPath = Join-Path $env:LOCALAPPDATA "TRMT\ai-finance-update.lock"
$lockDir = Split-Path -Parent $lockPath
New-Item -ItemType Directory -Path $lockDir -Force | Out-Null
$lock = $null
try {
    $lock = [System.IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
} catch {
    exit 0
}

try {
    if (-not (Test-Path -LiteralPath $AgentEnvFile)) { throw "Agent environment file not found" }
    foreach ($line in Get-Content -LiteralPath $AgentEnvFile) {
        if ($line -match '^\s*([^#=\s]+)=(.*)$') {
            [Environment]::SetEnvironmentVariable($matches[1], $matches[2].Trim(), 'Process')
        }
    }
    $python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) { throw "Project Python not found" }
    Push-Location $ProjectRoot
    $agentArgs = @("scripts\finance_update_agent.py", "--once")
    if ($QueueUpdate) { $agentArgs += "--queue-update" }
    & $python @agentArgs
    exit $LASTEXITCODE
} finally {
    Pop-Location -ErrorAction SilentlyContinue
    if ($null -ne $lock) { $lock.Dispose() }
}
