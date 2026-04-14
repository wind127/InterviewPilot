# 系统架构（当前版本）

```mermaid
graph TD
  U["Web 前端（资源管理 / 分析报告 / 模拟面试 / 任务中心）"] --> API["FastAPI 服务"]
  API --> DB[(SQLite)]
  API --> FS[(本地文件存储)]
  API --> REG["插件注册中心"]

  REG --> ASR["ASR Provider（local_faster_whisper）"]
  REG --> LLM["LLM Provider（DeepSeek OpenAI-compatible）"]
  REG --> RP["Resume Parser"]
  REG --> QA["QA Structurer"]
  REG --> RS["Report Synthesizer"]

  API --> WK["分析 Worker"]
  WK --> DB
  WK --> FS
```

## 说明

- 当前主链路不包含 OCR 模块。
- 问答切分与报告合成依赖 LLM（DeepSeek API）。
- 录屏文件、模型缓存、报告产物均默认本地保存。
