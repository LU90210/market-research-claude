# evals/ —— 批跑与评估

把产出质量从"手工复查"变成"批跑 → 评分 → 报告"的可持续闭环。

## 文件

- `rubric.md` —— 评分标准：硬性边界（无荐股、边界声明、可溯源）+ 质量维度（可溯源性、结构完整性、事实/推断分离、缺失处理、场景要点覆盖）+ 合格线。
- `golden-set.jsonl` —— 端到端测试集，每行一个 JSON。既是需求定义样本，也是 `claude -p` 批跑输入。核心字段：`id`、`user_scene`、`user_intent`、`task`、`ticker`/`tickers`、`scenario`、`expected_deliverable`、`out_glob`（产出匹配）、`eval_focus`（白盒评估关注环节）、`expect`（应含要点，用于覆盖度核对）。
- `score.py` —— 确定性评分器（规则检查）。
- `run_evals.py` —— 批跑驱动（调 headless `claude -p --output-format json` 生成产出、拿 `session_id`、自动评分，可选采集白盒日志）。
- `collect_trace.py` —— 白盒日志采样：按 `session_id` 导出主 agent / subagent JSONL，生成工具调用、路由指标和工具成功率摘要。
- `faithfulness-prompts.md` —— 主观报告忠实度评估 prompt：先抽 20 条 claims，再逐条做 LLM as a judge。
- `reports/` —— 评分报告输出目录（`<日期>.md`）。
- `samples/` —— 本地采样输出目录（`<run-id>/<case-id>/`），包含日志、trace、tool results、产出副本；按 `.gitignore` 不入库。
- `docs/e2e-testset.md` —— 人类可读的测试集说明，按"用户场景 / 用户意图任务 / 用户 query / 预期交付物"展示。
- `docs/evaluation-playbook.md` —— 面试用评估讲法：测试集准备、评估环节、模型选型、三段优化故事、策略迭代闭环。

## 怎么跑

```bash
# 1) 看任务清单（不实跑）
python3 evals/run_evals.py --dry-run

# 2) 单文件评分
python3 evals/score.py outputs/memos/600519-公司速览与财报摘要-20260601.md

# 3) 批量评分 outputs/ 并写报告
python3 evals/score.py outputs/ --report      # → evals/reports/<日期>.md

# 4) 批跑 golden-set（需本机有 claude CLI）：逐条生成产出并评分
python3 evals/run_evals.py
python3 evals/run_evals.py --id brief-600519  # 只跑一条
python3 evals/run_evals.py --id risk-000858 --model sonnet --collect-trace

# 5) 采样白盒日志（推荐先跑 1-4 条，不要一口气全量）
python3 evals/run_evals.py --id brief-600519 --collect-trace
python3 evals/run_evals.py --ids brief-600519,risk-000858,report-002594-htsc,chart-600519 --collect-trace
```

## 说明

- 第一版测试集共 10 条，覆盖公司速览、财报摘要、风险排查、素材清点、新闻分析、公告摘要、价格图表、行业对比、研报解读。
- `report-002594-htsc` 依赖本地研报 fixture：先确认 `data/raw/002594/20260529-华泰证券-比亚迪-002594-4nm芯片量产，城市智驾平权.pdf` 存在；该文件由 `node scripts/ingest-docs.ts --ticker 002594 --src "<PDF路径>"` 导入，按 `.gitignore` 规则本地保留、不入库。
- 跑批时使用 `claude -p --output-format json`，返回中的 `session_id` 用于定位 `~/.claude/projects/<项目路径编码>/` 下的 JSONL 日志。
- `run_evals.py` 默认 `--model auto`，当前端到端跑批统一映射到 `sonnet`，避免 Claude CLI 默认使用 Opus 造成过高消耗；如需对照实验可传 `--model opus`、`--model haiku` 或 `--model default`（不显式指定模型）。
- `run_evals.py` 默认传 `--permission-mode acceptEdits` 给 `claude -p`，用于非交互模式下自动接受文件写入；若仍未生成本次新产出，采样目录里的 `final_output.md` 会保存模型尝试写入的报告草稿，并在 `run-meta.json` 标记为草稿评分。
- `--collect-trace` 会生成 `run-meta.json`、`logs/main.jsonl`、`logs/subagents/`、`tool_calls.csv`、`tool_results.jsonl`、`trace-summary.json`、`trace-readable.md`、`final_output.md`。
- `trace-summary.json` 会基于 `golden-set.jsonl` 里的 `expected_route` 计算 subagent / skill / tool 的 precision、recall、F1，并统计工具执行成功率。skill 观测会同时记录 `direct_skill_tool` 和 `mentioned_in_tool_inputs`，用于区分显式 `Skill` 调用和 agent prompt / 工具输入中引用的方法论。
- `score.py` 给的是**确定性规则分**：硬性边界（荐股/声明/来源）可硬判；"场景要点覆盖"等语义维度只做启发式命中，最终质量判定建议人工或另一 Claude 会话读 `rubric.md` 复核。
- 报告忠实度等主观任务建议使用 `faithfulness-prompts.md` 做 LLM as a judge，并随机抽样人工复核 AI 评估一致性。
- 无 `claude` CLI 时，用 `--dry-run` 查看任务，或在 Claude Code 会话里手动执行 task，再用 `score.py` 对产出评分。
