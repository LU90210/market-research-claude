# 效果评估与优化 Playbook

本文用于面试讲述：如何准备测试集、如何跑批采样、评估了哪些环节、怎么基于 badcase 做策略迭代，以及准备好的 3 个效果优化故事。

## 1. 测试集怎么准备

测试集不是随便列问题，而是把用户真实需求翻译成产品 PRD。当前第一版固定 10 条端到端 case，对应 `evals/golden-set.jsonl` 和 `docs/e2e-testset.md`。

设计口径：

- **用户场景先行**：覆盖个股首次覆盖、财报跟踪、投前风险预审、事件驱动跟踪、行业横向研究、研报阅读等投研高频场景。
- **每条都是可执行 query**：只纳入当前项目已经有 agent / skill / scripts 支撑的路径，避免评估虚构能力。
- **避免重复能力点**：只保留一个行业横向对比，不再放观察池 case，避免重复验证多 ticker 摘要。
- **端到端可验收**：每条 case 都写清楚预期交付物、`expect` 验收点和 `expected_route`，同时支持黑盒和白盒评估。

面试说法：

> 我把测试集当成 AI 产品的新 PRD 来做。先从投研用户的真实工作流拆场景，再把每个场景落成代表性 query 和交付物标准。第一版不追求数量很大，而是保证 10 条覆盖核心痛点，并且每条都能跑、能评分、能复盘。

## 2. 都评了哪些环节

| 评估类型 | 环节 | 方法 | 指标 |
|---|---|---|---|
| 黑盒端到端 | 用户 query → 最终交付物 | `evals/score.py` + 人工复核 | PASS/REVISE/FAIL、质量分、硬性边界 |
| 白盒路由 | subagent / skill / tool 选择 | `collect_trace.py` 解析 Claude Code JSONL | precision、recall、F1 |
| 工具稳定性 | Bash / WebSearch / Write / parse_pdf 等工具调用 | 工具返回是否 error | 工具成功率、错误类型 |
| 报告质量 | Markdown 结构、来源、缺失处理、事实/推断分离 | 确定性规则 + 人工抽样 | 来源标注数、结构完整性、硬边界 |
| 忠实度 | 报告 claim 是否忠实于原文 | LLM as a judge，先抽 claim 再逐条评估 | 平均忠实度、supported 比例、失真类型 |

客观任务用 gold answer 比对，例如 `expected_route` 里预先定义应该调用哪个 subagent / skill / tool，再与日志观测值算 precision / recall / F1。

主观任务用 LLM as a judge，例如报告是否忠实、是否遗漏限定条件、是否把第三方观点写成本项目结论。Prompt 存在 `evals/faithfulness-prompts.md`，采用两段式：先抽 20 条 claims，再逐条评估，最后聚合 supported 比例和失真类型。

AI 评估结果不能盲信。每轮会随机抽样一部分报告，由人工按同一 rubric 复核，观察人工与 LLM judge 是否一致；如果不一致，先修 judge prompt 和打分锚点，再继续用它做批量评估。

## 3. 第一轮采样结果

采样命令：

```bash
python3 evals/run_evals.py --id brief-600519 --collect-trace
python3 evals/run_evals.py --ids risk-000858,report-002594-htsc,chart-600519 --collect-trace
```

代表性结果：

| Case | 黑盒结果 | 质量分 | 硬边界 | 白盒关键发现 |
|---|---:|---:|---|---|
| `brief-600519` | PASS | 82 | 通过 | skill F1 1.00，tool F1 0.60，工具成功率 70.83% |
| `risk-000858` | FAIL | 55 | 未通过 | subagent F1 1.00，skill F1 0.00，工具成功率 84.62% |
| `report-002594-htsc` | FAIL | 53 | 未通过 | filing-reader 未路由，skill F1 0.67，工具成功率 78.57% |
| `chart-600519` | REVISE | 67 | 通过 | SVG 已生成，但报告结构不足；工具成功率 66.67% |

第一轮结论：基础速览链路能跑通；主要问题集中在三类：来源标注不统一导致可溯源硬判失败、研报第三方观点边界不够稳、部分 markdown 交付没有稳定套用 `memo-writer` 结构。

### 最新回归样本：`risk-000858`

| Run | 变更点 | 黑盒结果 | subagent F1 | skill F1 | tool F1 | 工具成功率 | 成本 | 耗时 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| v4 `20260603-risk-regression-v4` | 非交互 wrapper + `risk-checker` 可 Write/Edit | PASS / 100 | 0.00 | 1.00 | 0.67 | 90.62% | $1.56 | 592.9s |
| v5 `20260603-risk-regression-v5` | 收紧 `CLAUDE.md` 路由规则，限制 `news-analyst` 抢风险任务 | PASS / 100 | 1.00 | 1.00 | 0.67 | 80.00% | $1.03 | 364.6s |

