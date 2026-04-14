$apiDir = Join-Path $PSScriptRoot '..\apps\api'
Set-Location $apiDir
if (!(Test-Path '.venv\Scripts\Activate.ps1')) {
  python -m venv .venv
}
.\.venv\Scripts\Activate.ps1
python -m pip install -e .[dev]
uvicorn retro_app.main:app --reload --port 8000
