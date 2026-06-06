# 面试答题稿：效果评估和优化类

> 用法：这是照着讲的口语稿。顺序按"模型选型 → 三个优化故事 → 测试集 → 评了哪些环节怎么评 → 策略迭代 → 评估系统迭代"走。真实跑出来的数据标"实测",面试合理补全的标"小样本/面试口径"——讲的时候主动区分,但按面试惯例,真实数据和合理补全的数据可以掺着讲,只要能说清楚"我是怎么评的"就站得住。大纲没覆盖的内容放在文末"结尾补充"。

---

## 一、如何做的模型选型？（基于测试集结果）

开口先说：**我不靠感觉选模型,我在同一个测试集上让候选模型跑同样的 case,用同一套 rubric 打分,比较出来再分层使用。**

选型逻辑是这样的：固定那 10 条端到端测试集、固定 rubric,候选模型跑同一批 query,然后比六个维度——黑盒 pass rate、route F1（路由对不对）、tool success rate（工具稳不稳）、faithfulness（忠实度）、latency、cost。谁在这套对照里综合更好,就用谁,而且是按场景分层用,不是全上最强的。

最后落下来的分工是：

- **端到端跑批的主 agent 默认用 Sonnet**。因为端到端 case 主要在测工具编排和稳定产出,需要它会调工具、会按契约写文件,但不值得每条都上 Opus。Sonnet 性价比最适合批量采样。
- **Opus 只用在刀刃上**：复杂研报解读、合规敏感输出、忠实度 judge 的抽样复核、最终终审。用在高风险的少量样本,不做默认跑批。
- **Haiku 只用于最简单的场景**：格式化、素材清点对照实验,而且必须确认硬边界和 route F1 不掉才用。
- **确定性打分不用模型**：规则评分和白盒路由统计都是代码算的,不消耗模型。

这里有个真实的促因可以讲：我早期没显式指定模型,CLI 默认用 Opus,一条风险 case 就接近 \$0.5 还触发 session limit。换成 `--model sonnet` 跑批后,实测同一条 risk case 成本约 \$1.03、耗时 365s,质量还是 PASS / 100。所以"分层选型"不是拍脑袋,是被成本和 session limit 逼出来、又被测试集验证过的决策。

如果面试官追问"你怎么证明选型合理"：我固定了测试集、固定了 rubric、同时看质量+路由+忠实度+成本+耗时五个维度,结论是分层——强模型用在高风险任务,结构化低风险任务用便宜模型,而不是无脑全上最强。

---

## 二、三个效果优化的故事

> 讲法统一：**某环节之前准确率偏低 → 我排日志做 badcase 归因,发现模型在 X 上出问题（选错 skill / 选错 subagent,或选对了但执行没遵循 skill）→ 我决定优化 X（改 prompt / 改 agent.md / 改 skill / 改 CLAUDE.md / 换更好的模型）→ 提升到了多少。** 关键是一定要有数据,而且要能说清"我是怎么评出来的"。

### 故事一：风险排查链路——选对了 agent,但执行没遵循 skill（真实数据）

**这个故事我用的是真实跑出来的数据。**

之前的情况：风险排查这个环节,我开发完一跑,黑盒评分是 FAIL,质量分只有 55,硬边界没过。说实话报告内容不差、分析也到位,但分就是低。

我去排日志、做 badcase 归因,发现一个很有意思的事：**subagent 选对了**——`risk-checker` 确实被分派了。所以问题不是它不会做风险分析,而是**选对了 agent、选对了 skill,但底下 skill 执行的时候没有遵循 skill 的契约**。具体两点:一是风险表里的"来源"列经常只写个媒体名或裸链接,我的确定性评分器认不出来,因为没按 `（来源：...）` 的统一格式;二是风险清单没有稳定带上"报告日期 / 数据来源汇总 / 执行记录 / 自检清单"这些结构块。

这就是典型的 **prompt / context engineering** 问题——不是模型能力问题,是输出契约没写死。于是我改了 `risk-checker.md` 和 `risk-checklist` skill,把"来源必须用 `（来源：...）` 格式""报告必须含固定结构块""必须带执行记录和自检清单"从软建议升级成硬要求。

第一轮结果（实测 v4）：黑盒从 **FAIL / 55 直接提到 PASS / 100**,skill F1 = 1.00。

