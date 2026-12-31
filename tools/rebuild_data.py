"""全量重建数据（首次使用 / 换机器）。

data/ 约 10MB，未随仓库分发。本脚本从公开接口重建框架所需的基础数据：

  data/indices.csv          39 个指数日线（默认自 2018-09-04）
  data/arm_connect.csv      沪深股通成交总额（外资活跃度参考，默认自 2020-01-01）
  data/arm_margin_net.csv   融资净买入 RZMRE−RZCHE（默认自 2010-01-01）
  data/arm_lhb_net.csv      龙虎榜净买入（默认自 2020-01-01）
  data/arm_block_inst.csv   机构大宗净买入（默认自 2020-01-01）

季频数据（etf_gmbd.jsonl / active_gmbd.jsonl）请另行运行：
    python3 tools/fetch_quarterly.py --pool all

用法：
    python3 tools/rebuild_data.py [--only all|indices|arms]
                                  [--data-dir DIR] [--index-start YYYY-MM-DD]
                                  [--arm-start YYYY-MM-DD]

数据来源：新浪财经（指数日线）、东方财富数据中心（资金流）。接口可能变更，
失败时会打印原因并重试；如仍失败请按 update_index.py / update_daily.py 中的
接口说明调整。
"""
import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
import update_index as UI  # noqa: E402
import update_daily as UD  # noqa: E402


def arg(name, default=None):
    """极简参数解析：--name value。"""
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return default


def rebuild_indices(data_dir, start):
    nm = UI.names()
    if not nm:
        print("⚠️ 指数名称抓取失败（新浪行情接口），请检查网络后重试")
        return

    series = {}
    for s in UI.SYMS:
        name = nm.get(s)
        if not name:
            continue
        k = UI.kline(s, n=3000)  # 新浪日线最大约 3000 根（约 12 年）
        if k:
            series[name] = k
        else:
            print(f"⚠️ {s} {name} 日线抓取失败")
        time.sleep(0.15)

    cols = [nm[s] for s in UI.SYMS if s in nm and nm[s] in series]
    if not cols:
        print("⚠️ 未抓到任何指数日线")
        return

    dates = sorted({d for k in series.values() for d in k if d >= start})
    rows, last = [], {}
    for d in dates:
        row = {"date": d}
        for c in cols:
            v = series[c].get(d)
            if v is not None:
                row[c] = f"{v:.4f}"
                last[c] = v
            elif c in last:
                row[c] = f"{last[c]:.4f}"  # 前向填充
            else:
                row[c] = ""
        rows.append(row)

    path = os.path.join(data_dir, "indices.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date"] + cols)
        w.writeheader()
        w.writerows(rows)
    print(f"  [指数] {len(cols)} 个指数 {len(rows)} 行 → {path}（{rows[0]['date']} ~ {rows[-1]['date']}）")


def paged_all(report, cols, filt, sort="TRADE_DATE", per=500):
    """按 count 翻完所有页（update_daily.paged 默认最多 20/40 页，全量重建需要更多）。"""
    out, page = [], 1
    while True:
        d = UD.api({"reportName": report, "columns": cols, "source": "WEB", "client": "WEB",
                    "pageNumber": page, "pageSize": per, "filter": filt,
                    "sortColumns": sort, "sortTypes": -1})
        r = d.get("result") or {}
        data = r.get("data") or []
        if not data:
            break
        out.extend(data)
        total = r.get("count") or 0
        if page * per >= total:
            break
        page += 1
        time.sleep(0.08)
    return out


def rebuild_arms(data_dir, start):
    # 沪深股通成交总额（参考臂）
    rows = paged_all("RPT_MUTUAL_DEAL_HISTORY", "MUTUAL_TYPE,TRADE_DATE,DEAL_AMT",
                     f"(TRADE_DATE>='{start}')")
    mut = {}
    for x in rows:
        if x.get("MUTUAL_TYPE") in ("001", "003") and x.get("DEAL_AMT"):
            k = (x["TRADE_DATE"] or "")[:10]
            mut[k] = mut.get(k, 0) + x["DEAL_AMT"]
    UD.write_csv(os.path.join(data_dir, "arm_connect.csv"), "connect_turnover", mut)
    print(f"  [沪深股通] {len(mut)} 天 → {start} ~ {max(mut) if mut else '-'}")

    # 融资净买入（2010 起全量）
    rows = paged_all("RPTA_RZRQ_LSHJ", "DIM_DATE,RZMRE,RZCHE",
                     "(DIM_DATE>='2010-01-01')", sort="DIM_DATE")
    rz = {r["DIM_DATE"][:10]: float(r["RZMRE"]) - (r.get("RZCHE") or 0.0)
          for r in rows if r.get("RZMRE") is not None}
    UD.write_csv(os.path.join(data_dir, "arm_margin_net.csv"), "margin_net", rz)
    print(f"  [融资净买入] {len(rz)} 天")

    # 龙虎榜净买入
    rows = paged_all("RPT_DAILYBILLBOARD_DETAILSNEW", "TRADE_DATE,BILLBOARD_NET_AMT",
                     f"(TRADE_DATE>='{start}')")
    lhb = {}
    for x in rows:
        if x.get("BILLBOARD_NET_AMT") is not None:
            k = (x["TRADE_DATE"] or "")[:10]
            lhb[k] = lhb.get(k, 0) + float(x["BILLBOARD_NET_AMT"])
    UD.write_csv(os.path.join(data_dir, "arm_lhb_net.csv"), "lhb_net", lhb)
    print(f"  [龙虎榜] {len(lhb)} 天")

    # 机构大宗净买入
    rows = paged_all("RPT_DATA_BLOCKTRADE", "TRADE_DATE,DEAL_AMT,BUYER_NAME,SELLER_NAME",
                     f"(TRADE_DATE>='{start}')")
    blk = {}
    for x in rows:
        amt = x.get("DEAL_AMT")
        if amt is None:
            continue
        amt = float(amt)
        k = (x["TRADE_DATE"] or "")[:10]
        if "机构专用" in (x.get("BUYER_NAME") or ""):
            blk[k] = blk.get(k, 0) + amt
        if "机构专用" in (x.get("SELLER_NAME") or ""):
            blk[k] = blk.get(k, 0) - amt
    UD.write_csv(os.path.join(data_dir, "arm_block_inst.csv"), "block_inst_net", blk)
    print(f"  [机构大宗] {len(blk)} 天")


def main():
    only = arg("--only", "all")
    data_dir = arg("--data-dir", os.path.join(HERE, "data"))
    index_start = arg("--index-start", "2018-09-04")
    arm_start = arg("--arm-start", "2020-01-01")

    os.makedirs(data_dir, exist_ok=True)
    print(f"数据目录: {data_dir}")
    if only in ("all", "indices"):
        rebuild_indices(data_dir, index_start)
    if only in ("all", "arms"):
        rebuild_arms(data_dir, arm_start)
    print("完成。季频数据请运行: python3 tools/fetch_quarterly.py --pool all")


if __name__ == "__main__":
    main()
