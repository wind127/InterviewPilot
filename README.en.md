# InterviewPilot · Rehearse the follow-up

**“I redesigned checkout and conversion went up.” Would it have gone up anyway?**

Preparing for your next interview? Jump from a comment to the answer you gave on the recording. Try it again in 60 seconds, take a follow-up question and compare it with an earlier interview to see whether you keep skipping the same detail.

**[Quick setup](#docker-setup)** · [Watch the tour](docs/assets/app-tour.gif) · [Compare interviews](#compare-interviews) · [中文](README.md)

[![A practice card in Chinese links a sample answer at 00:15 to a follow-up about the candidate’s contribution.](docs/practice.png)](docs/assets/app-tour.gif)

## Docker setup

Paste this into an assistant with Docker access. You can open the workspace without a model key.

```text
Run https://github.com/wind127/InterviewPilot with Compose, check the UI and API and share the local URLs. Skip uploads.
```

Or run these commands with Git and Docker Compose on a trusted network. Compose publishes ports 5173 and 8000.

```sh
git clone https://github.com/wind127/InterviewPilot.git
cd InterviewPilot
docker compose up -d --build
```

Open the [workspace](http://localhost:5173) and look for `"status":"ok"` at the [API root](http://localhost:8000/). Stop both services with `docker compose down`.

**For model-generated reports**, copy [apps/api/.env.example](apps/api/.env.example) to `apps/api/.env` if missing. Set `RETRO_API_KEY` locally for the default DeepSeek provider and run `docker compose --env-file apps/api/.env up -d --build` from the repository root. Keep the key private. Local transcription downloads a model on first use.

Recordings, résumés and model caches stay on disk by default. **Remote model calls send relevant text to the provider.** Try synthetic material first and check consent before using real recordings.

## Rehearse one answer

1. Open a report and choose a comment with a citation. Check the speaker and the surrounding transcript. Speaker roles are inferred.
2. Pick a practice topic. Try explaining the baseline, your contribution and the result in 60 seconds. If you lack a number, say which evidence you could check.
3. Reveal the follow-up and assess your answer against the card. Expand earlier answers to compare how you handled the same topic.

Practice cards require an unambiguous link to a candidate statement. Drafts and self-assessments survive view changes in the same recording, but disappear when you switch reports or reload the page.

## Compare interviews

Choose an earlier report or compare up to five recent recordings by upload time. Each bar shows the share of questions with feedback linked to a candidate answer. One question can have both a strength and a suggestion. The comparison runs locally. Repeated themes use keyword matching and may miss paraphrases.

Reports and Markdown exports share classification and deduplication rules. Only explicit praise attached to a candidate answer qualifies as a strength. Demo transcripts and model fallback give you practice prompts. Review the evidence before relying on the assessment.

[API docs](http://localhost:8000/docs) · [Deployment scripts](README.md#其他启动方式)

<!-- 2026-12-15 · Codex 校订项目示例与本地部署说明 -->

[Architecture](docs/architecture/system-architecture.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
