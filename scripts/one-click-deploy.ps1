$ErrorActionPreference = 'Stop'

$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Resolve-Path (Join-Path $scriptRoot '..'))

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

# Read settings directly through Compose. Never rewrite an existing file or persist a shell secret.
$hasApiKey = -not [string]::IsNullOrWhiteSpace($env:RETRO_API_KEY) -or $content -match '(?m)^[ \t]*RETRO_API_KEY[ \t]*=[ \t]*[^\s#]'

if (-not $hasApiKey) {
  throw 'RETRO_API_KEY is required. Please set it in apps/api/.env and rerun this script.'
}

Write-Host '[3/4] Starting containers (first run may take several minutes)...'
docker compose --env-file $envFile up -d --build
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed. Check the engine and configuration.' }

Write-Host '[4/4] Done.'
Write-Host '  Web:  http://localhost:5173'
Write-Host '  API:  http://localhost:8000'
Write-Host '  Docs: http://localhost:8000/docs'
Write-Host '  Stop: docker compose down'
