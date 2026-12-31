"""CAQTD-v2 · 报告构建（日报 / 周报共用，单一实现）。

日报（daily，仅打印不落盘）与周报（weekly，落盘 + 与上期对比）共用本模块，
消除 weekly.py / run_full.py 的重复代码。

用法：
    import report as R
    text = R.build("daily")   # 或 "weekly"
"""
from __future__ import annotations

import csv
import os

import optimal as O
import validate as V

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs", "weekly")
HISTORY = os.path.join(RUNS, "history.csv")

HISTORY_HEADER = ["anchor", "state", "state_name", "L1_gap", "L1_g_pct",
                  "L2_rv", "L2_rv_pct", "L3_jy", "L3_jy_pct"]

_QWIN = (8, 4, 1)


# --------------------------------------------------------------------------
# 季频背景：三窗口 + 季均 + 双维度结论
# --------------------------------------------------------------------------
def _quarter_label(etf_cum, act_cum):
    """双维度结论：绝对方向 + 相对结构。"""
    if etf_cum > 0 and act_cum < 0:
        abs_ = "被动化加速"
    elif etf_cum < 0 and act_cum < 0:
        abs_ = "双流出"
    elif etf_cum > 0 and act_cum > 0:
        abs_ = "双流入"
    else:
        abs_ = "均衡"
    d = etf_cum - act_cum
    rel = "被动相对占优" if d > 0 else ("主动相对占优" if d < 0 else "相对均衡")
    return abs_, rel


def _quarter_rows(bg):
    """把 quarterly_bg 的原始序列切成 n∈{8,4,1} 三窗口，返回统计行列表。"""
    axis, etf, act, lev = bg["axis"], bg["etf"], bg["active"], bg["leverage"]
    rows = []
    if not axis:
        return rows
    for n in _QWIN:
        win = axis[max(0, len(axis) - n):]
        k0 = axis.index(win[0])
        e = sum(etf[k0:])
        a = sum(act[k0:])
        l = sum(lev[k0:])
        abs_, rel = _quarter_label(e, a)
        rows.append({
            "n": len(win),
            "start": win[0],
            "end": axis[-1],
            "etf_cum": e,
            "act_cum": a,
            "lev_cum": l,
            "etf_avg": e / len(win),
            "act_avg": a / len(win),
            "abs": abs_,
            "rel": rel,
        })
    return rows


