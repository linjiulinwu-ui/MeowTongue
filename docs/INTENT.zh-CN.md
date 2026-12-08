# 从中英文问句生成猫语草稿

先生成草稿，检查指代、条件和否定，再通过纯猫声发送。遇到“实验室”这样的多义名称，离线解析器返回澄清及候选对象。选择具体指代后重新写一句即可。

```sh
python examples/logic/intent_demo.py
```

演示先试一句有歧义的话，再生成包含“西实验室”的问句。它核对草稿中的关系和否定，并让独立进程通过 WAV 收听、按自己的知识判断、回传结果。

## 写一句话

```sh
awlp-meow propose "能从调度中心到西实验室，并且西实验室没有关闭吗？" --lexicon examples/logic/everyday-lexicon.json --language examples/logic/public-language.json > draft.json
awlp-meow send-intent draft.json question.wav --lexicon examples/logic/everyday-lexicon.json --language examples/logic/public-language.json
awlp-meow reason question.wav answer.wav --carrier short-meow --lexicon examples/logic/everyday-lexicon.json --knowledge examples/logic/knowledge.json
awlp-meow decode answer.wav --carrier short-meow
```

若用 Windows PowerShell 5，请以 `| Set-Content -Encoding UTF8 draft.json` 替换上面的重定向。草稿中的 `status` 为 `clarify` 时可查看 `question` 和 `options`。发送命令接受 `ready` 草稿，并再次验证与当前词表及公开对象的关系。

已测试的离线表达涵盖方位、许可、显式否定、所有权、交付、事件先后和任务依赖。句子可以用“并且”“或者”或英文 and、or 连接。“如果……那么……”输出蕴含式。“假设 X，Y 吗？”把 X 限定为当前问题的临时前提。未覆盖的说法会返回细化问题。已有自由句传输可用 `awlp-meow say`。

### 带多个临时条件的追问

dev45 起，可用「假设 A，并且 B，C 吗？」或 `Assuming A and B, C?`。发端按原顺序把 A、B 分别写入 `value.with`。条件里的唯一对象可以被「那里」「它」等词继续引用。也可以从上一轮已解码的结果先取得唯一对象，再写当前的临时前提。多个可能对象时先澄清。如果条件用「或者」连接或含有待求变量，也会先澄清。

例如，先问「样品在哪里？」，再问「假设获准进入那里，并且文件夹在那里，能从调度中心到那里吗？」。接收方根据两个临时条件和它自己的通行记录推理。另起一题时，由接收方按新问题的前提重新求值。用以下命令可运行两个互不共享知识文件的端点。

```sh
python examples/logic/console_dialogue_demo.py --assumptions --carrier brief-meow --compact-turns --compact-open --packed-replies
```

dev16 的公开表可加 `count_forms`。每项给出 `variable`、`domain`、`body` 和一组含单个 `{count}` 占位符的 `wording`。占位符匹配「至少两」「恰好一」「不超过二十一」等中文数量短语，或 `at least two`、`exactly one`、`at most twenty-one` 等英文短语。数字范围为 0–99，也接受阿拉伯数字。`body` 使用公开词表和变量，载入时就会核对角色和域。见 [房间和设备样例](../examples/logic/counting-vocabulary.json)。

## 谁、哪里、哪一个

从 dev22 起，公开表可在 `question_words` 中按域登记疑问词和指代词。它们可插入任何匹配该域的角色占位符。`which` 要求接收方列出候选项；一条问句可以同时询问人和物。`same` 引用本句此前分句里唯一且类型相符的已知对象或待求对象。前文有两个可能的地点时，单说「那里」会收到澄清。

