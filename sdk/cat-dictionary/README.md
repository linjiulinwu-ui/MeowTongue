# 猫猫小字典离线 SDK

这套 SDK 把 3,000 个象形字、91 个组合词、TrueType 字体、猫声拼音、二进制编解码及原速猫声合成放在同一个可离线交付的包里。

## 在 App 中接入

**已有 WebView 或 Web 前端**时，把 SDK 目录随 App 一起放进本地资源，打开 `example.html` 即可体验查字、组句、播放和导出。正式接入时，把 `index.js` 作为普通脚本载入，使用 `globalThis.AWLPCatDictionary`，并载入 `assets/font.css`。给显示猫字的元素设置 `font-family: "AWLP Cat Dictionary"`。原生宿主也可通过其 WebView 消息桥调用 JS，引擎端不依赖特定桥接框架。

**Node 或支持模块的前端**可以本地导入 `index.mjs`，或者用 CommonJS 的 `require("./index.js")`。使用 ES 模块的浏览器页面按应用原有方式提供本地模块资源；双击预览推荐用普通脚本版。运行环境需要现代 JavaScript 的 `Uint8Array`、`Map` 与 `atob`，Node 以 22 或更高版本作为接入基线。无需运行 Python 或联网。

```js
import cat from "./index.mjs";

const text = cat.compose(["幼猫", "猫窝", "内", "睡"]);
const candidates = cat.search("猫窝", { limit: 5 });
const bytes = cat.pack(text);
const restored = cat.unpack(bytes);
const signs = cat.identify(restored);
const wav = cat.renderWav(restored);
```

| API | 输出 |
| --- | --- |
| `info`、`entries`、`words` | 版本及只读词典。条目含字形、义项、字号、拼音、12 位码和造字说明或释义 |
| `search(query, options)` | 按中文、猫字、拼音、字号或二进制查询，支持 `limit` 和 `offset` |
| `compose(terms)` | 按调用方给定的句序拼接已有词条，遇到未知或歧义词报错 |
| `identify(text)` | 将猫字串逐字识别为字典条目 |
| `encode`、`decode` | 猫字串与二进制位串互转 |
| `pack`、`unpack` | 猫字串与实际字节 `Uint8Array` 互转，兼容现有字典的 `.bin` |
| `renderWav(text)` | 返回可直接播放或保存的 24 kHz 单声道 PCM16 WAV |

播放时可把 WAV 包成 `Blob`，用浏览器音频播放器加载；原生 App 可把返回值交给现有音频接口。位串每字 12 位，高位在前。奇数字数的字节包末尾有四位零填充。码表版本请随持久化记录一起保存，可用 `info.dictionarySha256` 标识。字形采用 Unicode 私用区，交换文本时请随应用提供字体。

本包用于查字、按词组句、声音生成和字节转译。自由中文翻译、自然猫叫识别和现行 AWLP 音频线路由其他层处理。包内 `manifest.json` 给出文件校验和，`index.d.ts` 提供类型，`dictionary.json` 可供其他语言读取。源录音来源示于 `AUDIO-NOTICES.md`。
