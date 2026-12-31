"""CAQTD-v2 数据更新编排（插件 /caqtd2 update 的后端）。

分两类节奏：
  快（每次跑）：指数日线 tools/update_index.py + 日频资金 tools/update_daily.py
  慢（自动触发）：季频资金 tools/fetch_quarterly.py —— 仅当「今天 >= 最近一个
    已结束季度末 + 40 天」且 jsonl 里还没有该季度时才跑一次（季报有约 1 个月
    披露滞后，提前抓会得到残缺季度，污染状态描述）。

本脚本只做编排与触发判断，不联网抓数据；抓取仍由上述三个独立脚本完成，
三个脚本用 subprocess 独立运行（cwd 固定为本目录），避免 import 副作用。

纯函数约定：本脚本的纯函数（daily_start / _is_qend / latest_quarter / quarterly_due）
可单独导入做干跑测试；其中 latest_quarter(path) 需显式传入 jsonl 路径（不读全局），
路径相对本目录（如 "data/etf_gmbd.jsonl"）。
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from datetime import date, timedelta

DISCLOSURE_LAG_DAYS = 40

HERE = os.path.dirname(os.path.abspath(__file__))

# 日频资金涉及的 4 个数据文件（用于推导增量抓取起点）。
# v2 三臂 = 机构大宗 / 融资净买入 / 龙虎榜，外资成交额为参考；无 arm_margin.csv。
DAILY_FILES = [
    "data/arm_connect.csv",
    "data/arm_margin_net.csv",
    "data/arm_lhb_net.csv",
    "data/arm_block_inst.csv",
]


def run(script: str, *args: str) -> bool:
    """用独立进程跑一个工具脚本（cwd 固定为本目录），输出透传到父进程。"""
    cmd = [sys.executable, script, *args]
    print(f"\n=== {script} {' '.join(args)} ===", flush=True)
    r = subprocess.run(cmd, cwd=HERE)
    return r.returncode == 0


def _latest_date(path: str) -> str | None:
    try:
        latest = None
        with open(os.path.join(HERE, path), encoding="utf-8") as f:
            for row in csv.DictReader(f):
                d = row.get("date")
                if d and (latest is None or d > latest):
                    latest = d
        return latest
    except FileNotFoundError:
        return None


def daily_start() -> str:
    """从日频 CSV 里取最新日期，往前推 10 天作为增量抓取起点（幂等，安全）。"""
    latest = None
    for p in DAILY_FILES:
        d = _latest_date(p)
        if d and (latest is None or d > latest):
            latest = d
    if latest is None:
        return "2020-01-01"
    y, m, dd = map(int, latest.split("-"))
    return (date(y, m, dd) - timedelta(days=10)).isoformat()


def _is_qend(d: str) -> bool:
    """季度末的 mm-dd 才是真正的季报披露日；jsonl 里还混着「上市日占位行」
    （date=上市日、sub/red=None，如 2026-12-16），必须过滤掉，否则会把占位行
    误判成「已抓过最新季度」。"""
    return d[-5:] in ("03-31", "06-30", "09-30", "12-31")


def latest_quarter(path: str) -> str | None:
    """jsonl 里所有基金所有季度中，最大的**季度末** date（过滤上市日占位行）。"""
    best = None
    try:
        with open(os.path.join(HERE, path), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                o = json.loads(line)
                for q in o.get("quarters", []):
                    d = q.get("date")
                    if d and _is_qend(d) and (best is None or d > best):
                        best = d
    except FileNotFoundError:
        pass
    return best


def quarterly_due(today: date | None = None) -> str | None:
    """返回应触发季频抓取的目标季度末（YYYY-MM-DD），无需更新则返回 None。

    规则：最近一个已结束的季度末 qend，若今天 >= qend + 40 天（披露期已过）
    且 jsonl 里还没有 >= qend 的季度，则触发。
    """
    today = today or date.today()
    ends = []
    y = today.year
    for yy, mm, dd in [(y - 1, 12, 31), (y, 3, 31), (y, 6, 30), (y, 9, 30), (y, 12, 31)]:
        d = date(yy, mm, dd)
        if d <= today:
            ends.append(d)
    if not ends:
        return None
    qend = max(ends)
    if today < qend + timedelta(days=DISCLOSURE_LAG_DAYS):
        return None  # 披露期未到
    latest = latest_quarter("data/etf_gmbd.jsonl")
    if latest is not None and latest >= qend.isoformat():
        return None  # 该季度已抓过
    return qend.isoformat()


def main() -> None:
    print("CAQTD-v2 数据更新", flush=True)

    ok1 = run("tools/update_index.py")
    ok2 = run("tools/update_daily.py", daily_start())

    due = quarterly_due()
    if due:
        print(f"\n季频数据触发更新：目标季度末 {due}（可能需 10–30 分钟）", flush=True)
        ok3 = run("tools/fetch_quarterly.py")
    else:
        print("\n季频数据无需更新（披露期未到或已是最新季度）", flush=True)
        ok3 = True

    status = []
    if not ok1:
        status.append("指数日线失败")
    if not ok2:
        status.append("日频资金失败")
    if not ok3:
        status.append("季频资金失败")
    if status:
        print(f"\n⚠️ 更新部分失败：{'；'.join(status)}", flush=True)
    else:
        print("\n✅ 更新完成（指数日线 + 日频资金 + 季频资金）", flush=True)


if __name__ == "__main__":
    main()
