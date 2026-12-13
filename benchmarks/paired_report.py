# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Verify causal timing, summarize separate runs, and pair identical R2T2 chunk deadlines."""
import hashlib
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np
from benchmarks.paired_cases import ROOT,CASES,scenario,RATE
from benchmarks.stream_suite import score
from benchmarks.stream_report import transitions
from cuetrack.alignment.tracker import Tracker
from cuetrack.alignment.script_tracker import ScriptTracker

NAMES={"base":"R2T2 320","c":"C 稿件感知","a":"A 并发 Small"}
LABEL={"mix":"原声混读","zh":"模糊中文","en":"模糊英文","switch":"模糊混读"}
KINDS=("resume","skip","back")

def load(mode,case):
    path=ROOT/("final" if mode=="c" else "run1")/f"{mode}-{case}.json"
    d=json.loads(path.read_text(encoding="utf8"))
    script,events,samples=scenario(case)
    assert d["sha"]==hashlib.sha256(samples).hexdigest(),path
    assert d["script"]==script and d["events"]==events
    assert d["case"]==case and d["mode"]==mode and abs(d["duration"]-len(samples)/RATE)<1e-6
    assert score(d)==d["summary"]
    last=0
    for r in d["rows"]:
        assert r["audio"]<=r["begin"]+.0001 and r["begin"]<=r["finish"]<=r["received"]<=r["at"]
        assert last<=r["at"]
        last=r["at"]
    assert any(r["src"]=="small" for r in d["rows"])==(mode=="a")
    assert all(g[1]>0 and 0<=g[2]<=100 for g in d["stats"] if g[0]>=0)
    return d


def ablate(d,cls):
    # Older baseline logs contain the last 100 characters. Reassemble the
    # append-only transcript and verify the suffix for every update.
    tracker=cls(d["script"])
    full=""
    rows=[]
    for r in d["rows"]:
        s=r["tail"]
        if d["mode"]=="base" and len(s)==100 and full and not s.startswith(full):
            common=max(k for k in range(1,101) if full.endswith(s[:k]))
            full+=s[common:]
        else:full=s
        assert full.endswith(s)
        rows.append(dict(r,**asdict(tracker.feed(full,r["received"]))))
    replay=dict(d,rows=rows)
    return score(replay),transitions(replay)


def cuts(data):
    return [r for r in data["rows"] if r["src"]=="r2"]


def paired(base,dual):
    matched=[]
    for case in base:
        first,second=cuts(base[case]),cuts(dual[case])
        helpers=[r for r in dual[case]["rows"] if r["src"]=="small"]
        assert [r["audio"] for r in first]==[r["audio"] for r in second]
        for a,b in zip(first,second):
            overlap=any(h["begin"]<b["finish"] and b["begin"]<h["finish"] for h in helpers)
            matched.append((a["ms"],b["ms"],overlap))
    return matched


def pt(xs,p=50):
    return round(float(np.percentile(xs,p)),1) if xs else "—"


def value(n):
    return str(n) if n is not None else "漏"


def recovery(g):
    return [g[k]["summary"]["recovery"][name] for k in ("zh","en","switch") for name in KINDS]


def method(g):
    items=[d["summary"] for d in g.values()]
    med=[check["ms"] for s in items for check in s["checks"] if check["ms"] is not None]
    trans=[transitions(d) for d in g.values()]
    totals=lambda k:sum(s[k] for s in items)
    main=sum(t["main"] for t in trans)
    rec=[v for v in recovery(g) if v is not None]
    return (len(med),totals("end"),main,totals("preview"),totals("offscript"),totals("wrong"),
            len(rec),pt(rec),pt(med),pt(med,95))


