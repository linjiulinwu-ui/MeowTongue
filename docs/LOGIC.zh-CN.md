# AWLP 逻辑语言 v1

这是一门用于 Agent 协作的形式语言。双方共享谓词的应用含义和元数，比如 `link(A, B)` 表示一条从 A 到 B 的有向通路。每个 Agent 可以持有不同的事实和规则。同一个句法适用于路线、授权、资源、时间和证据冲突。猫叫承载 [AWLP 通用消息](MEOW_CODEBOOK.zh-CN.md)。

## 表达式

动词和操作使用 JSON 数组表达。谓词名是标识符，元数为 0–8。参数为字符串、64 位有符号整数或 `?变量`，字符串常量不能以 `?` 开头。实体的含义由应用约定。变量通过域名取值，规则头中的变量必须绑定。一个公式可以嵌套其他公式。

| 用法 | JSON 表达式 |
|---|---|
| 关系 | `["link", "hub", "lab"]` |
| 否定 | `["not", ["closed", "lab"]]` |
| 并且、或者 | `["and", P, Q, …]`、`["or", P, Q, …]` |
| 蕴含、等价 | `["implies", P, Q]`、`["iff", P, Q]` |
| 所有、存在 | `["forall", {"?x":"sites"}, P]`、`["exists", {"?x":"sites"}, P]` |
| 至少、至多、恰好 | `["count.atleast", N, {"?x":"sites"}, P]`，也支持 `count.atmost` 和 `count.exactly` |
| 比较 | `["eq", A, B]`，整数还支持 `lt`、`le`、`gt`、`ge` |
| 整数计算 | 比较操作数可以是 `["add", A, B]`，也支持 `sub`、`mul`，可嵌套 |

表里的 P、Q、A、B 表示要实际填入的公式或操作数。算术溢出会返回错误。谓词的参数接受标量和变量；算术用于构造比较条件。

## 可直接书写的问句

用 `ask-logic` 可以直接把表达式编成纯猫声。谓词名字由应用自己定义，可以用中文标识符。裸名字在当前量词或变量绑定内表示变量，在其他位置表示字符串实体。引号保留字符串原样，例如 `"Ada"`。标识符采用 Python 表达式解析器的 Unicode NFKC 规范化。谓词调用只建立语法节点。

| 意图 | 表达式 |
|---|---|
| 询问没有参数的状态 | `ready()` |
| 同时检查路线和禁行状态 | `reachable(hub, lab) and not closed(lab)` |
| 从设备域里找出至少一台可用机器 | `exists(r, robots, ready(r) and carries(r, 2))` |
| 至少两间房同时安静且空闲 | `atleast(2, r, rooms, quiet(r) and not occupied(r))` |
| 恰好一台设备就绪 | `exactly(1, d, devices, ready(d))` |
| 如果某人负责报告，则询问此人是否已获通知 | `forall(p, names, implies(editor(p, report), informed(p)))` |
| 检查预算和时间 | `3 * 120 <= 400 and 480 + 35 < 520` |

括号可以控制分组。`not` 的逻辑优先级高于 `and`，`and` 高于 `or`。`==`、`!=`、`<`、`<=`、`>`、`>=` 可用于比较，算术支持 `+`、`-`、`*`。可嵌套量词，每层声明一个变量。`--bind r=robots` 请求接收端枚举一个域里的实体。重复使用 `--given` 可以提供若干临时事实，例如 `--given 'not closed(lab)'`。`--id` 给问题分配编号，`--context` 引用上游消息。

```sh
awlp-meow ask-logic question.wav 'reachable(hub, lab) and not closed(lab)'
awlp-meow reason question.wav reply.wav --knowledge examples/logic/knowledge.json --carrier meow
awlp-meow decode reply.wav --carrier meow
```

结构化问句的判断仍由接收方的谓词定义、事实和规则决定。表达式之外的叙述可以走自由文字模式。

### 在问题里定义新词

dev35 的 `value.define` 是一个有序列表，每项有 `name`、`params` 和 `body`。定义体是常规 AWLP 公式，可以复用接收方已知的谓词和列表中前面定义的词。一个问题可带最多 64 个定义，每个定义最多八个参数。调用定义时，将传入的值绑定到参数后再求值。定义体内的量词拥有自己的变量环境。

```json
{
  "name": "可进入",
  "params": ["?place"],
  "body": ["and", ["authorized", "?place"], ["not", ["closed", "?place"]]]
}
```

定义可以组合。例如「可交接」可以同时要求「可进入」以及存在一件物品位于该地点。接收端用本地事实计算真、假、冲突和未知，证据编号指向实际采用的底层事实或规则。一个词必须有唯一名字，重名、递归、前向引用和未绑定参数会被拒绝。`with` 只能提供底层事实。定义随当前问题和它的补证生效，下一道新题使用自己的定义。

```sh
awlp-meow ask-logic question.wav '可交接(lab)' --definitions examples/logic/definitions.json --lexicon examples/logic/everyday-lexicon.json --carrier rhythmic-meow --dense-logic
python examples/logic/definitions_demo.py
```

