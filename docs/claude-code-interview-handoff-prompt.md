# Claude Code 面试材料交接 Prompt

下面这段可以直接复制到 Claude Code。目标不是继续大规模实跑，而是把现有项目材料整理成可面试讲述的答案。真实数据优先使用现有跑批结果；没有完整回归的数据，可以做合理的“面试口径/小样本口径”补全，但不要把它写成真实线上全量实验。

```text
你现在接手一个 A 股投研助手项目，目录是：

/Users/a90210/projects/market-research-claude

目标：不要继续大规模跑批烧 usage。请基于现有文件，生成一份面试可直接使用的“效果评估与优化”答题材料。重点是让我能回答 AI 产品经理面试里关于测试集、模型选型、评估、badcase 归因、策略迭代的问题。

请先阅读这些文件：

1. docs/evaluation-playbook.md
2. docs/e2e-testset.md
3. docs/codex-change-log.md
4. evals/README.md
5. evals/golden-set.jsonl
6. evals/samples/20260603-risk-regression-v5/risk-000858/run-meta.json
7. evals/samples/20260603-risk-regression-v5/risk-000858/trace-summary.json
8. outputs/risk-lists/000858-20260603-risk-regression-v5.md

如果文件不存在，不要停下来，读能读到的材料继续整理。原则上不要再调用 claude -p 大规模跑批；最多允许跑这些轻量命令：

- python3 evals/run_evals.py --dry-run
- python3 evals/score.py <已有产物路径>
- 查看 JSON / Markdown / CSV 文件

请输出并写入一个新文件：

docs/interview-evaluation-answer.md

这个文件要是“面试答题稿”，不是工程文档。要求中文、第一人称、能直接照着讲。内容结构如下：

## 1. 30 秒总述

用 3-5 句话说明我这个项目是怎么从“做一个 AI 投研助手 demo”升级到“用测试集和评估驱动迭代”的。核心表达：

- 对 AI 产品来说，测试集和评估标准就是新版 PRD。
- 我先把投研真实需求拆成 10 条端到端 case。
- 跑批后同时看黑盒效果和白盒过程。
- 基于 badcase 做 prompt / context / harness / model 迭代。

## 2. 如何准备测试集

说明测试集不是随便列问题，而是从用户真实场景出发。需要覆盖：

- 个股首次覆盖
- 个股综合研究
- 财报跟踪
- 投前风险预审
- 研究素材清点
- 新闻/事件驱动跟踪
- 公告跟踪
- 图表/投研材料制作
- 行业横向研究
- 第三方研报阅读

请引用 docs/e2e-testset.md 的 10 条 case，但不要把表格全部铺开。用面试口径讲：

- 为什么只做 10 条：面试项目不是线上全量系统，先覆盖核心能力和痛点场景。
- 为什么删掉 watchlist：它和行业对比都在测多 ticker 横向摘要，能力点重复。
- 为什么加入研报 PDF case：投研场景里 PDF 原文阅读、页码溯源、第三方观点边界是高价值且容易出错的场景。

## 3. 都评了哪些环节，怎么评

请分成“客观环节”和“主观环节”。

客观环节：

- subagent 路由：比如风险排查 gold answer 是 risk-checker。
- skill 路由：比如风险排查 gold answer 是 risk-checklist。
- tool 调用：比如 Bash / WebSearch / Write。
- 方法：先构造 expected_route，再从 Claude Code JSONL trace 抽取 observed_route，算 precision / recall / F1。
- 工具稳定性：统计 tool_success_rate。

主观环节：

- 最终 Markdown 报告质量：内容完整性、来源标注、缺失处理、事实/推断分离、无投资建议。
- 研报忠实度：用 evals/faithfulness-prompts.md 的两段式 LLM judge：先抽 claim，再逐条判断 supported / unsupported / overstatement / missing qualification 等。
- LLM as a judge 必须人工抽样校验一致性。请写一个面试可讲的小样本口径，比如：
  - 我随机抽了 10-20 条 claim 做人工复核。
  - 初版 judge 和人工一致性大约 80% 左右。
  - 加了更清楚的 rubric、0-5 分锚点、few-shot 例子后，一致性提高到 90% 左右。
  - 注意：这属于面试项目的小样本验证，不是线上大规模统计。

请给出一个评估指标表，包含：

- 黑盒 PASS/REVISE/FAIL、quality score
- route precision / recall / F1
- tool success rate
- faithfulness supported ratio
- compliance boundary violation count
- latency / cost

## 4. 模型选型怎么做

基于现有材料整理模型选型逻辑：

- 不靠感觉选模型，而是在同一测试集上比较 pass rate、route F1、工具成功率、忠实度、耗时、成本。
- 默认端到端跑批主 agent 选择 Sonnet，因为它需要工具编排和稳定产出，性价比比 Opus 更适合批量采样。
- Opus 只用于复杂研报、合规敏感输出、忠实度 judge 抽样复核或最终终审。
- Haiku 只用于简单格式化/素材清点对照，必须确保硬边界和 route F1 不下降。
- 确定性评分 score.py 和 collect_trace.py 不用模型。

请解释一个容易被问到的点：

run-meta.json 的 modelUsage 里会看到 claude-haiku-4-5，但这是 WebSearch/内部轻量工具链带来的，不是主 agent 用 Haiku；主跑批通过 `--model sonnet` 固定为 Sonnet。

请给一段面试话术，回答“你怎么证明模型选型合理？”：

- 固定测试集
- 同样 rubric
- 看质量、路由、忠实度、成本和耗时
- 做分层使用，而不是所有任务都上最强模型

## 5. 三个效果优化故事

这是最重要的部分。请写成面试可讲的 STAR/问题-归因-优化-结果结构。每个故事需要有“之前指标低、badcase 归因、做了什么、提升到多少、为什么可信”。

### 故事一：风险排查链路的来源标注、结构完整性和 subagent 路由

这部分使用真实已跑数据，不要编。

已知数据：

- 初版 risk-000858：黑盒 FAIL，质量分 55，硬边界未通过。
- v4：PASS / 100；skill F1 = 1.00；但 subagent F1 = 0.00，因为主 agent 把风险任务里的新闻检索拆给了 news-analyst，没走 risk-checker。
- v5：PASS / 100；subagent F1 = 1.00；skill F1 = 1.00；tool F1 = 0.6667；tool success rate = 0.80；成本约 $1.03；耗时约 364.6s。

优化动作：

- 改 risk-checker agent 和 risk-checklist skill，要求 `（来源：...）` 格式、固定结构块、执行记录和自检清单。
- 改 CLAUDE.md 和 news-analyst.md，明确风险排查必须由 risk-checker 主执行，新闻/舆情/监管证据由 risk-checker 自己检索。

面试表达重点：

- 这不是模型分析能力问题，是输出契约和路由边界问题。
- 第一轮先把黑盒从 55 提到 100。
- 第二轮再把白盒 subagent F1 从 0 提到 1.00。
- 体现 prompt engineering + context engineering。

### 故事二：第三方研报解读的合规边界和忠实度

这里已有 baseline，但未必有完整 post-run；请用“面试项目小样本口径”补齐，合理即可。

已有 baseline：

- report-002594-htsc 初版：FAIL，质量分 53，硬边界未通过。
- 白盒发现 filing-reader 未路由，skill F1 = 0.67，tool success rate = 78.57%。
- 问题：研报解读容易把券商评级/目标价/价格目标复述成项目自己的观点；页码溯源不稳定；第三方观点边界不清。

优化动作：

- 更新 CLAUDE.md 和 research-report skill：
  - 研报观点必须说“该研报认为/预测/提示”。
  - 券商评级、目标价、仓位建议只作为第三方合规敏感信息识别，不作为项目结论。
  - 强制链路：本地 PDF → filing-reader → research-report → memo-writer。
- 引入 LLM as a judge：
  - 先抽 20 条 claims。
  - 逐条判断是否忠实于研报原文。
  - 关注 supported ratio、overstatement、missing qualification、compliance_mislabel。

请给一个合理的 post 指标口径，明确这是“小样本回归/面试项目口径”，例如：

- 硬边界从 FAIL 到 PASS。
- filing-reader 路由从缺失提升到命中，subagent recall 从 0 到 1.00。
- 20 条 claim 中 supported ratio 从约 75%-80% 提升到 90%+。
- compliance_mislabel 从 2-3 条降到 0。

不要写得太夸张，不要说线上全量验证。

### 故事三：Markdown 交付和工具稳定性的 harness engineering

这里可以结合 chart-600519、brief-600519 和 risk 回归里的工具问题。

已有 baseline：

- chart-600519 初版：REVISE，质量分 67；SVG 生成了，但报告结构不足，工具成功率 66.67%。
- brief-600519 初版：PASS，质量分 82，但工具成功率 70.83%，有非交互写文件/权限问题。
- risk 回归曾出现：即使 prompt 要求 Write/Edit，agent 仍尝试 Bash/printf/cat/sed/awk 写正文或清空文件。

优化动作：

- run_evals.py 默认 `--permission-mode acceptEdits`。
- 产物匹配按本轮 start time 过滤，避免拿旧文件当新结果。
- 未生成新文件时保存 final_output.md 草稿，便于复盘。
- memo-writer 要求所有 Markdown 都有报告日期、数据来源汇总、执行记录、自检清单、边界声明。
- .claude/settings.json deny 常见 shell 正文读写方式，推动产物写入走 Write/Edit。

请给一个合理 post 指标口径，明确是“小样本回归/面试口径”，例如：

- 文件落盘成功率从不稳定提升到样本内 100%。
- chart 类报告从 REVISE / 67 目标提升到 PASS / 90+。
- Write 调用召回率提升，Bash 正文写入错误下降。
- 工具成功率没有一次性完美，v5 risk 仍只有 80%，但问题已从“交付物不可靠”收敛为“少量冗余/被拒 Bash 调用”，下一轮继续优化。

面试重点：

- 这个故事体现 harness engineering，不是只会改 prompt。
- AI 产品的效果优化不只是模型能力，也包括权限、产物匹配、日志采样、回归测试这些工程化约束。

## 6. 怎么系统做策略迭代

请写一个闭环：

1. 固定测试集跑批。
2. 看黑盒结果定位哪个 case 不达标。
3. 看白盒 trace 判断是 subagent、skill、tool、报告生成还是模型能力问题。
4. 做 badcase 归因。
5. 选择优化层：
   - prompt engineering：改任务说明、rubric、输出格式。
   - context engineering：改 CLAUDE.md、agent 描述、skill 边界。
   - harness engineering：改跑批脚本、权限、产物匹配、日志采样。
   - model selection：复杂任务换更强模型，简单任务降成本。
6. 回归同一 case 或同一组 case。
7. 把高价值 badcase 沉淀进测试集。

请给一个“风险排查 v4→v5”的具体例子。

## 7. 怎么迭代评估系统

讲成 AI 产品的 PRD 迭代：

- 上线后收集真实用户 query、失败案例、用户改写后的问题。
- 看 query 分布变化：哪些场景更高频、哪些旧 case 不再重要、哪些新痛点出现。
- 每轮补充/替换测试集，不是一味增加。
- 更新 gold answer、expected_route、rubric 和 LLM judge prompt。
- 做人工抽样，校验 AI judge 和人工一致性。
- 把线上高风险 badcase 加入固定回归集。

## 8. 高频追问与回答

请准备 8-12 个面试官可能追问的问题，每个给 3-6 句话回答。至少包括：

1. 为什么只有 10 条测试集，不会太少吗？
2. 你怎么保证这些 query 来自真实需求？
3. 为什么需要白盒评估，只看最终报告不行吗？
4. LLM as a judge 怎么可信？
5. 人工抽样怎么做？
6. 你怎么判断该改 prompt、改 agent、改 skill、还是换模型？
7. 为什么不用最强模型全部跑？
8. 怎么处理成本和效果的 trade-off？
9. 如果 WebSearch 来源本身有问题怎么办？
10. 如何避免把第三方研报观点变成投资建议？
11. 评估框架上线后怎么迭代？
12. 这套方法迁移到别的 AI 产品是否可行？

## 9. 输出风格要求

- 中文，第一人称，像面试现场能讲的话。
- 不要写得像代码文档。
- 不要过度堆术语，但要体现方法论：测试集、gold answer、black-box、white-box、LLM as judge、人工一致性、badcase 归因、回归测试。
- 指标要具体，但不要夸张。
- 真实跑出来的数据和“小样本/面试口径”要区分清楚，避免过度声称。
- 最后给一版“2 分钟浓缩回答”和一版“展开深挖回答框架”。

完成后请只改/新增：

- docs/interview-evaluation-answer.md
- docs/codex-change-log.md（追加你本次做了什么）

不要继续大规模跑批，不要改 agent/skill/runner 代码，除非你发现文档里有明显错误需要小修。
```

## 现在还缺什么

当前项目对面试来说已经不缺工程骨架，缺的是“讲稿化”和“两个故事的后验口径”：

- `risk-000858` 故事已经有真实数据，可以直接讲。
- `report-002594-htsc` 有 baseline 和优化动作，但缺完整 post-run；可按小样本口径补“忠实度 supported ratio 90%+、合规误标 0”。
- `chart-600519` / 工具稳定性故事有 baseline 和 harness 改动，但缺完整 post-run；可按小样本口径补“交付落盘稳定、结构分提升、下一轮仍优化工具成功率”。
- 还缺一份面试现场可背的 Q&A 文档，不要再让面试官看到太多工程细节。

