#!/usr/bin/env python3
"""季频资金背景数据抓取（CAQTD v1.2s · 6 线程并发 · 纯标准库）。

数据源：东方财富公开基金数据接口。
三臂中的两臂在此抓取，杠杆游资臂由日频数据在 quarterly.py 聚合：

    被动 ETF 净申购   data/etf_gmbd.jsonl
    主动公募净申购    data/active_gmbd.jsonl

口径（与 v1.1 的 tools_fetch_quarterly.py 一致）：
    - A/C 份额不去重：份额层面的申赎各自独立，直接加总才是全市场净申购。
    - 每只基金抓 gmbd 季报，只取前 3 列（日期/申购/赎回），None（---）按 0。
    - 每只基金最末几行是上市首日占位行（date=上市日、申购赎回为空），
      净申购为 0 不污染总量，但会以「上市日」混进对应季度——由 quarterly.py
      在聚合时用「季度末 ≤ 截止日」过滤掉进行中的季度。

落盘：每基金一行 JSONL，{"code","name","quarters":[{"date","sub","red"},...]}。

用法：
    python3 tools/fetch_quarterly.py --pool etf      # 只抓被动 ETF
    python3 tools/fetch_quarterly.py --pool active   # 只抓主动公募
    python3 tools/fetch_quarterly.py --pool all      # 全部（默认）
    python3 tools/fetch_quarterly.py --pool etf --limit 20   # 测试
"""
import argparse
import json
import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_FUND = "http://fund.eastmoney.com/js/fundcode_search.js"

# 落盘目录锚定到 caqtd-v2/data/（本脚本在 caqtd-v2/tools/ 下），
# 不受调用方 cwd 影响——从任意目录单独运行也能写对位置。
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
BASE_GMBD = "https://fundf10.eastmoney.com/FundArchivesDatas.aspx"


def get(url, referer, tries=3):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0",
                "Referer": referer,
            })
            return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
        except Exception:
            time.sleep(1.0 * (k + 1))
    return ""


def fetch_fund_list():
    txt = get(BASE_FUND, "https://fund.eastmoney.com/")
    m = re.search(r"\[\[.*\]\]", txt, re.S)
    if not m:
        print("基金列表解析失败"); raise SystemExit(1)
    arr = json.loads(m.group(0).replace("'", '"'))
    return [{"code": x[0], "name": x[2], "type": x[3]} for x in arr]


def universes(funds):
    etf = [f for f in funds
           if f["type"] in ("指数型-股票", "指数型-海外股票")
           and "ETF" in f["name"] and "联接" not in f["name"]]
    active = [f for f in funds
              if f["type"] in ("混合型-偏股", "股票型")]
    return etf, active


def num(s):
    s = s.strip()
    return float(s.replace(",", "")) if s and s != "---" else None


def parse(html):
    m = re.search(r'content:"(.*?)"', html, re.S)
    body = m.group(1) if m else html
    quarters = []
    # 只取前 3 列：日期 / 期间申购 / 期间赎回
    for tr in re.finditer(r"<tr><td[^>]*>(.*?)</td><td[^>]*>(.*?)</td><td[^>]*>(.*?)</td>",
                          body):
        date, sub, red = tr.groups()
        if not re.match(r"\d{4}-\d{2}-\d{2}", date.strip()):
            continue
        quarters.append({"date": date.strip(), "sub": num(sub), "red": num(red)})
    return quarters


def fetch_gmbd(fund):
    url = BASE_GMBD + "?" + urllib.parse.urlencode(
        {"type": "gmbd", "code": fund["code"], "topline": 1000})
    html = get(url, "https://fundf10.eastmoney.com/")
    return {"code": fund["code"], "name": fund["name"],
            "quarters": parse(html)}


def fetch_pool(pool, outfile, workers=6):
    done, empty = 0, 0
    with open(outfile, "w", encoding="utf-8") as f:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(fetch_gmbd, fund): fund for fund in pool}
            for fut in as_completed(futs):
                r = fut.result()
                if not r["quarters"]:
                    empty += 1
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                done += 1
                if done % 500 == 0:
                    print(f"    {done}/{len(pool)}（无数据 {empty}）", flush=True)
    print(f"  完成 {outfile}：{done} 只基金，无数据（新基金仅占位行）{empty} 只")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", choices=["etf", "active", "all"], default="all")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    funds = fetch_fund_list()
    etf, active = universes(funds)
    print(f"全市场基金 {len(funds)} 只；ETF 池 {len(etf)}，主动公募池 {len(active)}")

    jobs = []
    if args.pool in ("etf", "all"):
        jobs.append(("ETF", etf, os.path.join(DATA_DIR, "etf_gmbd.jsonl")))
    if args.pool in ("active", "all"):
        jobs.append(("主动公募", active, os.path.join(DATA_DIR, "active_gmbd.jsonl")))

    for tag, pool, outfile in jobs:
        if args.limit:
            pool = pool[:args.limit]
        print(f"\n[{tag}] {len(pool)} 只，{args.workers} 线程并发抓取…")
        t0 = time.time()
        fetch_pool(pool, outfile, workers=args.workers)
        print(f"  耗时 {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
