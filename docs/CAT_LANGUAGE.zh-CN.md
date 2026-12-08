# AWLP 猫猫语言整体方案

猫猫语言把**一句话的含义、它写成的字、它发出的声音**连成同一套系统。比如「窝没有湿吗」是一条否定问句。可以用喵文字写它，用原速猫叫问它，也可以用 JSON 给另一款模型检查它。接收方从字或声音恢复同一个问句，再用自己的证据决定怎么回答。

词汇持续建设使用[固定条目进度与生成流水线](LANGUAGE_PROGRESS.zh-CN.md)。

## 一句话怎么走完全程

| 环节 | 共同约定 | 目前入口 |
| --- | --- | --- |
| 准备一句话 | 结构化话语区分问、说、质疑、定义和请求。条件、证据、变量绑定和上下文都有明确的位置。 | `awlp-language draft`，也可直接写 AWLP JSON |
| 读写 | Meowscript 用原创字形写同一份语义结构，保留新名字和嵌套逻辑。 | `awlp-script encode` / `decode` |
| 共同词义 | 新词用定义消息说明。双方确认后，在同一场会话里可引用该定义。 | `open.chat/3` 的共享会话词典 |
| 发音 | 声音编译器挑选现有可逆编码，输出原速录音编号、停顿和节拍。发音方案同时决定单声长度和是否带纠错。 | `awlp-script score` / `play-score`，或 `speak` |
| 听懂 | 接收方解调并通过帧校验，还原消息。程序可以显示字形或用本地证据求值。 | `awlp-script listen` / `awlp-language receive` / `chat` |
| 继续交谈 | 各端保留自己的证据。遇到未知、冲突或词义不一致时，选择追问、补证、澄清或结束。 | 多轮示例、会话引擎和模型适配器 |

写法、语义和音频线路各有独立版本。画成什么形状由字表决定，一句话什么意思由语义码本决定，怎么排列猫叫由载体决定。单声猫叫表达固定短语仍可走 `single-meow/1`；开放句子走可组合的语义帧。两端对照时使用同一个会话词典和载体。

## 可编程地发音

先将一条 JSON 话语写成字稿。`speak` 支持单条结构化话语、原文字符串或完整 AWLP 包。完整包保留原有消息号与上下文。带范围的结构化话语用 `--domains` 提供共同的有限域。新的独立问句可以带本题定义，`chat` 则复用已确认的会话定义。

```sh
awlp-script encode question.json question.meow
awlp-script speak question.meow question.wav --carrier brief-meow
awlp-script listen question.wav restored.meow --carrier brief-meow --act
awlp-script score question.meow question.score.json --carrier brief-meow
awlp-script play-score question.score.json reproduced.wav
```

`listen` 默认写回整个 AWLP 包。原输入是结构化话语时可用 `--act`，是原文字符串时可用 `--text`。`score` 导出版本、载体名和每声的符号编号。`Score.calls()` 展开为准确的样本时间、录音编号、速度、前置停顿和时隙长度。播放器先校验整个乐谱能恢复一个合法帧。

```python
from pathlib import Path
from awlp.cat_voice import compile_score, frame

question = frame({"act": "ask", "ask": ["not", ["wet", "窝"]]}, ident=41)
quick = compile_score(question, carrier="brief-meow")
gentle = compile_score(question, carrier="gentle-meow")
guarded = compile_score(question, carrier="protected-brief-meow")
for call in quick.calls():
    print(call.start_sample, call.voice, call.voice_offset_samples)
quick.write(Path("question.wav"))
```

`brief-meow` 使用柔和处理的 420 毫秒原速录音片段。`gentle-meow` 保留完整原速叫声，`protected-brief-meow` 为短发音增加纠错符号。同一条话换发音谱，接收方按该载体读回同一份意义。任意改音高或节奏会改变当前载体的识别条件。探索音乐化或自创发音时，先设计双方约定的声音码本，并在独立声道验证后接入同样的语义层。

## 怎样做到短而准确

1. **先少写重复的信息。** 一次讲清一个新词，确认后只引用它。语义能精确表达才进入结构化路径，保留证据不足和冲突。暂无对应结构的内容可以原文保留。
2. **把重复压在声音发出前。** 现有紧凑编码按实际猫叫时隙选择较短的格式。会话再省去重复的实体名、定义和部分头部。字稿后续可为已确认的新词增加合字，底层仍能回到同一个词义。
3. **把可靠性和听感放在一起测。** 同一句话分别报告原始语义量、序列化字节、猫叫次数、原速播放时长、解码正确率。对接模型后再额外报告实际 Token 用量。设备试验比较安静室内、噪声、回声和电话链路，同时保留同载体无噪声对照。

## 当前验收与后续关卡

```sh
python experiments/verify_cat_voice.py
python examples/language/meowscript_dialogue.py --voice brief-meow
python -m unittest discover -s tests -v
```

- **书写与发音闭环。** 同一句话换原速发音方案能还原同一份消息与字稿。七句对话以 WAV 作为两端唯一的对话数据，收端解码后才作答。更改一条独有线索，最终结论和提议随之改变。相同七句话、相同 `brief-meow` 载体逐帧渲染实测，独立包对照为 788.70 秒，复用紧凑会话表示为 242.22 秒，原速播放长度减少 69.3%。这组对照只计算七条实际话语，复用现有会话压缩格式。试听或解释带会话引用的单条 WAV 时，需要它之前的对话状态。见 `experiments/results/cat-voice-dev62.json` 和 `experiments/results/meowscript-spoken-dialogue-dev62.json`。
- **独立模型。** 沿用陌生话题盲测的私有线索与评测端答案。实跑两个配置模型，分别看释义、追问、证据和对话成本。模型用量以接口实报为准。
- **合字与会话缩短。** 以同样的实际对话比较首次定义和重复引用。通过双端独立解码、重放和格式兼容检查之后，再考虑加入新的书写规则或载体。现有线路继续使用 v1 帧与 `open.chat/3`。
- **真实声音通道。** 分别用扬声器与麦克风、通话设备做采样，测回声、编解码与干扰下的恢复率。真实通话与开放话题的结果各自以实测归档。

本地闭环的完备性针对 AWLP 已实现的结构和可逆发音。自然语言的开放表达能力、真机声道以及短句听感需要各自的实测。
