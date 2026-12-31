"""CAQTD-optimal · 三层核心计算（从零搭建版）。

三层（每层均经严格测法验证，见 验证报告.md）：

    L1 谱隙 g = λ₁/λ₂   市场单因子主导度（13 行业指数、60 日窗口相关矩阵谱）
                        → 预测未来收益（正 IC +0.156/+0.259/+0.291）
    L2 已实现波动 RV    波动聚集（沪深300、60 日年化波动）
                        → 预测未来波动（正 IC +0.248/+0.276/+0.245）
    L3 资金合力 J_Y     三臂对称合力（机构大宗/融资净买入/龙虎榜、20 日 Z）
                        → 预测未来波动（负 IC −0.212/−0.240，独立于 RV）

数据自持于 data/（已从 qef-v12s 复制隔离，不再引用 v1.1/v1.2s）。
"""
from __future__ import annotations

import csv
import datetime as dt
import math
import os

import numpy as np

import validate as V

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# 三层窗口参数
W_L1 = 60   # 谱隙：60 日窗口
W_L2 = 60   # RV：60 日窗口
W_L3 = 20   # J_Y：20 日 Z
STEP = 5    # 谱隙/RV 每 5 日一步（与 S_E 对齐）
EPS = 1e-9


# --------------------------------------------------------------------------
# 数据加载
# --------------------------------------------------------------------------
def load_indices_prices():
    p = V.load_indices()
    return p


def _load_arm(path, col):
    with open(os.path.join(DATA, path), newline="", encoding="utf-8-sig") as fh:
        return {r["date"]: float(r[col]) for r in csv.DictReader(fh)}


# --------------------------------------------------------------------------
# L1 谱隙
# --------------------------------------------------------------------------
def L1_at(p, i):
    """在价格日期下标 i 处算谱隙 λ₁/λ₂（用 [i-60, i) 的收益率窗口）。"""
    rets = p.returns()
    idx = [p.codes.index(c) for c in V.UNIVERSE]
    rows = [[r[k] for k in idx] for r in rets[i - W_L1:i]]
    ev, _, _, _ = V.spectrum(rows)
    l1 = ev[0] if len(ev) >= 1 else 0.0
    l2 = ev[1] if len(ev) >= 2 else EPS
    return l1 / l2 if l2 > 0 else float("nan")


def L1_series(p):
    """返回 (indices, gap)，gap = λ₁/λ₂，每 5 日一步。"""
    T = len(p.dates)
    ii = list(range(W_L1, T, STEP))
    gg = [L1_at(p, i) for i in ii]
    return ii, gg


# --------------------------------------------------------------------------
# L2 已实现波动
# --------------------------------------------------------------------------
def L2_at(p, i):
    """在价格日期下标 i 处算沪深300 60 日年化波动。"""
    rets = p.returns()
    bulk = [r[p.codes.index(V.BULK)] for r in rets]
    return V.linalg.stdev(bulk[i - W_L2:i]) * math.sqrt(252)


def L2_series(p):
    """返回 (indices, rv)，rv = 沪深300 60 日年化波动，每 5 日一步。"""
    T = len(p.dates)
    ii = list(range(W_L2, T, STEP))
    rv = [L2_at(p, i) for i in ii]
    return ii, rv


