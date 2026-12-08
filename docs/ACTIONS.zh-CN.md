# 带条件的行动请求

`logic.ask/1` 查询一个命题的证据。`logic.perform/1` 请求接收方在条件得到证实时执行它自己登记的动作。例如「如果录音室安静且空闲，预约 17 点」。接收方还会独立检查房间是否开放预约，以及时间是否在它允许的范围内。

## 请求与答复

请求使用 AWLP v1 的 `request`，`fields.action` 为 `logic.perform/1`。`fields.value` 包含 `do`、`args` 和可选的 `when`。`do` 是版本化动作名。`args` 是按角色名填写的参数对象，值为字符串或有符号 64 位整数。`when` 是没有自由变量的 [AWLP 逻辑公式](LOGIC.zh-CN.md)。省略时，发送方没有附加条件。可选的 `context` 引用上游消息。可选的 `x-awlp-lexicon` 由接收方核对共享词表指纹。

```json
{
  "version": 1,
  "id": 430,
  "kind": "request",
  "fields": {
    "action": "logic.perform/1",
    "value": {
      "do": "room.reserve/1",
      "args": {"room": "studio", "hour": 17},
      "when": ["and", ["quiet", "studio"], ["not", ["occupied", "studio"]]]
    }
  }
}
```

接收方按自己的知识库求值。先判断请求附带的条件，再判断接收方给这个动作登记的本地条件。每项都必须得到 `true` 才能执行。请求无法附加 `with` 临时假设。每次请求只求值一次，结果缺证据时，发送方可在核对后用新 ID 发起新请求。

| 答复 | 含义 |
|---|---|
| `ack`，`state=applied` | 动作已写入本地状态。`value` 由动作契约定义。 |
| `ack`，`state=blocked` | 条件未获充分支持。`value.check` 为 `requested` 或 `local`，`value.evidence` 包含四值判断和对应证据。 |
| `ack`，`state=unavailable` | 条件通过，但动作无法完成，例如该时间已预约。 |
| `error` | 请求结构、动作名、参数、公式或词表不受支持，或者消息 ID 被另一个请求使用。 |

所有答复的 `context` 都引用当前请求的 `id`。`blocked` 中的 `false`、`unknown` 和 `both` 分别表示被反驳、缺证据、证据冲突。脚本和 Agent 可以据此决定补资料、更换时间或停止。

## 重试与接入

参考实现将动作对 SQLite 的写入和回执存进同一个事务。同一数据库中的同一消息 ID 和同一规范请求会返还原回执。用同一 ID 发送不同请求会得到 `id-conflict`。动作异常时，已执行的 SQL 和未完成的回执一起回滚。发送端继续使用原请求重试即可找回已经提交的回执，包括答复 WAV 写入失败的情形。

应用在接收端用 `awlp.action_exchange.Action` 登记允许的动作、参数类型、本地条件和处理函数，并把它们传给 `Responder`。处理函数必须使用传入的数据库连接完成修改并交回结果。返回 `None` 会撤销处理函数的 SQL，并记录 `unavailable`。处理函数须将事务交给接收器管理。这个事务范围覆盖本地数据库。

接收账本应按可信对端或会话分开使用。猫声帧的 CRC 检测传输错误。它无法验证发送者身份。示例预约只修改本地演示数据库，集成其他系统时需由应用建立身份认证和访问策略。[项目安全说明](../SECURITY.md)

## 运行录音室演示

```sh
python examples/actions/demo.py
python examples/actions/demo.py --carrier natural-meow
```

同一段请求录音分别送入多个独立进程。每个接收进程从自己的资料文件取证。在允许案例中，接收方写入 `studio` 的 17 点预约。重启它再播放同一段录音会取回原回执。冲突、缺失和明确拒绝的案例各生成一份解释，并保留空日历。`decoded.json` 来自对返回 WAV 的解码和对演示日历的核对。

```sh
awlp-meow ask-action request.wav room.reserve/1 '{"room":"studio","hour":17}' --when 'quiet(studio) and not occupied(studio)' --id 430
python examples/actions/reservation.py request.wav reply.wav --knowledge examples/actions/available.json --ledger booking.db
awlp-meow decode reply.wav --carrier short-meow
```

## 紧凑正文

从 dev14 起，紧凑逻辑格式可用 MessagePack 数组 `[-4, id, do, args, when?, context?, fingerprint?]` 表示此请求，末尾仍带规范 AWLP 帧的四字节 CRC。尾部未提供的字段可省略。位置中间缺省用 nil 表示。`when` 使用现有的逻辑操作码，`fingerprint` 为 16 字节。接收端恢复出完整 AWLP v1 消息后再验证 CRC。[猫语码本](MEOW_CODEBOOK.zh-CN.md)
