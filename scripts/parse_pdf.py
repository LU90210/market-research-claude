#!/usr/bin/env python3
"""PDF 文本提取（研报/财报原文 → 文本）。

供"研报获取→解析→阅读理解"小场景使用：把上传到 data/raw/<代码>/ 的 PDF
抽成文本，便于 build-index 索引、research-files 检索，以及 agent 阅读理解。

用法：
  python3 scripts/parse_pdf.py --file "data/raw/600519/研报.pdf"
  python3 scripts/parse_pdf.py --file x.pdf --max-chars 8000   # 截断长文
  python3 scripts/parse_pdf.py --file x.pdf --json             # 输出 JSON（含页数/元信息）
"""
import argparse
import json
import sys


def extract(path, max_chars=0):
    from pypdf import PdfReader

    reader = PdfReader(path)
    meta = reader.metadata or {}
    pages = []
    for i, page in enumerate(reader.pages, 1):
        try:
            pages.append({"page": i, "text": (page.extract_text() or "").strip()})
        except Exception as e:  # 单页失败不影响整体
            pages.append({"page": i, "text": "", "error": str(e).splitlines()[0][:120]})
    full = "\n\n".join(f"[第 {p['page']} 页]\n{p['text']}" for p in pages if p.get("text"))
    if max_chars and len(full) > max_chars:
        full = full[:max_chars] + f"\n\n…（已截断，全文约 {len(full)} 字）"
    return {
        "file": path,
        "num_pages": len(reader.pages),
        "title": str(meta.get("/Title", "")) if meta else "",
        "chars": len(full),
        "text": full,
    }


def main():
    ap = argparse.ArgumentParser(description="PDF 文本提取")
    ap.add_argument("--file", required=True, help="PDF 路径")
    ap.add_argument("--max-chars", type=int, default=0, help="截断字符数，0=不截断")
    ap.add_argument("--json", action="store_true", help="输出 JSON（默认只打印文本）")
    args = ap.parse_args()

    try:
        import pypdf  # noqa: F401
    except ModuleNotFoundError:
        print("pypdf 未安装，请运行 pip install pypdf", file=sys.stderr)
        sys.exit(1)

    try:
        result = extract(args.file, args.max_chars)
    except FileNotFoundError:
        print(f"文件不存在：{args.file}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"解析失败：{str(e).splitlines()[0][:200]}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["text"])


if __name__ == "__main__":
    main()