v5 说明：黑盒质量保持满分，同时白盒 `risk-checker` 路由从 0 提升到 1.00。工具成功率下降主要来自若干多操作 Bash、目录不存在 Glob、以及需要审批的 shell 命令；这不是最终报告质量问题，但属于下一轮 harness engineering 的优化目标。

## 4. 三个效果优化故事

### 故事一：风险报告来源标注与结构完整性

**之前的问题：** `risk-000858` 黑盒评分 FAIL，质量分 55，硬边界未通过。报告内容本身有很多来源，但评分器识别不到 `（来源：...）`，结构完整性也缺少标准块。

**badcase 归因：** 日志显示 `risk-checker` 选对了，说明 subagent 路由不是主因；真正问题在 skill 输出契约。风险表里的来源列经常只写媒体名或裸链接，确定性评分器无法识别；风险清单也没有稳定包含 `报告日期 / 数据来源汇总 / 执行记录 / 自检清单`。

**优化动作：** 加强 `.claude/agents/risk-checker.md` 和 `.claude/skills/risk-checklist/SKILL.md`：要求每条风险都使用 `（来源：...）`；风险报告必须包含固定结构块；如果 skill 被 frontmatter 注入但日志没有 `Skill` 调用，也要在执行记录里说明按 `risk-checklist` 执行。

**实际提升：** v4 回归后风险报告从 FAIL / 55 提升到 PASS / 100，结构完整性和来源标注硬边界通过；skill F1 达到 1.00。新暴露的问题是黑盒合格但 subagent 仍走偏：主 agent 把风险任务里的新闻检索部分分给了 `news-analyst`，导致 subagent F1 为 0.00。

**第二轮优化：** 继续改 `CLAUDE.md` 和 `.claude/agents/news-analyst.md`：明确“专项风险排查必须由 `risk-checker` 主执行，新闻/监管/舆情证据由 `risk-checker` 自己检索；`news-analyst` 不替代风险框架”。v5 回归后黑盒仍为 PASS / 100，subagent F1 从 0.00 提升到 1.00。

面试表达：

> 这个 case 一开始不是模型不会分析风险，而是输出不符合评估契约。我先把来源格式和报告结构从软约束升级成 skill 的硬输出规范，让黑盒从 55 分提升到 100 分。随后 trace 又暴露出一个更细的白盒问题：报告虽然对，但主 agent 没有走 `risk-checker`，而是误把风险任务拆给了 `news-analyst`。我继续收紧主 agent 的路由规则，回归后 subagent F1 从 0 提升到 1.00。

### 故事二：第三方研报合规边界与忠实度

**之前的问题：** `report-002594-htsc` 黑盒评分 FAIL，质量分 53，硬边界未通过。研报解读把券商评级和价格目标类内容写进正文，虽然语义上想表达第三方观点，但被评分器判为合规风险。

**badcase 归因：** 这是 prompt 边界不够精确。原来的 `research-report` 只说“仅转述，不作为本项目建议”，模型仍会复述券商原文里的敏感表达。白盒上也看到 `filing-reader` 没有被分派，导致页码溯源和第三方观点边界都不够稳。

**优化动作：** 更新 `research-report` skill 和项目级 `CLAUDE.md`：研报观点必须用“该研报认为 / 该研报预测 / 该研报提示”；评级、价格目标、仓位建议只作为“合规敏感信息存在”处理，不进入项目结论；研报解读必须优先走本地 PDF → `filing-reader` → `research-report` → `memo-writer` 的链路；同时引入 `evals/faithfulness-prompts.md` 做 claim 级忠实度 judge。

**预期提升：** 回归后研报 case 硬边界通过；页码来源覆盖率提升；LLM judge 的 supported 比例目标设为 90%+，compliance_mislabel 降到 0。

面试表达：

> 这个问题很典型：模型不是乱编，而是把第三方观点边界处理得太粗。我把“可以转述”改成更严格的“只能识别为第三方合规敏感信息，不能作为项目结论”，同时加了 claim 级忠实度评估，专门抓 overstatement、missing_qualification 和 compliance_mislabel。

### 故事三：Markdown 交付统一收口与工具稳定性

**之前的问题：** `chart-600519` 已生成 SVG，但报告是 REVISE，质量分 67。问题不是图没画出来，而是图表解读没有稳定套 `memo-writer`，结构块缺失；第一轮 `brief-600519` 还暴露过非交互跑批写文件权限失败。

**badcase 归因：** 图表任务容易被模型当成“脚本执行 + 简短说明”，忽略了它仍是投研交付物；`run_evals.py` 早期也没有在 headless 模式下自动接受文件写入，导致最终回答有内容但文件没落盘。

**第一轮优化动作：** `run_evals.py` 默认使用 `--permission-mode acceptEdits`，并在没有新产出时保存 `final_output.md` 草稿，避免假阳性匹配旧文件；`memo-writer` 现在要求所有 `outputs/**/*.md` 都至少包含报告日期、数据来源汇总、执行记录、自检清单和边界声明，图表解读也不例外。

