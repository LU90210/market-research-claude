# market-research-claude

基于 Claude Code 的**二级市场投研助手**（A 股）。不训练模型，而是在 Claude Code 外面套一层项目级配置——业务主 agent（`CLAUDE.md`）、专项执行 agent、skills、取数脚本——把基本面研究方法论模块化执行。

架构为**两层**：主 agent（`CLAUDE.md` 主循环，负责拆任务/编排/汇总）+ 专项执行 agent（data-collector / filing-reader / news-analyst / risk-checker）。能力分层：方法论在 `.claude/skills/`，底层实现在 `scripts/`，agent–skill 白名单见 `docs/agent-skill-matrix.md`。

<p align="center">
  <img src="docs/architecture-whiteboard-v2.png" alt="一个主 Agent 编排，四个专项 Agent 执行 —— 架构白板图" width="720">
</p>

当前场景：**单家公司速览 + 财报解读**。只做研究辅助，**不构成任何投资建议**。

## 快速开始

```bash
# 1. 装依赖（AKShare 取数 + pypdf 解析研报 PDF）
pip install -r requirements.txt

# 2. 验证取数（贵州茅台）
python3 scripts/akshare_fetch.py --ticker 600519

# 3. 在项目根启动 Claude Code，让主 agent 出纪要
claude
# 然后输入：对 600519 出公司速览和财报摘要
```

**解读自己上传的研报 PDF：**

```bash
# 把研报放到对应公司目录（或手动拖进去）
node scripts/ingest-docs.ts --ticker 600519 --src ~/Downloads/某券商-茅台深度.pdf
# 启动后输入：用 research-report skill 解读 data/raw/600519/ 下的研报
claude
```

> 主 agent 直接 Bash 调 `python3 scripts/akshare_fetch.py` 取数、`python3 scripts/parse_pdf.py` 解析 PDF，无需 Node/MCP。`.mcp.json` 仅预留给未来的外部系统（Wind/券商库/飞书/Notion）。TS 辅助脚本（ingest-docs/build-index/render-chart）用 Node ≥ 23.6 直接 `node scripts/xxx.ts` 运行。

产出写在 `outputs/memos/<代码>-<场景>-<日期>.md`。

## 结构

| 路径 | 作用 |
|------|------|
| `CLAUDE.md` | 业务主 agent + 软性 harness：角色、边界、编排工作流、能力归属、文件规则 |
| `.mcp.json` | 预留给未来外部系统的 MCP 配置（当前内部脚本直接 Bash 调用，无内部 server） |
| `docs/agent-skill-matrix.md` | agent–skill 白名单矩阵（单一事实来源） |
| `.claude/agents/data-collector.md` | 子 agent：一次性收集行情/财务/公告/新闻+本地原文，清点素材包 |
| `.claude/agents/filing-reader.md` | 子 agent：精读 `data/raw/` 的财报/公告 |
| `.claude/agents/news-analyst.md` | 子 agent：akshare 新闻 + WebSearch 时间线与影响分析 |
| `.claude/agents/risk-checker.md` | 子 agent：六类风险框架独立排查 |
| `.claude/skills/company-brief/` | 公司速览方法论 |
| `.claude/skills/earnings-summary/` | 财报摘要方法论 |
| `.claude/skills/industry-compare/` | 行业/可比公司横向对比方法论 |
| `.claude/skills/risk-checklist/` | 公司风险系统化梳理方法论 |
| `.claude/skills/memo-writer/` | 研究纪要生成（结构与来源规范）方法论 |
| `.claude/skills/research-report/` | 研报获取→解析→阅读理解方法论（支持上传 PDF）|
| `scripts/akshare_fetch.py` | 取数 CLI：行情 / 财务摘要 / 公告 / 新闻 → JSON |
| `scripts/parse_pdf.py` | PDF 分层解析：text(pypdf)/docling/auto，保留页码/章节/表格，供研报/财报解读 |
| `scripts/ingest-docs.ts` | 导入原文到 `data/raw/<代码>/` 并维护清单 |
| `scripts/build-index.ts` | 扫描 `data/raw` 建本地关键词索引 → `data/index/` |
| `scripts/render-chart.ts` | 生成价格走势 SVG（取数复用 akshare_fetch.py）|
| `data/raw/` | 原始资料（只读，不入库），按 `data/raw/<代码>/` 分公司 |
| `data/index/` | 本地检索索引缓存（不入库）|
| `outputs/{memos,comparisons,risk-lists}/` | 纪要 / 行业对比 / 风险清单产出 |
| `evals/` | 批跑与评估：golden-set.jsonl + rubric.md + score.py（确定性评分）+ run_evals.py（批跑） |
| `docs/` | 项目思路与演示脚本 |

## Harness（软 + 硬双层）

prompt 约束（`CLAUDE.md` + `agents/*.md`）为主、code 权限（`settings.json` allow/deny）兜底，覆盖轻量 Harness 四件套：**Context**（过程数据 → `data/processed/`）、**Memory**（研究台账 → `docs/research-log.md`）、**Trace**（产出末尾「执行记录」块）、**Output**（`outputs/` 三目录）。详见 `docs/project-notes.md`。

## 边界

- 只做研究辅助，不给买卖建议、目标价、仓位建议。
- 所有财务/行情数字可溯源到 AKShare 或原文；拿不到就标"未获取"，不编造。

详见 `docs/project-notes.md`（设计取舍）与 `docs/demo-script.md`（演示脚本）。
