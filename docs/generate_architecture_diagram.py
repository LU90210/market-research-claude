import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch
import matplotlib
import os

# ── Try to find a CJK font ──
CJK_FONT = None
candidate_fonts = [
    '/System/Library/Fonts/PingFang.ttc',
    '/System/Library/Fonts/STHeiti Light.ttc',
    '/System/Library/Fonts/Hiragino Sans GB.ttc',
    '/Library/Fonts/Arial Unicode.ttf',
]
for f in candidate_fonts:
    if os.path.exists(f):
        CJK_FONT = f
        break

if CJK_FONT:
    from matplotlib.font_manager import FontProperties
    fp = FontProperties(fname=CJK_FONT)
    font_name = fp.get_name()
    matplotlib.rcParams['font.family'] = [font_name, 'sans-serif']
    matplotlib.rcParams['axes.unicode_minus'] = False

fig, ax = plt.subplots(1, 1, figsize=(22, 15))
ax.set_xlim(0, 22)
ax.set_ylim(0, 15)
ax.axis('off')
fig.patch.set_facecolor('#FAFAFA')

# ── Colors ──
C_USER = '#2D3436'
C_MAIN = '#0984E3'
C_AGENT = '#00B894'
C_SKILL = '#6C5CE7'
C_SCRIPT = '#E17055'
C_DATA = '#FDCB6E'
C_OUTPUT = '#55EFC4'
C_HARNESS = '#DFE6E9'
C_TEXT = '#2D3436'
C_WHITE = '#FFFFFF'
C_ARROW = '#636E72'

fkw = dict(fname=CJK_FONT) if CJK_FONT else {}

def txt(x, y, s, **kwargs):
    kwargs.setdefault('fontsize', 10)
    kwargs.setdefault('color', C_TEXT)
    kwargs.setdefault('ha', 'center')
    kwargs.setdefault('va', 'center')
    if CJK_FONT:
        kwargs['fontproperties'] = FontProperties(fname=CJK_FONT, size=kwargs.get('fontsize', 10))
    ax.text(x, y, s, **kwargs)

def draw_box(x, y, w, h, color, label, fontsize=10, bold=False, alpha=0.9, text_color=C_WHITE):
    box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.15",
                         facecolor=color, edgecolor='#B2BEC3', linewidth=1.2, alpha=alpha)
    ax.add_patch(box)
    weight = 'bold' if bold else 'normal'
    kw = {}
    if CJK_FONT:
        kw['fontproperties'] = FontProperties(fname=CJK_FONT, size=fontsize,
                                               weight=weight)
    txt(x + w/2, y + h/2, label, fontsize=fontsize, color=text_color,
        weight=weight, ha='center', va='center', **kw)

def draw_section(x, y, w, h, color, label, fontsize=11):
    box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.2",
                         facecolor=color, edgecolor='#B2BEC3', linewidth=1.5, alpha=0.35)
    ax.add_patch(box)
    kw = {}
    if CJK_FONT:
        kw['fontproperties'] = FontProperties(fname=CJK_FONT, size=fontsize, weight='bold')
    txt(x + 0.3, y + h - 0.35, label, ha='left', va='top',
        fontsize=fontsize, color=C_TEXT, weight='bold', **kw)

def draw_arrow(x1, y1, x2, y2, color=C_ARROW, lw=1.5):
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle='->', color=color, lw=lw))

# ══════════════════════════════════
# Title
# ══════════════════════════════════
txt(11, 14.5, 'market-research-claude  系统架构',
    fontsize=20, weight='bold')
txt(11, 14.0, '基于 Claude Code 的 A 股二级市场投研助手  ·  两层 Agent 架构',
    fontsize=11, color='#636E72')

# ══════════════════════════════════
# User
# ══════════════════════════════════
draw_box(9.0, 12.8, 4, 0.8, C_USER, '分析师 / 用户', fontsize=12, bold=True)

# ══════════════════════════════════
# Layer 1: Main Agent
# ══════════════════════════════════
draw_section(1.5, 10.2, 19, 2.3, C_MAIN,
             '第一层：主 Agent（CLAUDE.md — 拆任务 / 取数 / 编排 / 套 Skill / 汇总）')

steps = [
    ('任务拆解\n& 路由',   2.0),
    ('取数编排',           5.0),
    ('子 Agent 分派',      7.8),
    ('方法论 Skill 套用',  11.0),
    ('汇总产出\nmemo-writer 收口', 14.8),
]
sw = 2.5
for (label, sx) in steps:
    draw_box(sx, 10.5, sw, 1.0, C_MAIN, label, fontsize=9, bold=True)

for i in range(len(steps)-1):
    x1 = steps[i][1] + sw
    x2 = steps[i+1][1]
    draw_arrow(x1, 11.0, x2, 11.0, color='#74B9FF', lw=1.5)

# user -> main
draw_arrow(11.0, 12.8, 11.0, 12.5, color=C_ARROW, lw=2.5)

# ══════════════════════════════════
# Layer 2: Sub-Agents
# ══════════════════════════════════
draw_section(0.5, 7.0, 21, 2.9, C_AGENT,
             '第二层：专项执行 Agent（.claude/agents/）— 被主 Agent 按需分派，做完返回')

agents_info = [
    ('data-collector\n\n结构化数据收集\nBash · WebSearch · Read',        1.0,  4.5),
    ('filing-reader\n\nPDF 原文精读\nBash · Read · Grep',                6.0,  4.5),
    ('news-analyst\n\n新闻时间线 & 影响分析\nWebSearch · Read',           11.0, 4.5),
    ('risk-checker\n\n多源交叉验证风险排查\nBash · WebSearch · Skill',    16.0, 4.5),
]
for (label, sx, sw) in agents_info:
    draw_box(sx, 7.3, sw, 1.7, C_AGENT, label, fontsize=8.5)

