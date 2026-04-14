# 开源发布说明（当前版本）

本项目公开发布前，建议按以下流程做最终验收。

## 发布门槛

- ✅ Docker 部署可一键启动（Windows / macOS / Linux）
- ✅ DeepSeek API 配置说明完整且可复现
- ✅ 前后端基础验证通过
- ✅ `LICENSE` / `CONTRIBUTING.md` / README（中英）齐全
- ✅ 演示资产与回归目录无隐私泄露

## 建议流程

1. 执行测试与构建

```powershell
apps\api\.venv\Scripts\python -m pytest -q apps/api/tests
cd apps/web
npm run build
```

2. 新机器视角验证部署

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/one-click-deploy.ps1
```

3. 隐私检查

- `docs/assets` 仅保留匿名化演示图
- `docs/regression` 不提交真实回归产物
- 不提交真实简历、录屏、API Key

4. 发布稿准备

- 可基于 `docs/release-notes-v1.0.0.md` 生成 GitHub Release 文案
