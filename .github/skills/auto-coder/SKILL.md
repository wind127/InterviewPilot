---
name: auto-coder
description: Spec-driven coding workflow for InterviewPilot.
---

# Auto Coder

## Goal
Implement tasks from `DEV_SPEC.md` schedule using a repeatable loop.

## Workflow
1. Read `DEV_SPEC.md`
2. Find first unchecked item in section `Schedule`
3. Implement code + tests
4. Run tests
5. Mark task done in `DEV_SPEC.md`

## Script
Use:

```bash
python .github/skills/auto-coder/scripts/sync_spec.py
```
