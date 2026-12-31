"""六状态设计 · 正式定义 + 滚动分位验证（caqtd-v2 自持数据）。

设计依据（A股实战 + 已验证 IC 方向）：
  g  谱隙：主线强度，g 高=单因子主导(有主线)→收益偏强，g 低=无主线→收益偏弱
  RV 已实现波动：波动聚集，RV 高→未来波动高，RV 低→未来波动低
  J_Y 资金合力：J_Y 高=同向流入→波动抑制，J_Y 低=同向流出→波动放大

探索发现的关键锚点（对齐样本 334 点）：
  g低+RV高（无主线+高波动）前瞻20日收益 -3.96% —— 最强风险态
  g高 前瞻20日 +1.58% —— 主线明确是收益正信号

六状态（互斥完备，阈值用滚动250日分位 p30/p70，防前视）：

  1 主线趋势期  g>g70 且 RV<RV70   主线明确+波动温和 → 收益最强、波动中低
  2 主线过热期  g>g70 且 RV≥RV70   主线明确+波动高企 → 收益弱正、波动最高
  3 系统性风险期 g<g30 且 RV>RV70   无主线+高波动     → 收益最差、波动高
  4 缩量低迷期  g<g30 且 RV<RV30   无主线+低波动     → 收益弱负、波动最低
  5 资金撤离期  J_Y<J_Y30 且不在1-4 资金同向流出     → 波动偏高
  6 常态震荡期  其余             中间态           → 居中

验证：滚动250日分位(防前视) → 各状态前瞻10/20日收益、20日波动、
状态转移矩阵、相邻状态区分度。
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

    rows = O.build_rows(p)
    n = len(rows)
    NAMES = {s: O.STATE_NAMES[s][0] for s in range(1, 7)}

    fwd10 = V.fwd_logret(closes, 10)
    fwd20 = V.fwd_logret(closes, 20)
    fwd_vol20 = V.fwd_vol(logrets_300, 20)

    print("=" * 88)
    print("六状态设计 · 滚动250日分位验证")
    print("=" * 88)

    # 各状态频率 + 前瞻
    print(f"\n{'状态':<12}{'频率':>8}{'前瞻10日收益':>14}{'前瞻20日收益':>14}{'前瞻20日波动':>14}")
    from collections import Counter
    cnt = Counter(rows[m]["state"] for m in range(n) if rows[m]["state"] is not None)
    for s in range(1, 7):
        idx = [m for m in range(n) if rows[m]["state"] == s]
        if not idx:
            print(f"{NAMES[s]:<12}{0:>8}")
            continue
        r10 = [fwd10[rows[m]["i"]] for m in idx if rows[m]["i"] < len(fwd10) and fwd10[rows[m]["i"]] == fwd10[rows[m]["i"]]]
        r20 = [fwd20[rows[m]["i"]] for m in idx if rows[m]["i"] < len(fwd20) and fwd20[rows[m]["i"]] == fwd20[rows[m]["i"]]]
        v20 = [fwd_vol20[rows[m]["i"]] for m in idx if rows[m]["i"] < len(fwd_vol20) and fwd_vol20[rows[m]["i"]] == fwd_vol20[rows[m]["i"]]]
        print(f"{NAMES[s]:<12}{len(idx)/n:>7.1%}"
              f"{sum(r10)/len(r10) if r10 else 0:>+14.4f}"
              f"{sum(r20)/len(r20) if r20 else 0:>+14.4f}"
              f"{sum(v20)/len(v20) if v20 else 0:>14.3f}")

    # 状态转移矩阵（当前→下期，5日步长）
    print("\n状态转移矩阵（行=当期，列=下期，5日一步）:")
    trans = {s: Counter() for s in range(1, 7)}
    for m in range(n - 1):
        a, b = rows[m]["state"], rows[m + 1]["state"]
        if a is not None and b is not None:
            trans[a][b] += 1
    print(f"{'':>8}" + "".join(f"{NAMES[s][:2]:>8}" for s in range(1, 7)))
    for a in range(1, 7):
        tot = sum(trans[a].values()) or 1
        row = "".join(f"{trans[a][b]/tot:>8.0%}" for b in range(1, 7))
        print(f"{NAMES[a][:4]:>8}{row}")

    # 关键对比：状态3(系统性风险) vs 状态1(主线趋势) 的收益差
    s1 = [fwd20[rows[m]["i"]] for m in range(n) if rows[m]["state"] == 1 and rows[m]["i"] < len(fwd20) and fwd20[rows[m]["i"]] == fwd20[rows[m]["i"]]]
    s3 = [fwd20[rows[m]["i"]] for m in range(n) if rows[m]["state"] == 3 and rows[m]["i"] < len(fwd20) and fwd20[rows[m]["i"]] == fwd20[rows[m]["i"]]]
    if s1 and s3:
        print(f"\n关键对比：主线趋势期 前瞻20日 {sum(s1)/len(s1):+.4f}  vs  "
              f"系统性风险期 {sum(s3)/len(s3):+.4f}  （差 {sum(s1)/len(s1)-sum(s3)/len(s3):+.4f}）")


if __name__ == "__main__":
    main()
