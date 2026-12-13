# InterviewPilot

**“Conversion went up after the redesign.” How much of that change can you attribute to your work?**

Practice the follow-up with the words you actually used. InterviewPilot links feedback to timestamped interview answers and highlights topics that keep coming up across recordings.

[Deploy locally](#docker-setup) · [Interface tour](docs/assets/app-tour.gif) · [中文](README.md)

![A sample practice card in Chinese shows the original answer, a rewrite, a follow-up and a self-check](docs/practice.png)

## Rehearse one answer

1. Open a report and choose a comment with a citation. Check the speaker and the surrounding transcript. Speaker roles are inferred.
2. Pick a practice topic. Try explaining the baseline, your contribution and the result in 60 seconds. If you lack a number, say which evidence you could check.
3. Reveal the follow-up and assess your answer against the card. Expand earlier answers to compare how you handled the same topic.

Practice cards require an unambiguous link to a candidate statement. Drafts and self-assessments survive view changes in the same recording, but disappear when you switch reports or reload the page.

## Compare interviews

Choose an earlier report or compare up to five recent recordings by upload time. Each bar shows the share of questions with feedback linked to a candidate answer. One question can have both a strength and a suggestion. The comparison runs locally. Repeated themes use keyword matching and may miss paraphrases.

Reports and Markdown exports share classification and deduplication rules. Only explicit praise attached to a candidate answer qualifies as a strength. Demo transcripts and model fallback give you practice prompts. Review the evidence before relying on the assessment.

## Docker setup

Use Git, Docker Compose and a DeepSeek API key. Recordings, résumés and model caches are stored locally by default. **Remote model calls send relevant text to the provider.** Start with synthetic material and check consent before using an actual recording.

```bash
git clone https://github.com/wind127/InterviewPilot.git
cd InterviewPilot
```

Copy [apps/api/.env.example](apps/api/.env.example) to `apps/api/.env` if needed. Set `RETRO_API_KEY` in that file. The template uses `https://api.deepseek.com/v1` and `deepseek-chat`. Keep the key out of version control.

```bash
docker compose --env-file apps/api/.env up -d --build
```

Open the [workspace](http://localhost:5173) or [API docs](http://localhost:8000/docs). Stop with `docker compose down`.

For the Windows and macOS/Linux deployment scripts, see the [deployment guide](README.md#docker-部署). Speech recognition and language model providers are replaceable.

[Architecture](docs/architecture/system-architecture.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
