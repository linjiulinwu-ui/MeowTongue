# 共享词表与词义推理

在同一个词表中，`可达(destination=lab, start=hub)` 和 `reachable(hub, lab)` 产生相同的结构化问句。位置可以按参数名写明。接收方继续用自己的事实和规则回答，因此“去得了”和“从那里回得来”是两个问题。

## 共享的格式

[示例词表](../examples/logic/everyday-lexicon.json) 定义了 20 个带中英文名称的谓词。文件顶层有 `schema`、`name`、`revision`、`words`。schema 为 1，revision 为正的 32 位整数。words 用规范名作键，词条列出 `roles`、`aliases`、`meaning`。roles 是顺序固定的参数名列表，最多八项。规范名和别名在整张表中唯一。解析器接受完整的具名参数列表或完整的位置参数列表。写成 JSON 知识库时请用规范名。

对词表做 UTF-8 JSON 序列化，递归对对象键按 Unicode 码位排序，省去分隔符外的空格，保留数组顺序和非 ASCII 字符。取 SHA-256 的前 16 字节为词表指纹。逻辑消息通过 `logic.lexical/1` 要求接收方使用相同指纹。少词表时返回 `lexicon-required`，指纹不同则返回 `lexicon-mismatch`。接收方能为该会话加载额外的本地谓词签名，只要它们与共享词表兼容。

词条的释义和角色表达双方的约定。参数的取值域、单位、时区及证据标准如果会影响结果，应由应用词表进一步定义。指纹确认双方使用同一份文件。发送方身份由独立的认证方案建立。

```sh
awlp-meow ask-logic route.wav '可达(destination=lab, start=hub)' --lexicon examples/logic/everyday-lexicon.json
awlp-meow reason route.wav reply.wav --carrier meow --knowledge examples/logic/knowledge.json --lexicon examples/logic/everyday-lexicon.json
awlp-meow decode reply.wav --carrier meow
```

## 可选的开放英语词网

AWLP 能直接读取 Open English WordNet 2025 的官方 WN-LMF XML 压缩包，为词条、词义和上下位关系建立本地 SQLite 索引。安装 Python 包不需要下载这些数据。索引验证该发行文件 SHA-256 为 `9ca6d1dcb75f822fdd66617f7d9da48142ace38dd544d6ad5e2feca1674ad3fe`。数据归功于 Princeton WordNet 和 Open English WordNet 项目，按 CC BY 4.0 提供。[官方发布和下载](https://en-word.net/downloads) · [上游许可](https://github.com/globalwordnet/english-wordnet/blob/main/LICENSE.md)

从官方下载页保存 `english-wordnet-2025.xml.gz` 后运行以下命令。lookup 列出同词的不同词义及编号。提问者选择编号后，才会将该含义发给对方。

```sh
awlp-wordnet index english-wordnet-2025.xml.gz oewn-2025.sqlite
awlp-wordnet lookup oewn-2025.sqlite cat
awlp-wordnet lookup oewn-2025.sqlite mammal
awlp-meow ask-logic cat-question.wav "属于类别(category='oewn-01864419-n', term='oewn-02124272-n')" --lexicon examples/logic/everyday-lexicon.json
awlp-meow reason cat-question.wav cat-answer.wav --carrier meow --lexicon examples/logic/everyday-lexicon.json --wordnet oewn-2025.sqlite --knowledge examples/logic/empty-knowledge.json
awlp-meow decode cat-answer.wav --carrier meow
```

`oewn_kind_of(term, category)` 表示两个已登记的词义相同，或 term 通过一条以上 hypernym 边到达 category。查询成功会附带可从数据集复核的词义编号。关系可以放进否定、量词和局部规则中。有明确本地反证时返回冲突。词网里找不到路径时自然保留为未知。词网规模描述英语词条及词义覆盖，日常长对话仍需更广的语料与任务验证。

也可运行 `python examples/logic/wordnet_demo.py oewn-2025.sqlite`。本例选取 `cat` 的家猫和履带车辆两个词义，发送给独立接收进程。录音与实际解码结果一起保存。可查看本次[实测记录](../experiments/results/wordnet-dev2.json)。

dev3 可以为同一演示加 `--carrier short-meow`。短猫声模式使用紧凑的词义编号传输，接收端仍恢复完整的英文词网词义 ID 和证据 ID。

## 中、英、日、西词义对齐

dev17 可以在建库时额外导入 Open Multilingual Wordnet 2.0 的简体中文 (`cmn-Hans`)、日语 (`ja`) 和西班牙语 (`es`) 发布包。导入者核对各包的 SHA-256，只读包内指定的 XML 文件。对齐使用两个发行版同时给出的 CILI 编号。原始词形、输入语言及对应的英语词义分开存储，找不到目标词义的源映射不进入索引。[OMW 2.0 发布页](https://github.com/omwn/omw-data/releases/tag/v2.0) · [CILI 项目](https://github.com/globalwordnet/cili)

从发布页获取 `omw-cmn-2.0.tar.xz`、`omw-ja-2.0.tar.xz` 和 `omw-es-2.0.tar.xz`。把它们和前节的英文压缩包一起放进工作目录。可以只导入需要的语言。旧的英语数据库仍能读，增加语言时请建立一个新数据库。

```sh
awlp-wordnet index english-wordnet-2025.xml.gz oewn-2025-multi.sqlite --omw omw-cmn-2.0.tar.xz --omw omw-ja-2.0.tar.xz --omw omw-es-2.0.tar.xz
awlp-wordnet lookup oewn-2025-multi.sqlite 猫 --language cmn-Hans
awlp-wordnet translate oewn-2025-multi.sqlite banco --from-language es --to-language en
```

`lookup` 返回与该词形相连的词义，`translate` 在每个词义下列出目标语言的词形。词网未收录的译名会留空。同一个词形可能有多个词义，找到的词义也可能来自不同语域。句子自动翻译与基于上下文的自动消歧仍需单独实现。

`ask` 可以分别指定关系两端的语言。只有两端的词义都唯一，或用 `--term-sense` 和 `--category-sense` 从候选中指定后，才写 WAV。遇到歧义、无匹配或指定编号不属于该词形时，返回 `status: clarify` 和候选项，无需传出声音。

```sh
awlp-wordnet ask oewn-2025-multi.sqlite question.wav 猫 mammal --term-language cmn-Hans --term-sense oewn-02124272-n --lexicon examples/logic/everyday-lexicon.json
awlp-meow reason question.wav reply.wav --carrier short-meow --wordnet oewn-2025.sqlite --knowledge examples/logic/empty-knowledge.json --lexicon examples/logic/everyday-lexicon.json
python examples/logic/multilingual_demo.py oewn-2025-multi.sqlite oewn-2025.sqlite
```

发送端用本地 CILI 映射把词形还原成英文词网的词义 ID。声音只携带选定的 ID 和关系，两端可安装不同的语言包。独立接收端用自己的英文词网沿上位关系查证。同一个 `banco` 确认为银行或长椅时，发送的词义不同。示例中「是金融机构」分别得到 `true` 和 `unknown`。词网找不到路径仍表示未知。
