# 猫言原始实验材料

## 声音和频谱

- 同一声猫叫的 [源录音](wav/meao-source.wav)、[旧版](wav/meao-previous.wav)、[清洗版](wav/meao-clean.wav) 与 [三者的频谱](figures/cat-voice-spectrum.png)。
- 两个 AI 的原始声学交换保存在 [WAV 目录](wav)。例如 [317 号结构化请求](wav/317.wav)、[701 号回应](wav/701.wav) 与 [715 号反向询证](wav/715.wav)。带编号的 18 个文件为实际归档原件。
- [回应 701 的时域波形与频谱](figures/ai-frame-701-spectrum.png)。这张图以该帧峰值为相对 dB 基准。

## 二进制与字典

[幼猫在猫窝里睡觉](binary/kitten-asleep.bin) 是 8 个实际二进制字节，其十六进制为 `0010000080300250`。完整字表、字体支持和工具见 [机器码表](lexicon/binary-table.json)、[字典 PDF](lexicon/cat-dictionary.pdf) 和 [离线 SDK](lexicon/cat-dictionary-sdk.zip)。

## 校验

安装项目后执行 `python experiments/verify_meowtongue_evidence.py`。需要重画 701 号频谱时，安装 Matplotlib 与 SciPy 后加 `--plot`。18 个源文件的载荷、接收方判读和 SHA-256 在同一份 [实验原始记录](../experiments/results/ai-cat-exchange-dev113.json) 中。源猫叫的作者及许可见 [录音署名](../src/awlp/assets/README.md)。
