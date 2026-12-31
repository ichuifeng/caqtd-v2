"""六状态设计 · 探索与验证（caqtd-v2 自持数据）。

先探索三层（谱隙 g / RV / J_Y）的分位分布与相关性，确定切分阈值；
再按 A 股语境设计六状态，验证：状态频率 + 前瞻收益/波动区分度。

三层经济含义（已验证的 IC 方向）：
  g  高=单因子主导(主线明确)  → 未来收益偏强 (IC +0.29)
  RV 高=高波动                 → 未来波动偏高 (IC +0.25)
  J_Y 高=资金同向流入          → 未来波动偏低 (IC -0.21)
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V
import optimal as O


def main():
    p = V.load_indices()
    ib = p.codes.index(V.BULK)
    closes = [r[ib] for r in p.closes]
    logrets_300 = [0.0] + [math.log(closes[t] / closes[t - 1])
                           for t in range(1, len(closes))]

    g_i, g_v = O.L1_series(p)
    r_i, r_v = O.L2_series(p)
    j_i, j_v = O.L3_series(p)

    # 对齐到共同日期下标
    T = len(p.dates)
    def last_at(ii, vals, upto):
        best = None
        for i, v in zip(ii, vals):
            if v == v and i <= upto:
                best = (i, v)
            elif i > upto:
                break
        return best

    # 每5日一个快照，用 g_i 的时间轴（L1/L2 都是每5日，L3 是日频）
    rows = []
    for i in g_i:
        g = g_v[g_i.index(i)]
        rv = last_at(r_i, r_v, i)
        jy = last_at(j_i, j_v, i)
        if rv is None or jy is None:
            continue
        rows.append((i, g, rv[1], jy[1]))

    gg = [x[1] for x in rows]
    rv = [x[2] for x in rows]
    jy = [x[3] for x in rows]
    n = len(rows)
    print(f"对齐样本 {n} 点 ({p.dates[rows[0][0]]} ~ {p.dates[rows[-1][0]]})")

    def corr(a, b):
        return V.spearman(a, b)

    print(f"\n三层 Spearman 相关:")
    print(f"  g  vs RV  = {corr(gg, rv):+.3f}")
    print(f"  g  vs J_Y = {corr(gg, jy):+.3f}")
    print(f"  RV vs J_Y = {corr(rv, jy):+.3f}")

    # 分位切点（用全历史分位）
    def q(xs, qq):
        s = sorted(xs)
        return s[int(qq * (len(s) - 1))]
    print(f"\n分位切点:")
    for nm, xs in (("g 谱隙", gg), ("RV", rv), ("J_Y", jy)):
        print(f"  {nm:<6} p30={q(xs,0.3):+.3f}  p50={q(xs,0.5):+.3f}  p70={q(xs,0.7):+.3f}")

    # 前瞻收益/波动
    fwd10 = V.fwd_logret(closes, 10)
    fwd20 = V.fwd_logret(closes, 20)
    fwd_vol20 = V.fwd_vol(logrets_300, 20)

    def state_stats(mask, label):
        idx = [k for k in range(n) if mask[k]]
        if len(idx) < 10:
            return f"  {label:<14} 样本{len(idx)}太少"
        r10 = sum(fwd10[rows[k][0]] for k in idx if rows[k][0] < len(fwd10) and fwd10[rows[k][0]] == fwd10[rows[k][0]])
        r20 = sum(fwd20[rows[k][0]] for k in idx if rows[k][0] < len(fwd20) and fwd20[rows[k][0]] == fwd20[rows[k][0]])
        v20 = sum(fwd_vol20[rows[k][0]] for k in idx if rows[k][0] < len(fwd_vol20) and fwd_vol20[rows[k][0]] == fwd_vol20[rows[k][0]])
        n10 = len([k for k in idx if rows[k][0] < len(fwd10) and fwd10[rows[k][0]] == fwd10[rows[k][0]]])
        n20 = len([k for k in idx if rows[k][0] < len(fwd20) and fwd20[rows[k][0]] == fwd20[rows[k][0]]])
        nv = len([k for k in idx if rows[k][0] < len(fwd_vol20) and fwd_vol20[rows[k][0]] == fwd_vol20[rows[k][0]]])
        return (f"  {label:<14} 频率{len(idx)/n:5.1%}  "
                f"前瞻10日收益 {r10/n10:+.4f}  前瞻20日收益 {r20/n20:+.4f}  "
                f"前瞻20日波动 {v20/nv:.3f}")

    # 单层高低两档（p70/p30）
    print("\n—— 单层高低两档前瞻 ——")
    print(state_stats([gg[k] >= q(gg, 0.7) for k in range(n)], "g 高位"))
    print(state_stats([gg[k] <= q(gg, 0.3) for k in range(n)], "g 低位"))
    print(state_stats([rv[k] >= q(rv, 0.7) for k in range(n)], "RV 高位"))
    print(state_stats([rv[k] <= q(rv, 0.3) for k in range(n)], "RV 低位"))
    print(state_stats([jy[k] >= q(jy, 0.7) for k in range(n)], "J_Y 高位"))
    print(state_stats([jy[k] <= q(jy, 0.3) for k in range(n)], "J_Y 低位"))

    # 二维组合（g × RV），看 2×2 前瞻
    print("\n—— g × RV 二维 2×2 前瞻 ——")
    g70, g30 = q(gg, 0.7), q(gg, 0.3)
    r70, r30 = q(rv, 0.7), q(rv, 0.3)
    gh = [gg[k] >= g70 for k in range(n)]
    gl = [gg[k] <= g30 for k in range(n)]
    rh = [rv[k] >= r70 for k in range(n)]
    rl = [rv[k] <= r30 for k in range(n)]
    print(state_stats([gh[k] and rh[k] for k in range(n)], "g高+RV高"))
    print(state_stats([gh[k] and rl[k] for k in range(n)], "g高+RV低"))
    print(state_stats([gl[k] and rh[k] for k in range(n)], "g低+RV高"))
    print(state_stats([gl[k] and rl[k] for k in range(n)], "g低+RV低"))


if __name__ == "__main__":
    main()
