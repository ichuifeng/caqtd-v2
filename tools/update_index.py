"""增量更新指数日线（data/indices.csv，v1.2s 自有副本）。

原 fetch_data.py 只做一次性全量抓取，没有增量更新入口，
导致周度跑批时指数数据停在首次抓取日。
"""
import urllib.request, json, csv, time, sys, os

CSV = "data/indices.csv"
SINA_KLINE = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php"
              "/CN_MarketData.getKLineData?symbol={sym}&scale=240&ma=no&datalen={n}")
SINA_QUOTE = "https://hq.sinajs.cn/list={syms}"

BROAD = ["sh000001", "sz399001", "sz399006", "sh000300",
         "sh000905", "sh000852", "sh000016", "sh000688"]
INDUSTRY = [
    "sh000928", "sh000932", "sh000933", "sh000934", "sh000935",
    "sh000986", "sh000987", "sh000989", "sh000991", "sh000992", "sh000993",
    "sh000819", "sh000827", "sh000814",
    "sz399231", "sz399232", "sz399233", "sz399234", "sz399235",
    "sz399236", "sz399237", "sz399239",
    "sz399967", "sz399971", "sz399975", "sz399986", "sz399989",
    "sz399995", "sz399996", "sz399997", "sz399998",
]
SYMS = BROAD + INDUSTRY


def read(url, timeout=15, enc="utf-8"):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0",
                                               "Referer": "https://finance.sina.com.cn/"})
    return urllib.request.urlopen(req, timeout=timeout).read().decode(enc, "ignore")


def names():
    out = {}
    for i in range(0, len(SYMS), 20):
        try:
            txt = read(SINA_QUOTE.format(syms=",".join(SYMS[i:i+20])), enc="gbk")
            for line in txt.splitlines():
                if "=" not in line:
                    continue
                head, _, rest = line.partition("=")
                sym = head.strip().split("_")[-1]
                nm = rest.strip().strip('";').split(",")[0]
                if nm:
                    out[sym] = nm
        except Exception:
            pass
        time.sleep(0.2)
    return out


def kline(sym, n=40):
    for _ in range(3):
        try:
            d = json.loads(read(SINA_KLINE.format(sym=sym, n=n)))
            return {x["day"]: float(x["close"]) for x in d if x.get("day") and x.get("close")}
        except Exception:
            time.sleep(1.0)
    return {}


def main():
    rows = list(csv.DictReader(open(CSV)))
    header = list(rows[0].keys())
    last = rows[-1]["date"]
    nm = names()
    print(f"现有 {len(rows)} 行，最后日 {last}")

    missing = [s for s in SYMS if s not in nm]
    if missing:
        print(f"⚠️ 名称缺失 {len(missing)} 个: {missing[:5]}")

    series = {}
    for s in SYMS:
        name = nm.get(s)
        if not name:
            continue
        k = kline(s)
        if k:
            series[name] = k
    print(f"抓到 {len(series)} 个指数的日线")

    # 前向填充基准：现有最后一行（保证 CSV 始终是完整矩形，不因单点缺失出现空洞）。
    last_row = {c: float(rows[-1][c]) for c in header[1:]}

    new_dates = sorted({d for k in series.values() for d in k if d > last})
    added = 0
    missing = set()
    for d in new_dates:
        row = {"date": d}
        for c in header[1:]:
            if d in series.get(c, {}):
                row[c] = f"{series[c][d]:.4f}"
                last_row[c] = series[c][d]
            else:
                # 指数名称未抓到或当日无数据：前向填充，而不是整行跳过（否则会静默停更）。
                row[c] = f"{last_row[c]:.4f}"
                missing.add(c)
        rows.append(row)
        added += 1
    if missing:
        print(f"⚠️ {len(missing)} 个指数在部分/全部新日期缺失，已前向填充: {sorted(missing)[:8]}")

    rows.sort(key=lambda r: r["date"])
    with open(CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        w.writerows(rows)
    print(f"新增 {added} 个交易日 → 共 {len(rows)} 行，最后日 {rows[-1]['date']}")


if __name__ == "__main__":
    main()
