"""六状态可视化仪表盘（caqtd-v2 自持数据，纯 Python 生成 HTML）。

产出 dashboard.html：当前状态 + 三层读数 + 状态历史着色带 + 三层指标曲线。
零外部依赖（内联 CSS + SVG polyline）。
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V
import optimal as O

STATE_COLORS = {
    1: "#2e7d32",  # 主线趋势 绿
    2: "#f9a825",  # 主线过热 橙
    3: "#c62828",  # 系统性风险 红
    4: "#546e7a",  # 缩量低迷 灰蓝
    5: "#6a1b9a",  # 资金撤离 紫
    6: "#90a4ae",  # 常态震荡 浅灰
}


def _svg_line(points, w, h, color, ymin, ymax):
    if not points:
        return ""
    xs = [i / (len(points) - 1) * w for i in range(len(points))]
    ys = [h - (v - ymin) / (ymax - ymin) * h if ymax > ymin else h / 2 for v in points]
    d = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    return f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="1.2"/>'


def main():
    p = V.load_indices()
    rows = O.build_rows(p)
    cur = O.six_state(p)

    dates = [p.dates[r["i"]].isoformat() for r in rows]

    # 三层曲线（取最近 250 点）
    n = len(rows)
    tail = rows[-250:]
    W, H = 900, 130

    # 每层 y 范围
    gmin, gmax = min(r["g"] for r in tail), max(r["g"] for r in tail)
    rmin, rmax = min(r["rv"] for r in tail), max(r["rv"] for r in tail)
    jmin, jmax = min(r["jy"] for r in tail), max(r["jy"] for r in tail)

    def panel(title, vals, vmin, vmax, color, fmt):
        svg = _svg_line(vals, W, H, color, vmin, vmax)
        return (f'<div class="panel"><div class="ptitle">{title} '
                f'<span style="color:{color}">{fmt(vals[-1])}</span></div>'
                f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none" '
                f'style="width:100%;height:{H}px;background:#0d1b2a">'
                f'{svg}</svg></div>')

    g_panel = panel("L1 谱隙 λ₁/λ₂", [r["g"] for r in tail], gmin, gmax, "#4cc9f0", lambda v: f"{v:.2f}")
    r_panel = panel("L2 已实现波动 RV", [r["rv"] for r in tail], rmin, rmax, "#f9a825", lambda v: f"{v:.3f}")
    j_panel = panel("L3 资金合力 J_Y", [r["jy"] for r in tail], jmin, jmax, "#ab47bc", lambda v: f"{v:+.3f}")

    # 状态着色带（最近 250 点）
    cells = "".join(
        f'<div style="background:{STATE_COLORS[r["state"]]};flex:1 1 0;height:100%'
        f'" title="{dates[-250:][k]} · {O.STATE_NAMES[r["state"]][0]}"></div>'
        for k, r in enumerate(tail))

    # 当前状态卡
    if cur:
        cc = STATE_COLORS[cur["state"]]
        cur_card = (f'<div class="cur" style="border-color:{cc}">'
                    f'<div class="cname" style="color:{cc}">{cur["name"]}</div>'
                    f'<div class="cdesc">{cur["desc"]}</div>'
                    f'<div class="cread">谱隙 {cur["g"]:.2f}（{cur["g_pct"]:.0%}）· '
                    f'RV {cur["rv"]:.3f}（{cur["rv_pct"]:.0%}）· '
                    f'J_Y {cur["jy"]:+.3f}（{cur["jy_pct"]:.0%}）</div></div>')
    else:
        cur_card = '<div class="cur">数据不足，无法判读</div>'

    # 图例
    legend = "".join(
        f'<span class="lg"><i style="background:{STATE_COLORS[s]}"></i>{O.STATE_NAMES[s][0]}</span>'
        for s in range(1, 7))

    html = f"""<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CAQTD-v2 状态仪表盘</title>
<style>
body{{margin:0;padding:24px;background:#0d1b2a;color:#e0e6ee;
  font-family:system-ui,-apple-system,sans-serif;line-height:1.6}}
.wrap{{max-width:960px;margin:0 auto}}
h1{{font-size:20px;margin:0 0 4px}}
.sub{{color:#8896a8;margin:0 0 20px;font-size:13px}}
.cur{{border:2px solid;border-radius:12px;padding:16px 20px;margin-bottom:20px;background:#10202f}}
.cname{{font-size:18px;font-weight:700;margin-bottom:4px}}
.cdesc{{font-size:13px;color:#b8c4d0;margin-bottom:8px}}
.cread{{font-size:12px;color:#8896a8;font-family:ui-monospace,monospace}}
.panel{{margin-bottom:14px}}
.ptitle{{font-size:12px;color:#8896a8;margin-bottom:4px;font-family:ui-monospace,monospace}}
.band{{display:flex;height:26px;border-radius:6px;overflow:hidden;margin:18px 0 6px}}
.legend{{font-size:12px;color:#8896a8}}
.lg{{margin-right:14px}}
.lg i{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px}}
.foot{{margin-top:20px;font-size:11px;color:#5a6a7a}}
</style></head><body><div class="wrap">
<h1>CAQTD-v2 状态仪表盘</h1>
<p class="sub">锚点 {p.dates[-1]} · 六状态滚动分位（L1/L2≈5年、L3≈1年，防前视）· 近 250 步（约 5 年）</p>
{cur_card}
{g_panel}
{r_panel}
{j_panel}
<div class="ptitle">六状态历史（着色带，悬停看日期与状态）</div>
<div class="band">{cells}</div>
<div class="legend">{legend}</div>
<p class="foot">状态判定阈值 p30/p70；三层均经严格测法验证（见 caqtd-v2/验证报告.md）。本仪表盘为描述与监测工具，非择时建议。</p>
</div></body></html>"""

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"[落盘] {out_path}")
    print(f"样本 {n} 点，区间 {dates[0]} ~ {dates[-1]}")
    if cur:
        print(f"当前状态：{cur['name']}（谱隙 {cur['g']:.2f}@{cur['g_pct']:.0%}，RV {cur['rv']:.3f}@{cur['rv_pct']:.0%}，J_Y {cur['jy']:+.3f}@{cur['jy_pct']:.0%}）")


if __name__ == "__main__":
    main()
