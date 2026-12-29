# InterviewPilot · 拿自己的面试录屏练下一轮

[English](README.md) · **简体中文** · [一键部署](#一键部署) · [看工作台演示](docs/assets/app-tour.gif) · [比较多场面试](#比较历史复盘)

**00:15，你说转化率提高了。面试官追问，多少是你的功劳？**

准备下一轮面试时，用 InterviewPilot 在本机转写录屏，从复盘报告点回当时的回答，挑出最难解释的一句话，重答 60 秒，再和上一场对照。

[![合成案例。00:15 的回答只提到转化率提高，练习卡让求职者区分自己的贡献与同期活动的影响。点击看工作台实录。](docs/practice.png)](docs/assets/app-tour.gif)

<a id="一键部署"></a>

## 快速开始

**语言支持**　工作台使用简体中文。本地语音转写默认识别中文（`zh`）。即使更改转写语言，报告提示词仍要求模型用简体中文撰写，目前没有英文报告选项。

侧栏依次为「资源管理」「分析报告」「模拟面试」「任务中心」。

发给能使用本机终端的 AI 助手。默认的报告模型会收到相关转写文本和简历片段，可能收费。请仅使用获准处理的资料。

```text
请在本机部署 https://github.com/wind127/InterviewPilot，返回工作台地址和 API 状态，仅在片段和模型均获授权后核对实际后端、非空问答和时间戳对应的原声，并列出未验证项。
```

### Docker 部署

需 Git 和 Docker Compose，默认开放 `5173`、`8000` 端口，请在可信网络运行。[没有 Docker 时按本机安装](#本机安装)。

```sh
git clone https://github.com/wind127/InterviewPilot.git
cd InterviewPilot
docker compose build
```

如还没有 `apps/api/.env`，复制 [apps/api/.env.example](apps/api/.env.example) 为该文件。保留 `RETRO_STRICT_REAL_QA=true`。全新安装只检查启动时可以留空密钥。生成报告前，在本机填入默认 [DeepSeek](https://api-docs.deepseek.com/zh-cn/) 服务的 `RETRO_API_KEY`。使用其他兼容服务时同时填写 `RETRO_API_BASE` 和 `RETRO_LLM_MODEL`。更改配置后重新运行启动命令。

```sh
docker compose --env-file apps/api/.env up -d
```

**先检查安装。** 打开[工作台](http://localhost:5173)，确认 [API 状态](http://localhost:8000/) 返回 `"status":"ok"`。这两项可以在填写模型密钥前核对。

<a id="verify-report"></a>

**再验收报告。** 片段和模型均获授权后，在「资源管理」上传一段普通话问答清晰的短 MP4。首次转写会下载语音模型。

1. 在「任务中心」找到对应任务。`completed` 只表示任务结束，报告还需要单独核对。
2. 在「分析报告」找到至少一组问题和非空回答。点时间戳查看转写，再回听原片的同一时刻，核对原话。
3. 在[本机 API 文档](http://localhost:8000/docs)里运行 `GET /api/v1/assets/current`，在 `recordings` 中找到这段录屏，把它的 `latest_job.job_id` 填入 `GET /api/v1/jobs/{job_id}` 查询。查看结果中的 `provider_backends`，默认的 `asr` 应以 `local-faster-whisper:` 开头，`report_synthesizer` 应为 `llm-cloud`。

若出现 `dummy`、`rule-fallback` 或空问答，先排查录音和模型配置。一次未填密钥的本机测试生成了一组问答，但报告后端显示 `rule-fallback`。这次运行无法证明云端模型已接通。

<details>
<summary>核对转写和报告模型、重启服务或使用预构建镜像</summary>

### 正式部署

1. 优先使用 Docker Compose。没有 Docker 引擎时按[本机安装](#本机安装)启动工作台，保留 `apps/api/data/`、模型缓存和配置。只在缺少所选服务的配置时提醒用户在本机填写，勿把密钥贴到聊天或日志。先完成不依赖密钥的构建和本地转写准备。
2. 打开[工作台](http://localhost:5173)，在用户允许调用模型后，用一段含清晰中文问答的无敏感内容 MP4 验证转写与报告。首次转写需要下载语音模型。不要自行读取私人录屏。缺少合适素材时提示选择，标明尚未验证的步骤。
3. Docker 和本机安装都按上方[报告验收步骤](#verify-report)检查，记录实际使用的后端以及回答与原片是否一致。模型返回空结果时，先核对调用权限和返回格式，再重试。
4. 返回网址、实际数据目录和重启命令。以后可在「资源管理」上传获准使用的 MP4，处理结束后查看「分析报告」。

**免本机构建，直接拉取 GHCR 预构建镜像**（`ghcr.io/wind127/interviewpilot-api:latest` 与 `interviewpilot-web:latest`）：

```sh
docker compose -f docker-compose.ghcr.yml --env-file apps/api/.env up -d
```

[API 状态](http://localhost:8000/) 应显示 `"status":"ok"`。配置改动后重跑上面的启动命令。日常停止与恢复用 `docker compose stop` 和 `docker compose start`。录屏、数据库和模型默认在 `apps/api/data/`，迁移前先停止服务并备份整个目录。

[上传示例](docs/assets/upload-flow.png) · [报告示例](docs/assets/report-view.png)

</details>

## 再答一次，练到能解释为止

1. **先听清问题。** 在「分析报告」按「有引用」筛选，点题号或时间段回到对应转写。说话人由程序推断，先核对角色和上下文。
2. **试着重答。** 在「本场练习」选择主题，用 60 秒说明起点、行动和结果。可以先写草稿，也可以直接口述。图中是合成案例，缺少数字时应说明能查到什么证据。
3. **接住追问。** 点「进入追问」，对照卡片标准选「再练一次」或「已做到」。遇到反复出现的主题，展开以前的原话，比较两次回答。

练习只取可唯一定位到本场候选人发言的改进意见。同一录屏内切换问答视图会保留草稿，点引用会切到整理后的对应片段。切换报告或刷新会清空草稿和自评。达标数由你自己判断。

<details>
<summary>报告怎样处理证据不足的意见</summary>

报告和 Markdown 导出使用相同的分类与去重规则。只有明确的正面评价匹配到候选人回答后才可能列为亮点。模型不可用或使用演示转写时，展示自查练习。引用能帮你找到原话，评价是否合理仍需自己判断。

[离线评测与复跑方法](evals/QUALITY.md)使用合成案例检查重复改进主题的识别。

</details>

## 比较历史复盘

同一录屏只计一次。题号重复的报告会排除，空白原话、负时间或同题同一时间对应多条原话的意见也会跳过，以便每条趋势链接都能定位到一处回答。

在“分析报告”选择一场有有效转写引用的录屏，再从“历史表现对比”选择更早的一场，或最近至多五场。排序使用上传时间，可能与面试发生日期不同。仅在选择后读取所选报告，不发送给模型。自查、旧版及缺少有效引用的场次不计入。

条形表示有意见引用候选人原话的题数占比。亮点与待改进分别按题去重。同一题可同时出现两种意见。展开“多场提到的改进主题”可逐场跳回原文。关键词匹配可能遗漏同义表达，题目难度也可能不同，请结合实例判断变化。前端逻辑测试可在仓库根目录运行 `node --test apps/web/tests/*.test.mjs`。

## 其他启动方式

<details>
<summary>使用仓库内的启动脚本</summary>

在 `apps/api/.env` 或当前终端设置 `RETRO_API_KEY`。两个脚本都会把配置文件传给 Compose，保留已有设置。终端环境变量优先。密钥不要写进聊天或命令历史。

Windows PowerShell

```powershell
powershell -NoProfile -File scripts/one-click-deploy.ps1
```

macOS / Linux

```bash
bash scripts/one-click-deploy.sh
```

</details>

### 本机安装

没有 Docker 时，可用 Python 3.10+ 和 Node.js 20+。需要视频抽帧时请在本机安装 FFmpeg 并加入 PATH。首次按上方命令克隆并进入仓库，跳过 Docker 步骤。在 PowerShell 运行下面的命令，按上文配置 `apps/api/.env`。保留已有文件，使用 DeepSeek 旧配置时请先对照[模型名](https://api-docs.deepseek.com/zh-cn/)核对 `RETRO_LLM_MODEL`。

```powershell
cd apps/api
if (!(Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -e ".[local-asr]"
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn retro_app.main:app --host 127.0.0.1 --port 8000
```

另开终端，在仓库根目录启动前端。

```powershell
npm ci
npm run dev:web
```

打开 [工作台](http://localhost:5173) 和 [API 状态](http://127.0.0.1:8000/)，按「正式部署」第 2 至 4 步验收。两个终端各按 Ctrl+C 即可停止。以后在对应目录重跑每段最后一行即可，数据仍在 `apps/api/data/`。

## 文档与社区

语音识别和语言模型都使用可替换的 Provider。任务中心展示处理阶段、耗时、执行器和预计剩余时间。

- [开发日志](docs/development-log.zh-CN.md)
- [系统架构](docs/architecture/system-architecture.md)
- [发布清单](docs/release-checklist.md)
- [v1.0 发布说明](docs/release-notes-v1.0.0.md)
- [贡献指南](CONTRIBUTING.md)

## License

MIT ([LICENSE](LICENSE))

[![本地转写](https://img.shields.io/badge/asr-local--first-007f72?style=flat-square)](#docker-部署) [![Python + React](https://img.shields.io/badge/stack-Python%203.10%2B%20%7C%20React-3265bc?style=flat-square)](#本机安装) [![Release v1.0.1](https://img.shields.io/badge/release-v1.0.1-2b7a4b?style=flat-square)](https://github.com/wind127/InterviewPilot/releases/tag/v1.0.1) [![MIT](https://img.shields.io/badge/license-MIT-536579?style=flat-square)](LICENSE) [![CI](https://github.com/wind127/InterviewPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/wind127/InterviewPilot/actions/workflows/ci.yml)
