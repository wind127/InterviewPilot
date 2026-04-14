# 数据流（当前版本）

```mermaid
graph LR
  R1["上传简历（PDF）"] --> P1["简历解析"]
  K1["上传知识库（TXT/MD）"] --> K2["知识条目提取与去重"]
  V1["上传录屏（MP4）"] --> J1["创建分析任务"]

  J1 --> W1["Worker 执行阶段"]
  W1 --> S0["upload"]
  W1 --> S1["transcribe（ASR）"]
  W1 --> S2["structure（问答切分/纠错）"]
  W1 --> S3["synthesize（分析报告）"]
  W1 --> S4["link（证据关联）"]
  W1 --> S5["mock_seed（模拟题种子）"]

  S5 --> REP["分析报告落库"]
  REP --> UI1["分析报告页"]
  REP --> UI2["模拟面试页（参数化生成）"]
  J1 --> UI3["任务中心（阶段/进度/耗时/ETA）"]
```

## 说明

- 任务阶段与前端任务中心保持一致：`upload -> transcribe -> structure -> synthesize -> link -> mock_seed`。
- 模拟面试支持结合简历、录屏问答、知识库三类上下文生成问题。
