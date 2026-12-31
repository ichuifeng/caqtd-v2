"""季频核心资金层·详细验证（caqtd-v2 自持数据）。

验证对象：季频三臂（被动ETF / 主动公募 / 杠杆游资）多个候选信号，
对未来收益(N=20/60/120)与未来波动(N=60)是否有预测力。

信号候选（全部防前视）：
  1. z被动 / z主动 / z杠杆  滚动20季z（当时可得）
  2. 三臂z和                总资金方向
  3. 合流度                 |Σz| / Σ|z|，三臂方向一致度
  4. 被动-主动z差           被动化速度（ETF化快慢）
  5. 主导力量               绝对值最大的z（带符号），最活跃资金的强弱
  6. 被动占比(原始)         ETF净申购 / (ETF净申购+|主动净申购|)，份额结构

防前视约束：滚动20季z + 披露对齐(季度末+40天) + 未来收益从可得时点起算。
样本：2010Q1~2026Q3，滚动20季z后约46点。季频天然小样本，置换p功效有限，
结论按"诚实标注功效不足"呈现，不夸大。
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def quarter_key(date: str) -> str:
    y, m, _d = date.split("-")
    q = (int(m) - 1) // 3 + 1
    return f"{y}-Q{q}"


def load_gmbd(path: str) -> dict[str, float]:
    agg: dict[str, float] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            o = json.loads(line)
            for q in o.get("quarters", []):
                if q["date"] is None:
                    continue
                k = quarter_key(q["date"])
                net = (q["sub"] or 0.0) - (q["red"] or 0.0)
                agg[k] = agg.get(k, 0.0) + net
    return agg


def load_retail() -> dict[str, float]:
    margin = {r["date"]: float(r["margin_net"])
              for r in csv.DictReader(open(f"{DATA}/arm_margin_net.csv"))}
    lhb = {r["date"]: float(r["lhb_net"])
           for r in csv.DictReader(open(f"{DATA}/arm_lhb_net.csv"))}
    agg: dict[str, float] = {}
    for d in sorted(set(margin) | set(lhb)):
        k = quarter_key(d)
        v = (margin.get(d, 0.0) + lhb.get(d, 0.0)) / 1e8
        agg[k] = agg.get(k, 0.0) + v
    return agg


_QEND = {"1": "-03-31", "2": "-06-30", "3": "-09-30", "4": "-12-31"}


def qend(q: str) -> str:
    y, qq = q.split("-Q")
    return y + _QEND[qq]


def rolling_z(xs: list[float], i: int, w: int) -> float:
    win = xs[max(0, i - w + 1):i + 1]
    m = sum(win) / len(win)
    var = sum((x - m) ** 2 for x in win) / len(win)
    s = math.sqrt(var)
    return 0.0 if s == 0 else (xs[i] - m) / s


def eval_small(jj, vals, fwd, label, n):
    """季频小样本版 IC + 置换p + 五分位ΔQ。"""
    pairs = [(i, s, fwd[i]) for i, s in zip(jj, vals)
             if i < len(fwd) and fwd[i] == fwd[i] and s == s]
    if len(pairs) < 20:
        return f"  N={n:>3}: 样本{len(pairs)}太少跳过"
    xs = [s for _, s, _ in pairs]
    ys = [f for _, _, f in pairs]
    rx, ry = V.rankdata(xs), V.rankdata(ys)
    ic = V.pearson(rx, ry)
    pv = V.perm_p(rx, ry)
    order = sorted(pairs, key=lambda t: t[1])
    m = len(order)
    bins = [[] for _ in range(5)]
    for k, (_, s, f) in enumerate(order):
        bins[min(4, k * 5 // m)].append(f)
    qmeans = [sum(b) / len(b) if b else 0.0 for b in bins]
    spread = qmeans[-1] - qmeans[0]
    return f"  N={n:>3}: IC {ic:+.3f}  p {pv:.3f}  ΔQ {spread:+.4f}  n={len(xs)}"


def main():
    p = V.load_indices()
    ib = p.codes.index(V.BULK)
    dates = p.dates
    closes = [r[ib] for r in p.closes]
    logrets_300 = [0.0] + [math.log(closes[t] / closes[t - 1])
                           for t in range(1, len(closes))]

    passive = load_gmbd(f"{DATA}/etf_gmbd.jsonl")
    active = load_gmbd(f"{DATA}/active_gmbd.jsonl")
    retail = load_retail()
    quarters = sorted(set(passive) & set(active) & set(retail))
    P = [passive[q] for q in quarters]
    A = [active[q] for q in quarters]
    R = [retail[q] for q in quarters]
    print(f"季度数 {len(quarters)}  首季 {quarters[0]}  末季 {quarters[-1]}")
    print(f"被动ETF净申购范围 {min(P):+.0f} ~ {max(P):+.0f} 亿份")
    print(f"主动公募净申购范围 {min(A):+.0f} ~ {max(A):+.0f} 亿份")
    print(f"杠杆游资净额范围 {min(R):+.0f} ~ {max(R):+.0f} 亿元\n")

    W = 20
    rows = []
    for i in range(W, len(quarters)):
        q = quarters[i]
        qe = qend(q)
        avail = dt.date.fromisoformat(qe) + dt.timedelta(days=40)
        j = next((k for k in range(len(dates)) if dates[k] >= avail), None)
        if j is None:
            continue
        zp = rolling_z(P, i, W)
        za = rolling_z(A, i, W)
        zr = rolling_z(R, i, W)
        s = zp + za + zr
        conflu = abs(s) / (abs(zp) + abs(za) + abs(zr) + 1e-9)
        dom = max((zp, "p"), (za, "a"), (zr, "r"), key=lambda t: abs(t[0]))[0]
        pa_ratio = P[i] / (P[i] + abs(A[i]) + 1e-9)  # 被动占比(原始)
        rows.append({"q": q, "j": j, "zp": zp, "za": za, "zr": zr,
                     "sum": s, "conflu": conflu, "dom": dom,
                     "pa_diff": zp - za, "pa_ratio": pa_ratio})
    print(f"有效样本(滚动{W}季z后, 披露对齐) {len(rows)} 点\n")

    signals = {
        "z被动ETF":      [r["zp"] for r in rows],
        "z主动公募":     [r["za"] for r in rows],
        "z杠杆游资":     [r["zr"] for r in rows],
        "三臂z和(总方向)": [r["sum"] for r in rows],
        "合流度":        [r["conflu"] for r in rows],
        "被动-主动z差":  [r["pa_diff"] for r in rows],
        "主导力量z":     [r["dom"] for r in rows],
        "被动占比(原始)": [r["pa_ratio"] for r in rows],
    }
    jj = [r["j"] for r in rows]

    for name, vals in signals.items():
        print(f"===== {name} → 收益 =====")
        for h in (20, 60, 120):
            fwd = V.fwd_logret(closes, h)
            print(eval_small(jj, vals, fwd, name, h))
        fwd_vol = V.fwd_vol(logrets_300, 60)
        print(eval_small(jj, vals, fwd_vol, name, 60) + "  [波动]")
        print()


if __name__ == "__main__":
    main()
