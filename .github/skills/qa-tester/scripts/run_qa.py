from __future__ import annotations

import subprocess
from pathlib import Path

repo = Path(__file__).resolve().parents[4]
api_dir = repo / 'apps' / 'api'
web_dir = repo / 'apps' / 'web'

python_exe = api_dir / '.venv' / 'Scripts' / 'python.exe'
if not python_exe.exists():
    raise SystemExit('Backend venv missing. Run setup skill first.')

subprocess.check_call([str(python_exe), '-m', 'pytest', '-q'], cwd=api_dir)
subprocess.check_call(['cmd', '/c', 'npm', 'run', 'build'], cwd=web_dir)
print('QA checks passed.')
