# Agent–Skill 白名单矩阵

本文件是"哪个 agent 能调用哪些 skill"的**单一事实来源**。目的：把过去靠 prompt 软约束的调用关系，变成显式白名单——减少不确定性，也便于审计。

约定：每个 agent 的 `skills:` frontmatter 字段必须与本表一致；未列出的 skill 视为该 agent 不可调用。只有持有 `Skill` 工具的 agent 才可能调用 skill（见 `tools:` 字段）。

## 矩阵

| Agent | 类型 | 持有 Skill 工具 | 可用 skill | 说明 |
|-------|------|:--:|------|------|
| **主 agent**（`CLAUDE.md`） | 业务主 agent | 是 | `company-brief`、`earnings-summary`、`industry-compare`、`research-report`、`memo-writer` | 套用方法论并用 memo-writer 汇总；不直接做 `risk-checklist`（交 risk-checker） |
| `risk-checker` | 专项执行 | 是 | `risk-checklist` | 风险排查的执行载体，仅此一个 skill |
| `data-collector` | 专项执行 | 否 | （无） | 纯收集与清点，不套方法论 |
| `filing-reader` | 专项执行 | 否 | （无） | 纯原文抽取，方法论由主 agent 处理 |
| `news-analyst` | 专项执行 | 否 | （无） | 纯新闻梳理与影响分析 |

## skill 一览（方法论层）

| Skill | 归属 | 专属资产 |
|-------|------|----------|
| `company-brief` | 主 agent | — |
| `earnings-summary` | 主 agent | — |
| `industry-compare` | 主 agent | `templates/compare-table.md` |
| `research-report` | 主 agent | `extraction-schema.md` |
| `memo-writer` | 主 agent | `templates/memo-structure.md` |
| `risk-checklist` | risk-checker | `scoring.md` |

## 维护

- 新增/调整某 agent 的 skill 权限时：先改本表，再同步该 agent 的 `skills:` frontmatter。
- 给某 agent 放开 `Skill` 工具前，确认本表已列出它被允许的 skill，避免"有 Skill 工具就能调所有 skill"的软约束漏洞。