def generate(groups):
    lines=["# CueTrack · R2T2 单模型与方案 C、A 实测","",
           "2026-12-13，本机 RTX 5060 Laptop 8 GB。各配置各跑一轮。时间单位为毫秒，只对按时定位的样本计算分位数。漏句计入分母。详细方法见[说明](PAIRED.md)。","",
           "| 方案 | 定位 /32 | 句尾附近 /32 | 开口前已切主句 /19 | 含预览可见 /19 | 插话误动 | 错句移动 | 找回 /9 | 找回中位数 | 定位中位数 | 定位 P95 |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for mode,g in groups.items():
        lines.append(f"| {NAMES[mode]} | "+" | ".join(map(str,method(g)))+" |")
    lines+=["","## 按场景拆分","",
            "| 场景 | 方案 | 定位 | 句尾附近 | 定位中位数 | 定位 P95 | 开口前主句 | 含预览 | 重置次数 |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for case in CASES:
        for mode,g in groups.items():
            d=g[case]
            t=transitions(d)
            s=d["summary"]
            lines.append(f"| {LABEL[case]} | {NAMES[mode]} | {s['located']}/8 | {s['end']}/8 | {s['median']} | {s['p95']} | {t['main']}/{t['total']} | {t['visible']}/{t['total']} | {len(d.get('resets',[]))} |")
    lines+=["","## 脱稿后再次开口到定位","",
            "| 方案 | 中文续读 | 跳读 | 回读 | 英文续读 | 跳读 | 回读 | 混读续读 | 跳读 | 回读 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for mode,g in groups.items():
        lines.append(f"| {NAMES[mode]} | "+" | ".join(map(value,recovery(g)))+" |")
    common=list(zip(*(recovery(g) for g in groups.values())))
    common=[r for r in common if None not in r]
    lines+=["",f"只看三种方案均成功的 {len(common)} 项，找回中位数分别为"+"、".join(
            f"{NAMES[m]} {pt(v)}" for m,v in zip(groups,zip(*common)))+" 毫秒。",
            "","## GPU 与处理耗时","",
            "| 方案 | 整卡峰值 MiB | 平均 GPU 利用率 | R2T2 步数 | 单步中位数 | 单步 P95 | 超过 320 ms | 音频块到跟稿输出 P95 | 最大耗时含排队 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for mode,g in groups.items():
        samples=[s for d in g.values() for s in d["stats"] if 0<=s[0]<=d["duration"]]
        steps=[r for d in g.values() for r in cuts(d)]
        ms=[r["ms"] for r in steps]
        lag=[(r["at"]-r["audio"])*1000 for r in steps]
        lines.append(f"| {NAMES[mode]} | {max(s[1] for s in samples)} | {np.mean([s[2] for s in samples]):.1f}% | {len(ms)} | {pt(ms)} | {pt(ms,95)} | {sum(x>320 for x in ms)} | {pt(lag,95)} | {pt(lag,100)} |")
    if "a" in groups:
        pairs=paired(groups["base"],groups["a"])
        small=[r["ms"] for d in groups["a"].values() for r in d["rows"] if r["src"]=="small"]
        possible=sum(int(d["duration"]*4)-1 for d in groups["a"].values())
        lines+=["",f"Small 运行 {len(small)} 次，跳过 {possible-len(small)} 个时隙，推理中位数 {pt(small)} 毫秒，P95 为 {pt(small,95)} 毫秒。","",
                "| 按 A 中是否与 Small 调用重叠分组 | 对数 | 基线中位数 | A 中位数 | 逐对差值中位数 | 差值 P95 |",
                "|---|---:|---:|---:|---:|---:|"]
        for key,label in [(True,"重叠"),(False,"无重叠"),(None,"全部")]:
            vals=[(a,b) for a,b,o in pairs if key is None or key==o]
            diff=[b-a for a,b in vals]
            lines.append(f"| {label} | {len(vals)} | {pt([a for a,b in vals])} | {pt([b for a,b in vals])} | {pt(diff)} | {pt(diff,95)} |")
        lines+=["","重叠按同一时钟记录的主机调用区间判断。逐对差值为 A 减基线。采样覆盖整张卡，无法将耗时变化完全归因于 GPU 内核。"]
    return lines


def effects(groups):
    lines=["","## 分开看脚本匹配与识别恢复","",
           "下面固定每条转写原来的输出时刻，在相同转写上改用另一种跟稿器。它只用于解释变化的来源，不代表又跑了一次 GPU。","",
           "| 输入和跟稿器 | 定位 | 开口前主句 | 及时找回 | 中文续读 / 跳读 / 回读 | 混读续读 / 跳读 / 回读 |",
           "|---|---:|---:|---:|---|---|"]
    for mode,tracker,label in (("base",Tracker,"原始转写 + 原跟稿器"),
                               ("base",ScriptTracker,"原始转写 + C 跟稿器"),
                               ("c",Tracker,"允许重启识别 + 原跟稿器"),
                               ("c",ScriptTracker,"允许重启识别 + C 跟稿器")):
        located=main=0
        vals=[]
        for case,d in groups[mode].items():
            s,t=ablate(d,tracker)
            if (mode=="c")== (tracker is ScriptTracker):
                assert s==d["summary"] and t==transitions(d), (case,mode)
            located+=s["located"]
            main+=t["main"]
            if case!="mix":
                vals.extend(s["recovery"][k] for k in KINDS)
        lines.append(f"| {label} | {located}/32 | {main}/19 | {sum(v is not None for v in vals)}/9 | "+
                     " / ".join(map(value,vals[:3]))+" | "+" / ".join(map(value,vals[-3:]))+" |")
    lines+=["","## 按时完成定位的次数","",
            "以下各时间点均从本句开口算起，未定位的句子也计入分母。","",
            "| 方案 | 1 秒内 | 1.5 秒内 | 2 秒内 | 脱稿 1.5 秒内找回 | 脱稿 2 秒内找回 |",
            "|---|---:|---:|---:|---:|---:|"]
    for mode,g in groups.items():
        checks=[c for d in g.values() for c in d["summary"]["checks"]]
        vals=[c["ms"] for c in checks if c["ms"] is not None]
        rec=[x for x in recovery(g) if x is not None]
        counts=[f"{sum(x<=ms for x in vals)}/32" for ms in (1000,1500,2000)]
        counts.extend(f"{sum(x<=ms for x in rec)}/9" for ms in (1500,2000))
        lines.append(f"| {NAMES[mode]} | "+" | ".join(counts)+" |")
    lines+=["","## 原声混读的每次主句切换","",
            "主句首次切到目标行的时间减去该句开口时间，单位为毫秒。负值表示提前，正值表示落后。这里只看顺读的 7 次衔接，下一句预览另计。","",
            "| 方案 | 第 2 句 | 第 3 句 | 第 4 句 | 第 5 句 | 第 6 句 | 第 7 句 | 第 8 句 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for mode,g in groups.items():
        d=g["mix"]
        times=[]
        for e in d["events"][1:]:
            first=next((r["at"] for r in d["rows"] if r["prompt_line"]==e["index"]),None)
            times.append("漏" if first is None else str(round(1000*(first-e["onset"]))))
        lines.append(f"| {NAMES[mode]} | "+" | ".join(times)+" |")
    lines+=["","## 触发记录",""]
    for mode in ("c","a"):
        actions=Counter(a["kind"] for d in groups[mode].values() for a in d["actions"])
        keys={"local_phone":"读音辅助","unique_pair":"短词组候选确认","supported_prefix":"截去不完整尾词",
              "promote":"辅助提早切主句","rescue":"Small 接管后位置推进"}
        lines.append("- "+NAMES[mode]+"，"+"，".join(f"{keys[k]} {v} 次" for k,v in actions.items())+"。")
    for case,d in groups["c"].items():
        if d["resets"]:
            lines.append("- "+LABEL[case]+"在音频第 "+"、".join(map(str,d["resets"]))+" 秒重启流式状态。")
    return lines

if __name__=="__main__":
    groups={m:{k:load(m,k) for k in CASES} for m in NAMES}
    lines=generate(groups)+effects(groups)
    out="\n".join(lines)+"\n"
    Path("PAIRED_RESULTS.md").write_text(out,encoding="utf8")
    print(out)