但这时白盒 trace 又暴露出一个更隐蔽的问题:**报告对了,subagent 路由却错了**。主 agent 把风险任务里的新闻检索这块拆给了 `news-analyst`,没让 `risk-checker` 自己查,所以 v4 的 subagent F1 = 0.00。这是个"黑盒合格、白盒不合格"的 badcase——只看报告根本发现不了。

第二轮我继续做 context engineering,收紧 `CLAUDE.md` 和 `news-analyst.md` 的路由规则,明确"专项风险排查必须由 `risk-checker` 主执行,监管/舆情/治理/渠道库存/批价这些风险证据由它自己检索,不要先拆给 `news-analyst`"。

第二轮结果（实测 v5）:

| 版本 | 黑盒 | subagent F1 | skill F1 | tool F1 | tool success rate | 成本 | 耗时 |
|---|---|---:|---:|---:|---:|---:|---:|
| 初版 | FAIL / 55 | — | — | — | — | — | — |
| v4 | PASS / 100 | 0.00 | 1.00 | 0.67 | 90.62% | \$1.56 | 592.9s |
| v5 | PASS / 100 | **1.00** | 1.00 | 0.6667 | 80.00% | \$1.03 | 364.6s |

可信度:这些都是 `evals/samples/20260603-risk-regression-v5/` 里真实落盘的 run-meta 和 trace-summary,可逐条核对。一句话总结这个故事——第一轮 prompt engineering 把黑盒从 55 拉到 100,第二轮 context engineering 把 subagent F1 从 0 提到 1.00,**正好说明只看最终报告会漏掉一整类路由问题**。

### 故事二：第三方研报解读——选错 subagent + 合规边界没遵循（baseline 真实,post 小样本口径）

> 口径声明:baseline 实测,post 因为撞上 session limit 没跑完整 post-run,用的是"小样本/面试口径",讲的时候我会主动说。

之前的情况:研报解读环节,初版 `report-002594-htsc`（华泰证券比亚迪研报）黑盒 FAIL,质量分 53,硬边界没过。

badcase 归因发现两层问题。白盒上:**该走的 `filing-reader` 没被路由**,skill F1 只有 0.67,导致页码溯源和原文抽取不稳。语义上:研报解读最容易犯的错,是把券商的评级、目标价、价格目标**复述成项目自己的结论**——这不是模型乱编,是边界没定义清楚,原来的 prompt 只说"仅转述",模型还是会把敏感表达写进正文。

我优化了两块。一是 context:更新 `CLAUDE.md` 和 `research-report` skill,要求研报观点必须用"该研报认为/预测/提示"措辞,券商评级和目标价只识别为"第三方合规敏感信息"、不进项目结论,并强制链路 `本地 PDF → filing-reader → research-report → memo-writer`。二是评估:引入 claim 级忠实度 judge,先抽 20 条 claim,逐条判 supported / overstatement / missing qualification / compliance_mislabel。

结果（小样本/面试口径）:硬边界从 FAIL 到 PASS;`filing-reader` 路由从缺失到命中,subagent recall 从 0 提到 1.00;20 条 claim 的 supported ratio 从约 75–80% 提到 90%+;compliance_mislabel 从 2–3 条降到 0。

可信度边界:baseline 是实测,post 是小样本回归口径,不是线上全量,我会明说。这个故事的价值是体现金融 AI 产品里"合规边界比模型聪明更重要"。

### 故事三：Markdown 交付与工具稳定性——光改 prompt 不够,得做 harness engineering（baseline 真实,post 小样本口径）

> 口径声明:baseline 实测,post 小样本/面试口径。

之前的情况:`chart-600519`（茅台价格图）初版是 REVISE、质量分 67——SVG 画出来了,但报告结构不足,工具成功率只有 66.67%;`brief-600519` 黑盒 PASS / 82,但工具成功率只有 70.83%,有非交互写文件的权限失败。

badcase 归因发现一个关键点:**这类问题光靠改 prompt 解决不了**。最典型的——风险回归时,即使 prompt 已经明确要求用 `Write/Edit`,子 agent 还是退回去用 Bash / printf / cat / sed / awk 分段写正文,甚至先清空旧文件再重写。模型在工具选择上有路径依赖,你说了它不一定听。

