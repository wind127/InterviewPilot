# InterviewPilot · Rehearse the follow-up

**English** · [简体中文](README.zh-CN.md) · [Quick start](#one-prompt-setup) · [Watch the tour](docs/assets/app-tour.gif) · [Compare interviews](#compare-interviews)

**At 00:15 you said conversion went up. How much of that was your work?**

Preparing for a second interview? InterviewPilot transcribes your recording locally and links feedback to the exact answer. Replay the weak spot, try a 60-second reply and compare it with your last interview.

[![A synthetic interview practice card links the 00:15 answer to a follow-up asking how the candidate separated their work from concurrent campaigns. Click for the workspace tour.](docs/practice.png)](docs/assets/app-tour.gif)

<a id="one-prompt-setup"></a>

## Quick start

**Language support.** The workspace is in Simplified Chinese. Local speech recognition defaults to Chinese (`zh`). The report prompt asks for Simplified Chinese even if you change the transcription language. There is no English report setting.

The sidebar shows **资源管理** (Media library), **分析报告** (Reports), **模拟面试** (Mock interview) and **任务中心** (Task Center).

For an assistant with local terminal access. The default report uses a remote model that may receive transcript and résumé excerpts and incur charges. Use only authorized material.

```text
Set up https://github.com/wind127/InterviewPilot locally, return the workspace URL and API status, then use only an approved clip and model to check the backends, nonempty Q&A and a timestamp against the recording, marking any untested steps.
```

### Docker setup

Use Git and Docker Compose on a trusted network. The default ports are `5173` and `8000`. [No Docker?](#native-local-setup)

```sh
git clone https://github.com/wind127/InterviewPilot.git
cd InterviewPilot
docker compose build
```

If missing, copy [apps/api/.env.example](apps/api/.env.example) to `apps/api/.env`. Keep `RETRO_STRICT_REAL_QA=true`. To check startup alone, leave the key blank in a fresh install. For a report, set `RETRO_API_KEY` locally for the default [DeepSeek](https://api-docs.deepseek.com/) model, or supply your compatible `RETRO_API_BASE` and `RETRO_LLM_MODEL` too. After changing settings, repeat the launch command.

```sh
docker compose --env-file apps/api/.env up -d
```

**Check the installation.** Open [the workspace](http://localhost:5173) and confirm [API status](http://localhost:8000/) returns `"status":"ok"`. You can check both before entering a model key.

<a id="verify-report"></a>

**Verify a report.** Once you have permission to use the selected model and clip, upload a short MP4 with clear Mandarin Q&A in **资源管理** (Media library). The first transcription downloads the speech model.

1. Find the job in **任务中心** (Task Center). A status of `completed` tells you the job finished. Check the result separately.
2. In **分析报告** (Reports), find a question with a nonempty answer. Select its timestamp and compare the transcript with what you hear at that point in the original clip.
3. In the [local API docs](http://localhost:8000/docs), run `GET /api/v1/assets/current`. Find your clip in `recordings` and copy its `latest_job.job_id` into `GET /api/v1/jobs/{job_id}`. In the response, check `provider_backends`. For the default setup, `asr` starts with `local-faster-whisper:` and `report_synthesizer` is `llm-cloud`.

If you see `dummy`, `rule-fallback` or empty Q&A, check the audio and model settings. A local test without a key produced a question and answer but reported `rule-fallback`. That run did not verify the cloud model.

<details>
<summary>Verify the backends, restart or use prebuilt images</summary>

### Personal deployment

1. Prefer Docker Compose on a trusted network. Without a running Docker engine, follow [Native local setup](#native-local-setup) and keep existing `apps/api/data/`, model caches and configuration. Prompt locally only for missing model settings; never paste secrets into chat or logs. Complete the build and local transcription check before configuring a key.
2. Open the [workspace](http://localhost:5173). With permission to call the model, process a nonsensitive MP4 with clear Mandarin questions and answers. The first transcription downloads the speech model. Do not scan private recordings on your own; ask for a clip if none is provided and mark unverified steps clearly.
3. Follow the [report checks](#verify-report) above for both Docker and native installs. Record which backends ran and whether the answer matches the clip. If the model returned an empty result, check its permissions and response format before retrying.
4. Share the workspace URL, data directory and restart steps.

**Or skip local builds with prebuilt GHCR images** (`ghcr.io/wind127/interviewpilot-api:latest` & `ghcr.io/wind127/interviewpilot-web:latest`):

```sh
docker compose -f docker-compose.ghcr.yml --env-file apps/api/.env up -d
```

Re-run the `up -d` command after changing `.env`. Use `docker compose stop` and `docker compose start` for daily use. Recordings, SQLite data and speech models live in `apps/api/data/`; stop the service and back up that folder before migrating.

[Upload flow preview](docs/assets/upload-flow.png) · [Report view preview](docs/assets/report-view.png)

</details>

## Rehearse one answer

1. **Hear what you actually said.** In **分析报告** (Reports), choose **有引用** (With citations) and click a question or timestamp to inspect the transcript. Speaker roles are inferred, so check the context first.
2. **Re-answer in 60 seconds.** Under **本场练习** (Practice this session), pick a topic and cover the baseline, your own action and the measurable result. Draft in text or answer aloud. If a metric is missing, state what evidence you could verify.
3. **Take the follow-up.** Click **进入追问** (Show follow-up). Check the card criteria and select **再练一次** (Try again) or **已做到** (Met the criteria). Expand earlier interviews to compare how you handled the same recurring theme.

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

Set `RETRO_API_KEY` in `apps/api/.env` or in the current shell. Both scripts pass the file to Compose and preserve existing settings. Shell variables take precedence. Keep secrets out of chat and command history.

Windows PowerShell:

```powershell
powershell -NoProfile -File scripts/one-click-deploy.ps1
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

Both ASR and LLM backends are pluggable providers. **任务中心** (Task Center) displays live stages, elapsed time, active backend and estimated remaining time.

- [System architecture](docs/architecture/system-architecture.md)
- [Release checklist](docs/release-checklist.md)
- [v1.0.0 release notes](docs/release-notes-v1.0.0.md)
- [Development log (Chinese)](docs/development-log.zh-CN.md)
- [Contributing](CONTRIBUTING.md)

## License

MIT ([LICENSE](LICENSE))

[![Local ASR](https://img.shields.io/badge/asr-local--first-007f72?style=flat-square)](#docker-setup) [![Python + React](https://img.shields.io/badge/stack-Python%203.10%2B%20%7C%20React-3265bc?style=flat-square)](#native-local-setup) [![Release v1.0.1](https://img.shields.io/badge/release-v1.0.1-2b7a4b?style=flat-square)](https://github.com/wind127/InterviewPilot/releases/tag/v1.0.1) [![MIT](https://img.shields.io/badge/license-MIT-536579?style=flat-square)](LICENSE) [![CI](https://github.com/wind127/InterviewPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/wind127/InterviewPilot/actions/workflows/ci.yml)
