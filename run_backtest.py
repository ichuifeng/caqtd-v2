"""六状态择时回测（caqtd-v2 自持数据）。

把六状态判读串成一条净值曲线，与「沪深300 满仓持有」基准对比。
防前视：状态 s(t) 用截至 t 的数据算出，收益取 t 之后 5 日（信号 5 日一步）。

策略变体（仓位 w: state → [0,1]）：
  A 纯避险    w(3)=0，其余 1
  B 分级      w(1)=1, w(2)=0.5, w(3)=0, w(4)=0.5, w(5)=0.5, w(6)=1
  C 全映射    w(1)=1, w(2)=0.5, w(3)=0, w(4)=0.3, w(5)=0.3, w(6)=0.7

交易成本：单边 0.1%（每次换仓收一次）。
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V
import optimal as O

STEP = 5
COST = 0.001  # 单边 0.1%

VARIANTS = {
    "A纯避险": {1: 1.0, 2: 1.0, 3: 0.0, 4: 1.0, 5: 1.0, 6: 1.0},
    "B分级":   {1: 1.0, 2: 0.5, 3: 0.0, 4: 0.5, 5: 0.5, 6: 1.0},
    "C全映射": {1: 1.0, 2: 0.5, 3: 0.0, 4: 0.3, 5: 0.3, 6: 0.7},
}


def backtest(states, p, wmap, name):
    ib = p.codes.index(V.BULK)
    closes = [r[ib] for r in p.closes]
    T = len(closes)

    nav, bench = 1.0, 1.0
    nav_curve, bench_curve = [1.0], [1.0]
    prev_w = None
    trades = 0
    for (i, s) in states:
        if i + STEP >= T:
            break
        r_step = math.log(closes[i + STEP] / closes[i])  # 5 日对数收益
        w = wmap.get(s, 1.0)
        # 交易成本：仓位变化
        if prev_w is not None and abs(w - prev_w) > 1e-9:
            nav *= (1 - COST * abs(w - prev_w))
            trades += 1
        nav *= (1 + w * r_step)
        bench *= (1 + r_step)
        prev_w = w
        nav_curve.append(nav)
        bench_curve.append(bench)

    n = len(nav_curve)
    years = n * STEP / 252

    def ann(total):
        return total ** (1 / years) - 1 if years > 0 and total > 0 else float("nan")

    def sharpe(curve):
        rets = [math.log(curve[t] / curve[t - 1]) for t in range(1, len(curve))]
        if not rets:
            return float("nan")
        m = sum(rets) / len(rets)
        var = sum((x - m) ** 2 for x in rets) / len(rets)
        sd = math.sqrt(var)
        return (m / sd * math.sqrt(252 / STEP)) if sd > 0 else float("nan")

    def maxdd(curve):
        peak, dd = curve[0], 0.0
        for v in curve:
            peak = max(peak, v)
            dd = max(dd, 1 - v / peak)
        return dd

    return {
        "name": name,
        "years": years,
        "total": nav - 1,
        "ann": ann(nav),
        "sharpe": sharpe(nav_curve),
        "maxdd": maxdd(nav_curve),
        "trades": trades,
        "bench_total": bench - 1,
        "bench_ann": ann(bench),
        "bench_sharpe": sharpe(bench_curve),
        "bench_maxdd": maxdd(bench_curve),
    }


def main():
    p = V.load_indices()
    states = O.build_states(p)
    print(f"信号样本 {len(states)} 点，区间 {p.dates[states[0][0]]} ~ {p.dates[states[-1][0]]}")
    print(f"基准 = 沪深300 满仓持有，交易成本单边 {COST:.1%}，5 日一步\n")

    print(f"{'策略':<10}{'总收益':>10}{'年化':>10}{'夏普':>8}{'最大回撤':>10}{'换仓':>6}  {'基准总收益':>10}{'基准夏普':>10}")
    print("-" * 88)
    for name, wmap in VARIANTS.items():
        r = backtest(states, p, wmap, name)
        print(f"{r['name']:<10}{r['total']:>+9.1%}{r['ann']:>+9.1%}{r['sharpe']:>8.2f}"
              f"{r['maxdd']:>9.1%}{r['trades']:>6}  {r['bench_total']:>+9.1%}{r['bench_sharpe']:>10.2f}")


if __name__ == "__main__":
    main()
