# 猫猫小字典发音册

猫声拼音把每个猫字配到一串可朗读、可逆查的原速猫叫。家猫的喵叫可以有从开口元音滑向较圆、较闭元音的过程。实际猫叫也有时长和音高轮廓的变化。第一版用这些特征选择听读方向，保留录音里的滑音与音高曲线，以短读和全读区分同一组录音的两种形式。[家猫发声语音学试验](https://www.lunduniversity.lu.se/publication/d2621c3b-fdc1-485c-ade6-e5b2b6ad5dfb) · [猫叫语调感知研究](https://www.lunduniversity.lu.se/publication/a0ff22b4-4809-426f-806a-f5a7ca28100f)

八组助记拼写为 `miau`、`miao`、`miou`、`meou`、`mau`、`mao`、`meao`、`miu`。每组对应一段真实录音，后加 `~` 表示全读。短读是该段录音前 420 毫秒的柔化片段。全读保留整段时长，范围约 0.72 至 1.24 秒。拼写是这个字典的约定，罗马字母用于助记。录音来自 [AWLP 猫叫素材](../src/awlp/assets/README.md)。

每个字固定三个音节，以连字符相连。16 个音节提供 4,096 种三音节序列。用字号减一转换成三位十六进制，再按音节表顺序替换。已留空的字号在发音表也保留为空。字号 001「猫」读 `miau-miau-miau`，009「窝」读 `miau-miau-mau`。「猫窝」照字序连读。字内相邻两声之间留 110 毫秒，组合词的字间留 330 毫秒。

## 复现

从 AWLP 工作区根目录运行，使用现有 dev113 字典 JSON 及 3,000 字审阅版字体。

```powershell
$env:PYTHONPATH = 'src;.'
python -X utf8 experiments/cat_pinyin.py --all-wav
```

打开 `runs/cat-pinyin/index.html` 可按中文、字号、猫字或拼音检索。网页自带猫字字体及声音模板，可以离线打开，为任何一项播放并下载 WAV。机器可读取 `dictionary.json` 中的字形、读音、时长及 PCM 哈希。批量 WAV 位于 `audio/`。省略 `--all-wav` 时仍可在网页播放和导出全部条目，磁盘只额外写入独立音节和几个例词。

数字回读按模板的 PCM 样本和规定间隔恢复拼写。它验证编译和索引的一致性。人耳区分率、麦克风重录、不同猫的近似发声和自然猫叫的语义需要各自的实验。AWLP 的现行线路格式独立于本册。

复现实测见 [原始验收报告](../experiments/results/cat-pinyin-dev113.json)。

## 保真清洗版

同样从仓库根目录运行。清洗使用项目已有的录音准备依赖，可从 `experiments/requirements-meow-prep.txt` 安装。

```powershell
$env:PYTHONPATH = 'src;.'
python -X utf8 experiments/cat_pinyin.py --clean --all-wav
```

输出在 `runs/cat-pinyin-clean/`。打开 `index.html` 查字试听，`audio/` 提供全册 WAV，`comparison/` 里有源录音、旧版和清洗版的对照。源录音对照按同一时间段切片、淡入淡出并平衡峰值。

清洗从四个已归档的源录音读取八段片段。按各录音的无猫叫区间估计背景频谱，在时频域衰减噪声，保留原有相位、语速、时长和停顿。普通片段处理频带为 75–9,000 Hz。幼猫的原录音在叫声以外也有明显的低频轰鸣，因此该段下边界设为 550 Hz，并在频谱和基频对照时对三版同时排除这段轰鸣。四段源录音都用独立留出的背景区间测衰减，测量在峰值归一化之前完成。验收还要求每个音节的发声窗八度频带功率分布比旧版更接近原录音，且至少 95% 的有效周期窗基频相差不超过半音。

完整频带、时间窗、源录音哈希和逐音节结果见 [保真清洗验收报告](../experiments/results/cat-pinyin-clean-dev113.json)。
