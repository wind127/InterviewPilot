# InterviewPilot · 拿自己的面试录屏练下一轮

**「我重做了结算页，转化率提高了一些。」如果没有你的改动，转化率也会提高吗？**

准备下一轮面试，手里攒了几场录屏，却不知道该从哪一句练起？点报告里的时间戳，回到自己当时的回答。挑一句重答 60 秒，再接住一次追问。对照上次面试，就能看出自己是否又漏掉了同一个细节。

**[一键部署](#一键部署)** · [看工作台动图](docs/assets/app-tour.gif) · [比较多场面试](#比较历史复盘) · [English](README.en.md)

[![合成案例。00:15 的回答只提到转化率提高，练习卡让求职者区分自己的贡献与同期活动的影响。点击看工作台实录。](docs/practice.png)](docs/assets/app-tour.gif)

## 一键部署

复制给能操作 Docker 的 AI 助手。先启动空白工作台，查看界面无需模型密钥。

```text
用 Docker Compose 启动 https://github.com/wind127/InterviewPilot，验证网页和 API 后给我网址，不上传资料。
```

## Docker 部署

准备 Git 和带 Compose 的 Docker。在可信网络中运行，默认会发布 5173 和 8000 两个端口。

```sh
git clone https://github.com/wind127/InterviewPilot.git
cd InterviewPilot
docker compose up -d --build
```

进入 [Web 工作台](http://localhost:5173)，检查 [API 状态](http://localhost:8000/) 返回 `"status":"ok"`。首次构建需要下载镜像和语音识别依赖。用 `docker compose down` 停止。

### 生成模型报告

1. 将 [apps/api/.env.example](apps/api/.env.example) 复制为 `apps/api/.env`。若已有此文件，保留原配置。默认使用 DeepSeek，在本机填写 `RETRO_API_KEY`。不要把密钥发到聊天或提交到 Git。
2. 在仓库根目录执行 `docker compose --env-file apps/api/.env up -d --build` 载入配置。首次本地转写还需下载语音模型。
3. 先用虚构材料试跑。录屏、简历和模型缓存默认保存在本机，**远程模型会收到相关文本**。使用真实录屏前请确认已获许可。

[API 文档](http://localhost:8000/docs) · [上传示例](docs/assets/upload-flow.png) · [报告示例](docs/assets/report-view.png)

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

仅在当前终端已设置 `RETRO_API_KEY` 时使用。脚本会改写本地配置中的网关和模型为 DeepSeek 默认值，启动时从当前终端读取密钥。若密钥只保存在文件里，请用上方带 `--env-file` 的命令。

Windows PowerShell

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/one-click-deploy.ps1
```

macOS / Linux

```bash
bash scripts/one-click-deploy.sh
```

</details>

### 本地开发

后端需要 Python 3.10+。以下为 Windows PowerShell 示例。

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\activate
pip install -e .[dev,local-asr]
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# 启动前在 .env 中配置模型密钥
uvicorn retro_app.main:app --reload --port 8000
```

另开终端，在仓库根目录使用 Node.js 20+ 启动前端。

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

<!-- 2026-12-15 · Codex 校订项目示例与本地部署说明 -->

## License

MIT ([LICENSE](LICENSE))
