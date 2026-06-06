# 项目笔记：思路与取舍

## 定位

二级市场投研"套壳"插件。核心判断：投研里的**资料收集、财报阅读、纪要撰写**是高度可模块化的重复劳动，适合用 agent + skill 固化方法论来提效。第一版聚焦一个足够具体的场景——**A 股单家公司速览 + 财报解读**——而不是泛泛做一个"投研大平台"。

## 为什么是项目级配置，而不是独立 MCP / plugin

- Claude Code 本身就是 CLI，入口是项目根目录运行 `claude`，不需要自己写 `src/cli/index.ts`。
- v1 的"套壳"= 给 Claude Code 准备一套项目级 `CLAUDE.md` + `.claude/agents` + `.claude/skills` + 取数脚本 + 资料/产出目录。先把闭环跑通，再考虑是否封装成可分发 plugin。

## 数据源取舍

- **专业终端（Wind / Bloomberg）**：年费几十万，不现实，排除。
- **AKShare（开源免费）**：A 股行情、财务摘要、公告覆盖最全，作为 v1 主数据源。
- **研报**：免费来源少；不强求全量，可做"研报获取→解析→阅读理解"的小场景，未来封装成一个 skill。
- **券商内部数据接口**：真实项目中若有，可改造为 MCP / CLI 接入。**v1 不真实现**，仅在叙事与 `.env.example` 中预留设计位（`BROKER_DATA_ENDPOINT`），体现架构考虑。

## Harness：软性为主

以 prompt 约束为主、code 兜底，落在两层：
- **项目级约束** → `CLAUDE.md`：角色、边界（不荐买卖、数字可溯源）、工作流、每步自检、**收尾例程**。
- **agent 级约束** → 各 `agents/*.md`：单个 agent 的职责、自检清单、完成后回报。
- **code 兜底** → `.claude/settings.json` 权限 allow/deny（如禁写 `data/raw`），与 prompt 互补。

功能上覆盖轻量 Harness 四件套：
- **Context**（上下文整理）→ 取数原始 JSON 存 `data/processed/`，可复核/复用。
- **Memory**（记忆）→ `docs/research-log.md` 研究台账，跨 run 可查。
- **Trace**（日志）→ 每份产出末尾「执行记录」块（工具/数据截止/未获取项/错误降级）。
- **Output**（输出保存）→ `outputs/{memos,comparisons,risk-lists}/` + 命名规范。

汇报时的表述：说明做了哪些 harness 设计、解决了什么问题（越界给建议、乱写文件、数字无源、过程不可复核）即可——实现方式（代码 vs prompt）没有高下之分。

## v1 范围与刻意不做的（YAGNI）

**已做（全量按文档树）**：CLAUDE.md harness（软+硬双层，覆盖 Context/Memory/Trace/Output 四件套）；5 个 agent（market-researcher、data-collector、filing-reader、news-analyst、risk-checker）；6 个 skill（公司速览、财报摘要、行业对比、风险清单、纪要生成、研报解读）；Python 脚本（akshare_fetch 取行情/财务/公告/新闻 + parse_pdf 提取研报 PDF）+ WebSearch 定性补充；2 个 MCP server（market-data：get_market_data + get_stock_news；research-files：search_files/read_raw_file/read_table/read_pdf）；3 个 TS 脚本（ingest-docs / build-index 含 PDF 索引 / render-chart）；本地索引 data/index；研究台账 research-log；evals（golden-set + rubric）。

**研报解读（文档点名的小场景）**：用户把研报 PDF 放进 `data/raw/<代码>/`（或 ingest-docs 导入）→ `parse_pdf.py`(pypdf) 提取文本 → `research-report` skill 抽取投资逻辑/假设/预测/估值/催化剂/风险，并与 akshare 数据交叉核对。研报为第三方观点，不复述其买卖建议作为本项目结论。

**设计说明**：
- `market-data` MCP server **封装** `akshare_fetch.py` 而非用 TS 重写——akshare 是 Python 库，保证数据单一来源、不维护两套取数逻辑。
- `build-index` 为**轻量关键词索引**（非向量嵌入），无外部依赖即可跑；后续若需语义检索可替换为向量库。

**仍延后（YAGNI）**：事件驱动/实时推送场景、IM 增强、打包成可分发 plugin、向量嵌入检索。跑通后再按"做完任务 → 让 AI 沉淀成新 skill"迭代。
