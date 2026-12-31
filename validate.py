"""CAQTD-optimal · 严格验证 harness（不重叠子样本 + Spearman IC + 1000 置换 p + 五分位 ΔQ）

目标：沪深300 未来 N 日对数收益 / 已实现波动，N ∈ {5,10,20}。
基准信号：v1.1 谱熵 S_E（13 互斥行业指数、60 日窗口、每 5 日一步）。

用法：
    from validate import load_indices, spectrum, evaluate, report
    p = load_indices()
    idx, vals = build_my_signal(p)      # 自己实现
    report("我的信号", idx, vals, p)     # 打印 vs S_E 基线对比

方法学要点（防前视 + 处理重叠）：
  * 信号(t) 只用截至 t 的数据；目标 = t 之后 N 日对数收益/波动
  * 主检验用不重叠子样本（每隔 N 个交易日取一个）
  * 显著性用置换检验（打乱信号秩 1000 次，双尾）
  * 经济含义用五分位（Q5−Q1 前瞻收益差）
"""
from __future__ import annotations

import csv
import datetime as dt
import math
import random
import sys
import os

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib as linalg

# --------------------------------------------------------------------------
# 常数
# --------------------------------------------------------------------------
UNIVERSE = ["中证能源", "全指材料", "全指可选", "中证消费", "中证医药", "中证金融",
            "中证信息", "中证军工", "基建工程", "中证环保", "中证传媒", "中证银行", "证券公司"]
BULK = "沪深300"
EDGES = ["科创50", "中证军工", "中证环保"]
HORIZONS = [5, 10, 20]
SE_STEP = 5
N_PERM = 1000
SEED = 42
N_QUANT = 5
INDICES_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "indices.csv")


# --------------------------------------------------------------------------
# 数据加载
# --------------------------------------------------------------------------
class PriceData:
    def __init__(self, dates, codes, closes):
        self.dates = dates
        self.codes = codes
        self.closes = closes  # T x N

    def returns(self):
        T, N = len(self.closes), len(self.codes)
        out = []
        for t in range(1, T):
            row = []
            for i in range(N):
                p0 = self.closes[t - 1][i]
                p1 = self.closes[t][i]
                row.append(0.0 if p0 <= 0 or p1 <= 0 else (p1 / p0 - 1.0))
            out.append(row)
        return out


def load_indices(path=None):
    path = path or INDICES_CSV
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    header = rows[0]
    codes = [h.strip() for h in header[1:]]
    dates, closes = [], []
    for r in rows[1:]:
        if not r or not r[0].strip():
            continue
        dates.append(dt.datetime.strptime(r[0].strip(), "%Y-%m-%d").date())
        vals = []
        for i, c in enumerate(codes):
            cell = r[i + 1] if i + 1 < len(r) else ""
            try:
                vals.append(float(cell) if cell.strip() else float("nan"))
            except ValueError:
                vals.append(float("nan"))
        closes.append(vals)
    # 前向填充 NaN，仍 NaN 的用 0（返回会被判 0）
    for t in range(1, len(closes)):
        for i in range(len(codes)):
            if closes[t][i] != closes[t][i]:
                closes[t][i] = closes[t - 1][i]
    for i in range(len(codes)):
        if closes[0][i] != closes[0][i]:
            closes[0][i] = 0.0
    return PriceData(dates, codes, closes)


# --------------------------------------------------------------------------
# 谱工具（Gram 技巧，无需构造 N×N 矩阵）
# --------------------------------------------------------------------------
def _standardise(rows_t_x_n):
    t_len = len(rows_t_x_n)
    n = len(rows_t_x_n[0])
    z = [row[:] for row in rows_t_x_n]
    for i in range(n):
        s = [z[t][i] for t in range(t_len)]
        m = linalg.mean(s)
        sd = linalg.stdev(s) or 1e-12
        for t in range(t_len):
            z[t][i] = (z[t][i] - m) / sd
    return z, t_len, n


def spectrum(rows_t_x_n):
    """返回 (evals_desc, entropy, top_share, rank)。evals 为非零特征值降序。

    用 numpy.linalg.eigh 对 Gram 矩阵 (T×T) 求谱，等价于 N×N 相关矩阵的非零谱，
    但避免 O(N²T) 的显式矩阵构造；BLAS 加速比纯 Python Jacobi 快数百倍。
    """
    z, t_len, n = _standardise(rows_t_x_n)
    Z = np.array(z, dtype=float)          # T x N
    G = (Z @ Z.T) / t_len                 # T x T Gram
    evals = np.linalg.eigvalsh(G)         # 升序
    evals = evals[::-1]                   # 降序
    nz = evals[evals > 1e-10]
    if nz.size == 0:
        return [0.0], 0.0, 0.0, 0
    total = float(nz.sum())
    ps = nz / total
    ent = float(-(ps * np.log(ps)).sum())
    top_share = float(ps[0])
    return nz.tolist(), ent, top_share, int(nz.size)


def mp_edge(N, T):
    """Marchenko-Pastur 上界 λ₊ = (1 + sqrt(N/T))²。"""
    return (1.0 + math.sqrt(N / T)) ** 2


