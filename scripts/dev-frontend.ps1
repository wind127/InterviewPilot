$webDir = Join-Path $PSScriptRoot '..\apps\web'
Set-Location $webDir
npm install
npm run dev
