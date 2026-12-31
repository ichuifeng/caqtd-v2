"""谱隙 g=λ₁/λ₂  vs  S_E 谱熵 · 彻底裁决（caqtd-v2 自持数据）。

核心问题：两者相关 −0.921，本质都是「市场集中度」的度量，但：
  * S_E = −Σ p log p   全局度量，对整体分散度敏感
  * 谱隙 g = λ₁/λ₂     局部度量，对「是否有单一主导因子」最敏感

裁决维度：
  1. 分时段 IC（前半 2018-2022 vs 后半 2023-2026）谁更稳定
  2. 单调性（五分位是否单调）
  3. 极端值表现（Q5 与 Q1 的收益差，谁更强）
  4. 正交分解：谁的残差还有增量（谁包含对方没有的信息）
  5. 差异信号 g 高但 S_E 中等的「单因子主导但整体不极端」是否也有信息
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V  # noqa: E402


def build_gap(p):
    rets = p.returns()
    idx = [p.codes.index(c) for c in V.UNIVERSE]
    T = len(p.dates)
    ii, gg = [], []
    for i in range(60, T, 5):
        rows = [[r[k] for k in idx] for r in rets[i - 60:i]]
        ev, _, _, _ = V.spectrum(rows)
        l1 = ev[0] if len(ev) >= 1 else 0.0
        l2 = ev[1] if len(ev) >= 2 else 1e-9
        ii.append(i)
        gg.append(l1 / l2 if l2 > 0 else float("nan"))
    return ii, gg


def ic_by_period(p, ii, vals, fwd, n, split_year):
    pairs = [(i, s, fwd[i]) for i, s in zip(ii, vals)
             if i < len(fwd) and fwd[i] == fwd[i] and s == s]
    years = [p.dates[i].year for i, s, f in pairs]
    res = {}
    for label, pred in (("前半", lambda y: y <= split_year),
                        ("后半", lambda y: y > split_year)):
        sub = [(s, f) for (i, s, f), y in zip(pairs, years) if pred(y)]
        if len(sub) < 20:
            res[label] = None
            continue
        xs = [s for s, _ in sub]
        ys = [f for _, f in sub]
        res[label] = (V.spearman(xs, ys), len(xs))
    return res


def monotonic_score(ii, sig_vals, fwd, n):
    pairs = [(i, s, fwd[i]) for i, s in zip(ii, sig_vals)
             if i < len(fwd) and fwd[i] == fwd[i] and s == s]
    # 不重叠子样本
    sub, last = [], -10 ** 9
    for i, s, f in pairs:
        if i >= last + n:
            sub.append((s, f))
            last = i
    order = sorted(sub, key=lambda t: t[0])
    m = len(order)
    bins = [[] for _ in range(5)]
    for k, (s, f) in enumerate(order):
        bins[min(4, k * 5 // m)].append(f)
    qmeans = [sum(b) / len(b) if b else 0.0 for b in bins]
    # 单调性：Q5-Q1 为正，且相邻分位递增多于递减
    up = sum(1 for k in range(4) if qmeans[k + 1] > qmeans[k])
    return qmeans, up


def main():
    p = V.load_indices()
    ib = p.codes.index(V.BULK)
    closes = [r[ib] for r in p.closes]
    logrets_300 = [0.0] + [math.log(closes[t] / closes[t - 1])
                           for t in range(1, len(closes))]

    se_i, se_v = V.baseline_SE(p)
    gap_i, gap_v = build_gap(p)

    print("=" * 84)
    print("谱隙 g=λ₁/λ₂  vs  S_E 谱熵 · 彻底裁决")
    print("=" * 84)

    # 相关
    pairs = [(s, g) for s, g in zip(se_v, gap_v) if s == s and g == g]
    print(f"\n两信号 Spearman 相关: {V.spearman([a for a,_ in pairs],[b for _,b in pairs]):+.3f}"
          f"  (n={len(pairs)})")

    for h in (5, 10, 20):
        fwd = V.fwd_logret(closes, h)
        print(f"\n—— 目标：未来 N={h} 收益 ——")
        for nm, ii, vv in (("S_E 谱熵", se_i, se_v), ("谱隙 g", gap_i, gap_v)):
            r = V.evaluate(ii, vv, fwd, h)
            per = ic_by_period(p, ii, vv, fwd, h, 2022)
            q, up = monotonic_score(ii, vv, fwd, h)
            p1 = per["前半"] and f"{per['前半'][0]:+.3f}(n={per['前半'][1]})" or "—"
            p2 = per["后半"] and f"{per['后半'][0]:+.3f}(n={per['后半'][1]})" or "—"
            print(f"  {nm:<10} IC {r['ic']:+.3f}/p{r['p']:.3f}  前半 {p1}  后半 {p2}  "
                  f"单调{up}/4  ΔQ {r['spread']:+.4f}")

    # 正交分解（OLS 残差：gap 中与 S_E 线性无关的部分，反之亦然）
    print("\n—— 正交分解（OLS 残差，谁包含对方没有的增量？） ——")
    common = [(i, s, g) for i, s, g in zip(se_i, se_v, gap_v) if s == s and g == g]
    ii = [i for i, _, _ in common]
    xs = [s for _, s, _ in common]
    ys = [g for _, _, g in common]
    n = len(xs)

    def ols_resid(y, x):
        mx = sum(x) / n
        my = sum(y) / n
        b = sum((x[k] - mx) * (y[k] - my) for k in range(n)) / \
            (sum((x[k] - mx) ** 2 for k in range(n)) or 1e-12)
        a = my - b * mx
        return [y[k] - (a + b * x[k]) for k in range(n)]

    resid_gap = ols_resid(ys, xs)   # gap 去 S_E
    resid_se = ols_resid(xs, ys)    # S_E 去 gap
    for h in (5, 10, 20):
        fwd = V.fwd_logret(closes, h)
        r1 = V.evaluate(ii, resid_gap, fwd, h)
        r2 = V.evaluate(ii, resid_se, fwd, h)
        print(f"  N={h}: 谱隙去S_E残差 IC {r1['ic']:+.3f}/p{r1['p']:.3f}"
              f"   |   S_E去谱隙残差 IC {r2['ic']:+.3f}/p{r2['p']:.3f}")


if __name__ == "__main__":
    main()
