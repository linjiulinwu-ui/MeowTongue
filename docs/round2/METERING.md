# 双端调用与账本

## 离线复验

在仓库根目录中使用已安装项目依赖的 Python 3.11+，在 PowerShell 中运行以下命令。每次运行给原件使用新目录。

~~~powershell
$env:PYTHONPATH='src;.'
.venv/Scripts/python -m unittest discover -s tests -p 'test_round2_telemetry.py' -v
.venv/Scripts/python -m unittest discover -s tests -p 'test_blind_model*.py' -v
.venv/Scripts/python experiments/run_blind_models.py --backend substitute --n 1 --seed 20261212 --jobs 1 --capture-dir runs/round2/check-raw --out runs/round2/check.json
~~~

预期两组单测通过。旧 runner 的替身在第一次提议时故意给出错误格式。检查两端的 calls.jsonl 及各自 metrics.json，应保留拒绝、修复和后续选择，Token 留空。替身通过显式本地函数处理与 HTTP 相同的请求正文，不能收到认证头。这是旧语料的接线检查。它不进入第二轮确认集。

## 三种视图和证据边界

* 语义由旧版分角色任务、已确认定义和八项检查描述。模型选择言语行为，规则引擎从本地事实求值。旧评分器在有限基底上校验等价性和证明。只在 PCM 两端一致后评分。程序给出的 conclusion、proof、need 会进入工具辅助历史。
* 传输使用现有 AWLP 编码及数字 PCM。验证后的两个方向按 trial 保存为 WAV 并记录 SHA-256。中继在验证前退出时可能没有 WAV，调用账仍独立保存。此路径没有经过空气、扬声器或麦克风。
* 模型每次可见 system、intent、最近八个 history 条目及 catalog。密钥只从环境传入 HTTP 客户端。旧 runner 的两组环境前缀为 AWLP_LLM_ 与 AWLP_PEER_LLM_，必须分别提供 URL、MODEL。两组 KEY 分离，任一端都不会回退到另一端。模型名不能单独证明家族。旧入口的真实模式记 legacy_model，仅供兼容诊断，未接入正式冻结与预算。正式试验使用第二轮入口。
* compare_costs 的自然语言和 JSON 由已验证的同一轨迹重述，标记 serialization_replay。只有 observed_pcm_exchange 行可关联原模型用量。acknowledged_turns 是已确认的行为数，useful_turns 仅保留为兼容别名。成功任务数另按全部检查判定。

## 逐次原件与计量约定

Meter.chat 接收本次独立的 call 字典，先写 calls/ 中的待处理快照，再保存 model_requests/ 中的请求正文，通过预检和预算预扣后才允许发送。返回时保存 model_responses/ 中的原始字节及 SHA-256，解析用量，记录配置与实际模型、端点摘要、供应商请求 ID、错误、UTC 时间和单调钟耗时。沿用旧客户端 64 KiB 上限，超过上限只保留前 65537 字节并标记 response_truncated。调用者校验行为后在 finally 调用 finish 更新快照与 calls.jsonl。旧 runner 退出时按开始时间从各端检查点重建索引。进程中断时优先审计独立快照与账本，未决请求不可自动重发。

不保存 HTTP 头集合或原始端点 URL。检测到已知密钥、端点或认证字段回显时，遮盖正文并中止该次调用，摘要对应落盘文件。原件仅供本地评估者使用。canary 命中使该次记录无效，未命中不能证明全面隔离。没有为纯 API 端开放文件工具。不得把此处的进程或目录分离当作操作系统权限隔离。

* chat_completions 契约规定 prompt_tokens 与 completion_tokens 已包括各自的子项。两者相加得到完整 Token，若提供 total_tokens 必须一致。缓存、推理和音频子项单独保留。
* exclusive_cache 用于明确规定输入不含缓存的适配器。完整输入是 input_tokens、cache_read_input_tokens、cache_creation_input_tokens 的和，输出取 output_tokens。两种契约均有离线测试向量。使用前必须核实具体服务版本和返回口径。这里没有接入厂商专属的原生消息协议。
* 原始 usage 独立保存。缺计数、不一致、负数或布尔值会使完整计量失效。缺匹配 tokenizer 时 estimated_tokens 留空。HTTP 错误或超时存在计费不确定性。已知调用的 Token 下界不作余额，完整统计需覆盖成功、拒绝、修复、转译和会话失败。每成功任务 Token 用所有已启动任务的两端调用总额除以完整成功任务数。零成功或账不全时不可定义。

## 预算与停机

Budget 使用共享 SQLite 文件和整数微货币单位。每次请求按冻结的供应商全包最坏金额在事务内预扣，累计预扣和已核清支出不能突破总授权。不得根据 Token 下界、平均费用或试跑均值释放额度。缺价格、可执行封顶依据、版本、授权或请求限制时应在正式入口阻塞。Meter 还检查输入正文长度、输出上限参数和实际返回的版本。通用客户端本身无法核实供应商是否真正执行封顶，必须由预注册和服务合同保证。

没有网络重试或跟随重定向。修复是另一次独立付费调用。超时、错误、未知 usage 和进程中断均保留原预扣。只有独立核清的实收金额才可传给 Budget.settle。传入 None 不释放额度。实收超过封顶会记入账本并阻断后续发送。没有供应商账单时，即使 Token 完整也不自动释放预扣。费用和 Token 分开报告。
