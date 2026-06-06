#!/usr/bin/env python3
"""二级市场投研取数脚本（A 股）。

输入一个 A 股代码，输出 JSON，含三段：
  - quote          实时行情快照
  - financials     近 N 期财务摘要
  - announcements  最近公告列表（尽力而为）

设计原则：每段独立容错，拿不到的段落写入 error 字段并继续，
整体永远返回结构完整的 JSON，便于上层 agent 解析。

用法：
  python3 scripts/akshare_fetch.py --ticker 600519
  python3 scripts/akshare_fetch.py --ticker 600519 --periods 8
"""
import argparse
import json
import os
import sys


def _err(msg):
    """把异常压成短字符串，避免污染 JSON。"""
    return str(msg).splitlines()[0][:300]


def _sanitize(obj):
    """递归把 NaN/Inf 转成 None，保证输出是严格合法的 JSON（NaN 不是合法 JSON）。"""
    import math

    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    return obj


def _sina_symbol(ticker):
    """A 股代码 → Sina 前缀格式：sh600519 / sz000001 / bj430047。"""
    head = ticker[0]
    if head == "6":
        return "sh" + ticker
    if head in ("0", "3"):
        return "sz" + ticker
    return "bj" + ticker


def _latest_value(df):
    """从 [date, value] 估值序列取最近一条。"""
    row = df.tail(1).to_dict(orient="records")[0]
    return {"date": str(row.get("date")), "value": row.get("value")}


def fetch_quote(ak, ticker):
    """行情 + 估值快照。

    主源用稳定可达的 Sina 日线与百度估值（实测在境外网络可达）；
    eastmoney 基本信息作为可选补充，连不上时整段不受影响。
    """
    out = {}

    # 行情：Sina 日线，取最新收盘与近 5 日走势
    daily = ak.stock_zh_a_daily(symbol=_sina_symbol(ticker), adjust="")
    recent = daily.tail(5).to_dict(orient="records")
    last = recent[-1]
    out["price"] = {
        "date": str(last.get("date")),
        "close": last.get("close"),
        "volume": last.get("volume"),
        "recent_5d": recent,
        "source": "akshare/sina stock_zh_a_daily",
    }

    # 估值：百度估值序列，取最近一条
    valuation = {"source": "akshare/baidu stock_zh_valuation_baidu"}
    for label, indicator in (
        ("total_mv_yi", "总市值"),
        ("pe_ttm", "市盈率(TTM)"),
        ("pb", "市净率"),
    ):
        try:
            v = ak.stock_zh_valuation_baidu(symbol=ticker, indicator=indicator, period="近一年")
            valuation[label] = _latest_value(v)
        except Exception as e:
            valuation[label + "_error"] = _err(e)
    out["valuation"] = valuation

    # 基本信息（简称/行业等）：eastmoney，可选；部分境外网络不可达，失败不影响整段
    try:
        info = ak.stock_individual_info_em(symbol=ticker)
        out["basic_info"] = dict(zip(info["item"], info["value"]))
    except Exception as e:
        out["basic_info_error"] = _err(e)

    return out


def fetch_financials(ak, ticker, periods):
    """近 N 期关键财务指标摘要。"""
    df = ak.stock_financial_abstract(symbol=ticker)
    # 该接口返回宽表：前若干列为指标说明，其余列为各报告期。
    # 直接转 records，由上层 agent 按需读取；只截最近 periods 个报告期列。
    meta_cols = [c for c in df.columns if not str(c).isdigit()]
    period_cols = [c for c in df.columns if str(c).isdigit()]
    period_cols = sorted(period_cols, reverse=True)[:periods]
    slim = df[meta_cols + period_cols]
    return {
        "columns": list(slim.columns),
        "periods_kept": period_cols,
        "rows": slim.to_dict(orient="records"),
    }


def fetch_announcements(ak, ticker):
    """最近公告列表（不同 akshare 版本接口差异大，尽力而为）。"""
    # 优先尝试巨潮信息披露接口；失败则返回错误说明，不阻断整体。
    df = ak.stock_zh_a_disclosure_report_cninfo(symbol=ticker)
    df = df.head(20)
    return df.to_dict(orient="records")


def fetch_news(ak, ticker, limit=10):
    """最近个股新闻（标题/时间/来源/链接 + 内容截断）。"""
    df = ak.stock_news_em(symbol=ticker).head(limit)
    items = []
    for _, row in df.iterrows():
        content = str(row.get("新闻内容", ""))
        items.append({
            "title": row.get("新闻标题"),
            "time": row.get("发布时间"),
            "source": row.get("文章来源"),
            "url": row.get("新闻链接"),
            "excerpt": content[:200],
        })
    return items


SECTIONS = ("quote", "financials", "announcements", "news")


def main():
    parser = argparse.ArgumentParser(description="A 股投研取数脚本")
    parser.add_argument("--ticker", required=True, help="A 股代码，如 600519")
    parser.add_argument("--periods", type=int, default=8, help="保留最近几个报告期，默认 8")
    parser.add_argument("--sections", default=",".join(SECTIONS),
                        help=f"逗号分隔，按需只算指定段，默认全部：{','.join(SECTIONS)}")
    parser.add_argument("--out", default=None,
                        help="可选：把 JSON 直接写到该路径（脚本自行落盘，避免 shell 重定向被 headless 权限拦截）；"
                             "缺省则打印到 stdout。父目录会自动创建。")
    args = parser.parse_args()

    wanted = [s.strip() for s in args.sections.split(",") if s.strip()]

    try:
        import akshare as ak
    except ModuleNotFoundError:
        print(json.dumps({
            "ticker": args.ticker,
            "fatal_error": "akshare 未安装，请先运行 pip install akshare",
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    result = {"ticker": args.ticker, "akshare_version": getattr(ak, "__version__", "unknown")}

    fns = {
        "quote": lambda: fetch_quote(ak, args.ticker),
        "financials": lambda: fetch_financials(ak, args.ticker, args.periods),
        "announcements": lambda: fetch_announcements(ak, args.ticker),
        "news": lambda: fetch_news(ak, args.ticker),
    }
    for key in wanted:
        if key not in fns:
            result[key] = {"error": f"未知段：{key}（可选 {','.join(SECTIONS)}）"}
            continue
        try:
            result[key] = fns[key]()
        except Exception as e:
            result[key] = {"error": _err(e)}

    payload = json.dumps(_sanitize(result), ensure_ascii=False, indent=2, default=str, allow_nan=False)
    if args.out:
        out_path = os.path.abspath(args.out)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(payload)
        print(json.dumps({"ticker": args.ticker, "written_to": out_path,
                          "bytes": len(payload.encode("utf-8"))}, ensure_ascii=False))
    else:
        print(payload)


if __name__ == "__main__":
    main()
