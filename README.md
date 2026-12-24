# InterviewPilot · Rehearse the follow-up

**English** · [简体中文](README.zh-CN.md) · **[Quick setup](#one-prompt-setup)** · [Watch the tour](docs/assets/app-tour.gif) · [Compare interviews](#compare-interviews)

**“I redesigned checkout and conversion went up.” Would it have gone up anyway?**

[![Local ASR](https://img.shields.io/badge/asr-local--first-007f72?style=flat-square)](#docker-setup) [![Python + React](https://img.shields.io/badge/stack-Python%203.10%2B%20%7C%20React-3265bc?style=flat-square)](#native-local-setup) [![Release v1.0.0](https://img.shields.io/badge/release-v1.0.0-2b7a4b?style=flat-square)](https://github.com/wind127/InterviewPilot/releases/tag/v1.0.0) [![MIT](https://img.shields.io/badge/license-MIT-536579?style=flat-square)](LICENSE) [![CI](https://github.com/wind127/InterviewPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/wind127/InterviewPilot/actions/workflows/ci.yml)

Preparing for your next interview with a folder of past recordings, unsure which answer to practice first? Jump from any cited comment straight to what you said on the recording. Re-answer in 60 seconds, take a targeted follow-up question and compare across interviews to see whether you keep skipping the same detail.

[![A synthetic interview practice card links the 00:15 answer to a follow-up asking how the candidate separated their work from concurrent campaigns. Click for the workspace tour.](docs/practice.png)](docs/assets/app-tour.gif)

## One-prompt setup

Give this prompt to an AI assistant with local terminal access. The default setup transcribes audio locally with faster-whisper. Remote analysis sends relevant transcript and résumé text to your configured model provider and may incur charges. Only use recordings you are authorized to process.

```text
Use the README.md setup in https://github.com/wind127/InterviewPilot. Verify transcription and AI reports. Prompt me locally only for missing settings.
```

### Personal deployment

1. Prefer Docker Compose on a trusted network. Without a running Docker engine, follow [Native local setup](#native-local-setup) and keep existing `apps/api/data/`, model caches and configuration. Prompt locally only for missing model settings; never paste secrets into chat or logs. Complete the build and local transcription check before configuring a key.
2. Open the [workspace](http://localhost:5173). With permission to call the model, process a nonsensitive MP4 with clear Mandarin questions and answers. The first transcription downloads the speech model. Do not scan private recordings on your own; ask for a clip if none is provided and mark unverified steps clearly.
3. Check the job in **Task Center** and inspect `provider_backends` via [GET /api/v1/jobs/{job_id}](http://localhost:8000/docs). With the default setup, `asr` should start with `local-faster-whisper:` and `report_synthesizer` should be `llm-cloud`. Verify Q&A items against the transcript. Investigate `dummy`, `rule-fallback` or empty answers even when status is `completed`.
4. Share the workspace URL, data directory and restart steps.

## Docker setup

Requires Git and Docker Compose. Compose publishes ports `5173` and `8000`; run on a trusted network. Reuse your existing directory if already cloned.

```sh
git clone https://github.com/wind127/InterviewPilot.git
cd InterviewPilot
docker compose build
```

If `apps/api/.env` does not exist, copy [apps/api/.env.example](apps/api/.env.example) to `apps/api/.env`. The default provider is [DeepSeek](https://api-docs.deepseek.com/) (`RETRO_LLM_MODEL=deepseek-flash`): set `RETRO_API_KEY` locally. For another OpenAI-compatible provider, also check `RETRO_API_BASE` and `RETRO_LLM_MODEL`. Keep `RETRO_STRICT_REAL_QA=true`. Start from the repository root with explicit env loading:

```sh
docker compose --env-file apps/api/.env up -d
```

**Or skip local builds with prebuilt GHCR images** (`ghcr.io/wind127/interviewpilot-api:latest` & `ghcr.io/wind127/interviewpilot-web:latest`):

```sh
docker compose -f docker-compose.ghcr.yml --env-file apps/api/.env up -d
```

The [API status endpoint](http://localhost:8000/) should return `"status":"ok"`. Re-run the `up -d` command after changing `.env`. Use `docker compose stop` and `docker compose start` for daily use. Recordings, SQLite data and speech models live in `apps/api/data/`; stop the service and back up that folder before migrating.

[Upload flow preview](docs/assets/upload-flow.png) · [Report view preview](docs/assets/report-view.png)

## Rehearse one answer

1. **Hear what you actually said.** In the analysis report, filter by cited items and click a question or timestamp to inspect the transcript. Speaker roles are inferred—check the context first.
2. **Re-answer in 60 seconds.** Pick a practice topic and cover baseline, your own action and measurable result. Draft in text or answer aloud. If a metric is missing, state what evidence you could verify.
3. **Take the follow-up.** Reveal the follow-up prompt and self-assess against the card criteria. Expand earlier interviews to compare how you handled the same recurring theme.

Practice cards only include feedback unambiguously linked to a candidate statement. Drafts and self-assessments persist across Q&A views within the same recording, and reset when you switch reports or reload the page.

<details>
<summary>How reports handle weakly evidenced feedback</summary>

Reports and Markdown exports share classification and deduplication rules. Only explicit positive feedback anchored to a candidate answer qualifies as a strength. When the model is unavailable or using a demo transcript, the app falls back to self-review practice cards. Citations take you back to the source quote, while final judgment remains yours.

The [offline evaluation and replay guide](evals/QUALITY.md) uses synthetic cases to verify detection of recurring improvement themes.

</details>

## Compare interviews

Each recording counts once. Reports with duplicate question IDs are excluded, and comments with empty quotes, negative timestamps or ambiguous multi-quote anchors are skipped so every trend link resolves to one exact answer.

Pick a report with valid transcript citations, then compare against an earlier session or up to five recent recordings ordered by upload time. Comparison runs locally without sending data to a model. Each bar shows the share of questions with cited feedback; one question can carry both a strength and an improvement item. Recurring themes use keyword matching and may miss paraphrases. Run frontend logic tests with `node --test apps/web/tests/*.test.mjs`.

## Other launch options

<details>
<summary>Use the bundled startup scripts</summary>

Use only when `RETRO_API_KEY` is already exported in your current shell. The script sets the local gateway/model defaults to DeepSeek and reads the key from the shell environment. If your key lives only in `.env`, use the `--env-file` Docker command above.

Windows PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/one-click-deploy.ps1
```

macOS / Linux:

```bash
bash scripts/one-click-deploy.sh
```

</details>

### Native local setup

Without Docker, use Python 3.10+ and Node.js 20+ (plus FFmpeg on `PATH` for video frame extraction). Clone the repository, then start the API in PowerShell (or activate `.venv/bin/python` on macOS/Linux) after configuring `apps/api/.env`:

```powershell
cd apps/api
if (!(Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -e ".[local-asr]"
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn retro_app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal at the repository root, start the web client:

```powershell
npm ci
npm run dev:web
```

Open the [workspace](http://localhost:5173) and [API status](http://127.0.0.1:8000/), then verify steps 2–4 under [Personal deployment](#personal-deployment). Stop both terminals with `Ctrl+C`. Data remains in `apps/api/data/`.

## Docs and community

Both ASR and LLM backends are pluggable providers. Task Center displays live stages, elapsed time, active backend and estimated remaining time.

- [System architecture](docs/architecture/system-architecture.md)
- [Release checklist](docs/release-checklist.md)
- [v1.0.0 release notes](docs/release-notes-v1.0.0.md)
- [Development log (Chinese)](docs/development-log.zh-CN.md)
- [Contributing](CONTRIBUTING.md)

## License

MIT ([LICENSE](LICENSE))