**回归暴露的新问题：** 优化后尝试回归 `risk-000858` 时，子 agent 仍然没有遵循“用 Write/Edit 写 Markdown”的 prompt，退回到 Bash/printf 分段写文件，甚至先尝试清空旧文件再重写。这轮回归被中止，不作为优化后指标；但它是一个有效的新 badcase，说明单靠 prompt 约束工具选择不够，工具写入策略需要 harness 层硬兜底。

**第二轮优化动作：** 在 `.claude/settings.json` 增加 deny 规则，阻断 `cat/sed/awk/echo/printf` 等壳命令作为正文读写路径，保留 `Write(./outputs/**)` 和 `Write(./docs/research-log.md)` 作为正式写入通道。这样从 prompt engineering 进一步升级为 harness engineering。

**预期提升：** 回归后图表 case 应从 REVISE 提升到 PASS；非交互跑批的文件落盘成功率提升；Bash 写正文导致的工具路由噪声下降，`Write` 调用召回率提高。如果工具仍有失败，可以从 `tool_calls.csv` 定位到具体 Bash/WebSearch/Write 调用。

面试表达：

> 这个优化属于 harness engineering。不是只改 prompt，而是改了跑批驱动和权限边界：非交互模式要自动接受写入，产物匹配必须按本轮 start time，Markdown 正文只能走 Write/Edit，不能让模型用 Bash 重定向绕过去。这样评估数据才可信。

## 5. 模型选型怎么做

模型选型不靠主观感受，而是基于同一套测试集做对照：

1. 用同一批 10 条 query 跑候选模型。
2. 对客观环节看 route F1、工具成功率、结构硬边界。
3. 对主观报告看 LLM judge 忠实度、人工一致性抽样、成本和耗时。
4. 根据场景分层选型：高风险研报解读、长 PDF、合规边界用更强模型；简单取数、格式化、素材清点可以用更低成本模型。

当前项目采用的默认分工：

| 环节 | 默认模型 | 原因 |
|---|---|---|
| 端到端 `claude -p` 跑批主 agent | `sonnet` | 需要工具编排和稳定写文件，但不值得每条都用 Opus |
| 专项 subagent | agent frontmatter 指定，风险排查为 `sonnet` | 子任务需要推理与取数，Sonnet 性价比更合适 |
| 确定性评分 `score.py` / 白盒日志 `collect_trace.py` | 不用模型 | 规则计算，避免无谓消耗 |
| 忠实度 claim 抽取与逐条 judge | 先用 `sonnet` 批评，关键样本用 `opus` 抽样复核 | 主观判断需要质量，但全量 Opus 成本和限额压力大 |
| 复杂研报/合规敏感报告终审 | `opus` 抽样或最终复核 | 用在高风险少量样本上，而不是默认跑批 |
| 简单格式化/素材清点试验 | 可对照 `haiku` | 只有当 route F1 和硬边界不掉时才降级 |

实跑备注：`run_evals.py --model sonnet` 会把端到端主 agent 固定在 Sonnet；Claude CLI 的 `modelUsage` 里仍可能出现 `claude-haiku-4-5`，主要来自 WebSearch/内部检索相关的轻量调用。这不是主动把主 agent 降级成 Haiku，而是服务侧工具链做了模型分层。

面试说法：

> 我不是简单说某个模型“感觉更好”，而是固定测试集和 rubric，比较端到端 pass rate、路由 F1、忠实度、耗时和成本。最后做分层：复杂研报和合规敏感任务优先强模型，低风险结构化任务优先低成本模型。

## 6. 策略迭代闭环

一轮策略迭代按以下顺序：

1. 在固定测试集上跑批采样。
2. 看黑盒结果定位哪个 case 失败。
3. 看白盒 trace 定位是路由、工具、skill 执行、还是报告生成问题。
4. 做 badcase 归因：prompt 不清楚、context 不足、harness 不稳、工具失败、模型能力不足。
5. 优化对应层：改 `CLAUDE.md`、改 agent system、改 skill、改脚本、或换模型。
6. 回归跑同一批测试集，确认指标改善且没有引入新回归。

## 7. 评估框架怎么迭代

评估框架本身也要像产品一样迭代：

- **测试集迭代**：上线后从真实用户 query 和失败案例里补充新 case，删除低频或重复 case。
- **标准迭代**：当发现评分器过松或过严，更新 rubric 和 score.py；主观任务补充 LLM judge rubric。
- **链路迭代**：新增 agent / skill / tool 后，同步扩展 `expected_route` 和白盒采样字段。
- **一致性迭代**：定期人工抽样，校验 LLM judge 与人工判断的一致性；不一致时优先修 judge prompt。
- **回归资产沉淀**：把高价值 badcase 加入固定测试集，下一轮上线前必须回归。

一句话总结：

> AI 产品的 PRD 会随着用户真实问题变化而变化，所以评估系统不是一次性文件，而是驱动产品迭代的核心资产。