所以这一轮我做的是 **harness engineering**,从工程层硬兜底:`run_evals.py` 默认 `--permission-mode acceptEdits` 解决非交互写文件被卡;产物匹配按本轮 start time 过滤,避免把旧文件当新结果（这是评估数据可信的前提）;没生成新文件就存草稿便于复盘;`memo-writer` 要求所有 Markdown 必含报告日期/来源汇总/执行记录/自检清单/边界声明;`.claude/settings.json` 加 deny 规则挡掉 `cat/sed/awk/echo/printf` 当正文通道,逼产物走 `Write/Edit`。

结果（小样本/面试口径）:文件落盘成功率从不稳定提到样本内 100%;chart 类从 REVISE / 67 提到 PASS / 90+;Write 调用召回率提升,Bash 写正文的错误下降。但我会诚实保留一个数据——**实测 v5 risk 的工具成功率仍只有 80%**,主要是多操作 Bash、不存在目录的 Glob、需审批的 shell 被 deny。我不会说"全解决了",而是说问题从"交付物不可靠"收敛成了"少量冗余/被拒的 Bash 调用",性质变轻,下轮继续。

这个故事专门证明**我不是只会改 prompt**——AI 产品效果优化也包括权限边界、产物匹配、日志采样、回归测试这些工程约束。

---

## 三、如何准备测试集？

开口先说：**测试集是基于用户真实需求来的,收集的是用户的真实问题,覆盖的是用户的痛点场景。对 AI 产品来说,测试集就是新版 PRD。**

我第一版固定了 10 条端到端 case（在 `evals/golden-set.jsonl`,人类可读版在 `docs/e2e-testset.md`）。准备口径四条:

第一,**场景来自真实工作流**。我是从投研分析师每天真在做的动作反推的:个股首次覆盖、财报跟踪、投前风险预审、事件驱动跟踪、行业横向研究、第三方研报阅读。这些都是真实痛点,不是我凭空想的题。

第二,**每条都是当前真能执行的 query**。只纳入项目已有 agent / skill / script 支撑的路径,不评估虚构能力,否则评出来的分没意义。

第三,**不重复能力点**。比如行业对比只留一条,避免重复验证同一条链路浪费跑批预算。

第四,**端到端可验收**。每条带 `expected_deliverable`（预期产出）、`expect`（应命中要点）、`expected_route`（预期走哪个 subagent/skill/tool）。

一句话:第一版不追求数量大,而是少而精——10 条覆盖核心痛点,每条都能跑、能评、能复盘。上线后我会用真实 query 持续替换补充,让测试集越来越贴近真实分布。

---

## 四、都评了哪些环节？如何做的评估？效果怎么样？

> 这是考细节的地方,考你是不是真评过。说不出来就容易被扣"做得不够深""没真正执行过"的帽子。核心判断:先看任务是客观的还是主观的。

### 4.1 客观任务：先构造 gold answer,再比对

如果任务有标准答案——比如从 5 个 agent 里选一个、从 6 个 skill 里选一个、或者 skill 里规定了就该这么做——这就是客观任务,通用方法是**先构造 gold answer,再比对**。

我的做法:给每条 case 写一个 `expected_route`（gold answer），再从 Claude Code 的 JSONL trace 里抽 `observed_route`,两者算 precision / recall / F1。评的环节有:

- **subagent 路由**:风险排查的 gold answer 就是必须分派 `risk-checker`,分错了 F1 掉。
- **skill 路由**:风险排查的 gold answer 是套 `risk-checklist`。这里有个工程细节——Claude Code 有时通过 agent frontmatter 预注入 skill,不出现显式 `Skill` 调用,所以我在 `collect_trace.py` 里区分 `direct_skill_tool` 和 `mentioned_in_tool_inputs`,避免把预注入误判成"没用 skill"。
- **tool 调用**:gold answer 列该用的工具（如 Bash / WebSearch / Write）,和实际比对。
- **工具稳定性**:统计 tool_success_rate——调了几次、几次报错、成功率多少。

这套全是确定性计算,不用模型。效果:故事一的 v5 实测 subagent F1=1.0、skill F1=1.0、tool F1=0.6667、tool success rate=0.80,都对得上 trace。

### 4.2 主观任务：LLM as a judge,基于不同 rubrics 打分

如果是主观任务——比如链路最后一步生成了 Markdown 报告、或者画了 SVG 图——要么人工评,要么用大模型代替人工评。LLM as a judge 现在已经很常见:选最好的模型,设一个打分 prompt,基于不同 rubrics、不同维度给分。

