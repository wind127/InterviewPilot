# Demo 资产说明

用于 README 展示的截图与动图统一放在：`docs/assets/`。

## 当前资产清单

- `resource-management.png`（资源管理）
- `report-view.png`（分析报告）
- `mock-interview.png`（模拟面试）
- `task-center.png`（任务中心）
- `app-tour.gif`（流程动图）

## 生成命令（Windows PowerShell）

```powershell
.\apps\api\.venv\Scripts\python.exe .\scripts\capture_demo_assets.py
```

> 运行前请先停止本地已占用的 `8000/5173` 服务（如旧版 docker / npm dev），避免截到旧页面。

## 生成说明

- 脚本会自动启动本地前后端并写入匿名演示数据。
- 截图使用 Edge Headless。
- 脚本已内置 `--headless=new` -> `--headless` 回退逻辑，并使用临时 Edge Profile，提升 Windows 兼容性。
- 会自动生成旧文件名兼容副本（`upload-flow.png`、`dashboard-overview.png`），用于历史链接兼容。
