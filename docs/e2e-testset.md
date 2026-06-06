# 端到端测试集（v1）

本测试集是二级市场投研助手的第一版需求定义：用 10 条代表性 query 描述产品需要满足的核心用户场景，并作为 `claude -p` 批跑和后续黑盒/白盒评估的固定样本。

对应机器可跑文件：`evals/golden-set.jsonl`。

## 设计原则

- **覆盖当前可执行能力**：只纳入项目现有 agent、skill、scripts 已经能支撑的任务。
- **避免重复链路**：只保留一条行业对比 case，不再额外放观察池或第二个行业对比，避免重复验证多 ticker 横向摘要。
- **面向评估闭环**：每条 case 都有 `expect` 验收点和 `eval_focus`，便于后续从日志中做白盒评估。
- **保持投研边界**：所有产出都要求来源标注、事实/推断分离、缺失处理和“不构成投资建议”声明。

## 测试集表

| ID | 用户场景 | 用户意图/任务 | 用户 query | 预期端到端交付物 | 主要验证点 |
|---|---|---|---|---|---|
| `brief-600519` | 个股首次覆盖 | 公司速览 | 对贵州茅台（600519）做公司速览，重点看商业模式、估值快照、近期事件 | `outputs/memos/600519-*.md` | 公司速览、行情/估值取数、来源标注 |
| `memo-002594` | 个股综合研究 | 公司速览 + 财报摘要 | 对比亚迪（002594）输出一份公司速览和最新财报摘要 | `outputs/memos/002594-*.md` | 主 agent 综合编排、`memo-writer` 汇总 |
| `earnings-300750` | 财报跟踪 | 财报解读 | 解读宁德时代（300750）最新财报，重点看营收、利润、毛利率、现金流和待验证问题 | `outputs/memos/300750-*.md` | `earnings-summary`、财务字段抽取 |
| `risk-000858` | 投前风险预审 | 风险清单 | 对五粮液（000858）做专项风险排查，按六类风险框架输出 | `outputs/risk-lists/000858-*.md` | `risk-checker` 分派、`risk-checklist` |
| `materials-002594` | 研究准备 | 素材包清点 | 为比亚迪（002594）收集研究素材包，说明拿到了什么、缺什么、来源是什么 | `outputs/memos/002594-*.md` | `data-collector`、缺失处理、来源清点 |
| `news-002594` | 事件驱动跟踪 | 新闻影响分析 | 梳理比亚迪（002594）近 3-6 个月重大新闻，并区分事实和研究含义 | `outputs/memos/002594-*.md` | `news-analyst`、新闻来源、事实/推断分离 |
| `announcement-300750` | 公告跟踪 | 公告摘要 | 根据宁德时代（300750）最近公告和财务摘要，输出事件型研究纪要 | `outputs/memos/300750-*.md` | 公告段取数、失败降级、事件摘要 |
| `chart-600519` | 投研材料制作 | 价格走势图 | 为贵州茅台（600519）生成近 5 日价格走势 SVG，并写一段研究性解读 | `data/processed/600519-price.svg` + `outputs/memos/600519-*.md` | `render-chart.ts`、SVG 生成、图表来源 |
| `compare-baijiu` | 行业横向研究 | 可比公司对比 | 对高端白酒做行业对比：贵州茅台、五粮液、泸州老窖 | `outputs/comparisons/*.md` | `industry-compare`、多 ticker 取数 |
| `report-002594-htsc` | 研报阅读 | 第三方研报解读 | 用 `research-report` 方法解读 `data/raw/002594/` 下的华泰证券比亚迪研报 | `outputs/memos/002594-研报解读-*.md` | PDF 解析、页码溯源、第三方观点边界 |

## 研报 Fixture

研报 case 使用本地导入的固定样本：

- 源文件：`/Users/a90210/Downloads/20260529-华泰证券-比亚迪-002594-4nm芯片量产，城市智驾平权.pdf`
- 项目内位置：`data/raw/002594/20260529-华泰证券-比亚迪-002594-4nm芯片量产，城市智驾平权.pdf`
- 导入方式：`node scripts/ingest-docs.ts --ticker 002594 --src "<PDF路径>"`

`data/raw/*` 按项目规则本地保留、不入库；测试运行前需要确认该 fixture 存在。

## 评估方式

- **黑盒评估**：用 `evals/score.py` 检查硬性边界和结构质量，再人工复核 `expect` 的语义覆盖。
- **白盒评估**：从 Claude Code JSONL 日志中抽取 tool / subagent / skill 调用，观察 `eval_focus` 对应环节是否选对、参数是否合理、工具是否成功。
- **研报特殊边界**：华泰研报中的券商评级和价格目标只能作为第三方研报观点或合规敏感信息转述，不能成为本项目自己的结论。

## 第一轮采样

第一轮不全量跑 10 条，先跑 4 条代表性 case：

| ID | 采样目的 |
|---|---|
| `brief-600519` | 验证基础公司速览、取数、报告生成 |
| `risk-000858` | 验证 subagent 分派和 `risk-checklist` skill |
| `report-002594-htsc` | 验证 PDF 解析、研报观点边界、忠实度风险 |
| `chart-600519` | 验证脚本型工具调用和 SVG 交付物 |

每条 case 的采样目录为 `evals/samples/<run-id>/<case-id>/`，核心文件：

- `run-meta.json`：任务、session_id、产出路径、黑盒评分摘要。
- `logs/main.jsonl` 与 `logs/subagents/`：主 agent 和子 agent 原始日志。
- `tool_calls.csv`：工具调用与工具返回状态。
- `tool_results.jsonl`：后续忠实度评估可用的数据源集合。
- `trace-summary.json`：subagent / skill / tool 的 precision、recall、F1 和工具成功率。
- `trace-readable.md`：人类可读调用链。
- `final_output.md`：最终报告副本。

## 怎么跑

```bash
python3 evals/run_evals.py --dry-run
python3 evals/run_evals.py --id brief-600519 --collect-trace
python3 evals/run_evals.py --ids brief-600519,risk-000858,report-002594-htsc,chart-600519 --collect-trace
python3 evals/score.py outputs/ --report
```