# --------------------------------------------------------------------------
# L3 资金合力
# --------------------------------------------------------------------------
def L3_series(p):
    """返回 (indices, jy)，jy = 对称三臂合力 C·D·sgn(Σf)，日频。"""
    a = _load_arm("arm_block_inst.csv", "block_inst_net")
    b = _load_arm("arm_margin_net.csv", "margin_net")
    c = _load_arm("arm_lhb_net.csv", "lhb_net")
    dates = sorted(set(a) & set(b) & set(c))
    FA, FB, FC = [a[d] for d in dates], [b[d] for d in dates], [c[d] for d in dates]

    def z(xs, w=W_L3):
        out = [float("nan")] * len(xs)
        for t in range(w, len(xs) + 1):
            seg = xs[t - w:t]
            m = V.linalg.mean(seg)
            s = V.linalg.stdev(seg)
            out[t - 1] = 0.0 if s == 0 else (xs[t - 1] - m) / s
        return out

    fA, fB, fC = z(FA), z(FB), z(FC)
    d2i = {d.isoformat(): i for i, d in enumerate(p.dates)}
    ii, jj = [], []
    for t, day in enumerate(dates):
        fa, fb, fc = fA[t], fB[t], fC[t]
        if any(v != v for v in (fa, fb, fc)):
            continue
        i = d2i.get(day)
        if i is None:
            continue
        s = fa + fb + fc
        conv = abs(s) / (abs(fa) + abs(fb) + abs(fc) + EPS)
        jj.append(conv * abs(s) * (1.0 if s >= 0 else -1.0))
        ii.append(i)
    return ii, jj


# --------------------------------------------------------------------------
# 锚点 + 诊断
# --------------------------------------------------------------------------
def anchor(p):
    """共同截止日 = min(指数最新, 三臂最新)。"""
    d_ex = p.dates[-1]
    arm_dates = []
    for f, _ in (("arm_block_inst.csv", "block_inst_net"),
                 ("arm_margin_net.csv", "margin_net"),
                 ("arm_lhb_net.csv", "lhb_net")):
        arm_dates.append(max(_load_arm(f, _).keys()))
    return min([d_ex] + [dt.date.fromisoformat(x) for x in arm_dates])


# --------------------------------------------------------------------------
# 季频背景层（并列展示，非预测；验证证明无预测力，见验证报告第九节）
# --------------------------------------------------------------------------
def _quarter_end(d: str) -> str:
    y, m = d[:4], d[5:7]
    if m <= "03":
        return f"{y}-03-31"
    if m <= "06":
        return f"{y}-06-30"
    if m <= "09":
        return f"{y}-09-30"
    return f"{y}-12-31"


