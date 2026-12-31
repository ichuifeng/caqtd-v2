"""季频层·分时段稳健性检验（针对上轮发现的 z主动公募 N=120 收益显著）。

问题：8 信号 × 4 目标 = 32 检验，p=0.034 在多重比较下可能是假阳性。
裁决手段：
  1. 分时段：前半(2010-2018) vs 后半(2019-2026)，信号方向是否一致
  2. 留一季/逐年滚动：IC 符号稳定性
  3. 与沪深300同期已实现波动对照（z主动公募可能只是波动聚集的代理）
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
    return f"{y}-Q{(int(m) - 1) // 3 + 1}"


def load_gmbd(path: str) -> dict[str, float]:
    agg: dict[str, float] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            o = json.loads(line)
            for q in o.get("quarters", []):
                if q["date"] is None:
                    continue
                k = quarter_key(q["date"])
                agg[k] = agg.get(k, 0.0) + (q["sub"] or 0.0) - (q["red"] or 0.0)
    return agg


def load_retail() -> dict[str, float]:
    margin = {r["date"]: float(r["margin_net"])
              for r in csv.DictReader(open(f"{DATA}/arm_margin_net.csv"))}
    lhb = {r["date"]: float(r["lhb_net"])
           for r in csv.DictReader(open(f"{DATA}/arm_lhb_net.csv"))}
    agg: dict[str, float] = {}
    for d in sorted(set(margin) | set(lhb)):
        k = quarter_key(d)
        agg[k] = agg.get(k, 0.0) + (margin.get(d, 0.0) + lhb.get(d, 0.0)) / 1e8
    return agg


_QEND = {"1": "-03-31", "2": "-06-30", "3": "-09-30", "4": "-12-31"}


def qend(q: str) -> str:
    y, qq = q.split("-Q")
    return y + _QEND[qq]


def rolling_z(xs, i, w):
    win = xs[max(0, i - w + 1):i + 1]
    m = sum(win) / len(win)
    var = sum((x - m) ** 2 for x in win) / len(win)
    s = math.sqrt(var)
    return 0.0 if s == 0 else (xs[i] - m) / s


def spearman(x, y):
    return V.spearman(x, y)


def ic_of(jj, vals, fwd):
    pairs = [(i, s, fwd[i]) for i, s in zip(jj, vals)
             if i < len(fwd) and fwd[i] == fwd[i] and s == s]
    xs = [s for _, s, _ in pairs]
    ys = [f for _, _, f in pairs]
    return V.spearman(xs, ys), len(xs)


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

    W = 20
    rows = []
    for i in range(W, len(quarters)):
        q = quarters[i]
        avail = dt.date.fromisoformat(qend(q)) + dt.timedelta(days=40)
        j = next((k for k in range(len(dates)) if dates[k] >= avail), None)
        if j is None:
            continue
        rows.append({"q": q, "year": int(q[:4]), "j": j,
                     "za": rolling_z(A, i, W), "zp": rolling_z(P, i, W)})

    fwd120 = V.fwd_logret(closes, 120)
    jj = [r["j"] for r in rows]
    za = [r["za"] for r in rows]
    zp = [r["zp"] for r in rows]
    years = [r["year"] for r in rows]

    print("=" * 80)
    print("季频层分时段稳健性检验：z主动公募(za) → N=120 收益")
    print("=" * 80)

    # 1. 分时段（前半 2010-2018，后半 2019-2026）
    for lo, hi, label in ((2010, 2018, "前半 2010-2018"),
                          (2019, 2026, "后半 2019-2026")):
        idx = [k for k in range(len(rows)) if lo <= years[k] <= hi]
        ic, n = ic_of([jj[k] for k in idx], [za[k] for k in idx], fwd120)
        print(f"  {label:<16} IC(za→N120) {ic:+.3f}  n={n}")

    # 2. 逐年滚动 IC（za→N120），看符号稳定性
    print("\n  逐年 IC(za→N120收益)：")
    yrs = sorted(set(years))
    for y in yrs:
        idx = [k for k in range(len(rows)) if years[k] == y]
        ic, n = ic_of([jj[k] for k in idx], [za[k] for k in idx], fwd120)
        if n >= 2:
            bar = "+" if ic > 0 else "-"
            print(f"    {y}: IC {ic:+.3f} ({bar})  n={n}")

    # 3. za 与沪深300已实现波动(60日)的相关（是否波动聚集代理）
    fwd_vol = V.fwd_vol(logrets_300, 60)
    pairs = [(i, s, fwd_vol[i]) for i, s in zip(jj, za)
             if i < len(fwd_vol) and fwd_vol[i] == fwd_vol[i] and s == s]
    ic_za_vol, n = V.spearman([s for _, s, _ in pairs], [f for _, _, f in pairs]), len(pairs)
    print(f"\n  za → N60波动: IC {ic_za_vol:+.3f}  n={n}")

    # 4. 关键：za 与同期 RV（沪深300 已实现波动）的相关，看是否只是波动代理
    rv = []
    rv_idx = []
    for k, r in enumerate(rows):
        i = r["j"]
        if i < 60:
            continue
        seg = logrets_300[i - 59:i + 1]
        m = sum(seg) / len(seg)
        var = sum((x - m) ** 2 for x in seg) / (len(seg) - 1)
        rv.append(math.sqrt(var * 252))
        rv_idx.append(k)
    ic_za_rv = V.spearman([za[k] for k in rv_idx], rv)
    print(f"  za vs 同期RV(沪深300 60日年化波动): Spearman {ic_za_rv:+.3f}")

    # 5. 去 RV 后 za 的残差，对 N120 收益是否还有增量
    rv_rank = V.rankdata(rv)
    za_rank = V.rankdata([za[k] for k in rv_idx])
    resid = [za_rank[k] - rv_rank[k] for k in range(len(za_rank))]
    ic_resid, n = ic_of([jj[k] for k in rv_idx], resid, fwd120)
    print(f"  za 去RV残差 → N120收益: IC {ic_resid:+.3f}  n={n}")


if __name__ == "__main__":
    main()
