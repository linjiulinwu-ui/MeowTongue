# 猫言情绪附录

猫言把一句话的**字词、感受、说话目的和发声方式**分开记录。害怕与警告可以一起出现，生气也可以只想说出来。疼痛可以求助，拒绝也可以平静地表达。「未知」可明确记录说话者没有说明自己的感受。

## 录音与研究

Schötz 在四只家猫相识过程的个案中识别出低吼、嚎叫、嚎叫接低吼、嘶声、喷气和龇叫等类型。这些是发声类别，同一种发声在不同场景下可能有不同的作用。猫言以其中三类作为可选择的发声方式，由说话者另外记录它要表达的意思。[家猫对峙发声个案](https://journals.lub.lu.se/LWPL/en/article/view/19778)

| 付诸声音 | 猫言里的用法示例 | 本地音频 |
| --- | --- | --- |
| 低吼 growl | 生气时表达不满，或拉开边界 | [试听](growl.wav) |
| 嘶声 hiss | 拒绝靠近，表达需要空间 | [试听](hiss.wav) |
| 嚎叫 yowl | 请求注意，可以用于求援 | [试听](yowl.wav) |

录音从公开的 CC0 预览提取，切片时等速转换为 24 kHz 单声道 PCM16，只调整电平、直流偏移与边缘淡化。三例原声来自自然记录，组合句中的发声顺序由猫言设计。以下为作者和切取范围：

- **低吼**，dinoroki 的 *Cat Growling and Hissing*，0.45–1.75 秒。公开预览保存为 `growl-hiss.mp3`。[Freesound 679954](https://freesound.org/people/dinoroki/sounds/679954/) · [预览音频](https://cdn.freesound.org/previews/679/679954_14816633-hq.mp3)
- **嘶声**，patchytherat 的 *cat hiss.wav*，2.00–2.99 秒。公开预览保存为 `hiss.mp3`。[Freesound 532225](https://freesound.org/people/patchytherat/sounds/532225/) · [预览音频](https://cdn.freesound.org/previews/532/532225_5911297-hq.mp3)
- **嚎叫**，HenKonen 的 *Cat Yowl 1.wav*，0.00–0.902 秒。公开预览保存为 `yowl.mp3`。[Freesound 682078](https://freesound.org/people/HenKonen/sounds/682078/) · [预览音频](https://cdn.freesound.org/previews/682/682078_10938187-hq.mp3)

## 猫语示例

| 想说的话 | 实际写入的猫字义项 | 感受 | 目的和声型 |
| --- | --- | --- | --- |
| 我害怕，请离我远一点 | 我 怕 你 远 | 恐惧 | 请求距离，嘶声 |
| 我生气，别靠近 | 我 愤怒 禁止 靠近 | 愤怒 | 警告，低吼 |
| 我疼，来帮我 | 我 痛 求救 | 难受 | 求助，嚎叫 |
| 我觉得孤单，想要伙伴来 | 我 孤单 想 伙伴 来 | 孤独 | 倾诉，喵叫 |
| 我难过，想独处 | 我 难过 想 独处 | 难过 | 请求距离，喵叫 |
| 我不同意 | 我 不同意 | 未说明 | 拒绝，喵叫 |

情绪消息使用 `meowtongue.emotion/1`，带猫字、状态、意图、声型及 1–3 的强度。试听版把原速声型放在词句前。机器交换版把同一字段写入现有 AWLP UTF-8 帧，接收方可确定恢复字段。强度只调整试听前缀的电平，喵叫时只在消息字段中保留。猫声前缀用于表达，识别陌生猫的自然发声和理解其意图还需要单独的标注和动物行为试验。

## 运行

安装项目后从根目录运行。脚本输出 11 条试听 WAV 和 11 条可解码的传输 WAV 供对照。

```sh
python -X utf8 experiments/cat_emotion.py
python -X utf8 experiments/cat_emotion.py --receive runs/emotion-demo/hurt-help-channel.wav
```

准备源 MP3 时将上表的预览存为指定的文件名，再运行 `python -X utf8 experiments/prepare_emotion_voices.py <预览目录>`。准备脚本需要 `imageio-ffmpeg`，并校验源 SHA-256。 [例句与枚举](../../data/cat-dictionary/emotion-v1.json) · [原始往返结果](../../experiments/results/cat-emotion-dev113.json)
