# 发布检查清单（当前版本）

## 必查项

- [ ] README（中英）与当前产品一致（资源管理 / 分析报告 / 模拟面试 / 任务中心）
- [ ] `LICENSE`、`CONTRIBUTING.md` 可访问且无乱码
- [ ] `apps/api/.env.example` 与 DeepSeek 必填策略一致
- [ ] 一键部署脚本可运行（Windows 建议 `-NoProfile`）
- [ ] `docker compose up -d --build` 可成功启动
- [ ] 后端测试通过：`pytest -q apps/api/tests`
- [ ] 前端构建通过：`npm run build`
- [ ] API 文档可访问：`http://localhost:8000/docs`
- [ ] 演示截图链接有效（`docs/assets/*`）
- [ ] `docs/regression` 未提交真实回归产物
- [ ] 仓库与提交记录中无真实密钥、真实简历、真实录屏文件名

## 推荐项

- [ ] GitHub Release 附带 `app-tour.gif`
- [ ] Issue / PR 模板可用
- [ ] 分支列表仅保留 `main`（如有需要）
