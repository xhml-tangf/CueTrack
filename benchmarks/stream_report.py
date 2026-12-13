# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Aggregate gated position measurements. Never mix simulated timing and real-time runs."""
import json
from pathlib import Path
import numpy as np
from benchmarks.stream_suite import score, OUT, suite, words
from rapidfuzz.distance import LCSseq
from cuetrack.alignment.tracker import units
import hashlib

NAMES={"small":"Whisper Small","zip":"Zipformer","r2":"R2T2 160","r2320":"R2T2 320","nv":"Nemotron 320","nv80":"Nemotron 80","x2":"X2 NF4 80","x2320":"X2 NF4 320"}
LANGS={"zh":"中文","en":"英文","mix":"中英混读"}
EXTRA={"nvzh":"Nemotron 320 固定中文"}

def english_hits(reference, transcript):
    def english(text):
        return [w for w in words(text) if "a" <= w[0] <= "z"]
    ref=english(reference)
    return LCSseq.similarity(ref,english(transcript)),len(ref)

def transitions(data):
    counts={"main":0,"visible":0,"main500":0,"total":0}
    rows=data["rows"]
    for prev,cur in zip(data["events"],data["events"][1:]):
        i=cur["index"]
        if prev["index"]<0 or i!=prev["index"]+1:
            continue
        counts["total"]+=1
        t=cur["onset"]
        before=next((r for r in reversed(rows) if r["at"]<t),None)
        if before:
            counts["main"]+=before["prompt_line"]==i
            counts["visible"]+=i in (before["prompt_line"],before["peek_line"])
        counts["main500"]+=bool((before and before["prompt_line"]==i) or
                              any(t<=r["at"]<=min(t+.5,cur["stop"]) and r["prompt_line"]==i for r in rows))
    return counts

def replay_prompts(primary,helper):
    """Causal two-line display simulation. Never change either recognizer's cursor."""
    assert primary["sha"]==helper["sha"] and primary["script"]==helper["script"]
    lengths=[len(units(s)) for s in primary["script"]]
    merged=sorted((r["at"],source,j,r) for source,d in enumerate((primary,helper))
                  for j,r in enumerate(d["rows"]))
    main=hint=None
    rows=[]
    promoted=None
    actions=0
    for at,source,_,row in merged:
        if source:
            if row["advanced"]:hint=row
        else:
            main=row
            if row["advanced"]:promoted=None
        if not main:continue
        i=main["line"]
        if (promoted is None and i>=0 and main["peek_line"]==i+1
                and main["offset"]==lengths[i]-1 and hint and hint["line"]==i
                and hint["offset"]==lengths[i] and at-hint["at"]<=.5):
            promoted=i+1
            actions+=1
        rows.append(dict(at=at,prompt_line=promoted if promoted is not None else main["prompt_line"],
                         peek_line=main["peek_line"]))
    return transitions(dict(events=primary["events"],rows=rows)),actions

def simulation(groups):
    def read(name):
        return json.loads((OUT/f"{name}-{lang}.json").read_text(encoding="utf8"))
    lines=["## 句尾双模型回放模拟", "",
           "主模型 R2T2 320 只差最后一个字词，且已经给出下一句预览时，若辅助模型最近 500 毫秒内推进到同一句的最后一个字词，就把预览提升为主句。保留上一句供阅读，不移动跟稿位置。按各自单跑的实际输出时间合并，未计双模型争用资源，不能当作并发实测。触发次数包括插话前的句尾。", "",
           "| 辅助模型 | 触发次数 | 顺读开口前已切主句 | 半秒内已切主句 |","|---|---:|---:|---:|"]
    if len(groups.get("r2320",{}))!=3:return []
    for name in ("r2320","small","zip","nv"):
        if len(groups.get(name,{}))!=3:continue
        actions=main=half=0
        for lang in LANGS:
            if name=="r2320":
                counts,n=groups[name][lang]["switch"],0
            else:
                counts,n=replay_prompts(read("r2320"),read(name))
            actions+=n
            main+=counts["main"]
            half+=counts["main500"]
        label="无" if name=="r2320" else NAMES[name]
        lines.append(f"| {label} | {actions} | {main}/15 | {half}/15 |")
    return lines+[""]

def load():
    groups={}
    for lang in LANGS:
        script,events,signal=suite(lang)
        for name in (NAMES | EXTRA if lang=="mix" else NAMES):
            f=OUT/f"{name}-{lang}.json"
            if not f.exists():continue
            d=json.loads(f.read_text(encoding="utf8"))
            assert d["model"]==name and d["lang"]==lang
            assert d["sha"]==hashlib.sha256(signal).hexdigest() and not d["fast"]
            assert d["events"]==events and d["script"]==script
            assert all(a["at"]<=b["at"] for a,b in zip(d["rows"],d["rows"][1:]))
            assert all(0<=r["audio"]<=r["at"]+.0001 for r in d["rows"])
            s=score(d)
            assert s==d["summary"],f
            s["switch"]=transitions(d)
            assert s["switch"]["visible"]==s["preview"] and s["switch"]["total"]==s["transitions"]
            if lang=="mix" and d["text"] is not None:
                s["hits"],s["english_total"]=english_hits(" ".join(e["ref"] for e in events),d["text"])
            s["lag"]=round(1000*max(0,d["wall"]-d["duration"]))
            groups.setdefault(name,{})[lang]=s
    return groups

