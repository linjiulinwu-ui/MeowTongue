# AWLP 开放语义码本 v1

AWLP 用共享的关系和词义编号表达内容，用句法把关系组合成问题、证据和任务。遇到新概念时，双方可以把定义作为消息发送。码本规定词义及用法。帧校验、身份认证和声音传输分别由 AWLP 的相应层处理。

[猫猫象形文字](MEOWSCRIPT.zh-CN.md) 可以把这里的语义结构写成字形，并从字符文件还原出同一句话。

## 说明条件何时适用

`awlp.policy.Policy` 把一条约定的范围、条件和后果分别引用。`kind="sufficient"` 表示范围和条件都得到证据时规则适用。`kind="concessive"` 表示规则的适用性取决于范围，让步条件成立与否均可保持原要求。例如「即使退烧了也应按约复查」需要确认约定仍有效，退烧记录本身不会改动约定。

`policy.assertion()` 产生供传输的声明，`awlp.policy.read(body)` 可从已解码消息恢复公式。`policy.applicability()` 根据接收方记录核查适用性。声明回执、规则适用、实际授权及执行结果分别留证。可运行 `python examples/language/final_logic_demo.py` 复现最后一组冻结读法的原速交换。[原始试验](../experiments/results/final-logic-exchanges-dev106.json)

## 在假设里推演

`awlp.scenario.Scenario` 用现有 v1 关系和量词表达有限情景。`basis` 区分过去的反事实设想和一般可能性，`strength` 取 `all` 或 `some`。`all` 要求约定名单的每个情景都确认符合假设并支持结论，`some` 需要至少一个这样的情景。若缺少必要模型记录，接收方可返回未知；模型内同时有支持和反证时，保留冲突。名单需双方一致。

发送方可用 `scenario.assertion()` 或 `scenario.question()` 构建消息，再用 `scenario.domains(names)` 获取名单绑定。接收方用 `awlp.scenario.read(body)` 还原假设和结论，用 `scenario.evaluate_worlds(worlds)` 分别求值自己的情景知识库。情景证据引用假设和结论，现实世界的事实仍来自独立记录。结论的适用范围是双方约定的有限模型。

运行 `python examples/language/scenario_language_demo.py` 可复现带伞、实验断电、服务拒绝和其他情景的原速猫叫交换。[实验记录](../experiments/results/scenario-exchanges-dev105.json)

## 引用一个想法

`awlp.attitude.assertion` 表达「我认为」「我怀疑」「我当时以为」。被引用的公式放在已有关系的普通参数里，可以从收到的文字或声音中以 `read_assertion` 还原。引用采用同一份规范表示来比较命题身份，公式重排或换一种逻辑等价写法时需要共同确认。引用里的公式有独立作用域，接收方要另外查询世界证据才能判断它是否成立。

```python
from awlp import attitude

message = attitude.assertion("小禾", ["happens", "已经出发的事件"])
original = attitude.read_assertion(message)["content"]
```

定向怀疑需要确定记录和持有人。先前的信念还需要锚定一次发话，之后是否改变想法保留为未知。双方先确定所指的人、事、时间和范围。用 `python examples/language/attitude_exchange_demo.py` 可原速回读六个冻结句，分别检查支持观点的记录和支撑观点内容的事实。

## 表达承诺

`awlp.commitment.assertion` 用已有的 `promises` 关系引用一个目标和可选触发条件。`read_assertion` 从收到的消息还原它们。`assessment` 将「有承诺记录」「条件已发生」「行动满足所承诺内容」编成分开查证的行。没有触发条件时只查两行。接收回执只确认收到这句话，行动需要独立证据。

核对时间词时，双方先约定排期、日期边界和所指事件。保密用语按约定的对象、接收范围和审查时段核验，单纯缺少披露记录时保留未知。用 `python examples/language/commitment_exchange_demo.py` 能先实际听回承诺，再从听到的内容构建核验问题。

## 问为什么

`awlp.reason_question.question` 用 `cause` 查询实际发生事件的原因，用 `basis` 查询某个决定或判断引用的依据。发送端给出共享候选范围，接收端按自己的证据为每一项作答。多个候选可以同时成立。前后发生的证据、只列入排期的事件和来源冲突各有不同结果。

```python
from awlp import open_language, reason_question

query = reason_question.question("这次更改集合点的决定", mode="basis")
packet = open_language.packet(query, 41, domains={"reasons": ["原门口不再开放", "西门更便于等候"]})
```

实际用语可用 `conditions` 约束指定的决定、账单、观察对象或样本范围。带「恰好」或「只在」的问句需要足够的完整性证据。绑定行表示整个有条件的命题；某行被反驳时，反驳可能针对条件，具体依据在该行证据中。`python examples/language/reason_exchange_demo.py` 会原速回放 12 个例句。候选范围需要双方事先约定，保留范围以外仍可能有原因这一事实。

