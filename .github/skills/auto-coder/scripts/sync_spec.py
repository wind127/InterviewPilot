from __future__ import annotations

from pathlib import Path
import re

repo = Path(__file__).resolve().parents[4]
spec = repo / 'DEV_SPEC.md'
out = repo / '.github' / 'skills' / 'auto-coder' / 'references' / 'schedule.md'

text = spec.read_text(encoding='utf-8')
items = re.findall(r'^- \[(.| )\] (.+)$', text, flags=re.MULTILINE)

lines = ['# Schedule Snapshot', '', f'Total tasks: {len(items)}', '']
for mark, task in items:
    status = 'done' if mark.lower() == 'x' else 'pending'
    lines.append(f'- {status}: {task}')

out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print(f'Wrote {len(items)} schedule rows to {out}')
