from __future__ import annotations

import subprocess
import sys
from pathlib import Path


repo = Path(__file__).resolve().parents[4]
api_dir = repo / 'apps' / 'api'
web_dir = repo / 'apps' / 'web'

venv_python = api_dir / '.venv' / 'Scripts' / 'python.exe'
if not venv_python.exists():
    subprocess.check_call([sys.executable, '-m', 'venv', str(api_dir / '.venv')])

subprocess.check_call([str(venv_python), '-m', 'pip', 'install', '-e', '.[dev]'], cwd=api_dir)
subprocess.check_call(['cmd', '/c', 'npm', 'install'], cwd=web_dir)

print('Setup done.')
print('Run backend:')
print('  cd apps/api && .venv\\Scripts\\activate && uvicorn retro_app.main:app --reload --port 8000')
print('Run frontend:')
print('  cd apps/web && npm run dev')
