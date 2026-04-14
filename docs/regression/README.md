# docs/regression

本目录用于本地回归输出（JSON/Markdown 报告、问答产物等）。

为避免隐私信息泄露，仓库仅保留本说明文件，不提交真实回归结果。

如需本地验证，可执行：

```powershell
python scripts/run_real_recording_regression.py --recording resource/recording.mp4 --resume resource/resume.pdf
```

生成的文件会写入本目录，但默认被 `.gitignore` 忽略。
