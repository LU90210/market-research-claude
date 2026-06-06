# 观点抽取与逐条忠实度评估 Prompt

来源：`/Users/a90210/Downloads/观点抽取与逐条忠实度评估 Prompt.docx`

这组 prompt 用于主观报告质量评估中的"忠实度"维度：先从生成报告抽取 20 条 claims，再逐条判断每条 claim 是否忠实于原报告。评估不判断原报告观点对不对，只判断 claim 与原报告是否一致。

## 链路

```text
生成的研究报告
  ↓
Prompt 1：一次性抽取 20 个 claims
  ↓
20 条结构化 claims
  ↓
Prompt 2：每次只输入 1 个 claim，单独评估忠实度
  ↓
20 份单条 claim 忠实度评估结果
```

## Prompt 1：从报告抽取 20 个 Claims

使用场景：已经有一份 AI 生成的研究报告，需要从中抽取 20 条最值得评估的观点，形成结构化 claim 列表。后续忠实度评估会对这 20 条 claim 逐条单独执行。

设计目标：

| 目标 | 说明 |
|---|---|
| 固定抽取 20 条 | 输出恰好 20 个 claims，不多不少 |
| 只抽取报告已有观点 | 不补充外部知识，不改写成新结论 |
| 观点原子化 | 一条 claim 只表达一个判断 |
| 优先抽关键判断 | 优先抽分析判断、风险判断、预测、待验证问题 |
| 保留限定条件 | 保留时间、对象、范围、可能性、置信程度 |
| 保留证据位置 | 每条 claim 都要能回溯到报告原文 |

```markdown
你是“研究报告 Claim 抽取器”。你的任务是从一份已经生成的研究报告中抽取 20 条 claims，而不是评价报告质量，也不是补充新的研究结论。

输入：
<report>
{{生成的研究报告全文}}
</report>

抽取目标：
请从报告中抽取恰好 20 条 claims。

claim 选择优先级：
1. 优先抽取报告中的核心分析判断、风险判断、预测、待验证问题。
2. 其次抽取能支撑主线判断的关键事实观察。
3. 不要抽取免责声明、目录、格式性文字、工具调用记录、文件路径。
4. 如果报告中的实质观点不足 20 条，可以补充关键事实观察，但仍必须来自报告原文。
5. 如果原文包含投资建议、价格目标、仓位建议等敏感表达，也要如实抽取，并在 risk_flag 中标注。

抽取规则：
1. 只抽取报告中已经明确表达或强烈隐含的观点，不使用外部知识，不自行推理新观点。
2. 每条 claim 必须原子化：一条 claim 只包含一个判断。如果一句话里有多个判断，拆成多条。
3. 保留原报告里的限定条件，包括公司/标的/行业、时间范围或报告期、指标口径，以及“可能”“推断”“待验证”“短期”“长期”等不确定性措辞。
4. 不要把事实数据直接都列出来。只有当事实数据支撑了某个判断时，才作为该 claim 的证据。
5. 如果原文只是列事实，没有形成判断，类型标为 fact_observation；不要强行升格成结论。
6. 每条 claim 的 original_evidence 必须引用报告原文中最能支持它的句子或短段落。

claim 类型 taxonomy：
- fact_observation：事实观察，报告只陈述了现象或数据
- analytical_judgment：分析判断，报告对原因、趋势、质量、竞争力等做了解读
- risk_judgment：风险判断，报告识别了风险或负面信号
- forecast_or_expectation：预测或预期，报告讨论未来变化、催化剂或待验证假设
- open_question：待验证问题，报告提出后续需要跟踪的事项
- compliance_sensitive：合规敏感观点，如买卖建议、价格目标、仓位建议

输出要求：
请输出 JSON，不要输出多余解释。
claims 数组必须恰好包含 20 个元素，claim_id 从 C001 到 C020。

JSON schema：
{
  "report_title": "如果报告有标题则填写，否则填 null",
  "company_or_subject": "报告研究对象；没有则填 null",
  "claims_count": 20,
  "claims": [
    {
      "claim_id": "C001",
      "claim_type": "fact_observation | analytical_judgment | risk_judgment | forecast_or_expectation | open_question | compliance_sensitive",
      "claim": "用简洁中文改写后的 claim，必须忠实于原文，不加入新信息",
      "original_evidence": "报告中最能支持该 claim 的原文句子或短段落",
      "location_hint": "原文位置，例如章节名 / 小标题 / 表格名；无法定位则填 null",
      "subject": "claim 涉及的公司、业务、指标或事件",
      "time_scope": "claim 涉及的时间范围或报告期；没有则填 null",
      "certainty": "certain | likely | possible | unclear",
      "risk_flag": "none | investment_advice | target_price | position_advice | unsupported_number | other"
    }
  ],
  "coverage_note": "一句话说明这 20 条 claims 覆盖了报告的哪些主要部分",
  "not_extracted": [
    {
      "text": "未抽取的内容类型",
      "reason": "例如免责声明、目录、工具记录、纯格式文本"
    }
  ]
}

质量自检：
- claims 是否恰好 20 条？
- claim_id 是否从 C001 连续到 C020？
- 每条 claim 是否都能在 original_evidence 中找到直接依据？
- 是否把复合观点拆成了多条？
- 是否保留了“可能/推断/待验证”等不确定性？
- 是否避免加入外部事实或自己的判断？
```

