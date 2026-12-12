# InterviewPilot

Turn **Resume + Interview Recording + Knowledge Base** into actionable outputs:
real Q&A extraction, analysis report, and mock interview questions.

![App Tour](docs/assets/app-tour.gif)

## Highlights

- Local-first data and model cache
- End-to-end flow: Resource Management -> Analysis Report -> Mock Interview -> Task Center
- Review evidence: filter by citation status and click a timestamp to open the matching transcript passage. Speaker roles are inferred; matching text does not verify the assessment.
- The report and Markdown export share classification and deduplication. Only explicitly positive feedback linked to a candidate answer can appear as a strength. Demo transcripts and model fallback use practice prompts instead of personal assessments.
- Observable jobs: stage, progress, duration, executor, and ETA (estimated remaining time)
- Pluggable providers: LLM / ASR

## Docker Deploy (Recommended)

First, configure `apps/api/.env` (DeepSeek is required).

The following three deploy options are parallel. **Pick one**:

### Option A: One-click deploy on Windows PowerShell
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/one-click-deploy.ps1
```

### Option B: One-click deploy on macOS / Linux

```bash
bash scripts/one-click-deploy.sh
```

### Option C: Manual Docker Compose deploy

```bash
docker compose up -d --build
```

## DeepSeek API Setup (Required)

At minimum, set these fields in `apps/api/.env`:

```env
RETRO_API_BASE=https://api.deepseek.com/v1
RETRO_API_KEY=<YOUR_DEEPSEEK_KEY>
RETRO_LLM_MODEL=deepseek-chat
```

Full template: `apps/api/.env.example`

After startup:
- Web: http://localhost:5173
- API: http://localhost:8000
- Docs: http://localhost:8000/docs

Stop services:

```bash
docker compose down
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