## 问怎么做

`awlp.procedure_question.question` 按目标、适用语境和约束查找候选方法。`supported_plan` 仅在收到的记录里有一个明确受支持且没有争议候选时选出方法。双方先确认候选范围，还可以继续探索范围外的方法。

`step_order` 用带方案标识的顺位关系查询步骤。`confirmed_order` 需要在每一顺位得到一个支持的步骤。同一个步骤占两个位置、两个步骤占同一个位置、缺少顺位依据或报告相互冲突时，结果留空待核。顺序只覆盖双方约定的步骤和位置，旧方案中的顺位证据不会移到当前方案。步骤答复里的顺序来自解码后的证据，实际执行另行处理。

运行 `python examples/language/procedure_exchange_demo.py` 可以回放 12 个场景。每个场景把两种方法分别放入接收端证据，发端听完答复再追问相应步骤。遇到同时成立或冲突的方法时，示例保留未选状态。

## 否定、是非问句和先后

用 `not` 表达对目标命题的明确否定。缺少记录时，查询保留未知。需要否定整份清单中的所有候选时，用 `forall`、明确的待检集合和完成核对的证据。读者可用每项反证确认排除，并在同一项证据相互冲突时保留争议。

用 `ask` 检验所指命题，用 `request` 与 `when` 表达有前提的动作指令。查询实发次序时，结合事件记录和 `before`。`python examples/language/polarity_order_demo.py` 回读同一批是非、否定和时间表达，分别展示回执、事实证据、未确认范围以及冲突结果。

## 确数、量值比较和致因

确数使用 `count.exactly`。双方先确认统计对象和名册范围，并用接收端的完成记录确认该范围已经核对。已查到三人且还有待检项时，确数保持未知。有明确超额、缺额或相互冲突的逐项证据时，接收端分别保留反证与冲突。

量值比较将两次测量绑定到各自对象、同一属性口径和指定单位，再用整数比较、减法或交叉相乘。例如「亩产比去年低一成」在去年基数为正且口径一致时，检查今年量值的十倍是否等于去年量值的九倍。含口语歧义的「比第一组高两倍」在本批取双方澄清的增量读法，第二组最终值为第一组的三倍。评审用的「简单得多」也要先约定具体标尺和阈值。

致因陈述把 `happens` 的事件证据与 `causes` 的联系证据分别核对。比如核对会议取消时，主持人确实发烧、会议确实取消和发烧导致取消是三个不同条件。先后关系、相关记录和另一场会议的事件分别会得到未知。运行 `python examples/language/scoped_evidence_demo.py` 可回放这三类句式。

## 会话中新词与条件指令

用 `define` 把词名、参数和组合条件交给对方。下次在同一共享会话中可以只用词名和实参。接收定义的回执确认语法与词义已登记；判断某个对象是否符合，仍由接收端用自己的证据求值。

例如「夜猫邻居」的读法限定在双方约定的观察期。它需要夜间出现的证据，还需要每个白天查点的明确未出现记录。缺少一次白天记录时保留未知，有相反的白天证据时拒绝或保留冲突。「短访」按同一病案实际初诊结束后的七个完整日计算，本批包含第七日界点。「瞬警」的两分钟上限由双方约定，人工复位另行记录。

指令回执、前提触发和完成证据由不同消息查证。加分许可用 `authorized` 核对，实际加分另需记账证据。面向一组对象的条件规则先核对名单范围，再检查每个适用对象。运行 `python examples/language/operational_language_demo.py` 可回放 WAV。加 `--shared` 可运行独立进程间的 PCM 学词会话。

## 词汇从哪里来

| 层 | 标准表示 | 使用方式 |
| --- | --- | --- |
| 公共关系 | 英文规范名、有顺序的角色、中文标签和释义 | 可直接用于公式，例如 `["measured","外壳甲","表面湿度",78,"百分比"]`。角色有明确的应用含义。数值和单位由发送者显式给出。 |
| 大词义库 | 固定版本的 Open English WordNet 和 OMW 对齐词条 | 按 ID 选定某个词义，保留一词多义；可通过 `oewn_kind_of` 询问已载入词库里的上下位关系。 |
| 应用对象 | 双方约定的 UTF-8 标识及可选的有限域 | 地点、设备、事件、方案或证据都可以新起编号。量化前确认域成员。 |
| 新概念 | 带参数及公式体的定义 | 用共同关系写清应用含义，允许复用同一消息中先声明的定义。定义可以带给人或模型看的短释义。 |

