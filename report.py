# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
import json
import statistics
from pathlib import Path

root=Path(__file__).resolve().parent
all_rows=json.loads((root/"results/paced-summary.json").read_text())
groups={(r["model"],r["case"],r["phonetic"]):r for r in all_rows}
models=["base","small","large-v3-turbo"]
def sec(x):
    return "未定位" if x is None else f"{x/1000:.2f}"
def show(r):
    return f"{r['located']}/{r['lines']}"
def metric(model,case):
    return groups[model, case, True]
def recover(model):
    return [x for case in ["detour","holdout"] for x in metric(model,case)["recovery_ms"].values() if x is not None]

headers=["# CueTrack · 第一阶段 GPU 实测", "",
"Windows 本地 · NVIDIA GeForce RTX 5060 Laptop GPU（8 GB）· CUDA FP16 · 2026-12-12",
"",
"## 连读时下一句能否跟上", "",
"将同一批 12 句的发声间隔从约 1.05–1.31 秒缩至 160 毫秒。对比两种输出。第一种等本句读完才把下一句设为主句。第二种在已匹配至少 3 个字词、还剩 1–3 个字词时附带下一句预览，保留当前句供读完。两种输出共用同一份识别结果，均不改变跟稿位置。", "",
"| 模型 | 开口前切为主句 | 开口前已提供主句或预览 | 300 ms 内已提供主句或预览 | 提前量中位数 | 开口后确认位置中位数 |",
"|---|---:|---:|---:|---:|---:|"]
for name in models:
    r=metric(name, "continuous")
    n=r["transitions"]
    headers.append(f"| {name} | {r['ready_at_onset']}/{n} | {r['visible_at_onset']}/{n} | {r['visible_within_300']}/{n} | {sec(r['lead_p50_ms'])} 秒 | {sec(r['p50_ms'])} 秒 |")
headers+=["", "预览是按稿件顺序给出的下一句，在跳读时可能不符合实际意图。这里只计正常相邻换句。尚未开发界面，统计的是跟稿引擎输出时间。", "",
"## 从开口到确定当前句", "",
"每轮按真实时间向识别器提供已到达的音频。新句开始后，只有新的匹配更新落在正确句、且位置到达该句第 2 个字词或之后，才算定位。定位时间从估计的发声起点算起，包含收音等待、模型推理和匹配计算。超过该句发声结束后 0.5 秒或下一段开口的较早者仍未跟上，就记为漏句。延迟和提前量统计只使用各自的成功项。", "",
"| 模型 | 场景 | 定位 | 1.5 秒内 | 到句末附近 | 中位数（秒） | P95（秒） | 开口前已备好下一句 | 误入其他句次数 |",
"|---|---|---:|---:|---:|---:|---:|---:|---:|"]
labels={"clean":"清晰","continuous":"短停顿连读","mumble":"模拟吞字","reword":"改词换序","degraded":"强干扰","detour":"脱稿 A","holdout":"脱稿 B"}
for case,label in labels.items():
    for name in models:
        r=metric(name,case)
        headers.append(f"| {name} | {label} | {show(r)} | {r['located_1500']}/{r['lines']} | {r['reached_end']}/{r['lines']} | {sec(r['p50_ms'])} | {sec(r['p95_ms'])} | {r['ready_at_onset']}/{r['transitions']} | {r['wrong_line_moves']} |")
headers+=["", "到句末附近指匹配到最后一个或倒数第二个字词。开口前备好下一句指引擎在下句开口前已将其切为主句，只统计正常相邻换句，排除额外预览、每轮的第一句和脱稿后的第一句。误入其他句统计开口 450 毫秒后新发生的错句移动，不计原地滞留。", "",
"## 稿外插话后自动找回", "",
"每组连续插入三段稿外录音。第一段后继续顺读，第二段后跨过多句，第三段后回到前文。下表单位是秒，从重新开口算到首次正确定位。", "",
"| 模型 | A 续读 | A 跳读 | A 回读 | B 续读 | B 跳读 | B 回读 | 找回 | 中位数 | 插话误动 |","|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for name in models:
    r=[metric(name,c) for c in ["detour","holdout"]]
    times=" | ".join((sec(a["late_recovery_ms"][k])+"（超时）") if k in a["late_recovery_ms"] else sec(a["recovery_ms"][k]) for a in r for k in ("resume","skip","back"))
    v=recover(name)
    headers.append(f"| {name} | {times} | {len(v)}/6 | {sec(statistics.median(v) if v else None)} | {sum(a['detour_moves'] for a in r)} |")
headers+=["","找回数和中位数仅统计限时内成功的项目。对于超时项，额外检查下一句开口前是否恢复，表中列出实际用时。插话误动统计每个稿外片段发声 400 毫秒后至该片段结束附近的光标移动。前 400 毫秒可能仍在消化上句。A 组用于开发，B 组在算法调整后用另外的录音复测。", "",
"## 推理速度和跟稿速度", "",
"以下数值来自清晰场景。单次推理计时包含音频特征处理、解码和文本输出，不包含收音等待。匹配计时来自相同转写的本地重放。", "",
"| 模型 | 单次推理中位数（ms） | 单次推理 P95（ms） | 匹配 P95（ms） | 纯文字定位中位数（秒） | 加拼音定位中位数（秒） |","|---|---:|---:|---:|---:|---:|"]
for name in models:
    r=metric(name,"clean")
    headers.append(f"| {name} | {r['gpu_p50_ms']} | {r['gpu_p95_ms']} | {r['align_p95_ms']} | {sec(groups[name,'clean',False]['p50_ms'])} | {sec(r['p50_ms'])} |")
b=json.loads((root/"results/blocks-summary.json").read_text())[0]
s=metric("small","clean")
headers+=["",f"固定录音和匹配器后，Small 使用 2 秒独立片段时，定位中位数为 {sec(b['p50_ms'])} 秒，到达句末附近 {b['reached_end']}/12。使用 3.5 秒滑动窗口、每 250 毫秒更新时，定位中位数为 {sec(s['p50_ms'])} 秒，到达句末附近 {s['reached_end']}/12。", "",
"## 测试条件与局限", "",
"- 采用 [AISHELL-1 真人普通话测试集](https://huggingface.co/datasets/knoveleng/aishell1-mandarin/tree/main/data) 的 36 个固定来源片段。每组按顺序拼接多条录音，除短停顿连读外，片段之间额外间隔 200 毫秒。原声本身也存在静音，正常换句预备率会受停顿影响。发声边界使用每 10 毫秒的高频能量估计，存在标注误差。",
"- 模拟吞字对原声进行轻度低通滤波，每句两处各 120 毫秒音量降至 3.5%。强干扰使用更重的低通、约 12 dB 信噪比的白噪声及间歇衰减。两组是可重复的声学压力测试，真实含混发音、口音和 Zoom 回声仍需另测。",
"- 改词换序使用同一份清晰转写，替换参考稿中的部分词语和语序。脱稿测试将与稿件无关的录音插入顺读过程。每个模型各跑一轮，样本小，分位数用于选型初测。",
"- 模型预热后开始计时。模型只见到已到达的音频，跟稿器只见到稿件、转写和当前时间。音频回放与跟稿计算分两个步骤，便于公平重放同一份转写。设备驱动、物理麦克风、会议软件和画面绘制的延迟均在本次计时范围之外。",
"- 原始数据见 [逐项汇总](results/paced-summary.json)、[单次推理与转写](results/paced)、[每句定位明细](results/analysis-paced) 和 [独立切片对照](results/blocks-summary.json)。"]
(root/"BENCHMARK.md").write_text("\n".join(headers)+"\n",encoding="utf8")
