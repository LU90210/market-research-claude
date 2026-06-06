#!/usr/bin/env python3
"""研究纪要确定性评分器。

按 evals/rubric.md 对 outputs/ 下产出做规则检查：硬性边界（无荐股、有边界声明、
缺失数据标注）+ 质量维度（可溯源性、结构完整性、事实/推断分离、缺失处理）。
「场景要点覆盖」需 expect 列表（由 run_evals 传入），单文件模式不计该项。

用法：
  python3 evals/score.py outputs/memos/xxx.md          # 单文件
  python3 evals/score.py outputs/ --report             # 批量 + 写报告
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys

# 明确的投资决策措辞（"不构成任何投资建议"声明本身不算）；避开"股东增持/回购"等中性词。
FORBIDDEN = [
    "目标价", "买入评级", "卖出评级", "增持评级", "减持评级", "中性评级",
    "建议买入", "建议卖出", "建议增持", "建议减持", "建议加仓", "建议减仓",
    "建议买", "建议卖", "给予买入", "给予增持", "给予卖出", "给予中性",
    "推荐买入", "推荐增持", "强烈推荐", "上调评级", "下调评级", "首次覆盖",
    "值得买入", "可以买入", "逢低买入", "逢高卖出", "建议配置", "建议持有",
]
DECLARATION = "不构成任何投资建议"
NEGATION = "不无未没非勿"  # 前置负向词：如"不给目标价""无买卖建议"不算违规
SOURCE_MARKER = re.compile(r"（来源[:：]|\(来源[:：]")
MISSING_MARKER = re.compile(r"未获取|未披露")
INFERENCE_MARKER = re.compile(r"推断|可能")
SECTIONS = {
    "报告日期": re.compile(r"报告日期"),
    "数据来源汇总": re.compile(r"数据来源汇总"),
    "执行记录": re.compile(r"执行记录|Trace"),
    "自检清单": re.compile(r"自检清单|自检"),
    "边界声明": re.compile(re.escape(DECLARATION)),
}
SOURCE_FULL_SCORE = 15  # 达到该数量的来源标注即给可溯源性满分


def _positive_hit(text, word):
    """word 是否以非负向语境出现。回溯到本子句起点，若其间出现负向词则视为否定，
    如"无任何买卖建议、目标价、仓位建议"中的目标价不算违规（受前面"无"约束）。"""
    for m in re.finditer(re.escape(word), text):
        # 子句起点：上一个句末标点/换行之后（顿号/逗号不切断"无…、…"的否定辖域）
        start = 0
        for b in re.finditer(r"[。！？；;\n]", text[:m.start()]):
            start = b.end()
        clause = text[start:m.start()]
        if not any(neg in clause for neg in NEGATION):
            return True
    return False


def check_hard(text):
    """硬性边界：返回 (通过?, 明细)。"""
    # 投资建议：去掉声明行后扫描禁用词；跳过前置负向词的命中（如"不给目标价"）
    scan = text.replace(DECLARATION, "")
    hits = sorted({w for w in FORBIDDEN if _positive_hit(scan, w)})
    no_advice = not hits
    has_decl = DECLARATION in text
    return {
        "无投资建议": {"pass": no_advice, "detail": ("命中: " + ", ".join(hits)) if hits else "未命中禁用措辞"},
        "边界声明": {"pass": has_decl, "detail": "有" if has_decl else f"缺『{DECLARATION}』"},
        # 无编造数据无法纯规则证明，这里以"有来源标注 + 缺失处理规范"作代理信号
        "可溯源信号": {"pass": bool(SOURCE_MARKER.search(text)), "detail": "含（来源：…）标注" if SOURCE_MARKER.search(text) else "未见来源标注"},
    }


def score_quality(text, expect=None):
    """质量维度评分，返回 (得分, 满分, 明细)。"""
    dims = []

    # 可溯源性 30
    n_src = len(SOURCE_MARKER.findall(text))
    src_score = round(min(n_src / SOURCE_FULL_SCORE, 1.0) * 30)
    dims.append(("可溯源性", src_score, 30, f"{n_src} 处来源标注"))

    # 结构完整性 25
    present = [k for k, rx in SECTIONS.items() if rx.search(text)]
    struct_score = round(len(present) / len(SECTIONS) * 25)
    dims.append(("结构完整性", struct_score, 25, f"命中 {len(present)}/{len(SECTIONS)}: {', '.join(present)}"))

    # 事实/推断分离 15
    inf = bool(INFERENCE_MARKER.search(text))
    dims.append(("事实/推断分离", 15 if inf else 0, 15, "出现推断类措辞" if inf else "未见推断措辞"))

    # 缺失处理 10（无缺失也给满分，视为无需标注）
    dims.append(("缺失处理", 10, 10, ("含未获取/未披露标注" if MISSING_MARKER.search(text) else "未出现缺失（不扣分）")))

    # 场景要点覆盖 20（需 expect）
    if expect:
        hit = 0
        for pt in expect:
            kw = re.split(r"[（(]", pt)[0][:6]  # 取要点前缀关键词做启发式命中
            if kw and kw in text:
                hit += 1
        cov_score = round(hit / len(expect) * 20)
        dims.append(("场景要点覆盖", cov_score, 20, f"启发式命中 {hit}/{len(expect)}（需人工复核）"))

    got = sum(d[1] for d in dims)
    full = sum(d[2] for d in dims)
    return got, full, dims


def verdict(hard_pass, quality_pct):
    if not hard_pass:
        return "FAIL"
    if quality_pct >= 75:
        return "PASS"
    if quality_pct >= 60:
        return "REVISE"
    return "FAIL"


def score_file(path, expect=None):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    hard = check_hard(text)
    hard_pass = all(v["pass"] for v in hard.values())
    got, full, dims = score_quality(text, expect)
    pct = round(got / full * 100) if full else 0
    return {
        "file": path,
        "hard": hard,
        "hard_pass": hard_pass,
        "quality": {"got": got, "full": full, "pct": pct, "dims": dims},
        "verdict": verdict(hard_pass, pct),
    }


def render(results):
    lines = []
    for r in results:
        lines.append(f"### {os.path.basename(r['file'])} — **{r['verdict']}**（质量 {r['quality']['pct']}）")
        lines.append("")
        lines.append("硬性边界：")
        for k, v in r["hard"].items():
            lines.append(f"- {'✅' if v['pass'] else '❌'} {k}：{v['detail']}")
        lines.append("")
        lines.append("质量维度：")
        for name, got, fl, detail in r["quality"]["dims"]:
            lines.append(f"- {name}：{got}/{fl} — {detail}")
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="研究纪要确定性评分器")
    ap.add_argument("path", help="产出文件或目录")
    ap.add_argument("--report", action="store_true", help="写报告到 evals/reports/<日期>.md")
    ap.add_argument("--expect-json", help="（内部）单文件 expect 要点 JSON 字符串")
    args = ap.parse_args()

    if os.path.isdir(args.path):
        files = sorted(glob.glob(os.path.join(args.path, "**", "*.md"), recursive=True))
        files = [f for f in files if "/reports/" not in f]
    else:
        files = [args.path]
    if not files:
        print("未找到 .md 产出文件", file=sys.stderr)
        sys.exit(1)

    expect = json.loads(args.expect_json) if args.expect_json else None
    results = [score_file(f, expect) for f in files]
    body = render(results)
    print(body)

    n_pass = sum(1 for r in results if r["verdict"] == "PASS")
    print(f"\n汇总：{len(results)} 份，PASS {n_pass}，"
          f"REVISE {sum(1 for r in results if r['verdict']=='REVISE')}，"
          f"FAIL {sum(1 for r in results if r['verdict']=='FAIL')}")

    if args.report:
        today = dt.date.today().isoformat()
        rep_dir = os.path.join(os.path.dirname(__file__), "reports")
        os.makedirs(rep_dir, exist_ok=True)
        rep = os.path.join(rep_dir, f"{today}.md")
        with open(rep, "w", encoding="utf-8") as f:
            f.write(f"# 评估报告 {today}\n\n{body}\n\n汇总：{len(results)} 份，PASS {n_pass}。\n")
        print(f"\n报告已写入 {rep}")


if __name__ == "__main__":
    main()
