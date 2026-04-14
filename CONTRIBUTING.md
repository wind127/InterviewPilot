# Contributing Guide

感谢你参与 InterviewPilot！

## 贡献方式

- 提交 Issue：反馈 bug、体验问题、功能建议。
- 提交 PR：修复问题、完善文档、实现新功能。

## 本地开发

### 1) 启动后端

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\activate
pip install -e .[dev,local-asr]
Copy-Item .env.example .env
uvicorn retro_app.main:app --reload --port 8000
```

### 2) 启动前端

```powershell
cd apps/web
npm install
npm run dev
```

## 提交前检查

```powershell
# API tests
apps\api\.venv\Scripts\python -m pytest -q apps/api/tests

# Frontend build
cd apps/web
npm run build
```

## 代码与文档约定

- 尽量保持小步提交，PR 只做一件事。
- 新功能请补充最小可复现测试或验证说明。
- 用户可见文案优先中文，命名与术语保持一致（如：知识库、分析报告、任务中心）。
- 不要提交真实隐私数据（简历、录屏、API Key）。

## Commit 建议

推荐使用 Conventional Commits：

- `feat:` 新功能
- `fix:` 问题修复
- `docs:` 文档更新
- `refactor:` 重构
- `test:` 测试调整
