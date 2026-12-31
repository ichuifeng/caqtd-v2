"""CAQTD-v2 · 日报入口（daily）。

输出六状态判读（核心）+ 三层读数（滚动分位）+ 季频背景（并列展示），
仅打印不落盘（落盘由 weekly.py 负责）。

用法：python3 run_full.py
"""
from __future__ import annotations

import report as R


def build_report():
    return R.build("daily")


def main():
    print(build_report())


if __name__ == "__main__":
    main()
