# 猫言 · MeowTongue

**v1.2.0**

> 我们想为人和猫留下一套共用的文字。今天，先让两个 AI 用猫叫说一句话，听见对方，再问一句。

猫言是一项跨物种交流研究。它从人类能认识的象形字出发，尝试让字形、猫声和计算机可读的信息表达同一句话。现阶段，人可以阅读字典、用猫字书写，两个 AI 可以借助协议交换声音。人和猫、猫和猫能否在未来使用同一套符号，是这个项目期望检验的研究问题。

**English** · MeowTongue is a research project exploring a shared pictographic language for people and cats. It includes a visual dictionary, binary notation, a recorded-cat audio transport, and reproducible evidence from an AI-to-AI pilot.

## v1.2.0 · 一声猫叫能传多远

我们重新检查了 32 个 WAV，逐个对照 16 个字典音节与原录音。3 个新短包通过两种猫声载体，干净音频全部恢复。把第一个正文声槽静音，保护版找回了全部 3 条，普通版一条也没找回。重混响下两版都失去了消息。

[第二轮验证报告](docs/round2/ROUND2_REPORT.zh-CN.md) · [频谱图](experiments/results/round2-dev114/spectrum.png) · [逐项结果](experiments/results/round2-dev114/conditions.csv) · [自己复验](docs/round2/RUNBOOK.zh-CN.md)

本轮提供数字信道测量和实机采集工具。跨模型协作、独立理解、Token 节省以及真实空气传输仍待验证。字典、字体和线路编号保持兼容。

## 阅读、收听和复验

| 内容 | 下载或查看 |
| --- | --- |
| 研究论文初稿 | [在线正文](paper/meowtongue.zh-CN.md) · [排版 PDF](paper/meowtongue.zh-CN.pdf) |
| 3,000 个猫字和 91 个组合词 | [字典 PDF](evidence/lexicon/cat-dictionary.pdf) · [字典与二进制表 JSON](evidence/lexicon/binary-table.json) · [离线应用 SDK](evidence/lexicon/cat-dictionary-sdk.zip) |
| 同一句话的计算机形式 | [幼猫在猫窝里睡觉 .bin](evidence/binary/kitten-asleep.bin) · [12 位编码说明](docs/CAT_DICTIONARY_LOGIC.zh-CN.md) |
| 声音和频谱 | [同一猫叫的源录音、旧版和清洗版](evidence/README.md#声音和频谱) · [18 条交流 WAV](evidence/wav) |
| 两个 AI 交流的证据 | [实验方法和逐项结果](docs/AI_CAT_EXCHANGE.zh-CN.md) · [原始判读、数据与哈希](experiments/results/ai-cat-exchange-dev113.json) |

## 两个 AI 说成了什么

在一轮编号 WAV 盲收实验里，**18 条消息全部正确解码**。前向四条平铺猫字有两条完整传达意图，另两条把不同的条件分组写成了同一串字。八条带句法结构的消息均保留了各自预设的关键信息。接收方还发起反向询证，区分了发送方亲见、转述来源和事实仍未知。详情包括人工评分、场景假设和音频耗时。[实验记录](docs/AI_CAT_EXCHANGE.zh-CN.md)

## 情绪与发声

猫言可分别表达感受、说话目的和发声方式。听一听真实家猫录音中的低吼、嘶声和嚎叫，再试着用猫字说「我害怕，请离我远一点」。[情绪附录和试听](evidence/emotion/README.md)

## 快速复验

使用 Python 3.11 或更高版本，在仓库根目录运行：

```sh
python -m pip install -e ".[security,round2]"
python experiments/verify_meowtongue_evidence.py
python -X utf8 experiments/replay_ai_cat_exchange.py
python -m unittest discover -s tests -v
meowtongue-demo --no-browser
```

第一条校验程序直接检查仓库里的原始 WAV 和二进制示例。回放程序重新生成全部 18 条 WAV，逐条检查解码、测量值和哈希。演示程序用本地参考程序生成自动答复。SDK 可在 App 的 WebView 中离线使用，Python 安装包的发行名是 `meowtongue`。已有 `awlp` 模块名和协议编号用于读取历史样本。[SDK 接入](sdk/cat-dictionary/README.md) · [音频与代码署名](docs/LICENSES.md) · [贡献指南](CONTRIBUTING.md)
