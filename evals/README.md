# evals/ —— 占位，待 Isaiah 定标准

本目录用于评估产出质量。当前两份文件**都是占位模板**，等你填入自己的 eval 标准：

- `rubric.md` —— 打分标准。硬性边界已留（项目固有），质量维度与分值待你填。
- `golden-set.jsonl` —— 代表性测试任务，每行一个 JSON。字段：
  - `id` 任务标识、`task` 任务描述、`ticker`/`tickers` 标的、`scenario` 场景、
  - `expect` 该产出应包含的要点列表（用于核对打分）。
  - 当前只有一条 `_placeholder` 示例，请替换为你自己的任务集。

## 跑 eval（现状）

无自动脚本——跑出产出需完整 Claude Code agent。建议：让另一个 Claude 会话读 `rubric.md` + `golden-set.jsonl`，对 `outputs/` 下产出逐项打分。
