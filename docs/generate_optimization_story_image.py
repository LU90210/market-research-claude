#!/usr/bin/env python3
"""Generate a horizontal optimization-story image for interview materials."""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


OUT = Path(__file__).with_name("optimization-story-horizontal.png")
W, H = 2400, 1450

FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
FALLBACK = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT if Path(FONT).exists() else FALLBACK
    # Hiragino Sans GB ships as a TTC. Index 0 renders Chinese reliably; heavier
    # weights are not guaranteed across macOS versions, so size/color carry emphasis.
    return ImageFont.truetype(path, size=size, index=0)


F_TITLE = font(46, True)
F_SUB = font(24)
F_H = font(25, True)
F_LABEL = font(22, True)
F_BODY = font(19)
F_SMALL = font(18)
F_TINY = font(16)


def text_size(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont) -> tuple[int, int]:
    if not text:
        return 0, 0
    box = draw.textbbox((0, 0), text, font=fnt)
    return int(box[2] - box[0]), int(box[3] - box[1])


def wrap_text(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            lines.append("")
            continue
        current = ""
        tokens = re.findall(r"[A-Za-z0-9_./+\-]+|\s+|.", raw)
        for tok in tokens:
            candidate = current + tok
            if text_size(draw, candidate, fnt)[0] <= max_w:
                current = candidate
            else:
                if current:
                    lines.append(current.rstrip())
                    current = tok.lstrip()
                else:
                    current = tok
                if text_size(draw, current, fnt)[0] > max_w:
                    piece = ""
                    for ch in current:
                        candidate_piece = piece + ch
                        if text_size(draw, candidate_piece, fnt)[0] <= max_w:
                            piece = candidate_piece
                        else:
                            if piece:
                                lines.append(piece)
                            piece = ch
                    current = piece
        if current:
            lines.append(current.rstrip())
    return lines


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    fnt: ImageFont.FreeTypeFont,
    fill: str,
    max_w: int,
    line_gap: int = 8,
) -> int:
    x, y = xy
    for line in wrap_text(draw, text, fnt, max_w):
        draw.text((x, y), line, font=fnt, fill=fill)
        y += fnt.size + line_gap
    return y


def round_rect(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    radius: int,
    fill: str,
    outline: str,
    width: int = 2,
) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def arrow(draw: ImageDraw.ImageDraw, x1: int, y1: int, x2: int, y2: int, color: str = "#334155") -> None:
    draw.line((x1, y1, x2, y2), fill=color, width=4)
    draw.polygon([(x2, y2), (x2 - 16, y2 - 9), (x2 - 16, y2 + 9)], fill=color)


def pill(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, fill: str, outline: str) -> None:
    x, y = xy
    tw, th = text_size(draw, text, F_TINY)
    draw.rounded_rectangle((x, y, x + tw + 24, y + 30), radius=15, fill=fill, outline=outline, width=1)
    draw.text((x + 12, y + 6), text, font=F_TINY, fill="#334155")


def cell(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int,
    h: int,
    title: str,
    body: str,
    accent: str,
    fill: str = "#ffffff",
) -> None:
    round_rect(draw, (x, y, x + w, y + h), 18, fill, "#dbe3ef", 2)
    draw.rounded_rectangle((x, y, x + 8, y + h), radius=8, fill=accent)
    draw.text((x + 22, y + 18), title, font=F_LABEL, fill="#0f172a")
    draw_wrapped(draw, (x + 22, y + 58), body, F_BODY, "#334155", w - 44, 8)


