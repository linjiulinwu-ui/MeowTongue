# 有上下文的逻辑对话

两个 Agent 可以在猫叫里确认彼此用的是同一份词表。之后，一方可以引用刚收到的答复，只补对方追问的证据。接收方用自己记住的原问题和新增证据重新求值。

```sh
python examples/logic/dialogue_demo.py
python examples/logic/dialogue_demo.py --deny
```

输出包含八条逐轮 WAV、整段试听、实际解码的 JSON，以及和重发完整问题的时长比较。示例里，A 询问是否可到实验室、已获授权并且实验室开放。B 知道路和开闭记录，缺授权。A 从上一条答复的 `need` 读出缺的是哪条事实，再补发自己掌握的肯定或否定证据。两个进程通过 WAV 传递全部语义内容。

## 对话规则

1. 发起者用带 `action=logic.dialogue/1` 的 `hello` 提供名称、支持的版本和词表指纹。其中 hello 的 32 位消息 ID 也成为本次对话 ID。
2. 接收者检查版本 1 和自己所加载的词表指纹，返回 `ack`，其状态为 ready，并附带相同指纹。发起者核对指纹与原发起消息的引用。
3. 接下来的消息携带 `x-awlp-session`，并用 `context` 引用最后一条成功答复的 ID。`logic.dialogue.ask/1` 的 value 与普通逻辑问题相同。`logic.dialogue.supply/1` 的 value 只列出当前答复明确询问的临时事实，可以否定其中的原子命题。
4. 接收方把补充事实接到原问题的临时前提后，再求值。答复引用实际收到的请求。临时事实只在同一问题及其连续追问里有作用。发新问题便重置这些前提。
5. `close` 得到状态为 closed 的答复。第二个会话从一个新接收进程开始。一次对话至多接受 128 个请求，含开启和关闭。

接收方针对词表错误、会话编号错误、过期引用和未请求的补充证据返回可区分的错误。被拒绝的请求不推进当前对话。已接受的请求如果以完全相同的帧重传，会返回原有答复。用相同 ID 发送不同的帧会被拒绝。对话状态和重试缓存保存在接收进程内存中。跨重启、远程身份认证和长期防重放由更外层的应用处理。

## 先确认查询范围