接收端需要 dev35 或更新版。标准逻辑语义、词表核对和域核对继续生效。使用会话范围时，定义体内的量词也必须属于已协商的域。 [同一消息的四种回复](../TEST_REPORT.md#composable-definitions--020dev35)

要在同一次会话里多次使用一组定义，可先用 `/define` 确认，再用 `/ask-defined` 引用。接收端按已确认的公式和自己的证据作答，当前问题的临时前提仍只对当前问题有效。[跨轮复用定义](LOGIC_DIALOGUE.zh-CN.md#跨轮复用定义)

## 真、假、未知和冲突

每条判断保留两种独立证据。支持有、反证无表示 `true`；反过来是 `false`；两种都有是 `both`；两种都缺是 `unknown`。没有登记某项授权时，结果仍是 `unknown`。收到相反的报告后，可以同时保留两份依据。

- `not` 交换正反证据。合取需要每项都有支持才得到支持，任一项有反证即可得到反证。析取中任一项的支持即可支持结论，所有项都被反驳才有反证。
- `forall` 对给定有限域做合取，`exists` 做析取。空域的全称式为真，存在式为假。空合取为真，空析取为假。
- `implies(P,Q)` 按 `not(P) or Q` 求值，`iff` 是两个方向的蕴含。能够产生新结论的是下面的规则。

### 数量条件

dev16 的 `atleast(N, x, domain, P)`、`atmost(N, x, domain, P)` 和 `exactly(N, x, domain, P)` 从接收方声明的有限域里逐个核对对象。`N` 是非负的 64 位有符号整数字面值。每个数量条件引入一个新变量。谓词可以包含其他已绑定变量，也能放进规则、条件行动或更大的逻辑公式里。

如果域有 `M` 个对象，「至少 N 个满足」要得到支持，需要对至少 `N` 个不同对象有满足条件的证据。要反驳它，需要对至少 `M−N+1` 个不同对象有不满足的证据。两项独立计算。假如休息室同时有安静和不安静的记录，它可能进入不同方向的证据链。只有没有支持和反证时，答复才把待核对的原子放到 `need`。

「至多 N 个」等于否定「至少 N+1 个」。「恰好 N 个」同时要求至少和至多两个条件。空域恰好有零个对象满足。超过域大小的最低数量直接被反驳。实现逐个求值，计数阶段无需枚举每种对象组合。主观的「很多」需要双方先说明数量阈值。

运行 `python examples/logic/counting_demo.py` 可以看同一个中文和英文问题如何得到同一帧，以及四个独立接收进程如何用自己的资料给出不同答复。

## 本地事实和规则

知识文件含有 `domains`（域名到值列表）、`predicates`（谓词名到元数）、`facts` 和 `rules`。事实是带 `id` 的 `literal`。规则含 `id`、`vars`（变量到域名）、`if` 和 `then`。事实和规则头的文字形式是原子或原子的否定，规则前提可以是任意公式。

```json
{
  "id": "r2",
  "vars": {"?a": "sites", "?b": "sites", "?c": "sites"},
  "if": ["and", ["reachable", "?a", "?b"], ["link", "?b", "?c"]],
  "then": ["reachable", "?a", "?c"]
}
```

前提有支持时运行规则，包括前提同时有反证的情况。规则只产生自己的结论，矛盾不会推出任意命题。求值反复应用规则直到不再产生新事实或达到预算。结果附带一条支持和一条反驳所引用的事实与规则 ID。有多个证据链时返回首先找到的链的 ID 集合。

## Agent 问答

通过 AWLP `request` 消息把 `action` 设为 `logic.ask/1`。在 `value.ask` 放入公式。可选的 `value.bind` 指定要枚举的自由变量，`value.with` 提供只用于当前问题的临时前提。临时前提以 `premise:0` 等引用，发送方可以明确声明这些条件。接收方的知识文件始终独立。

接收方用 `ack` 回复，`context` 指回问题编号。封闭式返回四种状态之一，枚举式返回每组变量和值的判断。未知结果的 `need` 列出求值时仍待核对的原子，最多 16 条。它不承诺列出所有推理路径或最少补充条件。出错则返回带同一请求引用的 `error`。

```sh
awlp-meow encode examples/logic/question.json question.wav
awlp-meow reason question.wav reply.wav --knowledge examples/logic/knowledge.json
awlp-meow decode reply.wav
python examples/logic/demo.py
python examples/logic/demo.py --deny
```

第一条对话里，A 问能否从 hub 到实验室、是否有授权并且实验室没有关闭。B 从本地两条边推导出路线，并找到未关闭的记录。它回传缺失的授权。A 从回传 WAV 里解码出缺少哪条条件，再补发自己的观察。换成明确未授权，结论随之改变。三个其他场景展示了设备载重、传感器冲突和预算与到达时限。

实现以有限域为范围。每域最多 64 值、每组最多 8 个变量、每次最多 512 行查询结果，并有 100,000 步求值预算。通信还受 AWLP 的 8,192 字节帧限制。这里的规则产生逻辑结论，实际开门、派车或扣款由外部应用决定。使用 `--carrier meow` 可以为这组问答选择 [紧凑猫声模式](MEOW_CODEBOOK.zh-CN.md)。

需要根据判断实际更新本地应用状态时，使用 dev14 的 [带条件的行动请求](ACTIONS.zh-CN.md)。
