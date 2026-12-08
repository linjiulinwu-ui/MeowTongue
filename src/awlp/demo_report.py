"""Render the locally measured PCM, frames and replies in an offline report."""
from html import escape
import json

import numpy as np

from .modem import PCM

STYLE = """
* { box-sizing: border-box; }
:root { color-scheme: light; --paper: #f5eee4; --ink: #163b37; --muted: #415b56;
  --line: #c1cec0; --accent: #a73d24; --track: #e5ece1; }
body { margin: 0; background: var(--paper); color: var(--ink);
  font: 16px/1.6 'Trebuchet MS', 'Microsoft YaHei', 'PingFang SC', sans-serif; }
main { max-width: 1200px; margin: auto; padding: 32px clamp(16px, 5.5vw, 80px) 56px; }
header { border-top: 6px solid var(--ink); display: flex; justify-content: space-between;
  align-items: baseline; gap: 1rem; padding: 12px 0; border-bottom: 1px solid var(--line); }
header b { font: bold 21px Georgia, serif; letter-spacing: .07em; }
a { color: inherit; text-underline-offset: .2em; }
a:focus-visible, summary:focus-visible, audio:focus-visible { outline: 2px solid var(--accent); }
h1, h2 { font-family: Georgia, 'Songti SC', SimSun, serif; line-height: 1.2; }
h1 { font-size: clamp(40px, 8vw, 90px); letter-spacing: -.04em; margin: .35em 0 .12em; }
h2 { font-size: 22px; margin: 0; }
p { margin: .35em 0; }
.hero { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: 1rem; }
.status { padding: 0 0 0 15px; border-left: 4px solid var(--accent); min-width: 146px; }
.status strong { display: block; font-size: 24px; }
.status span, .axis, .note { color: var(--muted); }
dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 23px 0;
  border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
dl > div { padding: 12px; border-right: 1px solid var(--line); min-width: 0; }
dl > div:last-child { border-right: 0; }
dt { color: var(--muted); font-size: 14px; }
dd { margin: 0; font: bold clamp(17px, 3vw, 29px)/1.25 Georgia, 'Microsoft YaHei', serif; }
.tracks, .packets { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
figure { background: var(--track); margin: 0; padding: 15px; min-width: 0; }
figure h2 { margin-bottom: 9px; }
svg { display: block; width: 100%; height: 126px; border-bottom: 1px solid var(--line); }
.zero { stroke: #819f90; stroke-width: 1; }.peak { stroke: #1d655a; stroke-width: 1.25; fill: none; }
.axis { display: flex; justify-content: space-between; font: 12px/1.6 Consolas, monospace; }
audio { width: 100%; margin-top: 8px; display: block; height: 40px; }
.packets { margin-top: 15px; }.packets section { border-top: 2px solid var(--ink); padding-top: 10px; }
.packets { grid-template-columns: repeat(3, minmax(0, 1fr)); }
pre, code { font: 13px/1.55 Consolas, 'Courier New', monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
pre { margin: 0; padding: 10px 0; }
details { border-top: 1px solid var(--line); padding: 10px 0; }
summary { cursor: pointer; font-weight: bold; }
.diagnostic { color: var(--accent); }
@media (max-width: 620px) {
  .hero, .tracks, .packets { grid-template-columns: minmax(0, 1fr); }
  .status { margin-top: 6px; }
  dd { font-size: 17px; }
}
"""


def _track(title: str, source: str, pcm: PCM | None, rate: int) -> str:
    if pcm is None:
        return f'<figure><h2>{title}</h2><p class="note">没有可播放的回执。</p></figure>'
    bins = np.linspace(0, pcm.size, min(pcm.size, 640) + 1, dtype=int)
    peaks = []
    for index, (first, last) in enumerate(zip(bins[:-1], bins[1:], strict=True)):
        samples = pcm[first:last]
        x = (index + .5) / (len(bins) - 1) * 640
        high = 56 - int(samples.max()) * 54 / 32768
        low = 56 - int(samples.min()) * 54 / 32768
        peaks.append(f"M{x:.2f} {high:.2f}V{low:.2f}")
    seconds = pcm.size / rate
    drawing = " ".join(peaks)
    return f'''<figure><h2>{title}</h2>
<svg viewBox="0 0 640 112" preserveAspectRatio="none" role="img" aria-label="{title}的实际 PCM 峰值波形">
<path class="zero" d="M0 56H640"/><path class="peak" d="{drawing}"/></svg>
<div class="axis"><span>0 s</span><span>{seconds / 2:.2f}</span><span>{seconds:.2f} s</span></div>
<audio controls preload="metadata" src="{source}" aria-label="播放{title}"></audio></figure>'''


def _panel(title: str, data: object) -> str:
    content = "无" if data is None else escape(json.dumps(data, indent=2, ensure_ascii=False))
    return f"<section><h2>{title}</h2><pre>{content}</pre></section>"


def render(result: dict, received: PCM, returned: PCM | None) -> str:
    """Render the diagnostics from the actual recordings and station outputs."""
    metrics, wire = result["metrics"], result["wire"]
    title = "电子音通信" if result["carrier"] == "fsk" else "猫声通信"
    match = "解码成功" if result["success"] else "解码失败"
    observation = result["original"]["fields"]
    verdict = {"accepted": "接收入库", "rejected": "拒绝入库"}.get(result["verdict"], "未取得业务回执")
    received_track = _track("A → B · 收到的请求", "received.wav", received, metrics["sample_rate_hz"])
    reply_track = _track("B → A · 回执", "reply.wav", returned, metrics["sample_rate_hz"])
    bits = " ".join(f"{symbol:0{wire['symbol_width']}b}" for symbol in wire["symbols"])
    diagnostic = (f'<p class="diagnostic">{escape(result["diagnostic"])}</p>' if result["diagnostic"] else "")
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>AWLP · {title}</title>
<style>{STYLE}</style></head><body><main>
<header><b>AWLP / 波形语言协议</b><a href="report.json" download>下载 JSON</a></header>
<div class="hero"><div><h1>{title}</h1><p>发现目标，坐标 ({observation["x"]}, {observation["y"]})，置信度 {observation["confidence"]}，请求核对。</p></div>
<div class="status"><strong>{match}</strong><span>{verdict}</span></div></div>
<dl><div><dt>JSON → 二进制</dt><dd>{metrics["json_bytes"]} → {metrics["canonical_bytes"]} B</dd></div>
<div><dt>请求 WAV 时长</dt><dd>{metrics["request_audio_seconds"]:.2f} s</dd></div>
<div><dt>本机运行耗时</dt><dd>{metrics["wall_seconds"]:.2f} s</dd></div></dl>
<p class="note">{escape(result["carrier"])} · {metrics["sample_rate_hz"]:,} Hz · {escape(result["backend"])} 接收端</p>
{diagnostic}<div class="tracks">{received_track}{reply_track}</div>
<div class="packets">{_panel("发送端原始消息", result["original"])}
{_panel("接收端实际解码", result["decoded"])}{_panel("发送端收到的回执", result["reply"])}</div>
<details><summary>规范 AWLP 二进制 · {metrics["canonical_bytes"]} 字节</summary>
<pre>{wire["canonical_hex"]}</pre></details>
<details><summary>实际发送的声学符号 · {len(wire["symbols"])} 个</summary><pre>{bits}</pre></details>
</main></body></html>'''
