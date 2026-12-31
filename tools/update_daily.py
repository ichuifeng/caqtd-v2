"""增量更新资金流数据（只抓缺失日期，不重抓全量）。

v1.2s 自有副本：维护新口径（2026-12-19 混合方案）4 个文件
  data/arm_block_inst.csv  机构大宗净买入（臂A）
  data/arm_margin_net.csv  融资净买入 RZMRE−RZCHE（臂B）
  data/arm_lhb_net.csv     龙虎榜净买入（臂C）
  data/arm_connect.csv     沪深股通成交总额（外资活跃度参考，不进合力）
（不再维护 arm_margin.csv —— 旧口径"融资余额日差"已被 RZMRE−RZCHE 直接字段取代。）
"""
import urllib.request, urllib.parse, json, csv, time, sys

BASE = "https://datacenter-web.eastmoney.com/api/data/v1/get"

def api(p, tries=3):
    for k in range(tries):
        try:
            u = BASE + "?" + urllib.parse.urlencode(p)
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0",
                                                     "Referer": "https://data.eastmoney.com/"})
            return json.loads(urllib.request.urlopen(req, timeout=25).read())
        except Exception:
            time.sleep(1.0 * (k + 1))
    return {}

def paged(report, cols, filt, per=500, maxp=20, sort="TRADE_DATE"):
    out, page = [], 1
    while page <= maxp:
        d = api({"reportName": report, "columns": cols, "source": "WEB", "client": "WEB",
                 "pageNumber": page, "pageSize": per, "filter": filt,
                 "sortColumns": sort, "sortTypes": -1})
        r = d.get("result") or {}
        data = r.get("data") or []
        if not data:
            break
        out.extend(data)
        if page * per >= (r.get("count") or 0):
            break
        page += 1
        time.sleep(0.1)
    return out

def read_csv(path, col):
    return {r["date"]: float(r[col]) for r in csv.DictReader(open(path))}

def write_csv(path, col, data):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", col])
        for k in sorted(data):
            w.writerow([k, f"{data[k]:.2f}"])

def main(start="2026-12-01"):
    print(f"增量更新自 {start} 起")

    # 沪深股通成交总额（外资活跃度参考）
    mut = read_csv("data/arm_connect.csv", "connect_turnover")
    rows = paged("RPT_MUTUAL_DEAL_HISTORY", "MUTUAL_TYPE,TRADE_DATE,DEAL_AMT",
                 f"(TRADE_DATE>='{start}')")
    add = {}
    for x in rows:
        if x.get("MUTUAL_TYPE") in ("001", "003") and x.get("DEAL_AMT"):
            k = (x["TRADE_DATE"] or "")[:10]
            add[k] = add.get(k, 0) + x["DEAL_AMT"]
    mut.update(add)
    write_csv("data/arm_connect.csv", "connect_turnover", mut)
    print(f"  沪深股通   +{len(add)} 天 → 共 {len(mut)}")

    # 融资净买入（臂B：RZMRE − RZCHE 直接字段）
    rznet = read_csv("data/arm_margin_net.csv", "margin_net")
    rows = paged("RPTA_RZRQ_LSHJ", "DIM_DATE,RZMRE,RZCHE", f"(DIM_DATE>='{start}')", sort="DIM_DATE")
    add = {r["DIM_DATE"][:10]: float(r["RZMRE"]) - (r.get("RZCHE") or 0.0)
           for r in rows if r.get("RZMRE") is not None}
    rznet.update(add)
    write_csv("data/arm_margin_net.csv", "margin_net", rznet)
    print(f"  融资净买入 +{len(add)} 天 → 共 {len(rznet)}")

    # 龙虎榜净买入（臂C）
    lhb = read_csv("data/arm_lhb_net.csv", "lhb_net")
    rows = paged("RPT_DAILYBILLBOARD_DETAILSNEW", "TRADE_DATE,BILLBOARD_NET_AMT",
                 f"(TRADE_DATE>='{start}')")
    add = {}
    for x in rows:
        if x.get("BILLBOARD_NET_AMT") is not None:
            k = (x["TRADE_DATE"] or "")[:10]
            add[k] = add.get(k, 0) + float(x["BILLBOARD_NET_AMT"])
    lhb.update(add)
    write_csv("data/arm_lhb_net.csv", "lhb_net", lhb)
    print(f"  龙虎榜净额 +{len(add)} 天 → 共 {len(lhb)}")

    # 机构大宗净买入（臂A）
    blk = read_csv("data/arm_block_inst.csv", "block_inst_net")
    rows = paged("RPT_DATA_BLOCKTRADE", "TRADE_DATE,DEAL_AMT,BUYER_NAME,SELLER_NAME",
                 f"(TRADE_DATE>='{start}')", per=500, maxp=40)
    add = {}
    for x in rows:
        amt = x.get("DEAL_AMT")
        if amt is None:
            continue
        amt = float(amt); k = (x["TRADE_DATE"] or "")[:10]
        if "机构专用" in (x.get("BUYER_NAME") or ""):
            add[k] = add.get(k, 0) + amt
        if "机构专用" in (x.get("SELLER_NAME") or ""):
            add[k] = add.get(k, 0) - amt
    blk.update(add)
    write_csv("data/arm_block_inst.csv", "block_inst_net", blk)
    print(f"  机构大宗   +{len(add)} 天 → 共 {len(blk)}")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026-12-01")