# --------------------------------------------------------------------------
# 统计工具（置换检验）
# --------------------------------------------------------------------------
def rankdata(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2.0
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def pearson(x, y):
    n = len(x)
    mx = sum(x) / n
    my = sum(y) / n
    sxx = sum((v - mx) ** 2 for v in x)
    syy = sum((v - my) ** 2 for v in y)
    if sxx == 0 or syy == 0:
        return 0.0
    return sum((x[i] - mx) * (y[i] - my) for i in range(n)) / math.sqrt(sxx * syy)


def spearman(x, y):
    return pearson(rankdata(x), rankdata(y))


def perm_p(rx, ry, n_perm=N_PERM, seed=SEED):
    rng = random.Random(seed)
    obs = abs(pearson(rx, ry))
    if obs != obs:
        return float("nan")
    r = rx[:]
    cnt = 0
    for _ in range(n_perm):
        rng.shuffle(r)
        if abs(pearson(r, ry)) >= obs:
            cnt += 1
    return (cnt + 1) / (n_perm + 1)


# --------------------------------------------------------------------------
# 目标序列
# --------------------------------------------------------------------------
def fwd_logret(prices, n):
    out = [float("nan")] * len(prices)
    for i in range(len(prices) - n):
        out[i] = math.log(prices[i + n] / prices[i])
    return out


def fwd_vol(logrets, n):
    out = [float("nan")] * len(logrets)
    for i in range(len(logrets) - n):
        seg = logrets[i + 1:i + 1 + n]
        m = linalg.mean(seg)
        var = sum((x - m) ** 2 for x in seg) / (n - 1)
        out[i] = math.sqrt(var * 252)
    return out


# --------------------------------------------------------------------------
# 检验核心
# --------------------------------------------------------------------------
def evaluate(indices, sig_vals, fwd, n):
    """单信号×单目标×单期限：IC + 置换p + 五分位。"""
    pairs = [(i, s, fwd[i]) for i, s in zip(indices, sig_vals)
             if i < len(fwd) and fwd[i] == fwd[i]]
    if len(pairs) < 60:
        return None
    sub, last = [], -10 ** 9
    for i, s, f in pairs:
        if i >= last + n:
            sub.append((s, f))
            last = i
    xs = [s for s, _ in sub]
    ys = [f for _, f in sub]
    rx, ry = rankdata(xs), rankdata(ys)
    ic = pearson(rx, ry)
    p = perm_p(rx, ry)
    ic_all = spearman([s for _, s, _ in pairs], [f for _, _, f in pairs])
    order = sorted(pairs, key=lambda t: t[1])
    m = len(order)
    bins = [[] for _ in range(N_QUANT)]
    for k, (_, s, f) in enumerate(order):
        bins[min(N_QUANT - 1, k * N_QUANT // m)].append(f)
    qmeans = [linalg.mean(b) for b in bins]
    spread = qmeans[-1] - qmeans[0]
    return {"n": len(sub), "ic": ic, "p": p, "ic_all": ic_all,
            "spread": spread, "qmeans": qmeans}


def baseline_SE(p, universe=None):
    """v1.1 谱熵 S_E 基线：13 行业指数、60 日窗口、每 5 日一步。"""
    universe = universe or UNIVERSE
    rets = p.returns()
    idx = [p.codes.index(c) for c in universe]
    T = len(p.dates)
    se_i, se_v = [], []
    for i in range(60, T, SE_STEP):
        rows = [[r[k] for k in idx] for r in rets[i - 60:i]]
        _, ent, _, _ = spectrum(rows)
        se_i.append(i)
        se_v.append(ent)
    return se_i, se_v


def report(name, idx, vals, p):
    """打印某信号 vs S_E 基线的收益/波动 IC 对比表。"""
    ib = p.codes.index(BULK)
    prices_300 = [r[ib] for r in p.closes]
    logrets_300 = [0.0] + [math.log(prices_300[t] / prices_300[t - 1])
                           for t in range(1, len(prices_300))]
    base_i, base_v = baseline_SE(p)

    print("=" * 96)
    print(f"信号：{name}  （vs 基线 S_E）")
    print(f"体态：沪深300　样本 2018-09 起　不重叠子样本 + 1000 次置换（双尾）")
    print("=" * 96)
    for tgt_name, tgt_builder in (("收益", lambda n: fwd_logret(prices_300, n)),
                                  ("波动", lambda n: fwd_vol(logrets_300, n))):
        print(f"\n  —— 目标：未来 {tgt_name} ——  (IC / p / ΔQ)")
        print(f"  {'信号':<16}" + "".join(f"    N={h:>2}" for h in HORIZONS))
        for nm, si, sv in (("S_E 基线", base_i, base_v), (name, idx, vals)):
            cells = []
            for h in HORIZONS:
                fwd = tgt_builder(h)
                r = evaluate(si, sv, fwd, h)
                if r is None:
                    cells.append("     —      ")
                else:
                    cells.append(f"  {r['ic']:+.3f}/{r['p']:.3f}/{r['spread']:+.4f}")
            print(f"  {nm:<16}" + "".join(cells))


if __name__ == "__main__":
    p = load_indices()
    print(f"indices: {len(p.codes)} 列, {len(p.dates)} 天 ({p.dates[0]} ~ {p.dates[-1]})")
    report("S_E 基线自检", *baseline_SE(p), p)