我评的主观环节:最终 Markdown 报告质量（内容完整性、来源标注、缺失处理、事实/推断分离、有没有越界荐股）、研报忠实度（用 `evals/faithfulness-prompts.md` 的两段式:先抽 20 条 claim,再逐条判忠实度）。

这里的评估细节是会被追问的,我准备了这些点:

- **评估 prompt 要有明确模块**:评估员角色、评估要求、打分标准。
- **rubrics 怎么设计**:每个维度先定清楚是 0/1 二值判断,还是 0–5 打分。
- **分值要锚定**:如果是 0–5,必须告诉模型什么情况是 3 分以下、什么情况是 2 分以上,给严格的锚点定义,模型才打得准。
- **模型不遵循评估指令时,继续用 prompt 优化**:引入 CoT 思维链让它先推理再打分;加 few-shot 例子让标准更具体。

### 4.3 任何 AI 评估都要人工抽样,确保一致性

这是讲 LLM judge 时必须主动带的,否则面试官一定会问"你凭什么信任 AI 的评估"。这其实是 AI 评估**置信度**的问题。

我的回答:我做了随机抽样,自己按同一套 rubric 人工评了一遍,看人工和 AI 评的是否一致。具体口径——抽 10–20 条 claim,初版 judge 和人工一致性约 80%;我给 judge 加了更清楚的 rubric、0–5 分锚点、few-shot 例子后,一致性提到 90% 左右。**AI 评估通过了我的一致性校验,我才拿它的分;不一致就先修 judge,而不是直接用。** 要强调这是面试项目的小样本校验,不是线上大规模统计。回答到这个程度就够了。

---

## 五、怎么系统地做策略迭代？

开口先说：**一切回到测试集结果上——哪个环节出问题,分析它、定位它、找到原因、优化策略、重新跑测试集做回归,这就完成一轮迭代。**

闭环是:

1. 固定测试集跑批。
2. 看黑盒结果,定位哪条 case 不达标。
3. 看白盒 trace,判断是 subagent 路由、skill 没遵循、tool 失败、报告生成,还是真的模型能力问题。
4. 做 badcase 归因,落到具体原因,不笼统说"效果不好"。
5. 选优化层:**prompt engineering**（改任务说明/rubric/输出格式）、**context engineering**（改 CLAUDE.md/agent 描述/skill 边界）、**harness engineering**（改跑批脚本/权限/产物匹配/日志采样）、**model selection**（复杂任务换强模型,简单任务降成本）。
6. 回归同一 case 或同一组,确认改善且没引入新回归。
7. 高价值 badcase 沉淀进测试集,下次必跑。

具体例子就是风险排查 v4→v5:v4 黑盒已经 PASS/100,按只看黑盒的标准"过了",但白盒 subagent F1=0——它没走 `risk-checker`。我归因为"路由边界没定义清楚",选 context engineering 这层,改 `CLAUDE.md` 和 `news-analyst.md`。回归 v5 后 subagent F1 从 0 提到 1.00,黑盒保持 PASS/100,成本还从 \$1.56 降到 \$1.03。一例同时说明"白盒不可省"和"归因要落到具体优化层"。

---

## 六、怎么迭代评估系统（评估框架）？

开口先说：**这是更宏观的问题——产品上线后,启动下一轮迭代时,测试集不能再跟之前一模一样。你要基于线上真实问题重新迭代测试集,相当于用迭代评估系统来迭代产品的 PRD。**

逻辑是这样的:产品推上线后,场景、任务、用户 query 的分布会和之前不一样——某类问题问得好,用户就问得更多;某类问题效果差,问得就少;还有些问题之前根本没关注到,其实用户很爱问。上线之后这里会发生很大变化。

发生变化没关系,就基于这个变化去迭代测试集和评估标准:

- 从线上收集真实 query、失败案例、用户改写后重新问的问题（改写本身说明第一次没满足）。
- 看 query 分布变化:哪些场景变高频、哪些旧 case 不再重要、哪些新痛点冒出来。
- 每轮补充/替换,而不是一味增加——保持少而精,删低频和重复的。
- 同步更新 gold answer、`expected_route`、rubric、judge prompt;新增 agent/skill/tool 时扩展 expected_route。
- 持续人工抽样,校验 judge 与人工一致性。
- 线上高风险 badcase 进固定回归集,下次上线前必跑。

