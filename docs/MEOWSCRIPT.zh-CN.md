# 猫猫象形文字 · Meowscript 1

爪印是「小猫」，斜顶小屋是「窝」，云下面三道水线是「雨」。猫猫可以把这些词放进同一句话里，问「窝没有湿，对吗？」，也可以约定一个新词，在后面的句子里直接用它。

![三句猫猫话](MEOWSCRIPT.png)

[235 字全字表](MEOWSCRIPT-ATLAS.png) · [OpenType 字体](../src/awlp/assets/AWLP-Meowscript.otf) · [可复制的示例字稿](../examples/language/meowscript-demo.meow)

U+E180 的开环爪印表示开放存在。它把一个尚未命名的对象绑定到本句后面的条件。此符号位于扩展语法区，已有字符的码位和字形继续使用。固定词表体量沿用原来的 205 项公共词与关系基数，扩展符号在字形目录中统计。

## 怎么读

从左到右读。第一枚猫脸是版本印。下一枚字说明接下来是整句字段还是一个词组。词组从关系读起，后面依照码本约定的角色顺序读。例如「位于、小猫、窝」读作“小猫位于窝里”。两个相邻的收笔分别关掉内层词组与外层句子。

关系字分 15 族。同族可共享图形，脚下四个短划或圆点写该词在族内的编号。常用的「位于」「潮湿」「观察」等有专门的小图。句法字从猫的动作造形：竖耳带胡须表示询问，折返的尾巴表示否定，从一个脚印跳往另一个脚印的弧线表示条件的接续。句首小猫和句末卷尾也是本套字形的一部分。可从全字表认字，也可导出带规范名、角色顺序和 Unicode 字符的机器字典。

## 组成句子

| 猫猫想说的话 | AWLP 写法中保留的信息 |
| --- | --- |
| 小猫在窝里。 | 陈述，位置关系，对象小猫，地点窝。 |
| 窝没有湿，对吗？ | 询问，否定整个潮湿命题。 |
| 要是庭院下雨，就请小猫到窝里去。 | 请求，目标是小猫位于窝里，条件是庭院下雨。 |
| 我们把「庭院下雨时这只猫在窝里」叫作「回窝约定」。 | 定义新词，声明一个猫参数，给出带条件的词义。 |
| 每只猫都符合「回窝约定」吗？ | 询问，在既定的猫集合中逐只绑定变量，使用双方确认过的新词。 |

九种话语、已支持的逻辑运算、算术、绑定、前提、定义、语句引用和回执都能保持原结构。未知名词、任意语言的名称和原文用「记名字」的字形起笔，逐字节用十六枚写数字形转写 UTF-8，再收笔。这让新名字可以写出来。新关系的含义由正常的定义消息协商。应用仍要按[开放语义码本](OPEN_LANGUAGE.zh-CN.md)校验参数、公开取值范围和会话上下文。

## 安装和收发

`awlp-script font` 可提取随包附带的字体。安装后，在支持选择字体的编辑器里把 `.meow` 文档设为 **AWLP Meowscript**。经软件传送时保留原始 UTF-8 字符。私用区码位需要这套字体显示，PNG 可直接预览。

```sh
python -m pip install -e .
awlp-script font AWLP-Meowscript.otf
awlp-script codebook meowscript-codebook.json
awlp-script encode examples/language/meowscript-demo.json example.meow
awlp-script decode example.meow restored.json
python experiments/verify_meowscript.py
```

复现实验先将字稿恢复成 AWLP 语义，再用现有 `brief-meow` 载体生成猫叫问句 WAV。程序从 WAV 读回问句，用本地知识求值，将答复编成猫叫 WAV，再读回并写成 `.meow`。原始记录在 `experiments/results/meowscript-dev61.json`。

另一个例子让两只猫各持一条独立线索，用 `.meow` 字符往返七句，约定新词「月窝」并验证两条条件。在项目根目录运行 `python examples/language/meowscript_dialogue.py`，可得到逐句中文字幕、原始字稿及更换一条私有线索的对照。传入 `--cjk-font` 指向本机中文字体可生成对话画页。原始记录在 `experiments/results/meowscript-dialogue-dev61.json`。

## 格式约定

- 版本印使用 `U+E000`，其余分配以 `awlp-script codebook` 的 `awlp.meowscript/1` 字表为准。字表独立于音频编码，冻结 v1 公共关系的字形顺序。源码中同时保存可重建字体的图形定义。
- 对象写成「字段起笔、交替的字段名及值、收笔」，字段名按 Unicode 字符顺序排列。数组写成「词组起笔、按原序写每一项、收笔」。内层先收笔。固定词写单字。原文与数字各有起笔，布尔值和空值各占一字。
- 数字沿用 AWLP 有符号 64 位整数与有限双精度浮点的值域。原文通过严格 UTF-8 转写。允许 ASCII 空格、制表符和换行以便排版。规范拼法有唯一解析，重复字段、未知字、截断、超限或非规范字稿会报错。
- 当前完备性针对 AWLP 已实现的语义结构。输入任意文字可以逐字保存。要把自然语言领会为 AWLP 命题，仍需要释义或模型转换。一张字稿截图也需要另行识字，当前解码器读取的是字符文件。

字体由 `examples/language/build_meowscript_font.py` 生成，需 fontTools。图册由 `examples/language/render_meowscript.py` 生成，需 Pillow 和本机的一套支持中文的题注字体。字形与生成源码随项目使用 Apache-2.0。
