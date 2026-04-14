---
name: qa-tester
description: Run backend unit/integration tests and basic frontend build checks.
---

# QA Tester

## Test Commands

```bash
cd apps/api && .venv\Scripts\python -m pytest -q
cd apps/web && npm run build
```

## Script

```bash
python .github/skills/qa-tester/scripts/run_qa.py
```
