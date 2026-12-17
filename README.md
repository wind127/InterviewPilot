# InterviewPilot · Rehearse the follow-up

**“I redesigned checkout and conversion went up.” Would it have gone up anyway?**

[简体中文](README.zh-CN.md) · **[Quick setup](#docker-setup)** · [Watch the tour](docs/assets/app-tour.gif) · [Compare interviews](#compare-interviews)

Preparing for your next interview? Jump from a comment to the answer you gave on the recording. Try it again in 60 seconds, take a follow-up question and compare it with an earlier interview to see whether you keep skipping the same detail.

[![A practice card in Chinese links a sample answer at 00:15 to a follow-up about the candidate’s contribution.](docs/practice.png)](docs/assets/app-tour.gif)

## Docker setup

Give this prompt to an assistant with terminal access. The default setup transcribes audio locally. Remote analysis sends relevant transcript and résumé text to your provider and may incur charges.

```text
Use the README.md setup in https://github.com/wind127/InterviewPilot. Verify transcription and AI reports. Prompt me locally only for missing settings.
```

### Personal deployment

1. Use Git and Docker Compose on a trusted network. Without a running Docker engine, use the [native Windows setup (Chinese)](README.zh-CN.md#本机安装) and continue at step 3. Keep existing configuration and data. For a new install, run the commands below. Compose publishes ports 5173 and 8000.

```sh
git clone https://github.com/wind127/InterviewPilot.git
cd InterviewPilot
docker compose build
```

2. If missing, copy [apps/api/.env.example](apps/api/.env.example) to `apps/api/.env`. For [DeepSeek](https://api-docs.deepseek.com/), check `RETRO_LLM_MODEL` (default `deepseek-flash`) and set `RETRO_API_KEY` locally if needed. For another compatible provider also check `RETRO_API_BASE` and `RETRO_LLM_MODEL`. Keep `RETRO_STRICT_REAL_QA=true`. Never paste secrets into chat. Start with `docker compose --env-file apps/api/.env up -d`.
3. Check the [workspace](http://localhost:5173) and [API](http://localhost:8000/). With permission to call the model, process a nonsensitive MP4 with clear Mandarin questions and answers. The first transcription downloads the speech model. If a clip is needed, ask for one or mark the analysis as unverified.
4. Check `provider_backends` via [GET /api/v1/jobs/{job_id}](http://localhost:8000/docs). With the default setup, `asr` should start with `local-faster-whisper:` and `report_synthesizer` should be `llm-cloud`. Check answers against the transcript. Investigate dummy output, rule fallback or missing answers even if the job completed.
5. Share the workspace URL, data folder and restart steps. Use `docker compose stop` and `docker compose start` for daily use. Repeat the `--env-file` command after changes. Back up `apps/api/data/` before moving installations.

## Rehearse one answer

1. Open a report and choose a comment with a citation. Check the speaker and the surrounding transcript. Speaker roles are inferred.
2. Pick a practice topic. Try explaining the baseline, your contribution and the result in 60 seconds. If you lack a number, say which evidence you could check.
3. Reveal the follow-up and assess your answer against the card. Expand earlier answers to compare how you handled the same topic.

Practice cards require an unambiguous link to a candidate statement. Drafts and self-assessments survive view changes in the same recording, but disappear when you switch reports or reload the page.

## Compare interviews

Choose an earlier report or compare up to five recent recordings by upload time. Each bar shows the share of questions with feedback linked to a candidate answer. One question can have both a strength and a suggestion. The comparison runs locally. Repeated themes use keyword matching and may miss paraphrases.

Reports and Markdown exports share classification and deduplication rules. Only explicit praise attached to a candidate answer qualifies as a strength. Demo transcripts and model fallback give you practice prompts. Review the evidence before relying on the assessment.

[API docs](http://localhost:8000/docs) · [Deployment scripts (Chinese)](README.zh-CN.md#其他启动方式)

<!-- 2026-12-17 · Codex 更新双语导航和部署链接 -->
<!-- 2026-12-15 · Codex 校订项目示例与本地部署说明 -->

[Architecture](docs/architecture/system-architecture.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
