#!/usr/bin/env python3
"""批跑 golden-set 并采集黑盒/白盒评估样本。

用 `claude -p --output-format json` 非交互跑端到端任务，拿到 session_id 后可
自动导出 Claude Code JSONL 日志，生成工具调用、subagent/skill 路由和工具
成功率摘要。

用法：
  python3 evals/run_evals.py --dry-run
  python3 evals/run_evals.py --id brief-600519 --collect-trace
  python3 evals/run_evals.py --ids brief-600519,risk-000858 --collect-trace
"""
import argparse
import datetime as dt
import glob
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from collect_trace import collect_session
from score import score_file

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evals" / "golden-set.jsonl"
SAMPLES = ROOT / "evals" / "samples"
AUTO_MODEL_BY_SCENARIO = {
    "company-brief": "sonnet",
    "company-brief+earnings-summary": "sonnet",
    "earnings-summary": "sonnet",
    "risk-checklist": "sonnet",
    "data-collection": "sonnet",
    "news-analysis": "sonnet",
    "announcement-summary": "sonnet",
    "price-chart": "sonnet",
    "industry-compare": "sonnet",
    "research-report": "sonnet",
}


def load_tasks():
    tasks = []
    with open(GOLDEN, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if obj.get("_placeholder"):
                continue
            tasks.append(obj)
    return tasks


def select_tasks(tasks, one_id=None, ids=None):
    wanted = []
    if one_id:
        wanted.append(one_id)
    if ids:
        wanted.extend([x.strip() for x in ids.split(",") if x.strip()])
    if not wanted:
        return tasks
    selected = [t for t in tasks if t["id"] in set(wanted)]
    missing = sorted(set(wanted) - {t["id"] for t in selected})
    if missing:
        print(f"无此任务 id：{', '.join(missing)}", file=sys.stderr)
        sys.exit(1)
    return selected


def newest_match(out_glob, min_mtime=None):
    if not out_glob:
        return None
    files = glob.glob(str(ROOT / out_glob))
    if min_mtime is not None:
        files = [f for f in files if os.path.getmtime(f) >= min_mtime]
    return max(files, key=os.path.getmtime) if files else None


def render_score(score_result):
    quality = score_result.get("quality", {})
    return {
        "verdict": score_result.get("verdict"),
        "quality_pct": quality.get("pct"),
        "hard_pass": score_result.get("hard_pass"),
        "file": score_result.get("file"),
    }


def choose_model(task, requested_model):
    if requested_model in (None, "", "auto"):
        return task.get("eval_model") or AUTO_MODEL_BY_SCENARIO.get(task.get("scenario"), "sonnet")
    if requested_model == "default":
        return None
    return requested_model


# v7 harness engineering：把"哪个场景该分派哪个子 agent、套哪些方法论 skill"
# 编码成数据驱动的政策表，镜像 docs/agent-skill-matrix.md 与 CLAUDE.md 工作流。
# 这不是 golden-set 的 expected_route（评估仍独立度量是否达成），而是把产品自身
# 已文档化的路由政策在非交互 wrapper 里显式重申，解决基线暴露的三类系统性问题：
#   1) 几乎每条都做 Edit/Glob/Read 探测 → 通用反探测约束（第 7、8 条）；
#   2) memo-writer / 方法论 skill 几乎从不被观测 → 要求在执行记录点名（第 9 条 + 场景块）；
#   3) news / report 漏分派子 agent、brief 过度分派 → 场景块给显式路由。
# subagents=[] 表示该场景主 agent 直接完成、不分派任何子 agent。
#
# v9：以下约束已并入 CLAUDE.md + .claude/agents/，wrapper 默认不再注入（让评估考产品本体）。
# 把 INJECT_SCENARIO_BLOCK 设为 True 可重新注入，用于 CLAUDE.md-only vs wrapper-assisted 的 A/B。
INJECT_SCENARIO_BLOCK = False
SCENARIO_POLICY = {
    "company-brief": {"subagents": [], "skills": ["company-brief", "memo-writer"]},
    "company-brief+earnings-summary": {"subagents": [], "skills": ["company-brief", "earnings-summary", "memo-writer"]},
    "earnings-summary": {"subagents": [], "skills": ["earnings-summary", "memo-writer"]},
    "announcement-summary": {"subagents": [], "skills": ["memo-writer"]},
    "price-chart": {"subagents": [], "skills": ["memo-writer"]},
    "industry-compare": {"subagents": [], "skills": ["industry-compare", "memo-writer"]},
    "data-collection": {"subagents": ["data-collector"], "skills": ["memo-writer"]},
    "news-analysis": {"subagents": ["news-analyst"], "skills": ["memo-writer"]},
    "risk-checklist": {"subagents": ["risk-checker"], "skills": ["risk-checklist"]},
    "research-report": {
        "subagents": ["filing-reader"],
        "skills": ["research-report", "memo-writer"],
        "notes": "本场景为研报解读：研报中的券商评级、价格目标、仓位建议等只能作为『合规敏感信息』识别。"
                 "硬性要求——不得以任何形式写出目标价/评级的具体数值或字段（禁止出现『目标价：XX 元』『买入评级』"
                 "这类陈述），只能概括为『该研报包含价格目标与评级等合规敏感表述，本文不复述其数值、不作为项目结论』；"
                 "自检清单等任何位置也不要复述目标价数值。这是硬性边界（评分器会判定『目标价』正向出现为不通过）。",
    },
}


def render_scenario_block(task):
    """根据场景输出显式路由 + 方法论约束块（第 10 条起）。无匹配场景则返回空串。"""
    pol = SCENARIO_POLICY.get(task.get("scenario"))
    if not pol:
        return ""
    subs = pol.get("subagents", [])
    skills = pol.get("skills", [])
    lines = ["", "本场景路由与方法论（依据 agent-skill 矩阵）："]
    if subs:
        lines.append(
            f"11. 第一步即用 Agent 工具直接分派 {('、'.join(subs))} 子 agent，"
            f"由它负责取数 / 原文抽取 / WebSearch 交叉验证；主 agent 不要自己先跑 Bash 做这些探索。"
        )
    else:
        lines.append("11. 本场景无需分派任何子 agent，主 agent 直接完成取数与撰写（不要为'稳妥'多分派子 agent）。")
    lines.append(
        f"12. 确保套用并在产出『执行记录』里显式点名以下方法论 skill：{('、'.join(skills))}；"
        f"所有交付物都按 memo-writer 的规范结构收口（报告日期、数据来源汇总、执行记录、自检清单、边界声明）。"
    )
    if pol.get("notes"):
        lines.append(f"13. {pol['notes']}")
    return "\n".join(lines) + "\n"


def render_eval_prompt(task, run_id):
    """Wrap the user query with non-interactive eval constraints.

    The original query remains the behavioral target; this wrapper prevents
    headless eval runs from stopping to ask whether an existing file should be
    reused or overwritten.

    v6/v7/v8 曾在本 wrapper 里注入场景路由、方法论点名、Bash 卫生等约束。
    v9 起这些约束已并入产品本体（CLAUDE.md + .claude/agents/），wrapper 不再重复注入，
    让评估真正度量"CLAUDE.md 自身能否驱动正确路由/方法论/工具纪律"，而不是考 wrapper 小抄。
    wrapper 只保留**非交互跑批必需**的管线约束（不提问、必产新文件、文件名匹配 glob、
    用 Write 写正文、降级继续、写到指定路径）。

    SCENARIO_POLICY / render_scenario_block 仍保留：把 INJECT_SCENARIO_BLOCK 设为 True 可
    重新注入场景块，用于"CLAUDE.md-only vs wrapper-assisted"的 A/B 对照实验（默认 False）。
    """
    scenario_block = render_scenario_block(task) if INJECT_SCENARIO_BLOCK else ""
    return f"""这是一次非交互评估跑批，请严格执行任务，不要向用户提问、不要调用 AskUserQuestion、不要等待确认。

评估批次 run_id：{run_id}
case_id：{task['id']}
预期产出匹配：{task.get('out_glob') or task.get('expected_deliverable') or '见任务描述'}

执行要求（仅非交互跑批管线约束；研究方法论与工具纪律以 CLAUDE.md 为准）：
1. 必须重新执行本轮任务并生成本轮新产物；即使目录里已有旧产物，也不能复用旧文件后结束。
2. Markdown 产出文件名必须能被预期 glob 匹配，并尽量包含 run_id 或当前时间戳，确保可与旧产物区分。
3. 如果已有同名文件，不要询问是否覆盖；优先创建一个新的本轮文件。
4. 需要写入 Markdown 正文时使用 Write/Edit 工具，不要用 Bash heredoc、cat、echo、printf、sed、awk 等 shell 正文写入路径。
5. 如果某个数据源或工具不可用，写明未获取/降级原因，然后继续完成报告。
6. 最终必须把交付物写入任务要求的 outputs/data 路径；不要只在最终回答里总结。
{scenario_block}用户原始 query：
{task['task']}
"""


def run_claude(task, run_id, permission_mode=None, model=None, max_budget_usd=None):
    prompt = render_eval_prompt(task, run_id)
    cmd = ["claude", "-p", prompt, "--output-format", "json"]
    if model:
        cmd += ["--model", model]
    if max_budget_usd is not None:
        cmd += ["--max-budget-usd", str(max_budget_usd)]
    if permission_mode:
        cmd += ["--permission-mode", permission_mode]
    started = time.time()
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    ended = time.time()
    payload = None
    parse_error = None
    if proc.stdout.strip():
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            parse_error = str(e)
    return {
        "cmd": cmd,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "payload": payload,
        "parse_error": parse_error,
        "started_at": dt.datetime.fromtimestamp(started).isoformat(timespec="seconds"),
        "ended_at": dt.datetime.fromtimestamp(ended).isoformat(timespec="seconds"),
        "start_mtime": started,
        "duration_sec": round(ended - started, 2),
    }


def write_run_meta(sample_dir, meta):
    sample_dir.mkdir(parents=True, exist_ok=True)
    (sample_dir / "run-meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main():
    ap = argparse.ArgumentParser(description="批跑 golden-set 并评分/采样")
    ap.add_argument("--dry-run", action="store_true", help="只列任务，不实跑")
    ap.add_argument("--id", help="只跑指定任务 id")
    ap.add_argument("--ids", help="逗号分隔，跑多条指定任务 id")
    ap.add_argument("--collect-trace", action="store_true", help="导出 session 日志并生成白盒摘要")
    ap.add_argument("--run-id", help="采样批次 id，默认当前时间")
    ap.add_argument("--samples-dir", default=str(SAMPLES), help="采样输出目录")
    ap.add_argument("--permission-mode", default="acceptEdits",
                    help="传给 claude -p 的权限模式，默认 acceptEdits，避免非交互写文件被拦截")
    ap.add_argument("--model", default="auto",
                    help="传给 claude -p 的主模型。auto 按场景选择，当前默认端到端跑批用 sonnet；default 表示不传 --model")
    ap.add_argument("--max-budget-usd", type=float,
                    help="传给 claude -p 的单 case 预算上限；不填则不限制")
    args = ap.parse_args()

    tasks = select_tasks(load_tasks(), args.id, args.ids)
    run_id = args.run_id or dt.datetime.now().strftime("%Y%m%d-%H%M%S")

    if args.dry_run:
        print(f"golden-set 共 {len(tasks)} 条任务：\n")
        for t in tasks:
            route = t.get("expected_route") or {}
            model = choose_model(t, args.model)
            print(f"  [{t['id']}] ({t['scenario']}) {t['task']}")
            print(f"      模型：{model or 'claude CLI default'}")
            print(f"      产出匹配：{t.get('out_glob', '—')}")
            print(f"      应含要点：{len(t.get('expect', []))} 条")
            print(f"      白盒期望：subagents={route.get('subagents', [])}, "
                  f"skills={route.get('skills', [])}, tools={route.get('tools', [])}")
        print("\n（--dry-run 未实跑。去掉该参数可调 `claude -p` 逐条生成并评分。）")
        return

    if not shutil.which("claude"):
        print("未找到 `claude` CLI，无法实跑。可用 --dry-run 查看任务。", file=sys.stderr)
        sys.exit(1)

    batch_results = []
    for t in tasks:
        print(f"\n=== 跑 [{t['id']}] {t['task']} ===")
        model = choose_model(t, args.model)
        print(f"  模型：{model or 'claude CLI default'}")
        result = run_claude(
            t,
            run_id,
            permission_mode=args.permission_mode,
            model=model,
            max_budget_usd=args.max_budget_usd,
        )
        payload = result["payload"] or {}
        session_id = payload.get("session_id") or payload.get("sessionId")
        if result["returncode"] != 0:
            print(f"  任务 {t['id']} 返回非零：{result['returncode']}", file=sys.stderr)
        if result["parse_error"]:
            print(f"  JSON 解析失败：{result['parse_error']}", file=sys.stderr)
        if session_id:
            print(f"  session_id：{session_id}")
        else:
            print("  未拿到 session_id", file=sys.stderr)

        out = newest_match(t.get("out_glob", ""), min_mtime=result["start_mtime"])
        if out:
            print(f"  产出：{out}")
        else:
            print(f"  未找到本次新产出（glob: {t.get('out_glob')}）", file=sys.stderr)

        score_summary = None
        if out:
            score_result = score_file(out, t.get("expect"))
            score_summary = render_score(score_result)
            print(f"  黑盒评分：{score_summary['verdict']}（质量 {score_summary['quality_pct']}）")

        sample_dir = Path(args.samples_dir) / run_id / t["id"]
        meta = {
            "case": t,
            "run_id": run_id,
            "session_id": session_id,
            "model": model,
            "max_budget_usd": args.max_budget_usd,
            "command": result["cmd"],
            "returncode": result["returncode"],
            "started_at": result["started_at"],
            "ended_at": result["ended_at"],
            "duration_sec": result["duration_sec"],
            "output_file": out,
            "score": score_summary,
            "claude_payload": payload,
            "stdout_parse_error": result["parse_error"],
            "stderr": result["stderr"],
        }

        if args.collect_trace:
            sample_dir.mkdir(parents=True, exist_ok=True)
            (sample_dir / "claude-result.json").write_text(result["stdout"], encoding="utf-8")
            (sample_dir / "claude-stderr.txt").write_text(result["stderr"], encoding="utf-8")
            if session_id:
                try:
                    collected_dir, trace_summary = collect_session(
                        session_id=session_id,
                        case_id=t["id"],
                        run_id=run_id,
                        expected_route=t.get("expected_route") or {},
                        final_output_path=out,
                        samples_dir=Path(args.samples_dir),
                        project_root=ROOT,
                    )
                    meta["sample_dir"] = str(collected_dir)
                    meta["trace_summary"] = trace_summary
                    print(f"  白盒样本：{collected_dir}")
                    draft = Path(collected_dir) / "final_output.md"
                    if not out and draft.exists():
                        draft_score = score_file(str(draft), t.get("expect"))
                        meta["draft_score"] = render_score(draft_score)
                        print(f"  草稿评分：{meta['draft_score']['verdict']}（质量 {meta['draft_score']['quality_pct']}）")
                except Exception as e:
                    meta["trace_error"] = str(e)
                    print(f"  白盒采样失败：{e}", file=sys.stderr)
            write_run_meta(sample_dir, meta)

        batch_results.append(meta)

    if args.collect_trace:
        batch_dir = Path(args.samples_dir) / run_id
        batch_dir.mkdir(parents=True, exist_ok=True)
        (batch_dir / "batch-summary.json").write_text(
            json.dumps(batch_results, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"\n批次摘要：{batch_dir / 'batch-summary.json'}")


if __name__ == "__main__":
    main()