公共关系源表为 [open-relations-v1.tsv](../src/awlp/assets/open-relations-v1.tsv)。它覆盖指代、组成、空间、时间、量值、状态、事件、证据、沟通、计划、权限、交易、计算、环境、社会活动。新增或改变公共关系释义须提高关系词表修订号。应用要另行约定计量比例、日历、时区、坐标轴和测量标准。一个词义条目提供可互认的词义及部分上下位证据。具体世界事实由各端自行提供。

```sh
awlp-language codebook > open-codebook-v1.json
awlp-language codebook --wordnet lexicon.sqlite > open-codebook-with-counts.json
awlp-wordnet lookup lexicon.sqlite cat --language en
```

词库的下载归属、固定 SHA-256、四语构建方式和多义词处理见[共享词表文档](LEXICON.zh-CN.md)。命令以实际读取的索引统计词义数、词形数和已导入语言。收发两端可为词义使用不同自然语言标签，共享的是固定版本的概念 ID。一个陌生对象也可以直接使用新 ID，因为公用字段表没有提前列出全部对象。

## 消息与用法

开放码本消息是 AWLP v1 的 `request`，`fields.action` 为 `open.language/1`。`fields.x-awlp-lexicon` 是公共关系词表指纹。带量词或结果绑定时用 `x-awlp-domains` 校验实际引用的有限域，哈希算法沿用现有[范围规范](LOGIC_DIALOGUE.zh-CN.md#先确认查询范围)。`fields.value.act` 指定本句要做什么。下面各字段在同一个 `value` 对象内。

| 用法 | 必填内容 | 可选内容 | 接收端行为 |
| --- | --- | --- | --- |
| `ask` 求值 | `ask` 公式 | `bind` 结果变量、`with` 临时事实、`define` 本题定义 | 用接收方的事实及规则计算，返回状态、证据和待核对事项。 |
| `assert` 陈述 | `claim` 公式 | | 验证结构、回执。 |
| `report` 转述 | `source` 来源、`claim` 公式 | | 保留报告者以及报告内容的区别，验证结构、回执。 |
| `challenge` 质疑 | `claim` 公式及上游消息引用 | | 把质疑与被质疑的消息关联。 |
| `correct` 修正 | `claim` 新公式及上游消息引用 | | 传递修正和被修正消息的引用。 |
| `clarify` 请求澄清 | `detail` 问题文字及上游消息引用 | | 保留澄清问题与所针对的消息。 |
| `define` 提交定义 | `define` 有序定义 | `gloss` 名称到说明文字的映射 | 校验后回传定义摘要。 |
| `propose` 提议 | `goal` 目标公式 | `when` 条件公式 | 确认收到提议。 |
| `request` 请求 | `goal` 目标公式 | `when` 条件公式 | 确认收到目标请求。 |

上游引用使用外层 `fields.context`。单次 WAV 命令校验引用的格式，引用是否确实属于这段对话由会话应用核对。任何人都可声称自己是某个来源，身份由认证层核验。陈述、转述和修正属于消息，接收方决定采用哪些证据。收到请求时由应用决定如何安排实际动作。

「请把葱切碎」可以把发生、切碎的义项、执行者与受事连到同一个任务事件上。例句使用双方已约定的「受话方」与「葱」标识。接收回执保留请求意思。随后可以发一条独立问句，按记录检查任务是否完成。切碎了别的原料、切成大块或执行者不同的记录会产生不同证据结果。收发结果见 [请求与任务核查](../experiments/results/qualified-exchange-dev75.json)。

普通回执的 `state` 为 `received`。`definition-checked` 回执附 `value.definition_digest`，它是整个定义消息正文按 UTF-8 JSON 递归排序对象键、保留数组顺序和 Unicode、分隔符无空格后得到的 SHA-256 十六进制串。单次 WAV 接收器不会把定义持久化。后续独立 `ask` 可带同一份定义。既有会话协议还提供已确认定义的索引引用。

## 逻辑片段与边界

公式支持任意组合的合取、析取、显式否定、蕴含和等价，以及有限域全称、存在、计数、整数比较和整数加减乘。变量只在声明它的范围内有效。定义用有序的无环声明组成，临时前提只作用于当前问题。新关系的角色数、变量、定义引用和域成员在发端与收端核对。基础关系可以出现在接收方的推理规则里。

每个原子有两个证据位，正证据与反证据。四种状态分别对应支持、反驳、无证据和证据冲突。否定互换两位。合取的正位要求所有子式有正证据，反位只需一个子式有反证据。析取的正位只需一个子式有正证据，反位要求所有子式都有反证据。蕴含按 `not P or Q`，等价按双向蕴含。对有限域逐个绑定后，全称与存在分别沿用合取与析取。对「至少 N 项」计数，正位累计支持项数，反位累计足以排除该数量的反证项数。

### 表达没有完整名册的存在

`["exists.open", "?w", ["owns", "小周", "?w"], ["instance_of", "?w", "oewn-02837983-n"]]` 表示小周拥有至少一辆自行车。前一条关系提供候选见证，后一条关系检验同一个对象的类别。第一个参数声明一个新变量，第二个参数必须是在本地事实或规则中有正证据的基础关系。第三个参数可以继续组合条件或在局部有限域内量化。内部有限域仍按现有指纹规则核对。

接收方找到同一对象的两项正证据后返回支持。仅排除已知候选时，仍可能有其它对象，因此保留未知。对某个候选的反证无法推出整体不存在。存在询证只报告正面支持链，见证的冲突可用原子问句另查。若接收方只存了子类的归属，也可以提供类型泛化规则。陈述的回执保留 `assert`，接收应用可独立决定是否接纳。新操作符仍放在 v1 现有结构化字段里，需接收方支持该语义。

在固定有限域、固定外部证据、算术有定义且求值预算充足的条件下，规则只增加证据，不删除证据。规则头的自由变量都来自有限域，因此可能新增的结论有限。反复应用规则达到最小闭包，再对问句按上述规则求值。应用可核对回执中的事实和规则编号。这个片段有明确的边界，包括每域最多 64 值、每组最多 8 变量、每题最多 512 结果行、每消息最多 64 条定义、计算预算与帧大小。超出边界会报错。开放世界常识、自由自然句解析、跨消息自动协商和开放话题下的自主追问仍需模型或会话层完成。

两层开放见证也可各自绑定已观测的整数时间。比如同时检查某次加热的 `ends_at` 和同一条读数的 `occurs_at`，再比较后者是否等于前者加 180。会话需事先约定事件标识与时间单位。使用历史时点时，两端可统一为整数 UTC 秒。

## 收发一次新概念

示例让发端提出临时词「干燥锁」。接收端的独立文件保存测量和从测量推导潮湿的规则。发端把一条授权前提放入问句。预期支持结论同时引用发端前提、接收方测量和接收方规则。

```sh
awlp-language encode examples/language/moisture-question.json question.wav --id 101
awlp-language receive question.wav reply.wav --knowledge examples/language/moisture-knowledge.json
awlp-meow decode reply.wav --carrier brief-meow
```

问句或定义使用量词时，发端再以 `--domains` 指定公开域对象。接收端独立加载自己的知识文件。发端与收端只需交换 WAV 和事先共同选定的公共码本。词义推理需要为接收端传入 `--wordnet`。两端也可显式选用 `protected-brief-meow` 等相同载体。

## 双端自动补证

`awlp-language collaborate` 和 `awlp-language peer` 使用现有逻辑会话的开场、定义确认、提问、补证和关闭消息。它们共用开放码本指纹，用双向 24 kHz 单声道 PCM16LE 交换猫声。应用只给发起者一条结构化目标与本地资料，给接收者另一份本地资料。使用量词时，从发起方知识的 `domains` 选择目标与定义实际引用的域，与接收方核对成员指纹。

新定义发送一次。确认后发起者可用定义序号提问。接收方计算后在 `need` 列出缺证据的原子，这是它发出的结构化追问。发起方只核对刚收到的请求与 `--share` 文件中明确列出的 `disclose` 原子。它用该文件的 `knowledge` 求值，再回传得到的正向或反向证据。矛盾证据可同时传输。双方均没有证据时保留待核对事项。每次运行对一个目标进行不超过 16 轮补证，默认上限为 4 轮，报告记录最终状态和仍缺的原子。

可用如下命令启动两个独立进程。固定输入只包含目标、新词定义和各端资料。两个接收方持有不同的证据，因此同一目标产生不同的追问和补证。

```sh
python examples/language/session_demo.py --out runs/open-session
```

这里的自主决策范围是已给定结构化目标下的证据交换。开放话题的自然语言理解、自动起草定义与进一步选择讨论目标属于上层 Agent。

## 从自然语言起草会话目标

配置兼容 Chat Completions 的 `AWLP_LLM_URL` 和 `AWLP_LLM_MODEL`。如果服务需认证，用 `AWLP_LLM_KEY`。服务可在本机，远程连接使用 HTTPS。 `draft` 把原话、公开关系和显式选择的公开域交给模型。它会在本地检查模型返回的问句公式、词表指纹、角色、变量、定义顺序、公开域以及帧大小。

```sh
awlp-language draft "把「涂膜闩」定义成膜片 M1 表面潮湿，而且封条 S1 完整。涂膜闩成立吗？" --out draft.json
```

输出为 `awlp.goal-draft/1`。 `ready` 草稿带可核对的 `goal`，可把文件交给 `collaborate --draft draft.json`。 `clarify` 带要问用户的问题。模型返回非法目标会报告错误。已有双方 PCM 连接时，也可用 `collaborate --text '原话'` 直接起草与发起会话，模型若提出澄清，就把问题记入报告并在发出任何声音前结束本次运行。

两种入口共用同一个会话和补证实现。直接在 `collaborate` 起草时，只通过 `--public-domains` 提供可发给模型的域。 `--share` 文件中的本地事实和私有域留在发起端。准备开场前还会检查草稿所用域是否与本地成员一致。结构校验可以发现不存在的关系、错误角色、变量和范围，模型仍可能写出语法正确但含义理解有误的式子。需要核对原意时先用 `draft` 查看公式。

```sh
python examples/language/natural_session_demo.py --out runs/open-natural
```

该复现实验在 HTTP 请求与响应边界使用替身。两组独立 PCM 会话分别用新词定义和计数问题追问并补证，另有一组验证澄清时的零音频输出。替身提供固定的编译答案，模型实际理解能力需单独评估。

## 缩短同一条会话

两端均使用 dev49 或更新版本时，可给 `collaborate` 和 `peer` 加 `--compact-session`。发送端在每帧比较所需声槽数，选择较短的格式。适用的开场帧用一个约定标记表示完整的公共码本指纹。会话内使用相对编号和公共关系索引。新词、自定义证明、实际域指纹及完整消息 CRC 继续传输或按原值恢复。此选项沿用相同载体和声音片段。接入旧版设备时使用默认发送方式。

```sh
python examples/language/natural_session_demo.py --out runs/open-natural-short --compact-session
python experiments/benchmark_session_wire.py --out runs/open-comparison.json
```

## 沿规则追问缺失的事实

接收端 `peer` 或 `receive` 可用 `--askable FILE`，给出允许询问的具体原子列表，例如 `[["intact","cover_A"],["verified_by","fixture_A","Q1"]]`。在结论尚不确定时，接收端把缺失的结论与本地规则结论逐一匹配，再检查符合变量范围的规则前提。遇到未知前提就继续追踪。只把明确列出的原子放进 `need`，已经有反证的规则前提不用于进一步追问。继承旧版的输出上限，每个结果至多列 16 项。

追踪只决定需要问什么。接收端据补来的事实重新求值，再把用到的规则和事实写入证明。它会处理循环依赖，并用独立的 20,000 步预算限制追问搜索。预算用完时保留已找到的问题和原有的判断。这是有界的查找，可能留下尚未找出的证据途径。省略 `--askable` 沿用直接询问缺失原子的方式，空数组则省去追问。

```sh
python examples/language/trace_session_demo.py --out runs/open-trace
```

例子让两个独立进程用相同目标跑两次。启用追踪后，接收方会问外壳是否完整、夹具是否通过核验。得到两条补证后再按自己的供电记录和本地规则回答「可打磨」是否成立。

## 同一次会话里的连续问答

`awlp-language collaborate` 的 JSON 文件可提供一个 `questions` 列表。每项给出唯一的 `id` 和 `ask`，可带 `bind`、`with` 或 `when`。需要新词时把有序定义放在文件顶层的 `define`。定义确认一次，后续多个问题可引用同一目录。发送前检查所有公式，开场协商各条可能问到的公开域。

```json
{
  "questions": [
    {"id": "inspection", "ask": ["intact", "parcel_A"]},
    {"id": "follow_up", "ask": ["verified_by", "parcel_A", "inspection_A"],
     "when": {"id": "inspection", "states": ["true"]}}
  ]
}
```

`when` 只可引用排在前面的题。它根据补证结束后的实际回执选择是否继续。状态可以是 `true`、`false`、`unknown`、`both`、`bindings`。跳过的题没有结果，依赖该结果的后续题也会跳过。报告按输入顺序写出每道题的状态和实际证据轮数。条件与题目 ID 由发起方在本地处理，线路上传输选中的问句。当前问题的 `with` 和补来的证据在下一题开始时清除，后续题可以再请求同一条证据。

每题沿用 `--max-rounds` 的补证上限，并从已有会话上限中预留后续可能的问句和关闭消息。此前的单目标 JSON 和自然语言草稿仍走原入口。

```sh
python examples/language/plan_demo.py --out runs/open-plan
```

例子用同一份计划分别询问两份独立的接收方知识。包裹完整并通过核验时追问复验，包裹受损时改问备用件是否可用。两条分支均使用首轮确认过的目录。

### 从一段话得到计划

dev52 的模型适配器可以返回单目标、条件计划或澄清问题。条件计划用独立的 `awlp.plan-draft/1` 草稿格式，保留各题先后关系、各自的临时前提，以及执行后续题所需的确切结果状态。模型输出在本地检查，前向引用、未知关系、没声明的域或无法表示的状态会导致拒绝。程序会核对所有分支使用的域，包括实际可能跳过的题。

和单目标一样，可以先用 `draft --out` 保存计划，然后用 `collaborate --draft` 开会话，也可以用 `collaborate --text` 直接起草并执行。发送过程沿用现有的猫声帧。收到回执后，发端按经过验证的分支条件在本地选题。程序核对语法和范围，计划是否准确表达原话仍取决于模型和人工核对。

```sh
python examples/language/natural_plan_demo.py --out runs/open-natural-plan
```

此复现实验用 HTTP 接口替身，在不依赖在线模型的情况下验证直接入口、保存入口和错误计划的处理。两组接收方从实际 PCM 中读取被选中的问句，并依据自己的证据回复。

## 双方轮流决定下一句

两端可各自配置模型，把 `awlp-language chat start` 和 `awlp-language chat answer` 的二进制标准输出接到对方的标准输入。两条管道承载 24 kHz、单声道、16 位小端 PCM。两边各传 `--intent`、`--knowledge` 和独立的 `--report` 路径。`--knowledge` 只放允许对方通过提问获取的事实和规则。需要量化时，两端分别用 `--public-domains` 指定已知相同的公开范围。未列出的本地范围不能通过对话查询。

`open.chat/1` 从一帧 `hello` 开始，`sender` 为协议名称，`versions` 为 `[1]`，`x-awlp-lexicon` 为公共码本指纹，`value` 为支持的最大问答数（1–32）。对端以 `ready` 回执确认相同指纹和双方上限中的较小值。帧号从开场方选择的 32 位随机数开始，所有帧按顺序递增并按 32 位回绕。每个新话语复用 `open.language/1`，指向上一个话语或开场帧。对端先回执或用本地规则求值，再取得发言机会。回执和关闭确认都引用对应请求。任意一方可在自己发言时发送 `close`，达到上限也会发送 `close`，由对方确认结束。

模型收到自己的对话目标、语法和最近八轮已经交换的内容。模型给出一条 `say`，程序验证它的结构、词义角色和公开范围后才发声。`say` 为 `null` 表示结束。接收方的规则引擎计算答案，模型可以根据答案及用到的证据编号决定再问什么。收到的陈述只进入会话记录。定义在一个问句中有效，此处后续使用要重新携带定义。序号和 CRC 提供顺序检查和传输校验，任意外部设备的身份需要另行确认。

```sh
python examples/language/live_chat_demo.py --out runs/live-chat --seed 20261127
```

这个演示使用基于已解码问答作决策的 HTTP 模型接口替身。两端各自启动，只有两条猫声音频连接。对方提到新路径及“雨后可走”的条件后，接收方沿结果追问它缺少的湿度事实，拿到补充后分别询问不同的核验事项。真实模型对未知话题的理解需要独立验证。

## 两台设备收发猫声

在两台有麦克风和扬声器的电脑上分别安装音频依赖。下面的单问示例在发起端设置 `AWLP_LLM_URL`、`AWLP_LLM_MODEL` 和所需的 `AWLP_LLM_KEY`。多轮对话时，两端可分别配置不同的模型。`AWLP_LLM_URL` 填入模型服务的完整 Chat Completions 请求地址。

```sh
python -m pip install ".[audio]"
python -m sounddevice
```

接收端将下面的证据存为 `receiver.json`，先执行接收命令。

```json
{"facts":[{"id":"box-inspection","literal":["intact","archive_box"]}]}
```

```sh
awlp-language chat answer --mic --knowledge receiver.json --report receiver-report.json --intent "用本地证据回答发起端关于 archive_box 是否完整的问题。"
```

发起端将 `{}` 存为 `sender.json`，再执行发起命令。本例只安排一句问答，发起端会请求 `open.chat/3` 会话。

```sh
awlp-language chat start --mic --shared-definitions --max-turns 1 --knowledge sender.json --report sender-report.json --intent "询问接收端 archive_box 是否完整，使用 intact 关系。这次只问一个问题。"
```

将每台设备的扬声器放在对方麦克风能清楚收到的位置。可以用 `--device` 和 `--speaker` 指定设备名或索引。输入默认沿用麦克风的默认采样率。默认值超出 8000 至 48000 Hz 时，用 `--rate` 指定该范围内、设备支持的采样率。扬声器优先使用 24000 Hz 单声道，设备设置检查拒绝该格式时改用它的默认采样率。程序播放时暂停本端收音，播放结束后恢复。`--turnaround` 指定播放前的切换等待，默认 0.5 秒。`--timeout` 是每次等待一帧的上限，麦克风模式默认 180 秒，PCM 管道模式默认 60 秒。会话正常关闭后，两端各自的 `--report` 文件包含实际交换的话语和证据。可以按 Ctrl+C 停止。

设备链路的可靠性需要用实际环境检验。通话应用需要将两端各自的扬声器输出送到对端的录音输入，并保留猫声信号。

下面的复现程序用模拟音频设备和本地模型接口替身运行两端命令，逐帧核对实际输出和解码证据。运行时无需扬声器、麦克风或模型账号。

```sh
python examples/language/microphone_chat_demo.py --out runs/microphone-chat
```

### 丢帧时补发

在发起端和接收端的命令中各加 `--reliable`，即可在麦克风或 PCM 管道上使用停等重传。发起端负责发出轮询，接收端收到轮询才发回确认，也可以同时带回它要说的话。话语仍由两端各自起草。这样的发送顺序让重传统一由发起端控制，接收端在等对方说话时仍能补发已经生成的回执。

如果发起端在 `--timeout` 后还没有收到当前轮询的确认，就重播原帧。接收端核对重复轮询后重发缓存的回执，同一条话语只交给会话处理一次。`--retries` 指每次轮询最多额外发送几次，默认 2，可设为 0 至 8。接收端按重传窗口等待。两端使用相同的设置，超时要覆盖对端准备答复、切换设备和按原速播完整帧的时间，避免答复仍在播放时就开始重试。达到重传上限后，本次交换报错停止。

语义会话关闭并确认后，发起端再发送传输结束通知。接收端在等待通知期间仍可重发最终回执，听到通知、输入结束或等待期满后退出。报告保留会话记录，并在 `transport` 中提供可靠传输记录。重传能否在具体房间或手机通话里稳定完成，需要按实际设备和线路测量。

可靠传输帧以 `x-awlp-arq` 附加 `[会话编号, 类型, 原始话语编号]`。外层帧号是本次轮询编号，由发起端递增，回执使用同一轮询编号。类型为 `poll`、`reply` 或 `finish`，没有话语时原始编号为 `null`。紧凑传输使用 `0xC9` 标签、四字节大端会话编号、一字节轮询偏移和一字节标志。标志低两位是类型在上述列表中的位置，高位区分空载荷、普通消息和紧凑消息。外层 CRC 覆盖恢复后的完整帧。机器可读码本的 `live_chat.reliable_link` 列出这些常量。

```sh
python examples/language/reliable_chat_demo.py --out runs/reliable-chat
```

## 用短编号复用已确认的名字和定义

发起端以 `chat start --compact` 协商 `open.chat/2`，`hello.versions` 为 `[2]`。新版 `chat answer` 自动接受两个版本。使用较早的接收端时，发起端可使用原有的 `chat start`。

双方在收到有效回执后才把该轮话语里的词与定义加入会话表。每张表起初为空，编号从 0 顺序分配，各有 256 个位置。定义条目是该话语的完整 `define` 数组，按规范 MessagePack 字节去重。词按排序后的 JSON 对象键顺序遍历其值，数组从左到右遍历。首次出现、占至少 4 个 UTF-8 字节且不在公共表中的字符串分配一个编号。两张表在会话内只追加，表满后新值按原文传输。定义经展开后仍受原话语的范围限制，词表只影响传输字节。

紧凑话语仍是 `request`，`action` 为 `open.chat/2`，引用刚完成的上一条话语或 `hello`。`value` 为标准 Base64 文本，解码后由「展开后的 AWLP 帧末尾四字节 CRC」及「紧凑 MessagePack 对象」组成。对象键可按固定 `map_keys` 表换成整数索引。三个 MsgPack 扩展各带一个字节索引，分别引用 `public_words`、会话词表或会话定义表。其余字符串、数组和数值保持原值。还原时恢复 `open.language/1` 与开场的码本指纹，保留原话语的公开域指纹，再核对展开后的 CRC 和语义。无效引用或 CRC 不匹配时拒绝；内容较长而超出紧凑包容量时可使用原有的 `open.language/1` 话语。固定表和标签可通过 `awlp-language codebook` 的 `live_chat.compact` 导出。

猫声承载层复用紧凑会话编码 14 和 15。紧凑会话负载先写一字节标签和四字节大端帧号。`hello` 和 `ready` 另带一字节最大话语数，`act` 直接附上 `value` 的 Base64 解码所得字节，`scoped_act` 先写 16 字节公开域指纹再写这些字节。`close`、`closed` 无尾部字段。回执的 `context` 为帧号减 1，话语与 `close` 的 `context` 为帧号减 2，按 32 位回绕。最后附规范 AWLP 帧的四字节 CRC。接收者可从单独一帧恢复该帧的紧凑内容，展开会话引用时要按顺序读取前面的已确认话语。

```sh
python examples/language/live_chat_demo.py --out runs/compact-chat --seed 20261127 --compact
```

## 会话里的共同词典

用 `awlp-language chat start --shared-definitions` 启动 `open.chat/3`。接收端 `chat answer` 自动选择发起方声明的版本。`hello.sender` 为 `open.chat/3`，`versions` 为 `[3]`。`ready` 和 `definition-checked` 附 `x-awlp-chat-version: 3`，并分别有紧凑的编码标签。定义回执在标签和帧号后携带 32 字节的定义摘要，重建时转换为原有的 64 个十六进制字符。其余普通话语、回执和关闭沿用紧凑会话编码。版本 1 和 2 保留自己的词义范围规则。

双方都可以发送 `define`，用现有的 `name`、`params`、`body` 以及可选 `gloss`。收到经过验证且返回 `definition-checked` 的定义后，双方按原顺序加入词典，最多 64 项。已经确认的词在本次会话内有固定含义，后续定义可以依赖已确认词或同批前面的定义。未知关系、前向引用、重复定义和不能核对的公开域会导致拒绝。定义描述含义，具体事实仍来自各端的显式证据。留在 `ask` 里的临时定义和 `with` 前提仅作用于当前问句。

后续话语使用已确认的名字即可，例如在确认 `rain_passage` 后发送 `{"act":"ask","ask":["rain_passage"]}`。接收端按声明顺序取出该话语及其定义实际用到的所有依赖，再用公开范围核对并用本地证据求值。定义正文只需在定义轮发送。`--report` 中记录已交换的完整话语和词典。发给模型的 `catalog` 包含确认过的定义和释义，即使最早的定义已经离开最近八轮消息。

词典快照为 `{"definitions": [...], "gloss": {...}}`，JSON 编码用 UTF-8、对象键递归排序、保留 Unicode、分隔符无空格。SHA-256 的前 32 个十六进制字符作为 `x-awlp-chat-catalog`。词典为空时省略此字段。发端对带此字段的规范话语计算 CRC；使用紧凑编码时，接收端以自己的当前词典指纹重建该字段再检查 CRC。接收方按当前词典解释成功后才回应。回放需要按顺序从空词典处理已确认话语。此校验用于核对双方使用的词义版本。

```sh
python examples/language/live_chat_demo.py --out runs/shared-definitions --seed 20261127 --shared-definitions
```

## 跨话题盲测

`blind_chat_benchmark.py` 用种子生成新词和标识。档案、花园、工坊和活动场地各有两组对话。每组对照保留发端的定义、输入和公开范围，只换接收端独有的证据。测试覆盖合取、否定、计数、析取、存在量词，以及成立、反驳、缺证据和冲突四种结果。预期结果留在评测进程。发端和收端所用输入文件分开写入不带答案标签的试次目录，两端通过猫声 PCM 交换消息。

```sh
python examples/language/blind_chat_benchmark.py --out runs/blind-chat --seed 20261127 --jobs 2
```

默认使用参考程序。发端拿到自己要提出的形式定义，接收端从解码的定义中找自己缺少的具体事实，再依据收到的前提和本地证据决定如何回应。报告逐项检查定义结构、确认后复用、追问顺序、收到的前提、证据来源、判断和后续反应。对于冲突，后续转述包含支持和反驳两面。对于缺证据，接收端发出澄清。每个方向独立重解码，并与两端报告核对。测试记录原速音频时长和包含本地解码的墙钟时间。

真实模型模式用自然语言任务说明代替参考程序的形式输入。参考程序可以先查询自己的资料，模型的初次追问依据任务说明里给出的证据分工，后续依据实际收到的回执。配置 `AWLP_LLM_URL`、`AWLP_LLM_MODEL` 和所需的 `AWLP_LLM_KEY` 后，给命令加 `--backend model`。还可为接收端单独配置 `AWLP_PEER_LLM_URL`、`AWLP_PEER_LLM_MODEL` 和 `AWLP_PEER_LLM_KEY`。可用 `--topics archive` 缩小首轮评测范围。定义结构采用严格匹配，其余行为单独计分，因此等价改写也可能只通过部分检查。模型结果和参考程序结果分别记录。

## 对话里查词义关系

`awlp-language chat` 的任意一端都可用 `--wordnet` 加载已验证的本地 SQLite 词义索引。提出 `oewn_kind_of` 问题时用明确的词义 ID。回答端能用自己的索引证明上位关系，并把用到的词义编号作为证据发回。同一次会话里的新定义也可以使用这个关系。索引的构建和词义编号查询见 [词库说明](LEXICON.zh-CN.md)。

```sh
python examples/language/wordnet_chat_demo.py --out runs/wordnet-chat --wordnet /path/to/lexicon.sqlite
```

演示先通过猫声约定新词，再对新词提问。对照组只改变接收端是否载入词库，保留全部提问和发送端输入。