def _latest_complete_quarter(today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    y, m = today.year, today.month
    if m <= 3:
        return f"{y - 1}-12-31"
    if m <= 6:
        return f"{y}-03-31"
    if m <= 9:
        return f"{y}-06-30"
    return f"{y}-09-30"


def quarterly_bg(today: dt.date | None = None, n: int = 8) -> dict:
    """季频资金背景：三臂净值并列展示（不进 J、不做预测性判读）。

    被动 ETF / 主动公募 净申购（亿份），杠杆游资 = 融资+龙虎榜（亿元）。
    已验证无预测力，只作「背景事实」呈现被动化趋势。
    """
    import json

    def load_gmbd(path):
        acc: dict[str, float] = {}
        with open(os.path.join(DATA, path), encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                for q in r.get("quarters", []):
                    sub = q.get("sub") or 0.0
                    red = q.get("red") or 0.0
                    qe = _quarter_end(q["date"])
                    acc[qe] = acc.get(qe, 0.0) + (sub - red)
        return dict(sorted(acc.items()))

    lc = _latest_complete_quarter(today)
    etf = {k: v for k, v in load_gmbd("etf_gmbd.jsonl").items() if k <= lc}
    act = {k: v for k, v in load_gmbd("active_gmbd.jsonl").items() if k <= lc}
    margin = _load_arm("arm_margin_net.csv", "margin_net")
    lhb = _load_arm("arm_lhb_net.csv", "lhb_net")
    lev_acc: dict[str, float] = {}
    for d in sorted(set(margin) | set(lhb)):
        q = _quarter_end(d)
        lev_acc[q] = lev_acc.get(q, 0.0) + (margin.get(d, 0.0) + lhb.get(d, 0.0))
    lev = {k: v / 1e8 for k, v in sorted(lev_acc.items()) if k <= lc}

    axis = sorted(set(etf) | set(act) | set(lev))
    out = {
        "axis": axis,
        "etf": [etf.get(q, 0.0) for q in axis],
        "active": [act.get(q, 0.0) for q in axis],
        "leverage": [lev.get(q, 0.0) for q in axis],
        "last": axis[-1] if axis else None,
        "n_show": n,
    }
    # 被动化趋势：最近 n 季 ETF 净申购 vs 主动公募净申购 的累计
    i = len(axis) - 1
    win = axis[max(0, i - n + 1):i + 1]
    if win:
        k0 = axis.index(win[0])
        etf_cum = sum(out["etf"][k0:])
        act_cum = sum(out["active"][k0:])
        out["trend"] = ("被动化加速" if etf_cum > 0 and act_cum < 0
                        else ("资金撤离权益" if etf_cum < 0 and act_cum < 0
                              else ("双流入" if etf_cum > 0 and act_cum > 0 else "均衡")))
        out["etf_cum"] = etf_cum
        out["act_cum"] = act_cum
    return out


# --------------------------------------------------------------------------
# 六状态判读（滚动分位，防前视；验证见 run_sixstate.py）
# --------------------------------------------------------------------------
STATE_NAMES = {
    1: ("主线趋势期", "主线明确(谱隙高)+波动温和(RV中低) → 收益最强"),
    2: ("主线过热期", "主线明确(谱隙高)+波动高企(RV高) → 收益弱正、波动最高"),
    3: ("系统性风险期", "无主线(谱隙低)+高波动(RV高) → 收益最差"),
    4: ("缩量低迷期", "无主线(谱隙低)+低波动(RV低) → 收益弱负"),
    5: ("资金撤离期", "资金同向流出(J_Y低) → 波动偏高"),
    6: ("常态震荡期", "中间态 → 收益/波动居中"),
}


def rolling_pct(xs, upto_idx, val, window=250, min_pts=50):
    """val 在 xs[max(0, upto-window):upto+1] 中的分位（滚动，防前视）。

    序列下标口径：window = 信号点个数。xs 与 upto_idx 同轴。
    供 L1/L2（每 5 日一信号点）使用——window=250 信号点 ≈ 5 年。
    """
    win = [x for x in xs[max(0, upto_idx - window):upto_idx + 1] if x == x]
    if len(win) < min_pts:
        return None
    return sum(1 for x in win if x <= val) / len(win)


def date_pct(dates, vals, upto_date, val, window=250, min_pts=50):
    """val 在 [upto_date-window, upto_date] 交易日内的分位（滚动，防前视）。

    日期下标口径：window = 交易日个数。dates 与 vals 同轴（dates 为日期下标序列）。
    供 L3（日频）使用——window=250 交易日 ≈ 1 年。
    """
    pts = [v for d, v in zip(dates, vals)
           if v == v and upto_date - window < d <= upto_date]
    if len(pts) < min_pts:
        return None
    return sum(1 for x in pts if x <= val) / len(pts)


def classify(gp, rp, jp):
    """六状态判定纯函数（互斥完备）。gp/rp/jp 为三分位，None 表示不可判。

      1 主线趋势期  g≥p70 且 RV<p70
      2 主线过热期  g≥p70 且 RV≥p70
      3 系统性风险期 g≤p30 且 RV>p70
      4 缩量低迷期  g≤p30 且 RV≤p30
      5 资金撤离期  J_Y≤p30 且不在 1-4
      6 常态震荡期  其余
    """
    if gp is None or rp is None or jp is None:
        return None
    if gp >= 0.7 and rp < 0.7:
        return 1
    if gp >= 0.7 and rp >= 0.7:
        return 2
    if gp <= 0.3 and rp > 0.7:
        return 3
    if gp <= 0.3 and rp <= 0.3:
        return 4
    if jp <= 0.3:
        return 5
    return 6


def _aligned_rows(p):
    """把 L1/L2/L3 对齐到 g_i 的 5 日时间轴（防前视）。

    返回 rows，每项 {"i": 日期下标, "k": 序列下标, "g", "rv", "jy"}。
    仅保留 rv/jy 均可得（非 None）的信号点。
    """
    g_i, g_v = L1_series(p)
    r_i, r_v = L2_series(p)
    j_i, j_v = L3_series(p)

    def last_at(ii, vals, upto):
        best = None
        for i, v in zip(ii, vals):
            if v == v and i <= upto:
                best = (i, v)
            elif i > upto:
                break
        return best

    rows = []
    for k, i in enumerate(g_i):
        rv = last_at(r_i, r_v, i)
        jy = last_at(j_i, j_v, i)
        if rv is None or jy is None:
            continue
        rows.append({"i": i, "k": k, "g": g_v[k], "rv": rv[1], "jy": jy[1]})
    return rows


def _classify_row(rows, m, g_v, r_v, j_i, j_v, window=250):
    """算第 m 个对齐行的三分位并判定。返回 (state, g_pct, rv_pct, jy_pct)。

    g/rv 用序列下标 window 信号点（≈5 年），j 用日期下标 window 交易日（≈1 年）。
    """
    k = rows[m]["k"]
    i = rows[m]["i"]
    gp = rolling_pct(g_v, k, rows[m]["g"], window)
    rp = rolling_pct(r_v, k, rows[m]["rv"], window)
    jp = date_pct(j_i, j_v, i, rows[m]["jy"], window)
    s = classify(gp, rp, jp)
    return s, gp, rp, jp


def build_rows(p, window=250):
    """返回完整对齐行（含 state 与三分位），六状态的单一数据来源。

    每项 {"i": 日期下标, "k": 序列下标, "g", "rv", "jy",
          "g_pct", "rv_pct", "jy_pct", "state"}。
    g/rv 用序列下标 window 信号点（≈5 年），j 用日期下标 window 交易日（≈1 年）。
    """
    g_i, g_v = L1_series(p)
    r_i, r_v = L2_series(p)
    j_i, j_v = L3_series(p)
    rows = _aligned_rows(p)
    out = []
    for m in range(len(rows)):
        s, gp, rp, jp = _classify_row(rows, m, g_v, r_v, j_i, j_v, window)
        if s is None:
            continue
        out.append({"i": rows[m]["i"], "k": rows[m]["k"],
                    "g": rows[m]["g"], "rv": rows[m]["rv"], "jy": rows[m]["jy"],
                    "g_pct": gp, "rv_pct": rp, "jy_pct": jp, "state": s})
    return out


def build_states(p, window=250):
    """返回 [(日期下标, state)]，5 日一步，滚动分位防前视。

    派生自 build_rows，供回测（只需 i 与 state）使用。
    """
    return [(r["i"], r["state"]) for r in build_rows(p, window)]


def six_state(p, window=250):
    """六状态判读（当前锚点）。阈值 = 滚动分位 p30/p70（防前视）。

    g/rv 用序列下标 window 信号点（≈5 年），j 用日期下标 window 交易日（≈1 年）。
    """
    g_i, g_v = L1_series(p)
    r_i, r_v = L2_series(p)
    j_i, j_v = L3_series(p)
    rows = _aligned_rows(p)
    if not rows:
        return None
    end = anchor(p)
    epos = max(0, len(p.dates) - 1)
    while epos > 0 and p.dates[epos] > end:
        epos -= 1
    m = None
    for _m in reversed(range(len(rows))):
        if rows[_m]["i"] <= epos:
            m = _m
            break
    if m is None:
        return None
    s, gp, rp, jp = _classify_row(rows, m, g_v, r_v, j_i, j_v, window)
    if s is None:
        return None
    name, desc = STATE_NAMES[s]
    return {"state": s, "name": name, "desc": desc,
            "g": rows[m]["g"], "g_pct": gp, "rv": rows[m]["rv"], "rv_pct": rp,
            "jy": rows[m]["jy"], "jy_pct": jp}


def switch_alert(p, window=250, margin=0.05):
    """状态切换预警。

    六状态由三个分位 (g_pct, rv_pct, jy_pct) 相对 0.3/0.7 边界决定。
    对每个分位，模拟把它拨过其最近决策边界，重跑 classify（另两个分位不变），
    得到跨界后最可能进入的状态。边际 < margin（默认 5pp）时告警。
    仅供监测提示，非择时建议。
    """
    s = six_state(p, window)
    if s is None:
        return None
    gp, rp, jp = s["g_pct"], s["rv_pct"], s["jy_pct"]
    state = s["state"]

    def boundaries(which, v):
        """返回 (最近决策边界, 距离)。g/r 有 0.3/0.7 两边界，j 只有 0.3。"""
        ths = (0.3, 0.7) if which in ("g", "r") else (0.3,)
        b = min(ths, key=lambda t: abs(v - t))
        return b, abs(v - b)

    items = []
    for which, v in (("g", gp), ("r", rp), ("j", jp)):
        b, dist = boundaries(which, v)
        # 模拟拨过边界：v < b 拨到 b 上方，v > b 拨到 b 下方
        crossed = b + 1e-3 if v < b else b - 1e-3
        g2, r2, j2 = gp, rp, jp
        if which == "g":
            g2 = crossed
        elif which == "r":
            r2 = crossed
        else:
            j2 = crossed
        to_s = classify(g2, r2, j2)
        items.append({
            "which": which, "val": v, "boundary": b, "dist": dist,
            "to_state": to_s, "to_name": STATE_NAMES.get(to_s, "") if to_s else "",
        })

    alerts = [it for it in items if it["dist"] < margin and it["to_state"] is not None
              and it["to_state"] != state]
    return {
        "state": state, "name": s["name"],
        "g": gp, "r": rp, "j": jp,
        "items": items, "alerts": alerts,
    }


def diagnose(p):
    """返回三层当前读数 + 历史分位 + 方向提示。"""
    i1, g1 = L1_series(p)
    i2, r2 = L2_series(p)
    i3, j3 = L3_series(p)

    end = anchor(p)
    epos = max(0, len(p.dates) - 1)
    while epos > 0 and p.dates[epos] > end:
        epos -= 1

    def last_at(ii, vals, upto):
        """取 ≤ upto 的最后一个有效读数，及其在全历史中的分位。"""
        best_i = best_v = None
        for i, v in zip(ii, vals):
            if v != v:
                continue
            if i <= upto:
                best_i, best_v = i, v
            else:
                break
        hist = [v for v in vals if v == v]
        pct = V.linalg.percentile_rank(hist, best_v) if best_v is not None else None
        return best_i, best_v, pct

    # L1/L2 在 anchor 当天（epos）直接算当前值，分位用全历史序列
    v1 = L1_at(p, epos) if epos >= W_L1 else None
    v2 = L2_at(p, epos) if epos >= W_L2 else None
    p1 = V.linalg.percentile_rank([x for x in g1 if x == x], v1) if v1 is not None else None
    p2 = V.linalg.percentile_rank([x for x in r2 if x == x], v2) if v2 is not None else None
    li3, lv3, lp3 = last_at(i3, j3, epos)

    d1 = p.dates[epos] if v1 is not None else None
    d2 = p.dates[epos] if v2 is not None else None
    d3 = p.dates[li3] if li3 is not None else None

    return {
        "anchor": end,
        "L1": {"date": d1, "gap": v1, "pct": p1, "dir": "高谱隙→未来收益偏强(正IC)"},
        "L2": {"date": d2, "rv": v2, "pct": p2, "dir": "高RV→未来波动偏高(正IC)"},
        "L3": {"date": d3, "jy": lv3, "pct": lp3, "dir": "高J_Y(资金同向)→未来波动偏低(负IC)"},
    }


if __name__ == "__main__":
    p = load_indices_prices()
    print(f"指数 {len(p.codes)} 列, {len(p.dates)} 天 ({p.dates[0]} ~ {p.dates[-1]})")
    d = diagnose(p)
    for k in ("anchor", "L1", "L2", "L3"):
        print(f"{k}: {d[k]}")
