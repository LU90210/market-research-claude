#!/usr/bin/env python3
"""PDF 解析（研报/财报原文 → 可溯源文本/结构）。

分层策略：
  - text   ：pypdf 轻量抽取，适合可抽文本 PDF，按页保留页码。
  - docling：保留章节、表格（markdown）、图片占位，适合扫描件/双栏/复杂版式。
  - auto   ：先用 pypdf 抽，若文本产出率过低（疑似扫描件/复杂版式）自动切 docling；
             docling 未安装时降级回 pypdf 并在 stderr 提示。

用法：
  python3 scripts/parse_pdf.py --file "data/raw/600519/研报.pdf"
  python3 scripts/parse_pdf.py --file x.pdf --engine docling --json
  python3 scripts/parse_pdf.py --file x.pdf --max-chars 8000   # 截断长文
"""
import argparse
import json
import sys

# 文本产出率阈值：平均每页可抽字符数低于此值时，auto 判为疑似扫描件/复杂版式，切 docling。
TEXT_YIELD_THRESHOLD = 80


def extract_text(path, max_chars=0):
    """pypdf 轻量抽取，按页保留页码。"""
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
    truncated = bool(max_chars and len(full) > max_chars)
    if truncated:
        full = full[:max_chars] + f"\n\n…（已截断，全文约 {len(full)} 字）"
    return {
        "file": path,
        "engine": "text",
        "num_pages": len(reader.pages),
        "title": str(meta.get("/Title", "")) if meta else "",
        "pages": pages,
        "chars": len(full),
        "truncated": truncated,
        "text": full,
    }


def extract_docling(path, max_chars=0):
    """docling 结构化抽取：保留章节标题、表格（markdown）、图片占位。"""
    from docling.document_converter import DocumentConverter

    doc = DocumentConverter().convert(path).document
    md = doc.export_to_markdown()

    # 章节标题：从 markdown 抽取（版本无关，避免耦合 docling 内部结构）
    sections = [line.strip() for line in md.splitlines() if line.lstrip().startswith("#")]

    # 表格：逐张导出为 markdown，带页码（若有 provenance）
    tables = []
    for idx, t in enumerate(getattr(doc, "tables", []) or [], 1):
        page_no = None
        prov = getattr(t, "prov", None)
        if prov:
            page_no = getattr(prov[0], "page_no", None)
        try:
            t_md = t.export_to_markdown()
        except Exception:
            t_md = ""
        tables.append({"index": idx, "page": page_no, "markdown": t_md})

    # 图片占位：仅登记位置与页码，不抽像素
    images = []
    for idx, pic in enumerate(getattr(doc, "pictures", []) or [], 1):
        page_no = None
        prov = getattr(pic, "prov", None)
        if prov:
            page_no = getattr(prov[0], "page_no", None)
        images.append({"index": idx, "page": page_no, "note": "图片（未抽像素），见原文对应页"})

    truncated = bool(max_chars and len(md) > max_chars)
    text = md[:max_chars] + f"\n\n…（已截断，全文约 {len(md)} 字）" if truncated else md
    return {
        "file": path,
        "engine": "docling",
        "num_pages": len(getattr(doc, "pages", []) or []),
        "title": "",
        "sections": sections,
        "tables": tables,
        "images": images,
        "chars": len(text),
        "truncated": truncated,
        "text": text,
    }


def text_yield(result):
    """平均每页可抽字符数，用于 auto 路由判定。"""
    n = result.get("num_pages") or 0
    if not n:
        return 0
    raw = sum(len(p.get("text", "")) for p in result.get("pages", []))
    return raw / n


def parse(path, engine="auto", max_chars=0):
    if engine == "text":
        return extract_text(path, max_chars)
    if engine == "docling":
        try:
            return extract_docling(path, max_chars)
        except ModuleNotFoundError:
            print("docling 未安装，降级用 pypdf（pip install docling 可启用结构化解析）", file=sys.stderr)
            r = extract_text(path, max_chars)
            r["degraded_from"] = "docling"
            return r

    # auto：先 text，产出率过低则切 docling
    r = extract_text(path, max_chars)
    if text_yield(r) >= TEXT_YIELD_THRESHOLD:
        return r
    print(
        f"文本产出率偏低（平均每页 {text_yield(r):.0f} 字），疑似扫描件/复杂版式，尝试 docling…",
        file=sys.stderr,
    )
    try:
        return extract_docling(path, max_chars)
    except ModuleNotFoundError:
        print("docling 未安装，保留 pypdf 结果（pip install docling 可启用结构化解析）", file=sys.stderr)
        r["degraded_from"] = "docling"
        return r


def main():
    ap = argparse.ArgumentParser(description="PDF 解析（分层：text / docling / auto）")
    ap.add_argument("--file", required=True, help="PDF 路径")
    ap.add_argument("--engine", choices=["auto", "text", "docling"], default="auto", help="解析引擎")
    ap.add_argument("--max-chars", type=int, default=0, help="截断字符数，0=不截断")
    ap.add_argument("--json", action="store_true", help="输出 JSON（默认只打印文本）")
    args = ap.parse_args()

    if args.engine in ("auto", "text"):
        try:
            import pypdf  # noqa: F401
        except ModuleNotFoundError:
            print("pypdf 未安装，请运行 pip install pypdf", file=sys.stderr)
            sys.exit(1)

    try:
        result = parse(args.file, args.engine, args.max_chars)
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
