# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Verify paired R2T2 runs, score interruption deadlines, and replay ambiguity tests."""
import hashlib
import json
from itertools import groupby
from pathlib import Path
import numpy as np
from benchmarks.paired_cases import scenario
from benchmarks.reentry_checks import CASES, MODES, ROOT, data, replay, errors
from benchmarks.stream_suite import score
from benchmarks.stream_report import transitions

LABEL={"zh":"模糊中文","en":"模糊英文","switch":"模糊混读","fresh":"新增原声混读","mix":"原声混读顺读"}
KINDS=("resume","skip","back")
GROUPS=("zh","en","switch","fresh")
VERSIONS={"c":"原 C","c_v2":"新版 C"}


def validate(mode,k):
    d=data(mode,k)
    script,events,y=scenario(k)
    assert d["mode"]==mode and d["case"]==k
    assert d["script"]==script and d["events"]==events
    assert d["sha"]==hashlib.sha256(y).hexdigest() and not d.get("context")
    assert d["summary"]==score(d)
    assert d["stats"] and max(r[1] for r in d["stats"])>0
    last=0
    tracker=MODES[mode][1](script)
    for r in d["rows"]:
        assert r["src"]=="r2" and r["audio"]<=r["begin"]+.0001
        assert r["begin"]<=r["finish"]<=r["received"]<=r["at"] and last<=r["at"]
        last=r["at"]
        actual=tracker.feed(r["tail"],r["received"])
        assert (actual.line,actual.offset,actual.advanced,actual.prompt_line,actual.peek_line)==tuple(
            r[f] for f in ("line","offset","advanced","prompt_line","peek_line")), (k,r["at"])
    return d


def pair(k):
    a,b=[validate(m,k) for m in VERSIONS]
    assert [r["audio"] for r in a["rows"]]==[r["audio"] for r in b["rows"]]
    return a,b


def times(g,cases):
    return [g[k]["summary"]["recovery"][kind] for k in cases for kind in KINDS]


def pct(xs,n=50):
    valid=[x for x in xs if x is not None]
    return f"{np.percentile(valid,n):.1f}" if valid else "—"


def within(xs,bound):
    return sum(x is not None and x<=bound for x in xs)