# --------------------------------------------------------------------------
# 与上期对比
# --------------------------------------------------------------------------
def _read_history():
    rows = []
    if not os.path.exists(HISTORY):
        return rows
    with open(HISTORY, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("anchor"):
                rows.append(r)
    return rows


def _prev_row(anchor_iso):
    prev = None
    for r in _read_history():
        if r["anchor"] < anchor_iso:
            prev = r
    return prev


def _f(x, default=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _compare_section(anchor, s):
    """周报专用：与 history.csv 上一行对比。"""
    prev = _prev_row(anchor.isoformat())
    if prev is None or s is None:
        return []

    lines = ["## 与上期对比", ""]
    prev_state = prev.get("state_name", "")
    cur_state = s["name"]
    changed = prev_state != cur_state

    lines.append(f"- **状态**：{prev_state} → **{cur_state}**（{'🔄 已切换' if changed else '无变化'}）")
    lines.append("")

    pct_prev = {
        "g": _f(prev.get("L1_g_pct")), "r": _f(prev.get("L2_rv_pct")), "j": _f(prev.get("L3_jy_pct")),
    }
    cur_pct = {"g": s["g_pct"], "r": s["rv_pct"], "j": s["jy_pct"]}

    lines.append("| 分位 | 上期 | 本期 | 变化 |")
    lines.append("|---|---|---|---|")
    for key, label in (("g", "谱隙"), ("r", "RV"), ("j", "J_Y")):
        p0, p1 = pct_prev.get(key), cur_pct[key]
        if p0 is None or p1 is None:
            continue
        d = (p1 - p0) * 100
        sign = "+" if d > 0 else ""
        lines.append(f"| {label} | {p0*100:.1f}% | {p1*100:.1f}% | {sign}{d:.1f}pp |")
    lines.append("")
    return lines


def _snapshot(anchor, s, a):
    """日报速览：答案卡片（状态 + 依据 + 精简预警）。"""
    lines = []
    lines.append(f"# CAQTD-v2 日报 · {anchor}")
    lines.append("")
    if s is None:
        lines.append("## 当前状态")
        lines.append("")
        lines.append("（数据不足，无法判读。）")
        return "\n".join(lines)
    lines.append("## 当前状态")
    lines.append("")
    lines.append(f"### {s['name']}")
    lines.append("")
    lines.append(f"{s['desc']}")
    lines.append("")
    lines.append("> 谱隙 {:.2f}（{:.0%}）· RV {:.3f}（{:.0%}）· J_Y {:+.3f}（{:.0%}）".format(
        s["g"], s["g_pct"], s["rv"], s["rv_pct"], s["jy"], s["jy_pct"]))
    lines.append("")
    if a is not None and a.get("alerts"):
        for it in a["alerts"]:
            lines.append(f"**切换预警** ⚠️ {it['which']}_pct 距 {it['boundary']:.0%} 边界仅 {it['dist']:+.0%}，临近切换 → {it['to_name']}")
    else:
        lines.append("**切换预警**：暂无临近切换信号（三个分位均距边界 ≥5pp）。")
    lines.append("")
    lines.append("> 完整三层读数、六状态、季频背景请点「周度诊断」。")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 报告正文
# --------------------------------------------------------------------------
def build(view="daily"):
    """view ∈ {'daily', 'weekly'}。返回报告文本。"""
    p = V.load_indices()
    d = O.diagnose(p)
    s = O.six_state(p)
    a = O.switch_alert(p)
    anchor = d["anchor"]

    if view == "daily":
        return _snapshot(anchor, s, a)

    lines = []
    lines.append(f"# CAQTD-v2 周度诊断 · {anchor}")
    lines.append("")
    lines.append("> 三层：谱隙 λ₁/λ₂（收益）· 已实现波动 RV（波动）· 资金合力 J_Y（波动增量）")
    lines.append("> 六状态判读：L1/L2 滚动 250 信号点（约5年）、L3 滚动 250 交易日（约1年）分位 p30/p70，防前视。每层均经严格测法验证，见 验证报告.md")
    lines.append("")

    # 六状态（核心判读）
    if s is not None:
        lines.append("## 当前状态")
        lines.append("")
        lines.append(f"### {s['name']}")
        lines.append("")
        lines.append(f"{s['desc']}")
        lines.append("")
        lines.append("> 状态依据（滚动分位）：谱隙 {:.2f}（{:.0%}）· RV {:.3f}（{:.0%}）· J_Y {:+.3f}（{:.0%}）".format(
            s["g"], s["g_pct"], s["rv"], s["rv_pct"], s["jy"], s["jy_pct"]))
        lines.append("")
        # 切换预警
        if a is not None:
            lines.append("**切换预警**（分位到最近 0.3/0.7 决策边界的边际，<5pp 提示）：")
            lines.append("")
            lines.append("| 分位 | 当前 | 最近边界 | 边际 | 提示 |")
            lines.append("|---|---|---|---|---|")
            for it in a["items"]:
                flag = f"⚠️ 临近切换 → {it['to_name']}" if it in a["alerts"] else "—"
                lines.append(f"| {it['which']}_pct | {it['val']:.0%} | {it['boundary']:.0%} | {it['dist']:+.0%} | {flag} |")
            if not a["alerts"]:
                lines.append("")
                lines.append("当前三个分位均距决策边界 ≥5pp，暂无临近切换信号。")
            lines.append("")

    # 与上期对比（仅周报）
    if view == "weekly":
        lines.extend(_compare_section(anchor, s))

    # 三层读数明细
    lines.append("## 三层读数")
    lines.append("")
    lines.append("| 层 | 量 | 当前值 | 滚动分位 | 方向提示 |")
    lines.append("|---|---|---|---|---|")
    if s is not None:
        lines.append(f"| L1 | 谱隙 λ₁/λ₂ | {s['g']:.3f} | {s['g_pct']*100:.1f}% | 高谱隙→未来收益偏强(正IC) |")
        lines.append(f"| L2 | 已实现波动 RV | {s['rv']:.3f} | {s['rv_pct']*100:.1f}% | 高RV→未来波动偏高(正IC) |")
        lines.append(f"| L3 | 资金合力 J_Y | {s['jy']:+.3f} | {s['jy_pct']*100:.1f}% | 高J_Y(资金同向)→未来波动偏低(负IC) |")
    lines.append("")

    # 六状态全景
    if s is not None:
        lines.append("## 六状态一览")
        lines.append("")
        lines.append("| # | 状态 | 语义 |")
        lines.append("|---|---|---|")
        for st, (nm, ds) in O.STATE_NAMES.items():
            mark = "← 当前" if st == s["state"] else ""
            lines.append(f"| {st} | {nm}{mark} | {ds} |")
        lines.append("")

    lines.append("---")
    lines.append(f"数据锚点 {anchor}（指数与三臂资金共同截止日）。三层读数日期：L1/L2 = {d['L1']['date']}，L3 = {d['L3']['date']}。")
    lines.append("")

    # 季频背景层（并列展示，非预测）
    bg = O.quarterly_bg()
    if bg.get("last"):
        lines.append("## 季频资金背景（并列展示，非预测）")
        lines.append("")
        lines.append("> 已验证无预测力（验证报告第九节），仅作「被动化趋势」背景事实呈现。")
        lines.append("")
        lines.append("| 季度 | 被动ETF净申购(亿份) | 主动公募净申购(亿份) | 杠杆游资净额(亿元) |")
        lines.append("|---|---|---|---|")
        n = bg["n_show"]
        axis = bg["axis"]
        i = axis.index(bg["last"])
        win = axis[max(0, i - n + 1):i + 1]
        for q in win:
            k = axis.index(q)
            lines.append(f"| {q} | {bg['etf'][k]:+.2f} | {bg['active'][k]:+.2f} | {bg['leverage'][k]:+.2f} |")
        lines.append("")

        # 三窗口小结 + 季均 + 双维度结论
        lines.append("### 被动化趋势 · 三窗口")
        lines.append("")
        lines.append("| 窗口 | 区间 | ETF累计(亿份) | 主动公募累计(亿份) | 杠杆游资累计(亿元) | 季均(ETF/主动) | 结论 |")
        lines.append("|---|---|---|---|---|---|---|")
        for r in _quarter_rows(bg):
            rng = f"{r['start']} ~ {r['end']}" if r["n"] > 1 else f"{r['end']}（单季）"
            lines.append(
                f"| 近 {r['n']} 季 | {rng} | {r['etf_cum']:+.1f} | {r['act_cum']:+.1f} | "
                f"{r['lev_cum']:+.1f} | {r['etf_avg']:+.1f} / {r['act_avg']:+.1f} | "
                f"{r['abs']}·{r['rel']} |")
        lines.append("")
        lines.append("> 结论两维度：绝对方向（被动化加速/双流出/双流入/均衡）+ 相对结构（ETF累计−主动累计的符号：被动相对占优/主动相对占优）。近 1 季为单季快照，不称「趋势」。")
        lines.append("")

    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    print(build(sys.argv[1] if len(sys.argv) > 1 else "daily"))