dev25 起可用 `Initiator(lexicon, "A", domains={"places": [...]})` 开启 `logic.dialogue/2`。开启请求用 `versions=[2]`，同时发送 `x-awlp-domain-names` 与 `x-awlp-domains`。前者列出按 Unicode 码位排序且去重的域名，后者为这些域及成员的完整指纹。接收方核对后在 ready 答复里回送同样的范围和词表指纹。只携带后续变量的范围名即可继续问答。指纹算法见[域指纹](MEOW_CODEBOOK.zh-CN.md#域指纹)。

接收方可以有额外的本地域。量词和结果绑定引用未协商的域时返回 `domain-not-negotiated`。在已协商的集合里缺少或换入成员时，后续问答和重传会返回 `domain-mismatch`，最后成功的上下文保持有效，仍可关闭。初次协商不一致时，接收方回传错误并等待下一次开启。

```sh
python examples/logic/scoped_dialogue_demo.py
python examples/logic/scoped_dialogue_demo.py --mismatch
```

两个命令均启动独立进程，经 PCM 传送完整猫声。正常示例在范围确认后追问样品所在地点的开闭证据，收到补充后重新判断，再询问是否有地点关闭。另一例验证范围不一致的回执。输出目录有录音及实际解码的 JSON。两端需要 dev25 或更新版本。

## 补证后只传变化的结果

使用 dev26 的 `Initiator.supply(premises, delta=True)` 可发送 `logic.dialogue.supply/2`。若新旧结果都为绑定表、候选值与顺序完全一致，接收端可返回 `bindings-delta`。更新引用前一条完整答复，替换有变化的候选行，并携带恢复全文后的规范帧 CRC。规范编码没有更短、候选表结构改变或结果只有单个真假状态时，接收端返回完整答复。

发起端从最近一次成功答复恢复完整结果，再交给应用。错误会话、错误基础答复、错误行号和 CRC 失败都会被拒绝。同一条更新可以作为下一条更新的基础，前提是已经恢复过完整结果。

```sh
python examples/logic/scoped_dialogue_demo.py --delta
awlp-meow scan dialogue.wav --expand-dialogue --srt dialogue.srt
```

扫描器从同一录音较早的答复中恢复结果，在 JSON 的 `message` 输出完整表，在 `wire_message` 保存原更新。最近 128 张有会话编号的结果表可以作为基础。基础答复缺失或展开失败时，输出原更新和 `delta_error`。示例生成实际增量、同内容完整答复及全程录音。

## 独立接收端

```sh
awlp-meow listen-dialogue --lexicon examples/logic/everyday-lexicon.json --knowledge examples/logic/knowledge.json
```

默认载体是 `short-meow`。逐行向接收进程的 UTF-8 标准输入送入本机收到的 WAV 路径和回复去处。

```json
{"input":"received.wav","output":"reply.wav"}
```

进程写好回复 WAV 后，标准输出只给 `{"ok":true}`。如果录音解析或写入失败，会返回错误状态。对方听到回复后可用 `awlp-meow decode reply.wav --carrier short-meow` 查看内容。发起方可使用 Python API 的 `awlp.logic_dialogue.Initiator` 构造后续帧。

## 解码整场录音

```sh
awlp-meow scan dialogue.wav --srt dialogue.srt > decoded.jsonl
```

扫描器接受 8–48 kHz 单声道或双声道 PCM16 WAV，自动识别 `meow`、`short-meow`、`protected-meow` 和 `natural-meow`。逐行输出 JSON 对象，字段为 `start_seconds`、`end_seconds`、`carrier` 和 `message`。开始和结束时间用于定位和字幕，按识别到的帧估计。JSON Lines 中保留完整消息，SRT 显示摘要。一份录音里即使混有静音，或中间一条消息损坏，扫描仍会继续。若找不到可验证的消息，终端不会输出消息行。漏掉的消息可能是后续答复引用的前文，扫描器会如实保留该引用。

## 边听边解码

```sh
python -m pip install ".[audio]"
awlp-meow listen-live --mic
```

默认用设备提供的采样率。可用 `python -m sounddevice` 列设备，再用 `--device 1` 之类的参数选择。采样率可通过 `--rate` 指定，需在 8–48 kHz。按 Ctrl+C 停止。设备若报告输入块丢失，接收器会清除未完成的帧并重新搜寻起始音。此时后续时间按实际取得的 PCM 计。麦克风接入使用 PortAudio 支持的设备。 [设备选择和阻塞采样文档](https://python-sounddevice.readthedocs.io/en/latest/usage.html)

```sh
ffmpeg -i dialogue.wav -ac 1 -ar 24000 -f s16le dialogue.pcm
awlp-meow listen-live --pcm dialogue.pcm --rate 24000
```

把 `dialogue.pcm` 换成 `-` 即可从标准输入接收 PCM16LE，适用于能提供原始声音的程序。收到完整帧后，输出会立即刷新，字段与 `scan` 相同。实时接收不保存整段输入录音。PCM 窗口用于寻找开头，候选帧保留随后识别出的符号。候选数和长度有上限。多轮对话的应用状态由接收方程序维护。

对原速猫声，dev15 的实时接收会跟踪标称时钟及约 ±100、±200 ppm 五种读样比例。每组候选使用同一个帧起点，当一条路径恢复有效 CRC 后，只输出一次。它沿用原波形和帧格式。变化幅度超出测试范围、通话中的变速和音频丢失仍可能影响接收。

## 从声音直接回话

```sh
python examples/logic/pcm_dialogue_demo.py
python examples/logic/pcm_dialogue_demo.py --deny
python examples/logic/pcm_dialogue_demo.py --carrier natural-meow --clock-ppm 140 --word-ids
```

示例启动一个独立的接收进程。发送方和接收方各有一条持续打开的音频管道，确认词表、提问、追问、补证、关闭都走管道。演示把补证中的六个完整声槽变为静音。解码日志与两条真实流经管道的录音在演示结束后保存，可用 `scan` 独立核对。

第三条命令在 A 发往 B 的音频中模拟时钟偏差。B 回传到 A 的音频按标称采样率传输。软件以非实时速度传输这些采样。播放耗时和程序处理耗时分别记录。

```sh
awlp-meow respond-live --lexicon examples/logic/everyday-lexicon.json --knowledge examples/logic/knowledge.json
```

此命令从标准输入接收单声道 PCM16LE，默认 24 kHz，可用 `--rate` 指定输入采样率。标准输出是 24 kHz 单声道 PCM16LE 猫声答复，诊断走标准错误。输出跟随收到的载体。进程只回应有上下文的逻辑对话请求，环境中的普通帧和答复会被跳过。活动对话及重传记忆与 `listen-dialogue` 相同。

安装 `audio` 可选依赖后，可以加 `--mic` 直接用麦克风收听、用支持 24 kHz PCM16 的扬声器播放。用 `--device` 和 `--speaker` 指定输入和输出设备。播放时暂停收音，播放完再听。两端逐轮交替，发下一句前应让对方结束播放。可按 Ctrl+C 停止。目前通过设备接口替身验证了这一顺序，真实设备链路还待实测。

## 两台设备直接发起和接收

两台能安装 Python 音频依赖的设备可各开一个命令。先启动接收端，在两台设备之间建立可传送录音的音频路径，再启动发起端。同处一室可用扬声器和麦克风；通话应用的音频路由取决于它能否保留原始录音。

```sh
python -m pip install ".[audio]"
awlp-meow respond-live --mic --lexicon examples/logic/everyday-lexicon.json --knowledge examples/logic/console_knowledge.json --dense-logic --compact-bindings
```

```sh
awlp-meow converse --mic --lexicon examples/logic/everyday-lexicon.json --language examples/logic/public-language.json --scope places --delta
```

在发起端先输入 `/open`，等到 ready 后每行输入一个命令或问题。

```text
样品在哪里，并且那里没有关闭吗？
/supply [["not", ["closed", "lab"]]]
有没有地点关闭了？
/close
```

补证由发起者按收到的 `need` 和自己掌握的信息填写。离线句式不明确时，发起端在本地列出可澄清的对象。接收超时时用 `/retry` 原样重发，保持同一个消息 ID。默认在本端播放完成后等 300 秒，`--timeout 0` 可无限等待。双方可用 `--device` 与 `--speaker` 选音频设备，接收端默认在答复前留 0.35 秒切换，`--reply-delay` 可调整。指定 `--report` 可把本地事件存成一个新文件。

dev34 的 `converse --retries 1` 在每条请求超时后自动重发一次，发出的 PCM 与第一次相同。`--retries N` 需要正数 `--timeout`，等待从每次播放完成后开始。实际播放时，等待时间需覆盖接收方切换和播放完整答复的时长。匹配的答复或错误消息都会结束本次重发。自动次数用完后，请求仍可通过 `/retry` 从本机继续。重发前报告会写一条 `retry` 事件，包含请求 ID 和第几次发送。

```sh
python examples/logic/retry_dialogue_demo.py
```

此演示让中间的 PCM 转发程序按帧丢掉一条请求和一条答复。发生答复丢失时，接收端使用同一请求 ID 对应的缓存答复。十五秒超时用于非实时 PCM 管道实验。

dev35 起可用 `/ask` 直接输入 JSON 逻辑问句。例如 `/ask {"ask":["authorized","lab"]}`。可选的 `define` 让这道题组合出新词，`/supply` 仍然补底层证据。双方使用支持定义的版本时，可运行 `python examples/logic/console_dialogue_demo.py --definitions --compact-open --compact-turns`，从未知逐轮补证到肯定。 [定义语法](LOGIC.zh-CN.md#在问题里定义新词)

也可用 `converse --pcm --script 命令.txt`。脚本为 UTF-8，每行一个命令或问题。标准输入和输出传 24 kHz 单声道 PCM16LE，回执与澄清留在本地报告或标准错误。以下命令在一台电脑启动两个独立进程，并保存双方收到的音轨。

```sh
python examples/logic/console_dialogue_demo.py
```

### 跨轮指代

dev45 可在带多个临时条件的下一题中使用上一轮解码得到的对象，例如「假设获准进入那里，并且文件夹在那里，能从调度中心到那里吗？」。发送内容保留明确的对象 ID 和有序前提，接收端按本地规则计算。[临时条件的用法](INTENT.zh-CN.md#带多个临时条件的追问)

dev29 发起端可以在上一轮确认样品位于西实验室后，接着问「那里没有关闭吗？」。发送前把「那里」解析成 `lab`，发出的公式为 `not closed(lab)`，消息仍引用前一条答复的 ID。两个人都符合上一轮结果时，「这个人」会在本机列出两个候选人，等使用者明确其中一位。上一轮只有未证实候选或结果表不完整时同样需要澄清。命名对象可以延续为话题，例如问过「玛雅拥有样品吗？」后，「它」可以指样品，先前的拥有关系仍按原证据解释。

```sh
python examples/logic/console_dialogue_demo.py --referents
```

此示例启动独立的发起端与接收端。只有接收端读取 `referent_knowledge.json`。两个进程互传 PCM。发起端用完整校验通过且与当前会话匹配的回应更新候选，也能使用补证后的完整表。接收端使用原来的线格式，无须为指代功能升级。

### 撤回或更正临时前提

在 dev30 的发起命令上加 `--revision`。双方在 `hello` 和 `ready` 中用 `x-awlp-revision: 1` 确认能力；旧接收方可以继续问答。没有收到确认时，`/revise` 停在发起端。下面第一行撤回一条临时线索。第二行是另一种用法，原线索仍在当前问题中时，可以在同一条消息里撤回并改成否定。

```text
/revise {"remove":[["authorized","lab"]]}
/revise {"remove":[["authorized","lab"]],"add":[["not",["authorized","lab"]]]}
```

`logic.dialogue.revise/1` 的 `value` 包含 `remove` 与 `add`，省略命令中的 `add` 会发送空列表。只能撤回当前问题中发起方自己提供的精确有符号文字，包括原问题中的临时前提和随后提供的线索。`add` 只可逐条反转已撤回命题的肯定或否定。任何无效项都会使整个修改失败。接收端使用剩余前提和自己的事实、规则重新求值，返回完整答复，发起端据其更新跨轮指代候选。请求引用最后一条成功答复，同 ID、同内容的重试返回原答复。证据编号 `premise:N` 对应这一轮重新求值时的临时前提位置。

```sh
python examples/logic/console_dialogue_demo.py --revision
```

### 紧凑回合编号

dev31 的 `converse --compact-turns` 在 `hello` 中请求 `x-awlp-compact-turns`，收到值为 `1` 的确认后启用。会话号依旧是随机 32 位整数，发起端给后续请求分配相对于会话号的偶数偏移，接收端给成功答复分配对应请求编号加一。加法按模 `2^32` 进行。保留完整的会话号、消息号和成功答复的引用。没有确认时双方沿用完整编号。短偏移超出范围、编号已用或字段不能表示时，程序仍可发送普通帧。

```sh
python examples/logic/console_dialogue_demo.py --revision --compact-turns
```

紧凑模式把重复的大整数改写成会话号和短偏移。解码单帧即可还原完整编号并核对原 CRC，录音无须从开场开始。失败请求占用一个编号，下一条请求仍引用最近成功的答复，遇到这种间隔会显式发送上下文偏移。编号用于匹配会话，鉴权规则沿用原协议。

### 紧凑开场

确认双方都使用 dev32 或更新版本时，可加 `--compact-open`。它用短格式发送 `hello` 和 `ready`，并继续校验词表、范围和各能力位。公共词表和域仅在指纹及名称完全匹配时才使用短编号。自定义范围传输完整指纹并由接收方核对。与旧版互通时用默认开场。

```sh
python examples/logic/console_dialogue_demo.py --revision --compact-turns --compact-open
```

### 跨轮复用定义

双方使用 dev37 后，发起端用 `converse --definitions` 在开场请求 `x-awlp-definitions: 1`。只有收到确认能力的 `ready` 才能发送以下命令。使用 `--compact-open` 时，接收端也需要认识该能力位。与旧端通信可使用普通开场和普通问句。

```text
/define [{"name":"可进入","params":["?p"],"body":["and",["authorized","?p"],["not",["closed","?p"]]]}]
/ask-defined {"ask":["可进入","lab"]}
/ask-defined {"ask":["可进入","east_lab"]}
```

接收端检查声明顺序、公式和已协商的域。成功后返回 `state: "defined"`，`value` 是词典与定义的指纹。发起端核对指纹，并在每条 `logic.dialogue.ask-defined/1` 的 `x-awlp-definition-ref` 中引用这条确认的消息号。常规 `context` 仍引用最近一次成功答复。接收端用自己已有的事实推导结果。补证或撤回只影响当前问题。新的成功声明替换旧表，并清除当前问题。失败的声明保留旧表。精准重试同一声明可取回同一确认。普通 `/ask` 仍可以按题单独声明新词。单个 `ask-defined` 音频可独立解出公式和引用，实际求值时需要持有已确认的定义。

指纹输入为 ASCII 前缀 `awlp/dialogue-definitions/1` 加一个零字节，再拼接 MessagePack 数组 `[lexicon_fingerprint, domain_fingerprint_or_nil, declarations]`。两个指纹是小写十六进制字符串，无协商范围时域指纹为 nil。声明数组保持顺序，映射键按规范 AWLP 的规则排序。取 SHA-256 的前 16 字节，规范帧用小写十六进制传输。

```sh
python examples/logic/console_dialogue_demo.py --compare-shared-definitions
```

### 短词编号

双方使用 dev38 时，`converse --indexed-definitions` 会请求 `x-awlp-definitions: 1` 和 `x-awlp-indexed-definitions: 1`。收到两项确认后，`/ask-defined` 会把公式中已声明的谓词名称换成其零基序号。举例来说，第二条定义的调用 `["可交接","lab"]` 在消息中为 `["$def",1,"lab"]`。公式中的常量、算术和量词的域保持原义。接收端同时验证 `x-awlp-definition-ref`，再展开有效序号并进行推理。每个序号只在该确认的词表中有意义。

启用紧凑回合编号时，只含公共词、少量整数、声明调用和逻辑连接词的问句可使用下文的紧凑二进制格式。其他公式选用普通符号格式，继续使用同一词表。没有短词编号确认时，问句沿用完整谓词名。单帧解码可以得到序号和实参。恢复可读词名需要同一会话的已确认定义。

```sh
python examples/logic/console_dialogue_demo.py --compare-indexed-definitions
```

## 紧凑线格式

符号逻辑正文沿用 MessagePack 数组和原始规范 AWLP 帧末四字节 CRC。会话记录以 `-3` 开头，下一项为记录类型。

| 类型 | 后续参数 |
|---|---|
| 0，hello | id, sender, fingerprint |
| 1，ready | session, id, context, fingerprint |
| 2，ask | session, id, context, ask, bind?, with? |
| 3，supply | session, id, context, premises |
| 4，逻辑答复 | session, id, context, state, details |
| 5，close | session, id, context |
| 6，closed | session, id, context |
| 11，revise | session, id, context, remove, add |
| 12，支持更正的 ready | session, id, context, fingerprint |
| 13，支持更正的 scoped ready | session, id, context, fingerprint, domain_names, domain_fingerprint |
| 14，支持紧凑回合的 ready | session, revision_capability, fingerprint, domain_names?, domain_fingerprint? |
| 15，紧凑 hello | session, flags, sender, lexicon, scope? |
| 46，紧凑 ready | session, flags, reply_id_or_nil, lexicon, scope? |
| 47，define | session, id, context, declarations |
| 48，defined | session, id, context, digest |
| 49，ask-defined | session, id, context, reference_or_nil, [ask, bind?, with?] |
| 50，ask-indexed | session, id, context, reference_or_nil, [ask, bind?, with?] |

类型 14 的 `id` 是 `session + 1`，`context` 是 `session`。`revision_capability` 为 0 或 1。可选域参数成对出现。对于回合类型 `t ∈ {2, 3, 4, 5, 6, 9, 10, 11, 47, 48, 49, 50}`，类型 `16 + t` 传 `session, id_offset, context_offset`，类型 `32 + t` 传 `session, id_offset` 并隐含 `context_offset = id_offset - 1`，其后沿用类型 `t` 的正文。偏移满足 `0 ≤ context_offset < id_offset ≤ 255`。47、48、49 及其相对形式从 dev37 起可用，50 及其相对形式从 dev38 起可用。

类型 15 和 46 展开时补上 `x-awlp-compact-open: 1`。`flags` 的位 0 对应 `x-awlp-revision`，位 1 对应 `x-awlp-compact-turns`，dev37 的位 2 对应 `x-awlp-definitions`。置位的字段展开为 1，其余位必须为零。`lexicon` 可以是公共表中的整数索引，也可以是 16 字节指纹。`scope` 省略时是 `logic.dialogue/1` 开场，存在时是 `logic.dialogue/2`。公共域组合用位掩码，按码本顺序恢复域名和完整指纹。显式范围使用 `[domain_names, fingerprint]`，其中指纹也可引用公共位掩码。类型 46 的 `context` 等于 `session`，`reply_id_or_nil` 为 nil 时编号是 `(session + 1) mod 2^32`。用展开后的完整消息验证原 CRC。

类型 47 把每条声明按 `[name, params, encoded_body]` 发送。类型 48 把定义指纹作为 16 字节的 bin 发出。类型 49 和 50 的引用为 nil 时取该帧的 `context`，相对类型的非空引用则是相对于 `session` 的偏移，偏移必须小于该请求的编号偏移。解码后还原 `x-awlp-definition-ref` 的完整消息号。普通形式使用完整消息号。dev38 的开场能力位 3 对应 `x-awlp-indexed-definitions`，同时需要位 2。

紧凑二进制问句使用 dense-logic 载荷类型，起始字节为 MessagePack 的保留值 `0xc1`。随后是一个 flags 字节、4 字节大端无符号会话号和 1 字节消息号偏移。flags 的位 0 表示接下来有 1 字节的显式上下文偏移，否则上下文偏移是消息号偏移减 1。位 1 表示再读 1 字节定义确认偏移，否则使用上下文偏移。其余位为 0。要求 `1 ≤ 定义确认偏移 ≤ 上下文偏移 < 消息号偏移 ≤ 255`，编号加法按模 `2^32`。

后接一棵前缀编码的公式树。节点码 0–63 是已声明的谓词序号，64 加公共词序号表示普通谓词，二者都紧跟 1 字节参数个数和对应的参数码。公共词按机器可读码本的 `packed_word_table` 排列。参数码 64–127 表示整数 −32 至 31。其余有效参数码引用公共词。节点码 128–132 依次表示 `and`、`or`、`not`、`implies`、`iff`，其中前两项各加 1 字节子公式数（0–63），其余固定为一、二、二个子公式。最后四字节是展开为规范 AWLP 帧后的 CRC。音频调制和猫叫录音沿用现有载体。

指纹是 16 字节的 MessagePack bin。公式、前提、状态和证据的符号展开沿用[猫语码本](MEOW_CODEBOOK.zh-CN.md)。CRC 覆盖展开后的规范 AWLP 帧。dev4 解码器可解读上一版文件。接收该对话格式需要双方使用 dev4 或更新版本。

请求更正能力的 `hello` 走通用 AWLP 封装，让旧接收端也能解码。支持该能力的接收方可用 12 或 13 确认。11、12、13 需要 dev30 或更新版本。
