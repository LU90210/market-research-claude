import json, sys, subprocess

def fetch(ticker):
    r = subprocess.run(
        ["python3", "scripts/akshare_fetch.py", "--ticker", ticker],
        capture_output=True, text=True, cwd="/Users/a90210/projects/market-research-claude"
    )
    return json.loads(r.stdout)

def calc(d):
    rows = {r["指标"]: r for r in d["financials"]["rows"]}
    rev25 = rows["营业总收入"]["20251231"]
    cost25 = rows["营业成本"]["20251231"]
    rev24 = rows["营业总收入"]["20241231"]
    p25 = rows["归母净利润"]["20251231"]
    p24 = rows["归母净利润"]["20241231"]
    eq25 = rows["股东权益合计(净资产)"]["20251231"]
    eq24 = rows["股东权益合计(净资产)"]["20241231"]
    ocf25 = rows["经营现金流量净额"]["20251231"]
    eq_avg = (eq25 + eq24) / 2
    return {
        "rev25": rev25 / 1e8,
        "rev_growth": (rev25 - rev24) / rev24 * 100,
        "profit25": p25 / 1e8,
        "profit_growth": (p25 - p24) / p24 * 100,
        "gross_margin": (rev25 - cost25) / rev25 * 100,
        "net_margin": p25 / rev25 * 100,
        "roe": p25 / eq_avg * 100,
        "eq25": eq25 / 1e8,
        "ocf25": ocf25 / 1e8,
        "mv": d["quote"]["valuation"]["total_mv_yi"]["value"],
        "pe_ttm": d["quote"]["valuation"]["pe_ttm"]["value"],
        "pb": d["quote"]["valuation"]["pb"]["value"],
    }

tickers = [("600519", "贵州茅台"), ("000858", "五粮液"), ("000568", "泸州老窖")]
for t, name in tickers:
    d = fetch(t)
    m = calc(d)
    print(f"\n=== {name} ({t}) ===")
    for k, v in m.items():
        if isinstance(v, float):
            print(f"  {k}: {v:.2f}")
        else:
            print(f"  {k}: {v}")
