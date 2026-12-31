"""CAQTD-v2 · 周报入口。

输出六状态判读（核心）+ 与上期对比 + 三层读数（滚动分位）+ 季频背景（并列展示），
落盘 runs/weekly/{anchor}.md 与 history.csv。

用法：python3 weekly.py
"""
from __future__ import annotations

import csv
import datetime as dt
import os

import optimal as O
import report as R
import validate as V

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = R.RUNS
HISTORY = R.HISTORY


def main():
    p = V.load_indices()
    s = O.six_state(p)
    d = O.diagnose(p)
    anchor = d["anchor"]

    report = R.build("weekly")

    os.makedirs(RUNS, exist_ok=True)
    out_path = os.path.join(RUNS, f"{anchor}.md")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(report)

    # history.csv 追加（同 anchor 去重：已存在则跳过，避免重复行）
    existing_anchors = set()
    if os.path.exists(HISTORY):
        with open(HISTORY, newline="", encoding="utf-8") as fh:
            rd = csv.reader(fh)
            rows = list(rd)
        for row in rows[1:]:
            if row and row[0]:
                existing_anchors.add(row[0])
    if anchor.isoformat() not in existing_anchors:
        with open(HISTORY, "a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if not os.path.exists(HISTORY) or os.path.getsize(HISTORY) == 0:
                w.writerow(R.HISTORY_HEADER)
            w.writerow([anchor,
                        s["state"] if s else "",
                        s["name"] if s else "",
                        f"{s['g']:.6f}" if s else "",
                        f"{s['g_pct']:.4f}" if s else "",
                        f"{s['rv']:.6f}" if s else "",
                        f"{s['rv_pct']:.4f}" if s else "",
                        f"{s['jy']:.6f}" if s else "",
                        f"{s['jy_pct']:.4f}" if s else ""])

    print(report)
    print(f"\n[落盘] {out_path}")
    print(f"[落盘] {HISTORY}")


if __name__ == "__main__":
    main()