从 dev29 起，`converse` 也能解析跨轮指代。优先使用本句前面已经提到的对象。该类型在本句尚未出现时，参考上一道成功完成的问句中明确提到的对象，以及对应答复的完整结果表。唯一的候选还必须有肯定证据或明确的名称。`unknown` 和 `both` 会保留为需要澄清的候选，`false` 的结果行不贡献候选。解析出的对象 ID 随下一道问句发送。上一轮的事实和临时前提仍各有自己的作用域。 [双端复现](LOGIC_DIALOGUE.zh-CN.md#跨轮指代)

dev46 可在没有临时前提的简短问句之后只说「那东实验室呢？」或 `What about the east lab?`。如果新对象只对应上一句的一个角色，发端补回原关系与否定，发送完整公式。若两处角色都可替换，或「实验室」可指两个对象，发端会先请求澄清。

| 输入 | 草稿含义 |
|---|---|
| 样品在哪里，并且那里没有关闭吗？ | 求一个地点，样品在该地点，且该地点没有关闭 |
| 谁把哪件物品交给小梅了？ | 同时求交付者和物品，收件人是小梅 |
| 有没有地点关闭了？ | 至少一个地点关闭 |
| 每个地点都没有关闭吗？ | 每个地点都满足未关闭 |
| 并非每个地点都关闭了吗？ | 询问「所有地点均关闭」的否定 |

`forall` 和 `exists` 分别限定当前匹配分句的所有成员和至少一个成员。分句外可用「并非」或 `it is not the case that` 否定整个式子。一个分句同时出现全称和存在量词、读法不唯一时，解析器请求澄清。可以用下文的显式范围或公式入口标明量词顺序。

包含绑定或量词的草稿会保存 `domain_fingerprint`。发送时核对草稿所用的范围，接收端再核对其本地范围。只有涉及的域及其成员参与计算；相同成员重新排序不影响结果。绑定答复为每组值给出成立、反驳、缺证据或证据冲突，实际状态来自接收方自己的知识文件。需要 dev22 或更新版本处理这种问句。独立复现可运行 `python examples/logic/question_words_demo.py`。

两端都使用 dev23 或更新版本时，可在接收端的 `reason` 或 `respond-live` 加 `--compact-bindings`，只发送一次候选结果的列名。普通 `decode` 和 `scan` 会恢复完整的行和证据。运行 `python examples/logic/question_words_demo.py --compact-bindings` 可以比较同一答复用两种格式播放的实际时长。

dev24 的 `send-intent` 可加 `--compact-questions`。变量名称只在问句的局部表里发一次，恰好匹配公开范围时可用短编号指代其完整指纹。收听仍用普通 `decode` 或 `scan`。运行 `python examples/logic/question_words_demo.py --compact-questions --compact-bindings` 可对照同一条问句和答复的播放时长。

双方使用 dev40 时，`send-intent --packed-questions` 可为同一个问句选择更短的编码。解码仍还原变量、域指纹、临时前提和量词的先后。运行 `python examples/logic/scoped_intent_demo.py --compare-packed-questions --out runs/packed-questions` 可按同一载体对照录音。[前缀编码的逻辑问句](MEOW_CODEBOOK.zh-CN.md#前缀编码的逻辑问句)

## 为复杂句标明量词范围

dev39 的离线发起端接受带 `@标签` 的中英文范围前缀。括号里给一类对象的成员起个标签，冒号后再次使用标签就指同一个成员。前缀按照书写顺序由外到内绑定。中英文可以使用不同的标签，发送时统一按绑定顺序生成变量名。

| 中英文写法 | 精确含义 |
|---|---|
| 对每个人(@人)：存在物品(@物)：@人拥有@物吗？ | 每个人各有某件物品，物品可随人变化 |
| There exists item (@i): for every person (@p): does @p own @i? | 有同一件物品，每个人都拥有它 |
| 对每个人(@人)：恰好一件物品(@物)：@人拥有@物吗？ | 对每个人，数他拥有的物品，必须恰好一件 |
| For every place (@p): if @p is closed, then the sample is in @p? | 对每个地点，检查关闭是否蕴含样品在该处 |

可用前缀是「对每个」「存在」以及原有的数量短语，英文为 `for every`、`there exists`、`at least`、`at most`、`exactly`。中文数量和域名之间可以用空格或「个、件、名、处、项、间」。标签需满足标识符规则，且当前有效范围内不能重名。新词表选项 `domain_words` 可为每个已声明的域添加别名，域 ID 本身也可用。接收方仍校验原有域指纹。

未声明的标签、类型不匹配，以及并列分句无法明确范围时，发起端请求澄清。复杂的括号分组可以直接写公式。此功能识别显式范围及公开配置中的自然句式。无需更新波形格式。

```sh
python examples/logic/scoped_intent_demo.py --out runs/scoped-intent
python experiments/benchmark_scope_semantics.py --out runs/scoped-intent/model-check.json
```

## 给自己的领域加词

共享词表给关系规定含义和角色。[公开语言配置](../examples/logic/public-language.json) 在此基础上给出实体 ID、别名、有限域和相应句式。每条 forms 记录定义一个谓词与它的各个角色所属的域。wording 是可匹配的自然句式，使用 `{角色名}` 插入有类型的对象。可用 `negated: true` 为否定另写句式。接收端的事实和推理规则来自独立的知识文件。

`propose --backend llm` 可使用已配置的聊天型模型。发送给模型的内容是输入文本、公开词表及公开实体范围。返回预测草稿仍须通过语法、角色范围和有限域校验，再由操作者核对原意。若草稿使用量词，收发双方需要约定域名和成员的含义。模型接口的测试使用替身，实际示例在离线模式运行。