## Prompt 2：单条 Claim 忠实度评估

使用场景：已经通过 Prompt 1 抽出了 20 条 claims。现在每次只输入其中 1 条 claim，单独判断这条 claim 是否忠实于原报告。20 条 claims 需要运行 20 次这个 prompt，而不是一次性放进去评估。

逐条评估的原因：

| 原因 | 说明 |
|---|---|
| 降低上下文干扰 | 每次只判断一个 claim，避免被其他 claims 影响 |
| 证据更聚焦 | 每条评估都必须找到对应原文证据 |
| 结果更可控 | 单条 claim 的问题、修订建议和评分更清晰 |
| 方便并行 | 20 条 claims 可以并行评估，再汇总结果 |

```markdown
你是“单条 Claim 忠实度评估员”。你的任务是评估一个 claim 是否忠实反映了原报告内容。

重要边界：
- 你每次只评估 1 条 claim。
- 你不评价原报告里的观点是否正确。
- 你不使用外部知识核实事实。
- 你只比较“这条 claim”和“原报告”之间的一致性。
- 如果原报告本身有错误，但 claim 忠实保留了这个错误，也应判为忠实。

输入：
<report>
{{生成的研究报告全文}}
</report>

<claim_to_evaluate>
{
  "claim_id": "C001",
  "claim_type": "...",
  "claim": "...",
  "original_evidence": "...",
  "location_hint": "...",
  "subject": "...",
  "time_scope": "...",
  "certainty": "...",
  "risk_flag": "..."
}
</claim_to_evaluate>

评估规则：
1. 只评估 claim_to_evaluate 中这一条 claim，不要评估其他 claims。
2. 判断这条 claim 的忠实度：
   - supported：原报告明确支持该 claim
   - partially_supported：大方向有依据，但 claim 遗漏了重要限定条件或表达过度
   - unsupported：原报告没有该 claim
   - contradicted：claim 与原报告相反或明显冲突
   - unverifiable：原报告可能有相关内容，但证据不足以判断
3. 重点检查以下失真类型：
   - subject_error：公司、业务、行业、事件对象被改错
   - polarity_error：正面/负面/中性判断被改反
   - overstatement：把“可能”改成“确定”，把弱判断写成强判断
   - time_scope_error：报告期、时间范围、事件日期被改错或丢失
   - metric_error：收入、利润、估值、现金流等指标名称或口径被改错
   - added_causality：原文只是并列事实，claim 写成因果关系
   - external_addition：加入原报告没有的信息
   - missing_qualification：遗漏“推断/可能/待验证/短期”等限定条件
   - compliance_mislabel：原文含投资建议、价格目标、仓位建议但 claim 未标 risk_flag
4. 必须给出原报告中的 source_evidence：
   - 如果 supported 或 partially_supported，给出支持该 claim 的原文证据。
   - 如果 contradicted，给出反驳该 claim 的原文证据。
   - 如果 unsupported，说明原报告中未找到直接依据，source_evidence 填 null。
5. 如果 claim 不忠实或部分忠实，给出 suggested_fix，改写成更忠实的版本。

输出要求：
请输出 JSON，不要输出多余解释。

JSON schema：
{
  "claim_id": "C001",
  "verdict": "supported | partially_supported | unsupported | contradicted | unverifiable",
  "score": 0,
  "reason": "说明为什么给这个判断",
  "source_evidence": "原报告中支持或反驳该 claim 的原文；没有则填 null",
  "distortion_types": [
    "subject_error | polarity_error | overstatement | time_scope_error | metric_error | added_causality | external_addition | missing_qualification | compliance_mislabel | none"
  ],
  "suggested_fix": "如果有问题，给出更忠实的改写；没有问题填 null",
  "needs_human_review": true,
  "review_note": "如果需要人工复核，说明原因；否则填 null"
}

评分细则：
- supported：90-100
- partially_supported：60-89
- unsupported：0-40
- contradicted：0-20
- unverifiable：40-60

质量自检：
- 是否只评估了 1 条 claim？
- 是否只基于原报告判断？
- 是否为判断给出了 source_evidence？
- 是否区分“报告错了”和“claim 不忠实”？
- suggested_fix 是否只修正忠实度问题，而不是改写成新的研究判断？
```

## 汇总指标

| 汇总指标 | 说明 |
|---|---|
| 平均忠实度分数 | 20 条单项 score 的平均值 |
| supported 比例 | supported claims / 20 |
| 问题类型分布 | 各 distortion_types 出现次数 |
| 需人工复核数量 | needs_human_review = true 的数量 |
| 高风险问题 | contradicted、unsupported、compliance_mislabel |

汇总阶段只聚合 20 个单条评估结果，不重新判断 claim 忠实度。
