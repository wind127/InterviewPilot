# 开发日志（当前版本）

> 项目：InterviewPilot（面试复盘助手）  
> 维护者：Codex  
> 更新时间：2026-04-14

## 2026-04-14：发布前文档与隐私收敛

### 完成内容

- 文档口径统一为当前产品形态：`资源管理 / 分析报告 / 模拟面试 / 任务中心`
- 架构文档更新为当前链路：移除 OCR 与关键帧旧流程描述
- README（中英）统一为“Docker 优先 + DeepSeek 必填”说明
- 一键部署脚本收敛：未配置 `RETRO_API_KEY` 时直接提示并退出
- 回归产物目录隐私化：`docs/regression` 默认不提交真实回归输出
- 演示资产更新：`docs/assets` 对齐当前页面结构与命名
- 隐私信息修复：去除脚本中的个人简历文件名硬编码

### 关键变更

- 上传上限默认调整：`RETRO_UPLOAD_MAX_MB=4096`
- 默认模型配置调整：
  - `RETRO_API_BASE=https://api.deepseek.com/v1`
  - `RETRO_LLM_MODEL=deepseek-chat`
- 回归脚本新增匿名参数：
  - `--recording`
  - `--resume`

### 验证

- `python -m py_compile apps/api/src/retro_app/core/config.py`
- `python -m py_compile scripts/capture_demo_assets.py`
- `python -m py_compile scripts/run_real_recording_regression.py`
- `docker compose config`

## 当前发布建议

- 仅保留主分支 `main`
- 发布前再次执行：
  - README 链接检查
  - docs 目录隐私扫描
  - 一键部署端到端演练
