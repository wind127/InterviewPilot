# InterviewPilot · 面试复盘助手

**“改版后转化率提高了一些。”如果面试官追问，这里面有多少是你的贡献？**

用自己说过的话练下一轮面试。InterviewPilot 从录屏整理问答，把改进建议连回原话，还能对照多场面试里反复出现的问题。

[开始部署](#docker-部署) · [浏览界面](docs/assets/app-tour.gif) · [比较历史复盘](#比较历史复盘) · [English](README.en.md)

![合成案例中，同一问题在两场面试出现。候选人重答、接受追问，再根据证据自评](docs/practice.png)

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

## Docker 部署

准备 Git、Docker Compose 和 DeepSeek API 密钥。录屏、简历和模型缓存默认保存在本机。**使用远程模型生成报告时，相关文本会发给模型服务。** 请先确认材料可以用于分析，首次体验建议使用虚构资料。

```bash
git clone https://github.com/wind127/InterviewPilot.git
cd InterviewPilot
```

复制 [apps/api/.env.example](apps/api/.env.example) 为 `apps/api/.env`。如果已有配置，直接编辑原文件，保留自己的设置。填好以下三项，不要提交密钥。

```dotenv
RETRO_API_BASE=https://api.deepseek.com/v1
RETRO_API_KEY=<YOUR_DEEPSEEK_KEY>
RETRO_LLM_MODEL=deepseek-chat
```

在仓库根目录启动，显式让 Compose 读取刚才的配置。

```bash
docker compose --env-file apps/api/.env up -d --build
```

打开 [Web 工作台](http://localhost:5173) 或 [API 文档](http://localhost:8000/docs)。停止服务运行 `docker compose down`。

<details>
<summary>使用仓库内的启动脚本</summary>

如果已在当前终端设置 `RETRO_API_KEY`，也可以按系统选择脚本。脚本会更新本地配置，使用默认 DeepSeek 地址和模型。

Windows PowerShell

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/one-click-deploy.ps1
```

macOS / Linux

```bash
bash scripts/one-click-deploy.sh
```

</details>

## 本地开发

后端：

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\activate
pip install -e .[dev,local-asr]
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# 启动前在 .env 中配置模型密钥
uvicorn retro_app.main:app --reload --port 8000
```

前端：

```powershell
cd apps/web
npm install
npm run dev
```

## 文档与社区

语音识别和语言模型都使用可替换的 Provider。任务中心展示处理阶段、耗时、执行器和预计剩余时间。

- [开发日志](docs/development-log.zh-CN.md)
- [系统架构](docs/architecture/system-architecture.md)
- [发布清单](docs/release-checklist.md)
- [v1.0 发布说明](docs/release-notes-v1.0.0.md)
- [贡献指南](CONTRIBUTING.md)

## License

MIT ([LICENSE](LICENSE))