# star annotation for risk-checker
txt(18.25, 7.15, '* 唯一自带方法论 Skill 的子 Agent（risk-checklist）',
    fontsize=7.5, color='#00B894', ha='center', style='italic')

# main -> sub-agents
for (_, sx, sw) in agents_info:
    cx = sx + sw/2
    draw_arrow(cx, 10.5, cx, 9.0, color=C_AGENT, lw=1.3)

# ══════════════════════════════════
# Skills
# ══════════════════════════════════
draw_section(0.5, 4.0, 13.5, 2.7, C_SKILL,
             '方法论层：Skills（.claude/skills/）')

skills = [
    ('company-brief\n公司速览',      1.0),
    ('earnings-summary\n财报摘要',   3.5),
    ('industry-compare\n行业对比',   6.0),
    ('research-report\n研报解读',    8.5),
    ('risk-checklist\n风险框架',    11.0),
]
for (name, sx) in skills:
    draw_box(sx, 5.2, 2.2, 1.0, C_SKILL, name, fontsize=8.5)

# memo-writer bar
draw_box(1.0, 4.2, 12.5, 0.75, '#A29BFE',
         'memo-writer — 横切所有场景的统一收口（报告日期 / 来源汇总 / 执行记录 / 自检清单 / 边界声明）',
         fontsize=8.5, text_color=C_WHITE, bold=True)

# ══════════════════════════════════
# Scripts
# ══════════════════════════════════
draw_section(14.5, 4.0, 7.0, 2.7, C_SCRIPT,
             '底层实现：Scripts（scripts/）')

draw_box(15.0, 5.2, 3.0, 1.0, C_SCRIPT,
         'akshare_fetch.py\n行情/财务/公告/新闻', fontsize=8.5)
draw_box(18.3, 5.2, 2.7, 1.0, C_SCRIPT,
         'parse_pdf.py\nPDF 分层解析', fontsize=8.5)
draw_box(15.0, 4.2, 5.9, 0.75, '#E17055',
         'ingest-docs.ts  ·  build-index.ts  ·  render-chart.ts',
         fontsize=8.5, alpha=0.7)

# ══════════════════════════════════
# Data & Output & Harness
# ══════════════════════════════════
# Data
draw_section(0.5, 0.5, 8.5, 3.2, C_DATA, '数据层（Data）')

draw_box(1.0, 2.1, 3.5, 1.0, C_DATA,
         'data/raw/\n原始资料（只读）\n财报 PDF · 公告 · 研报',
         fontsize=8.5, text_color=C_TEXT)
draw_box(5.0, 2.1, 3.5, 1.0, C_DATA,
         'data/processed/\n取数 JSON\ndata/index/ 关键词索引',
         fontsize=8.5, text_color=C_TEXT)
draw_box(1.0, 0.8, 3.5, 0.9, '#DFE6E9',
         'AKShare API  ·  WebSearch',
         fontsize=9, text_color=C_TEXT)
draw_box(5.0, 0.8, 3.5, 0.9, '#DFE6E9',
         '预留 .mcp.json\nWind · 券商库 · 飞书',
         fontsize=8.5, text_color='#B2BEC3')

# Output
draw_section(9.5, 0.5, 5.5, 3.2, C_OUTPUT, '产出层（Outputs）')
draw_box(10.0, 2.1, 4.5, 1.0, '#00B894',
         'outputs/memos/       综合纪要\noutputs/comparisons/  行业对比\noutputs/risk-lists/   风险清单',
         fontsize=8.5, text_color=C_WHITE)
draw_box(10.0, 0.8, 4.5, 0.9, '#00B894',
         'docs/research-log.md  研究台账（跨 run）',
         fontsize=9, text_color=C_WHITE, alpha=0.7)

# Harness
draw_section(15.5, 0.5, 6.0, 3.2, C_HARNESS, 'Harness 四件套（软 + 硬）')
harness = [
    'Context  →  data/processed/ JSON',
    'Memory   →  research-log.md',
    'Trace    →  产出末尾执行记录',
    'Output   →  outputs/ 三目录',
]
for i, item in enumerate(harness):
    txt(16.0, 2.8 - i*0.5, item, ha='left', fontsize=9, fontfamily='monospace')

# ══════════════════════════════════
# Cross-layer arrows
# ══════════════════════════════════
# Skills -> Main Agent
draw_arrow(7.0, 6.2, 7.0, 10.5, color=C_SKILL, lw=1.3)
txt(6.0, 8.5, '方法论注入', fontsize=8, color=C_SKILL)

# Scripts -> Agents/Main
draw_arrow(16.5, 6.2, 16.5, 7.3, color=C_SCRIPT, lw=1.3)
txt(17.6, 6.7, '脚本调用', fontsize=8, color=C_SCRIPT)

# Data <-> upper layers
draw_arrow(4.0, 3.7, 4.0, 4.0, color='#F39C12', lw=1.2)
draw_arrow(16.5, 4.2, 16.5, 3.7, color='#F39C12', lw=1.2)

# Main -> Output
draw_arrow(16.0, 10.5, 12.5, 3.7, color='#00B894', lw=1.3)

plt.tight_layout(pad=0.5)
out_path = '/Users/a90210/projects/market-research-claude/docs/architecture.png'
plt.savefig(out_path, dpi=180, bbox_inches='tight', facecolor='#FAFAFA')
plt.close()
print(f"Done: {out_path}")
