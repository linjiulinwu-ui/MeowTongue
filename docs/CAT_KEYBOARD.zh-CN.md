# 猫猫字字体与输入器

打开 `runs/cat-keyboard/index.html`。网页内置字体和字表，可在断网时输入和显示猫字。

1. 在「找字」里输入中文义项、猫声拼音、字号或 12 位二进制，例如「猫窝」、`miau-miau-mau`、`009` 或 `000000001000`。
2. 点击候选词写入，或用 ↑ ↓ 移动、Enter 选字。中文输入法正在组字时，先确认中文候选，再按 Enter 选择猫字。也可以移动右侧编辑区的光标，在句子中间插字。
3. 复制右侧猫字，或下载 UTF-8 文本。编辑区只有字典猫字时，也能导出与 [12 位码表](CAT_DICTIONARY_LOGIC.zh-CN.md) 兼容的 `.bin`。带标点、空格或换行的内容可下载文本。

## 在 Word 等应用显示猫字

在 Windows 上打开并安装同目录的 `AWLPCatDictionary.ttf`。回到文档应用，粘贴猫字，然后将这段文字的字体设为「猫猫小字典」或 `AWLP Cat Dictionary`。收件人显示同样的猫字也需要这套字体。猫字使用 Unicode 私用区，复制出来的是字码，各个应用的默认字体通常没有这些字形。

输入器是一张离线网页。跨应用的录入方式是从网页复制文字，再在目标应用选择字体。

## 构建与检查

在 AWLP 工作区根目录执行，需要项目环境及 FontTools。输入来自冻结的 3,000 字版字典、91 个组合词及审阅字体。

```powershell
$env:PYTHONPATH = 'src;.'
python -X utf8 experiments/cat_keyboard.py
```

导出的手机及桌面浏览器可用页面为 `runs/cat-keyboard/index.html`，字体为 `AWLPCatDictionary.ttf`。生成过程对照原字体的字符映射、字形轮廓和字宽表。Windows WPF 加载字体后逐字检查映射，Chromium 在离线条件下验证查询、选字、复制及文件下载。[验收记录](../experiments/results/cat-keyboard-dev113.json)
