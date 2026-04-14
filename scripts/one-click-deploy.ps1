$ErrorActionPreference = 'Stop'

$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Resolve-Path (Join-Path $scriptRoot '..'))

function Set-Or-AppendEnvLine {
  param(
    [string]$Text,
    [string]$Key,
    [string]$Value
  )
  $pattern = "(?m)^$Key=.*$"
  $line = "$Key=$Value"
  if ($Text -match $pattern) {
    return [Regex]::Replace($Text, $pattern, $line)
  }
  return ($Text.TrimEnd() + "`r`n" + $line + "`r`n")
}

Write-Host '[1/4] Checking Docker...'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  throw 'Docker was not found. Please install and start Docker Desktop first.'
}

$envExample = 'apps/api/.env.example'
$envFile = 'apps/api/.env'

Write-Host '[2/4] Preparing backend .env...'
if (-not (Test-Path $envFile)) {
  Copy-Item $envExample $envFile
  Write-Host '  Created apps/api/.env from .env.example'
}

$content = Get-Content $envFile -Raw -Encoding UTF8

$content = Set-Or-AppendEnvLine -Text $content -Key 'RETRO_API_BASE' -Value 'https://api.deepseek.com/v1'
$content = Set-Or-AppendEnvLine -Text $content -Key 'RETRO_LLM_MODEL' -Value 'deepseek-chat'

# Allow users to pass RETRO_API_KEY from shell env for quick setup.
if ($env:RETRO_API_KEY) {
  $content = Set-Or-AppendEnvLine -Text $content -Key 'RETRO_API_KEY' -Value $env:RETRO_API_KEY
}

Set-Content -Path $envFile -Value $content -Encoding UTF8

$hasApiKey = $content -match '(?m)^RETRO_API_KEY\s*=\s*\S+'
if (-not $hasApiKey) {
  throw 'RETRO_API_KEY is required. Please set it in apps/api/.env and rerun this script.'
}

Write-Host '[3/4] Starting containers (first run may take several minutes)...'
docker compose up -d --build

Write-Host '[4/4] Done.'
Write-Host '  Web:  http://localhost:5173'
Write-Host '  API:  http://localhost:8000'
Write-Host '  Docs: http://localhost:8000/docs'
Write-Host '  Stop: docker compose down'
