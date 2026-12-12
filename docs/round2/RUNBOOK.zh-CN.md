# 复现猫言第二轮

完整源码包或 Git 检出包含证据、实验和测试。wheel 提供 awlp 运行库。所有命令从仓库根目录启动，推荐 Python 3.11 或 3.13。Windows PowerShell 可先设置环境。

~~~powershell
$env:PYTHONPATH="src;."
$env:OPENBLAS_NUM_THREADS="1"
$env:PYTHONUTF8="1"
~~~

## 只读检查与本地复算

~~~sh
python -m pip install -e ".[security,round2]"
python -m unittest discover -s tests -v
python -m experiments.round2 --help
python -m experiments.round2 report --run experiments/results/round2-dev114
~~~

发布数据清单见 [round2-dev114.json](../../experiments/results/round2-dev114.json)。其中 files 的相对路径均以 round2-dev114/ 为根。pristine.log 为固定提交导出目录的回归，verified.log 为新版本回归。3.log 与 4.log 对应 baseline.json 中的两条证据命令，带本地安装路径的完整 pip 日志仅保留摘要。

report 将在指定目录重建 CSV、JSON、声学图和 development.md。如要保留原始签名，先复制结果目录再运行。期望 digital_reference 6/6，simulated_channel 118/150，transport 24 条。analyze 只复算数字表。模型和实机无数据时不作图、不填 0。

## 从头生成

完整应用校验需已装 Node、Playwright Chromium。若还没有浏览器，运行 python -m playwright install chromium。仅校验历史音频及频谱时可省略 --sdk。每次使用新的本地目录。至少留出 2 GB 可用空间。

~~~sh
python -m experiments.round2 prepare --run runs/round2/release
python -m experiments.round2 audit --sdk --run runs/round2/release
python -m experiments.round2 run --stage offline --backend substitute --run runs/round2/release
python -m experiments.round2 plan --run runs/round2/release
python -m experiments.round2 analyze --run runs/round2/release
python -m experiments.round2 report --run runs/round2/release
~~~

audit 执行旧证据核验与另目录回放，从四个原录音重建字典音节。--sdk 直接校验随仓库发行的 ZIP，再跑 11 个情绪案例。offline 运行 24 个请求、旧版两端替身及 D0/D1，并生成硬件时长计划。声卡不参与。开发目录含完整 WAV、模型替身调用和原始证据。发布版保留选定 JSON、CSV、哈希及可复现代码。音频证据另打包。私有种子、确认侧答案和系统路径不发布。新建确认候选时哈希自然变化。

## 真实阶段

先阅读[预注册草案](PREREGISTRATION.md)、[计量](METERING.md)、[尚缺条件](BLOCKERS.md)。仅在本地新运行目录执行 prepare，复制 round2_config.template.json 至 runs/local.json。A、B 需要各自的 provider、family、id、snapshot、family_evidence、endpoint_sha256、price、max_micros、enforced_ceiling_evidence、context_limit。price 是带日期、币种和来源的公开价目快照。默认 usage_schema 为 chat_completions。凭据只放 R2_A_KEY、R2_B_KEY，端点放 R2_A_URL、R2_B_URL，配置中只写 URL 的 UTF-8 SHA-256。两个端点均须 HTTPS，无用户信息、查询或片段。只在核验单次强制账单上限及得到明确授权后填写 currency 与 cap_micros。切勿把密钥、带签名的地址或私有材料写入价格说明。

~~~sh
python -m experiments.round2 plan --config runs/local.json --run runs/round2/private
python -m experiments.round2 freeze --stage pilot --config runs/local.json --run runs/round2/private
python -m experiments.round2 run --stage pilot --backend model --config runs/local.json --run runs/round2/private --sha256 PILOT_DIGEST
python -m experiments.round2 freeze --stage confirmatory --config runs/local.json --run runs/round2/private
python -m experiments.round2 run --stage confirmatory --backend model --config runs/local.json --run runs/round2/private --sha256 CONFIRM_DIGEST
~~~

DIGEST 用对应 freeze 显示并独立保存的摘要替换。冻结要求干净的 Git 检出并记录整个 commit、私有清单、调度、版本及计划。程序不能自行鉴定供应商训练谱系。仅在已人工核验并完成 pilot 评审后运行确认。模型结果自动写各阶段 results.json，逐调用以 calls/ 下快照为准。--resume 只允许原计划未启动部分，已结束条目含失败直接沿用。已开始而无最终记录的 pending 项停机核账，无自动重发、无可假定的服务商幂等性。请求与回包仅本地存档。超出 64 KiB 的回包按上限截断并标记。保留未知用量预扣。

实机录音、导入、盲扫、冻结哈希和评分使用 [HARDWARE_HANDOFF](HARDWARE_HANDOFF.zh-CN.md) 的独立入口。run --stage acoustic 仅检查既有评分文件，没有录音时返回 BLOCKED，不能让两台机器在同一条命令中自动建立可信的物理路线。