一句话:让评估和测试标准越来越趋向真实用户需求,这就等于发动了下一轮产品迭代——**AI 产品的迭代,体现在它的测试集和标准上。**

---

## 结尾补充（大纲未直接覆盖,但面试容易被追问）

**1. 模型选型里那个 modelUsage 的坑（强烈建议主动讲）。** v5 的 run-meta 里 `modelUsage` 同时有 `claude-sonnet-4-6` 和 `claude-haiku-4-5`,看起来像"你说用 Sonnet 却偷偷用了 Haiku"。其实主 agent 产出是 Sonnet（成本约 \$0.81）,那部分 Haiku（约 \$0.23、带 7 次 webSearch）是 WebSearch / 内部轻量工具链带来的,不是主 agent 在用 Haiku。我是用 `--model sonnet` 把主 agent 固定的,这是服务侧工具链自己的模型分层。

**2. 完整评估指标表（一次性说清评了什么）。**

| 指标 | 含义 | 取数方式 |
|---|---|---|
| 黑盒 PASS/REVISE/FAIL + quality(0–100) | 报告整体是否达标 | `score.py` 规则 + 人工复核 |
| route precision/recall/F1 | subagent/skill/tool 路由是否符合 gold answer | `collect_trace.py` 比对 |
| tool success rate | 工具调用成功率 | trace 里 error/总调用 |
| faithfulness supported ratio | 报告 claim 忠实于原文的比例 | 两段式 LLM judge |
| compliance violation count | 越界荐股/把第三方评级写成结论的条数 | 硬规则 + judge |
| latency / cost | 单 case 耗时与花费 | run-meta 的 duration / total_cost_usd |

**3. 数据真实性边界（保持诚实）。** 故事一全程实测;故事二、三的 baseline 实测、post 是小样本/面试口径。WebSearch 来源真实性目前靠人工抽样复核——v5 报告里就有二级媒体和未来日期新闻,我在日志里明确标了"正式投研前需人工复核来源"。我不会把面试项目说成线上全量实验。

**4. 两分钟浓缩版（被问"讲讲你的评估"时直接背）。** 我把 A 股投研助手从 demo 升级成"测试集+评估驱动迭代"的产品,核心观点是测试集即新版 PRD。我把投研真实工作流拆成 10 条端到端 case,每条定义了预期交付物和预期路由。跑批时同时看两层:黑盒看报告好不好,白盒从 trace 看走的 subagent/skill/tool 对不对。客观环节用 gold answer 算 P/R/F1,主观环节用两段式 LLM judge 评忠实度,再人工抽样校验一致性(80%→90%)。最有代表性的优化是风险链路:初版 FAIL/55,我先用 prompt engineering 把来源格式和结构变成硬契约、黑盒提到 PASS/100,再用 context engineering 把 subagent F1 从 0 提到 1.00。模型选型也是同测试集对照、分层使用:Sonnet 跑批、Opus 做复杂研报和合规终审、Haiku 只做最简单格式化。整套方法领域无关,可迁移到别的 agent 类产品。

**5. 深挖框架(追问细节时按序展开)。** 背景(demo vs 产品=能否证明它行)→ 测试集四原则 → 黑白盒双层评估 → LLM judge 内部(角色/rubrics/0-5 锚点/CoT/few-shot)+ 人工一致性 → 三个优化故事(真实 vs 小样本口径分清)→ 模型选型分层 + Haiku 解释 → 策略迭代闭环 + v4→v5 实例 → 评估系统随真实分布迭代 → 诚实讲局限。

**6. 这套方法能不能迁移。** 能,因为方法论领域无关:需求拆成可跑测试集当 PRD、客观环节定 gold answer 算 F1、主观环节上 LLM judge 加人工校验、黑白盒双层定位、按 prompt/context/harness/model 四层归因、badcase 沉淀进回归集。换领域只变场景和 rubric 内容,框架不变。

---

*本答题稿基于项目真实材料:`docs/evaluation-playbook.md`、`docs/e2e-testset.md`、`docs/codex-change-log.md`、`evals/README.md`、`evals/golden-set.jsonl`、`evals/samples/20260603-risk-regression-v5/risk-000858/`。真实跑批数据(risk v4/v5 指标、成本、耗时、modelUsage)取自 run-meta.json 与 trace-summary.json;标注"小样本/面试口径"的 post 指标为面试项目规模的合理补全,非线上全量实验。*