def show(s):
    return str(s) if s is not None else "漏句"

def report(groups):
    names=NAMES | EXTRA
    lines=["# 中英文流式跟稿逐项结果", "",
           "## 三组汇总", "",
           "中文、英文与混读各 8 句。定位统计达到第 2 个字词或更远的句数。句尾统计跟到最后两个字词之一的句数。脱稿仅在纯中文和纯英文中测试。点击查看[方法和局限](STREAMING.md)。","",
           "| 模型 | 中文定位中位数 ms | 英文 ms | 混读 ms | 及时定位 | 句尾 | 插话后找回 |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    for name,g in groups.items():
        if len(g)!=3:continue
        medians=" | ".join(show(g[k]["median"]) for k in LANGS)
        located=sum(s["located"] for s in g.values())
        ends=sum(s["end"] for s in g.values())
        found=sum(v is not None for s in g.values() for v in s["recovery"].values())
        lines.append(f"| {names[name]} | {medians} | {located}/24 | {ends}/24 | {found}/6 |")
    lines+=["",
           "下方各语种表的前三列计数分别是及时定位、跟到句末附近和相邻句开口前已提供主句或预览。定位延迟从每句开口开始计时，单位为毫秒，只统计成功定位项。漏句多的配置不能仅凭延迟判断快慢。末尾滞后为跑完整段的实际耗时减去录音时长，含最后一块的解码。", ""]
    for lang,label in LANGS.items():
        lines.extend([f"## {label}","","| 模型 | 定位 | 句尾 | 预览 | 中位数 | P95 | 末尾滞后 | 错句移动 | 转写错误率 |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
        for name,g in groups.items():
            if lang not in g:continue
            s=g[lang]
            rate="—" if s["edits"] is None else f"{100*s['edits']/s['units']:.1f}%"
            lines.append(f"| {names[name]} | {s['located']}/{s['total']} | {s['end']}/{s['total']} | {s['preview']}/{s['transitions']} | {show(s['median'])} | {show(s['p95'])} | {s['lag']} | {s['wrong']} | {rate} |")
        lines.append("")
    lines+=["## 连续读稿时，下一句何时出现", "", "只看顺读的 15 次衔接，不计插话后重定位。按跟稿器在开口前最后一次输出统计。500 毫秒列包括已提前切换，及开口后半秒内切换的主句。双行可见包括主句和预览。", "",
            "| 模型 | 开口前已切主句 | 半秒内已切主句 | 开口前双行可见 |", "|---|---:|---:|---:|"]
    for name,g in groups.items():
        if len(g)!=3:continue
        total=sum(s["switch"]["total"] for s in g.values())
        vals=[sum(s["switch"][key] for s in g.values()) for key in ("main","main500","visible")]
        lines.append(f"| {names[name]} | "+" | ".join(f"{v}/{total}" for v in vals)+" |")
    lines+=["", "## 混读中的英文词", "", "参考与识别文本分别取出英文词，按原顺序取最长公共子序列。重复词按出现次数计，拼写须完全一致，忽略大小写。这个数字衡量能匹配多少词，不扣除多识别的词，也不要求它们出现在正确的时间。", "",
            "| 模型 | 英文词匹配 |", "|---|---:|"]
    for name,g in groups.items():
        s=g.get("mix",{})
        if "hits" in s:
            lines.append(f"| {names[name]} | {s['hits']}/{s['english_total']} |")
    lines.append("")
    lines+=simulation(groups)
    lines+=["## 插话后第一次定位", "", "| 模型 | 中文续读 | 跳读 | 回读 | 英文续读 | 跳读 | 回读 | 及时找回 | 成功项中位数 | 插话误动 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name,g in groups.items():
        if "zh" not in g or "en" not in g:continue
        vals=[g[lang]["recovery"][k] for lang in ["zh","en"] for k in ["resume","skip","back"]]
        good=[v for v in vals if v is not None]
        med=round(np.median(good)) if good else "—"
        lines.append(f"| {NAMES[name]} | "+" | ".join(map(show,vals))+f" | {len(good)}/6 | {med} | {g['zh']['offscript']+g['en']['offscript']} |")
    lines+=["", "中文按字、英文按词、中英混读按中文字和英文词计算编辑错误率。计入插话原声，忽略标点与大小写。Whisper 的重叠窗口没有唯一的完整转写，因此不计算该项。", "",
            "跟稿器仅依据已收到的转写与稿件工作。错句移动统计开口 450 毫秒后新发生的错位移动，插话误动从插话 400 毫秒后开始计算。详见[实验说明](STREAMING.md)。"]
    return "\n".join(lines)+"\n"

if __name__=="__main__":
    groups=load()
    out=report(groups)
    print(out)
    if all(len(groups.get(k,{}))==3 for k in NAMES) and all("mix" in groups.get(k,{}) for k in EXTRA):
        (OUT/"scores.json").write_text(json.dumps(groups,indent=1),encoding="utf8")
        Path("STREAMING_RESULTS.md").write_text(out,encoding="utf8")
    else:
        raise SystemExit("Incomplete runs. No report files were updated.")
