"""边缘态尾部信号（科创50超额→暴跌）分时段稳健性检验。

上轮发现：科创50 60日超额收益为负(跑输沪深300)时，未来20日暴跌(<-8%)率
6.9% vs 高超额时 0.9%。本脚本检验这个分化是否稳健：
  1. 暴跌事件的时间分布（是否只是几次事件驱动）
  2. 分时段（前半 vs 后半）命中率是否一致
  3. 用不同暴跌阈值(5%/8%/10%)看信号是否单调
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V  # noqa: E402


def main():
    p = V.load_indices()
    ib = p.codes.index(V.BULK)
    ie = p.codes.index("科创50")
    closes = [r[ib] for r in p.closes]
    rets = p.returns()
    bulk = [r[ib] for r in rets]
    edge = [r[ie] for r in rets]
    T = len(p.dates)

    # 科创50 60日超额收益序列
    ex_i, ex_v = [], []
    for i in range(60, T, 5):
        seg = range(i - 60, i)
        ex_i.append(i)
        ex_v.append(sum(edge[t] - bulk[t] for t in seg))

    print("=" * 80)
    print("科创50 60日超额 → 未来20日暴跌 稳健性检验")
    print("=" * 80)

    for thresh in (0.05, 0.08, 0.10):
        print(f"\n—— 暴跌阈值 {thresh:.0%} ——")
        ev = [None] * len(closes)
        for i in range(len(closes) - 20):
            r = math.log(closes[i + 20] / closes[i])
            ev[i] = 1 if r < -thresh else 0
        # 全样本命中率（低超额 30% vs 高超额 30%）
        pairs = [(i, v, ev[i]) for i, v in zip(ex_i, ex_v) if i < len(ev) and ev[i] is not None]
        order = sorted(pairs, key=lambda t: t[1])
        m = len(order)
        lo = order[:int(m * 0.3)]
        hi = order[int(m * 0.7):]
        n_crash = sum(1 for _, _, e in pairs if e == 1)
        print(f"  暴跌事件总数: {n_crash} / {len(pairs)} 点")
        print(f"  低超额30%: 暴跌率 {sum(e for _,_,e in lo)/len(lo):.1%}"
              f"   |  高超额30%: {sum(e for _,_,e in hi)/len(hi):.1%}")
        # 分时段
        for label, lo_y, hi_y in (("前半", 2018, 2022), ("后半", 2023, 2026)):
            sub = [(v, e) for i, v, e in pairs if lo_y <= p.dates[i].year <= hi_y]
            if len(sub) < 20:
                print(f"  {label}: 样本{len(sub)}太少")
                continue
            o = sorted(sub, key=lambda t: t[0])
            mm = len(o)
            slo = o[:int(mm * 0.3)]
            shi = o[int(mm * 0.7):]
            print(f"  {label}: 低超额暴跌率 {sum(e for _,e in slo)/len(slo):.1%}"
                  f" | 高超额 {sum(e for _,e in shi)/len(shi):.1%}  (n={mm})")

    # 暴跌事件时间分布（8%阈值）
    print("\n—— 未来20日暴跌(-8%)事件时间分布 ——")
    ev = [None] * len(closes)
    for i in range(len(closes) - 20):
        r = math.log(closes[i + 20] / closes[i])
        ev[i] = 1 if r < -0.08 else 0
    crash_dates = [p.dates[i] for i in range(len(ev)) if ev[i] == 1]
    # 合并相邻(20日内)事件
    merged = []
    for d in crash_dates:
        if not merged or (d - merged[-1]).days > 30:
            merged.append(d)
    for d in merged:
        print(f"  {d}")


if __name__ == "__main__":
    main()