def recovery_table(groups):
    lines=["# 方案 C 跟稿找回测试", "",
           "2026-12-13 · RTX 5060 Laptop 8 GB · R2T2 320 Q8_0。两版各跑一轮，每版 224.32 秒，按相同波形和稿件核验。毫秒从回到稿件的语音起点算到正确行首次推进至第 2 字词或更后位置。详见[方法及边界](REENTRY.md)。","",
           "## 找回耗时（毫秒）","",
           "| 范围 | 版本 | 成功 | 1 秒内 | 1.5 秒内 | 中位数 | P95 | 最慢成功项 |",
           "|---|---|---:|---:|---:|---:|---:|---:|"]
    for label,ks in (("全部",GROUPS),("原九项",GROUPS[:3]),("两段混读",GROUPS[2:])):
        for mode,g in groups.items():
            xs=times(g,ks)
            lines.append(f"| {label} | {VERSIONS[mode]} | {within(xs,1e8)}/{len(xs)} | {within(xs,1000)} | {within(xs,1500)} | {pct(xs)} | {pct(xs,95)} | {pct(xs,100)} |")
    lines+=["","| 场景 | 原 C 续读 | 新版续读 | 原 C 跳读 | 新版跳读 | 原 C 回读 | 新版回读 |",
            "|---|---:|---:|---:|---:|---:|---:|"]
    for k in GROUPS:
        xs=[x for t in zip(*(times(g,[k]) for g in groups.values())) for x in t]
        lines.append(f"| {LABEL[k]} | "+" | ".join("漏" if v is None else str(v) for v in xs)+" |")
    lines+=["","## 按音频拆分","",
            "| 场景 | 版本 | 定位 | 到句尾附近 | 定位中位数 | 开口前主句 | 含预览可见 | 插话误动 | 错行推进 |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k in CASES:
        for mode,g in groups.items():
            d=g[k]
            t=transitions(d)
            s=d["summary"]
            lines.append(f"| {LABEL[k]} | {VERSIONS[mode]} | {s['located']}/{s['total']} | {s['end']}/{s['total']} | {s['median']} | {t['main']}/{t['total']} | {t['visible']}/{t['total']} | {s['offscript']} | {s['wrong']} |")
    lines+=["","## 推理与跟稿","",
            "| 版本 | 处理块数 | 推理中位数 | 推理 P95 | 跟稿计算 P95 | GPU 平均利用率 | 显存峰值 MiB | 严格检查跨行异常次数 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for mode,g in groups.items():
        rows=[r for d in g.values() for r in d["rows"]]
        stats=[s for d in g.values() for s in d["stats"] if 0<=s[0]<=d["duration"]]
        ms=[r["ms"] for r in rows]
        align=[1000*(r["at"]-r["received"]) for r in rows]
        bad=sum(len(errors(d)) for d in g.values())
        lines.append(f"| {VERSIONS[mode]} | {len(rows)} | {pct(ms)} | {pct(ms,95)} | {pct(align,95)} | {np.mean([s[2] for s in stats]):.1f}% | {max(s[1] for s in stats)} | {bad} |")
    return lines


def guard_table(groups):
    lines=["","## 有干扰句的对照回放","",
           "固定原 C 的 GPU 转写和时间，两版分别重放，每类涉及 4 段录音的 12 个回稿点。落到额外插入的行后继续在该行推进只计一次错选。完全重复时可以不选，漏掉目标仍计入未定位。下表是回放，不能作为新的独立录音计数。","",
           "| 稿件干扰 | 版本 | 及时找回 | 错选干扰行 | 错行推进次数 |",
           "|---|---|---:|---:|---:|"]
    for foil,label in [("prefix","前四字词相同")]+[(f"aside{n}",f"与插话前 {n} 字词相同") for n in range(2,7)]+[("repeat","完全重复目标句")]:
        for mode in groups:
            good=wrong=decoy=0
            for k in GROUPS:
                d=groups["c"][k]
                s=replay(d,MODES[mode][1],foil)
                good+=sum(x is not None for x in s["recovery"].values())
                wrong+=len(s["bad"])
                decoy+=len({(i,line) for i,line,_,_ in s["bad"] if line>=len(d["script"])})
            lines.append(f"| {label} | {VERSIONS[mode]} | {good}/12 | {decoy} | {wrong} |")
    return lines


def main():
    pairs={k:pair(k) for k in CASES}
    groups={mode:{k:p[i] for k,p in pairs.items()} for i,mode in enumerate(VERSIONS)}
    lines=recovery_table(groups)+guard_table(groups)
    lines+=["","## 额外热词试验","",
            "试验使用当时的开发版跟稿器，把英文词去重排序后作为本地识别提示。只测试模糊混读和原声顺读两段。最终版本未开启热词。",""]
    for k in ["switch","mix"]:
        d=data("c_hint",k)
        assert d["sha"]==groups["c"][k]["sha"] and d["context"]
        s=d["summary"]
        extra="，续读、跳读、回读分别为 "+"、".join(str(s["recovery"][kind]) for kind in KINDS)+" 毫秒" if s["recovery"] else ""
        lines.append(f"- {LABEL[k]}定位 {s['located']}/8，中位数 {s['median']} 毫秒{extra}。")
    report="\n".join(lines)+"\n"
    Path("REENTRY_RESULTS.md").write_text(report,encoding="utf8")
    print(report)


def check_cli():
    for tag in ("cli","decoys"):
        filename=ROOT/"after_speed"/f"{tag}.jsonl"
        d=data("c","switch")
        records=[json.loads(s) for s in filename.read_text(encoding="utf-8-sig").splitlines()]
        assert records[0].get("ready")
        rows=[dict(x,at=x["seconds"]) for x in records[1:]]
        d["rows"]=rows
        d["script"]=filename.with_suffix(".txt").read_text(encoding="utf8").splitlines()
        route=[key for key,_ in groupby(r["line"] for r in rows if r["advanced"])]
        expected=[e["index"] for e in d["events"] if e["index"]>=0]
        print(tag,route,score(d)["recovery"],errors(d))
        assert route==expected and not errors(d)


if __name__=="__main__":
    main()
