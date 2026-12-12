# 失败记录与最小复现

先按 [运行说明](RUNBOOK.zh-CN.md) 完成 offline，或直接下载本版数字音频证据包。第一行命令从原始 JSON 列出所有失败，第二行对第一条重混响 WAV 重新盲扫。在源仓库根目录执行，解压后的 digital 放在 runs/round2/release/ 内。

~~~sh
python -c "import json,pathlib; x=json.loads(pathlib.Path('experiments/results/round2-dev114/acoustic.json').read_bytes()); print([(r['file'],r['factor'],r['value']) for r in x['trials'] if not r['exact']])"
python -c "from experiments.round2.acoustic import scan; from pathlib import Path; print(scan(Path('runs/round2/release/digital/0011.wav')))"
~~~

预期 32 条失败，0011.wav 返回空帧列表。所有未解出包保留在 PER 分母。失败发生在 WIRE_DECODE，扫描不到合法包，无法由此确定具体内部失锁点。

| 处理 | 未恢复 | 解释边界 |
| --- | ---: | --- |
| 重混响 | 6/6 | 使用给定四个回声抽头，未测真实房间 |
| 时钟 −500 ppm | 6/6 | +500 ppm 在这批包上通过，不能推广为对称容限 |
| 静音两个前导槽 | 6/6 | 预期拒绝的破坏试验，仍计入降质网格 |
| 删除 480 个样本 | 6/6 | 与等时擦除、插入零不同 |
| 0 dB 高斯噪声 | 5/6 | 单次噪声种子 |
| 首个正文槽静音 | 3/6 | 仅保护载体恢复全部三个包 |

最差的音节 miu 仍有 0.166628 的频带距离。现有四份源录音未覆盖其他个体或房间。优先补全新录音和 −500 ppm 附近的独立开发样本。确认前禁止用本表挑掉困难样本。

工程回归中，增加调用观测后使用上下文管理器外的响应对象，旧 test_llm_contract 失败。恢复读取进入上下文后返回的响应体，保留原测试。替身主动拒绝的第一次输出是修复路径检查，与该回归不同。
