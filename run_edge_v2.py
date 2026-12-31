"""第二层边缘态 · 重新评估（caqtd-v2 自持数据）。

背景：之前结论是 β_ano（科创50相对沪深300的滚动β偏离基线）无预测力，
被 RV 替换。但之前的测法只覆盖「连续值 → 未来N日收益/波动均值」，
可能遗漏边缘态的价值所在——「极端穿越 → 尾部事件」的事件性价值。

A股常识：科创50是市场风险偏好的放大器（高β、高波动、机构+游资聚集），
其相对沪深300的β偏离，理论上应该是「风险偏好切换」而非「收益均值」的信号。

本次全面重新评估，覆盖：
  目标维度：收益均值 / 波动均值 / 尾部事件(未来20日暴跌>8% / 暴涨>8%)
  信号维度：β_ano(750基线) / β_pct(滚动250分位) / 科创50超额收益 /
           科创50-沪深300波动比 / 科创50自身已实现波动 / β变化率
  方法：连续IC + 极端穿越命中率（事件研究）
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V  # noqa: E402


def build_beta_series(p, window=90, base=750):
    """科创50 相对沪深300 的滚动β，β_ano = (β_cur − β_base)/SE。"""
    rets = p.returns()
    ib = p.codes.index(V.BULK)
    ie = p.codes.index("科创50")
    bulk = [r[ib] for r in rets]
    edge = [r[ie] for r in rets]
    T = len(p.dates)
    out = []
    for i in range(base + window, T, 5):
        cur = list(range(i - window, i))
        bse = list(range(i - base, i))
        def beta(seg):
            mb = sum(bulk[t] for t in seg) / len(seg)
            me = sum(edge[t] for t in seg) / len(seg)
            cov = sum((bulk[t] - mb) * (edge[t] - me) for t in seg)
            var = sum((bulk[t] - mb) ** 2 for t in seg)
            return cov / var if var > 0 else 0.0
        bc = beta(cur)
        bb = beta(bse)
        # 斜率差标准误（v1.1 口径）
        def se(seg):
            n = len(seg)
            mb = sum(bulk[t] for t in seg) / n
            me = sum(edge[t] for t in seg) / n
            cov = sum((bulk[t] - mb) * (edge[t] - me) for t in seg)
            var = sum((bulk[t] - mb) ** 2 for t in seg)
            res = [edge[t] - (me + (cov / var if var > 0 else 0) * (bulk[t] - mb)) for t in seg]
            rv = sum(x * x for x in res) / (n - 2)
            return math.sqrt(rv / var) if var > 0 else 1.0
        se_diff = math.hypot(se(cur), se(bse))
        out.append((i, (bc - bb) / se_diff if se_diff > 0 else 0.0))
    return out


def build_edge_signals(p):
    """多边缘态信号。返回 {name: [(i, val), ...]}。"""
    rets = p.returns()
    ib = p.codes.index(V.BULK)
    ie = p.codes.index("科创50")
    bulk = [r[ib] for r in rets]
    edge = [r[ie] for r in rets]
    T = len(p.dates)

    beta_ano = build_beta_series(p)
    sig = {
        "β_ano(750基线)": beta_ano,
        "β变化率dβ": [],
        "科创50超额(60日)": [],
        "波动比(科创50/300)": [],
        "科创50自身RV": [],
    }
    for i in range(60, T, 5):
        seg = range(i - 60, i)
        # 科创50 超额收益（60日累计）
        ex = sum(edge[t] - bulk[t] for t in seg)
        sig["科创50超额(60日)"].append((i, ex))
        # 波动比
        mb = sum(bulk[t] for t in seg) / 60
        me = sum(edge[t] for t in seg) / 60
        vb = math.sqrt(sum((bulk[t] - mb) ** 2 for t in seg) / 59)
        ve = math.sqrt(sum((edge[t] - me) ** 2 for t in seg) / 59)
        sig["波动比(科创50/300)"].append((i, ve / vb if vb > 0 else 0.0))
        # 科创50 自身 RV
        sig["科创50自身RV"].append((i, ve * math.sqrt(252)))
    # β 变化率
    ba = beta_ano
    for k in range(5, len(ba)):
        i, v = ba[k]
        _, vp = ba[k - 5]
        sig["β变化率dβ"].append((i, v - vp))
    return sig


def tail_events(closes, n, thresh):
    """未来 n 日：暴涨>+thresh 记为 +1，暴跌<−thresh 记为 −1，否则 0。"""
    out = [None] * len(closes)
    for i in range(len(closes) - n):
        r = math.log(closes[i + n] / closes[i])
        out[i] = 1 if r > thresh else (-1 if r < -thresh else 0)
    return out


def main():
    p = V.load_indices()
    ib = p.codes.index(V.BULK)
    closes = [r[ib] for r in p.closes]
    logrets_300 = [0.0] + [math.log(closes[t] / closes[t - 1])
                           for t in range(1, len(closes))]

    sig = build_edge_signals(p)
    print("=" * 88)
    print("第二层边缘态 · 重新评估（连续 IC + 尾部事件命中率）")
    print("=" * 88)

    for name, seq in sig.items():
        ii = [i for i, _ in seq]
        vv = [v for _, v in seq]
        print(f"\n===== {name}  (n={len(seq)}) =====")
        # 收益/波动均值 IC
        for h in (10, 20):
            fwd = V.fwd_logret(closes, h)
            r = V.evaluate(ii, vv, fwd, h)
            print(f"  收益 N={h}: IC {r['ic']:+.3f}/p{r['p']:.3f}  ΔQ {r['spread']:+.4f}")
        fwd_vol = V.fwd_vol(logrets_300, 20)
        r = V.evaluate(ii, vv, fwd_vol, 20)
        print(f"  波动 N=20: IC {r['ic']:+.3f}/p{r['p']:.3f}")

        # 尾部事件命中率（未来20日 ±8%）
        ev = tail_events(closes, 20, 0.08)
        pairs = [(i, v, ev[i]) for i, v in seq if i < len(ev) and ev[i] is not None]
        crash = [(v, e == -1) for _, v, e in pairs]
        rally = [(v, e == 1) for _, v, e in pairs]
        if len(crash) >= 30:
            def hitrate(vals_flag):
                order = sorted(vals_flag, key=lambda t: t[0])
                m = len(order)
                hi = [f for _, f in order[int(m * 0.7):]]
                lo = [f for _, f in order[:int(m * 0.3)]]
                return sum(hi) / len(hi), sum(lo) / len(lo)
            hc, lc = hitrate(crash)
            hr, lr = hitrate(rally)
            print(f"  尾部(未来20日±8%): 暴跌率 高{name}30%={hc:.1%} vs 低30%={lc:.1%}"
                  f"  |  暴涨率 高30%={hr:.1%} vs 低30%={lr:.1%}")


if __name__ == "__main__":
    main()
