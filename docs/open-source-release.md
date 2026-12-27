# 开源发布说明（当前版本）

本项目公开发布前，建议按以下流程做最终验收。

## 发布门槛

- [ ] 在本次声明支持的操作系统上验证 Docker 部署
- [ ] 核对模型配置说明，使用获准的测试素材和服务验证报告
- [ ] 运行前后端测试并完成构建
- [ ] 核对 `LICENSE`、`CONTRIBUTING.md` 和中英文 README
- [ ] 检查演示资产、回归目录和打包内容中的隐私信息

## 建议流程

1. 执行测试与构建

```powershell
apps\api\.venv\Scripts\python -m pytest -q apps/api/tests
npm ci
node --test apps/web/tests/*.test.mjs
npm run build:web
```

2. 新机器视角验证部署

```powershell
powershell -NoProfile -File scripts/one-click-deploy.ps1
```

3. 隐私检查

- `docs/assets` 仅保留匿名化演示图
- `docs/regression` 不提交真实回归产物
- 不提交真实简历、录屏、API Key

4. 发布稿准备

- 可基于 `docs/release-notes-v1.0.0.md` 生成 GitHub Release 文案
