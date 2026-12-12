# 2026 年 12 月 12 日 · 验证日志

| 工作 | 复现命令 | 实际输出摘要 |
| --- | --- | --- |
| 基线 | 在 198b96a 的独立导出中执行 python -m unittest discover -s tests -v | 381 项，OK |
| 原件 | python experiments/verify_meowtongue_evidence.py | 18 条 WAV，0010000080300250 |
| 重建 | python -X utf8 experiments/replay_ai_cat_exchange.py --out runs/round2/baseline-replay | 18 条载荷、指标与哈希通过 |
| 字典 | python -m experiments.round2 audit --sdk | 32 个公开 WAV，3,091 条 SDK 对照，11 条情绪往返 |
| 语料 | python -m experiments.round2 prepare | 24 条开发、240 条确认候选，另 48 条反事实 |
| 离线 | python -m experiments.round2 run --stage offline --backend substitute | 24 条正文一致，旧替身 2/2，D0 6/6，D1 118/150 |
| 复算 | python -m experiments.round2 report --run experiments/results/round2-dev114 | 核对规范帧、逐项失败与频带指标 |
| 新版 | python -m unittest discover -s tests -v | 408 项，OK |

命令各自使用的运行目录及哈希见[清单](../../experiments/results/round2-dev114.json)。真实模型与实机均待测。既有 AWLP 线路保持原样。

## 失败记录

在初次全量回归中 test_llm_contract 报错。HTTP 日志封装错误地在上下文进入前的对象上读响应，拿到的内容无法按 JSON 解析。定点复现后改用上下文返回的响应对象读取正文和头字段，未修改原测试。后续定点复测与完整回归均通过。勿绕过上下文读取响应。

数字信道的 32 次未恢复另见[失败目录](FAILURE_CATALOG.md)。不将重跑成功替换第一次结果。