def main() -> None:
    img = Image.new("RGB", (W, H), "#f8fafc")
    draw = ImageDraw.Draw(img)

    # Background bands
    draw.rectangle((0, 0, W, 168), fill="#eef6ff")
    draw.rectangle((0, 168, W, H), fill="#f8fafc")

    draw.text((64, 40), "效果优化故事链路图：之前 → 归因 → 改了 → 结果 → 意义", font=F_TITLE, fill="#0f172a")
    draw.text(
        (66, 102),
        "用真实跑批数据讲清楚：哪个环节准确率低、怎么从日志归因、优化了哪一层，以及指标提升了多少。",
        font=F_SUB,
        fill="#475569",
    )

    # Evaluation evidence strip
    strip_y = 188
    round_rect(draw, (64, strip_y, W - 64, strip_y + 104), 22, "#ffffff", "#cbd5e1", 2)
    draw.text((92, strip_y + 28), "我是怎么评出来的", font=F_H, fill="#0f172a")
    evidence = [
        ("测试集", "10 条端到端 query；每条有 gold route + expect"),
        ("白盒", "解析会话日志：实际路由 vs gold，算 P/R/F1"),
        ("黑盒", "规则评分：0-100 + PASS/REVISE/FAIL，查结构/来源/硬边界"),
    ]
    ex = 360
    for label, text in evidence:
        pill(draw, (ex, strip_y + 20), label, "#e0f2fe", "#7dd3fc")
        draw_wrapped(draw, (ex, strip_y + 58), text, F_SMALL, "#475569", 560, 4)
        ex += 620

    margin = 64
    gutter = 24
    col_w = int((W - 2 * margin - 4 * gutter) / 5)
    xs = [margin + i * (col_w + gutter) for i in range(5)]
    headers = [
        ("01 之前", "准确率偏低"),
        ("02 归因", "排日志定位 X"),
        ("03 改了", "prompt / context / harness"),
        ("04 结果", "数据提升"),
        ("05 意义", "可复用方法论"),
    ]
    header_y = 322
    header_colors = ["#dbeafe", "#ffedd5", "#dcfce7", "#ede9fe", "#e2e8f0"]
    header_lines = ["#3b82f6", "#f97316", "#22c55e", "#8b5cf6", "#475569"]
    for i, (top, bottom) in enumerate(headers):
        round_rect(draw, (xs[i], header_y, xs[i] + col_w, header_y + 80), 18, header_colors[i], header_lines[i], 2)
        draw.text((xs[i] + 22, header_y + 16), top, font=F_H, fill="#0f172a")
        draw.text((xs[i] + 22, header_y + 48), bottom, font=F_SMALL, fill="#475569")
        if i < 4:
            arrow(draw, xs[i] + col_w + 4, header_y + 40, xs[i + 1] - 12, header_y + 40, "#64748b")

    stories = [
        {
            "title": "故事一：漏选 / 选错 subagent（路由准确率）",
            "tag": "路由",
            "color": "#2563eb",
            "bg": "#eff6ff",
            "cells": [
                ("之前", "subagent F1 均值只有 0.70。\nnews / report / brief 三条单项 F1 = 0.00：该派没派，不该派却多派。"),
                ("归因", "白盒 trace 对比“实际分派”与 gold route。\n根因：CLAUDE.md 只是软约束，主 agent 倾向自己用通用工具做完。"),
                ("改了", "不换模型。\n把 agent-skill 矩阵做成场景政策表；wrapper 显式要求：第一步分派 X / 或明确不分派。"),
                ("结果", "全集 subagent F1：0.70 → 1.00。\nnews、report、brief：0.00 → 1.00。\nbrief：REVISE 71 → PASS 93。"),
                ("意义", "路由问题不是靠“更努力地提示”，而是把场景政策结构化、可执行化；多派和漏派都能用 F1 量化。"),
            ],
        },
        {
            "title": "故事二：选对 skill 但执行没遵循（方法论 & 合规边界）",
            "tag": "Skill",
            "color": "#16a34a",
            "bg": "#f0fdf4",
            "cells": [
                ("之前", "skill F1 均值只有 0.33。\nmemo-002594 三个方法论 skill 全漏；report 因券商目标价字段触发硬边界，FAIL。"),
                ("归因", "trace 显示 agent 常“隐式按结构写”，但不显式点名 skill，memo-writer 收口容易漏。\n评分器抓到结构缺失和合规禁用词。"),
                ("改了", "wrapper 强制在执行记录点名 skill；所有交付物按 memo-writer 五段收口。\n研报场景加合规隔离；测试集同口径重算。"),
                ("结果", "skill F1：0.33 → 0.97 → 1.00。\n平均质量：82.4 → 95.0。\nreport：FAIL → PASS；全集 10/10 PASS。"),
                ("意义", "把方法论从“模型心里知道”变成可观测契约；合规边界从原则话术变成可评分硬约束。"),
            ],
        },
        {
            "title": "故事三：选对工具但执行报错（工具成功率）",
            "tag": "工具",
            "color": "#f97316",
            "bg": "#fff7ed",
            "cells": [
                ("之前", "路由/方法论修好后，工具成功率仍卡在 0.764。\nannouncement 只有 0.70，23 次调用失败 7 次；compare 0.62。"),
                ("归因", "导出失败命令表后发现：35 次失败几乎都是 headless 权限拦截。\n重定向、链式命令、mkdir/ls 探测、多行 python 被拒。"),
                ("改了", "取数脚本增加 --out，让脚本自己落盘，绕开 shell 重定向。\nwrapper 增加 Bash 卫生规则：禁链式、禁重定向、禁探测。"),
                ("结果", "工具成功率：0.764 → 0.851。\nannouncement：0.70 → 1.00（7 错 → 0 错）。\nmemo / materials → 1.00；10/10 PASS 保持。"),
                ("意义", "白盒日志把“模型问题”和“环境/权限问题”拆开；harness 稳定后，端到端指标才可复现。"),
            ],
        },
    ]

    row_y = 438
    row_h = 282
    cell_h = 202
    row_gap = 36
    for s_idx, story in enumerate(stories):
        y = row_y + s_idx * (row_h + row_gap)
        round_rect(draw, (64, y, W - 64, y + row_h), 24, story["bg"], "#cbd5e1", 2)
        draw.rounded_rectangle((88, y + 22, 164, y + 56), radius=17, fill=story["color"])
        draw.text((108, y + 28), story["tag"], font=F_TINY, fill="#ffffff")
        draw.text((180, y + 22), story["title"], font=F_H, fill="#0f172a")

        cy = y + 66
        for i, (title, body) in enumerate(story["cells"]):
            cell(draw, xs[i], cy, col_w, cell_h, title, body, story["color"], "#ffffff")
            if i < 4:
                arrow(draw, xs[i] + col_w + 5, cy + 96, xs[i + 1] - 10, cy + 96, "#475569")

    # Footer
    foot_y = H - 64
    draw.text(
        (68, foot_y),
        "数据出处：evals/samples/* 的 trace-summary / run-meta；汇总见 docs/interview-three-optimization-stories.md 与 docs/codex-change-log.md。口径调整均同口径重算。",
        font=F_TINY,
        fill="#64748b",
    )

    img.save(OUT, "PNG", optimize=True)
    print(OUT)


if __name__ == "__main__":
    main()
