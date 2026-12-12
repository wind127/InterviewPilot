# InterviewPilot（面试复盘助手）

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](apps/api)
[![Node](https://img.shields.io/badge/Node-20%2B-339933?logo=nodedotjs&logoColor=white)](apps/web)
[![Docker Ready](https://img.shields.io/badge/deploy-docker-blue?logo=docker)](docker-compose.yml)

把“简历 + 面试录屏 + 知识库”转成可执行复盘结果：真实问答、分析报告、模拟面试。

English version: [README.en.md](README.en.md)

![应用演示](docs/assets/app-tour.gif)

[离线评测与复跑方法](evals/QUALITY.md)覆盖识别重复改进主题，使用合成样例。

## 用原话练习下一次回答

打开有复盘意见的报告，在「本场练习」选择主题。先读带时间戳的原话，在草稿框重答或直接口述，再点「进入追问」，按卡片上的具体标准选择「再练一次」或「已做到」。点击问题编号可回到证据。 即使正在看「原始问答」，点击练习卡上的引用或复盘意见里的「查看转写」，也会切回「整理后」并聚焦对应片段。同一录屏内切换不会清空重答草稿。

选择较早的报告后，涉及多场的主题排在前面，可以展开对照原话。只从本场可唯一定位到候选人发言的改进意见生成练习，同一主题每场只计一次。关键词可能漏掉同义表达。达标数是自评，草稿和自评在切换报告或刷新时清空。

![合成示例中的重答、追问和自评](docs/practice.png)

## 核心特性

- 本地优先：录屏、简历、模型缓存默认保存在本地。
- 全流程闭环：资源管理 -> 分析报告 -> 模拟面试 -> 任务中心。
- 复盘核对：按“有引用”和“待核对”筛选意见。点击题号和时间段即可回到回答。角色由程序推断，引用不等于评价正确。
- 报告与 Markdown 使用相同的分类和去重规则。只有明确的正面评价匹配到候选人回答后才可能列为亮点。模型不可用或使用演示转写时，显示自查练习而非对个人表现的推断。
- 可观测任务：阶段、进度、耗时、执行器、预计剩余时间（ETA）一目了然。
- 可扩展架构：LLM / ASR Provider 可插拔替换。

## 比较历史复盘

同一录屏只计一次。题号重复的报告会排除，空白原话、负时间或同题同一时间对应多条原话的意见也会跳过，以便每条趋势链接都能定位到一处回答。

在“分析报告”选择一场有有效转写引用的录屏，再从“历史表现对比”选择更早的一场，或最近至多五场。排序使用上传时间，可能与面试发生日期不同。仅在选择后读取所选报告，不发送给模型。自查、旧版及缺少有效引用的场次不计入。

条形表示有意见引用候选人原话的题数占比。亮点与待改进分别按题去重。同一题可同时出现两种意见。展开“多场提到的改进主题”可逐场跳回原文。关键词匹配可能遗漏同义表达，题目难度也可能不同，请结合实例判断变化。前端逻辑测试可在仓库根目录运行 `node --test apps/web/tests/*.test.mjs`。

## Docker 部署（推荐，优先）

先完成配置：`apps/api/.env`（DeepSeek 必填）。

下面三种部署方式是并列关系，**任选其一**：

### 方式 A：Windows PowerShell 一键部署
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/one-click-deploy.ps1
```

### 方式 B：macOS / Linux 一键部署
```bash
bash scripts/one-click-deploy.sh
```

### 方式 C：手动 Docker Compose 部署
```bash
docker compose up -d --build
```

## DeepSeek API 配置（必填）

请在 `apps/api/.env` 至少配置以下字段：

```env
RETRO_API_BASE=https://api.deepseek.com/v1
RETRO_API_KEY=<YOUR_DEEPSEEK_KEY>
RETRO_LLM_MODEL=deepseek-chat
```

完整模板见：`apps/api/.env.example`

启动后访问：
- Web：<http://localhost:5173>
- API：<http://localhost:8000>
- API Docs：<http://localhost:8000/docs>

停止服务：

```bash
docker compose down
```

## 本地开发

后端：

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\activate
pip install -e .[dev,local-asr]
Copy-Item .env.example .env
uvicorn retro_app.main:app --reload --port 8000
```

前端：

```powershell
cd apps/web
npm install
npm run dev
```

## 文档与社区

- 开发日志：`docs/development-log.zh-CN.md`
- 系统架构：`docs/architecture/system-architecture.md`
- 发布清单：`docs/release-checklist.md`
- v1.0 发布说明：`docs/release-notes-v1.0.0.md`
- 贡献指南：[CONTRIBUTING.md](CONTRIBUTING.md)

## License

MIT ([LICENSE](LICENSE))
