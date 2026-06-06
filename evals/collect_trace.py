#!/usr/bin/env python3
"""导出 Claude Code session 日志并生成白盒评估摘要。

输入一个 `claude -p --output-format json` 返回的 session_id，从本机
`~/.claude/projects/<项目路径编码>/` 找到主 agent 和 subagent JSONL，
复制到 `evals/samples/<run-id>/<case-id>/`，并抽取工具调用、工具返回、
subagent/skill 路由和工具执行成功率。
"""
import argparse
import csv
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SAMPLES = ROOT / "evals" / "samples"


def encoded_project_dir(project_root):
    return str(Path(project_root).resolve()).replace("/", "-")


def log_root(project_root):
    return Path.home() / ".claude" / "projects" / encoded_project_dir(project_root)


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def ensure_dir(path):
    path.mkdir(parents=True, exist_ok=True)
    return path


def short_text(value, limit=240):
    if value is None:
        return ""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = text.replace("\n", "\\n")
    return text[:limit]


def content_items(event):
    msg = event.get("message") or {}
    content = msg.get("content")
    return content if isinstance(content, list) else []


# v7：Read / Edit 是任何产出型任务都会用到的中性文件工具（读取已取数据、修订草稿），
# 不代表路由错误。把它们从工具维度的期望/观测里同时剔除，使工具 precision 只衡量
# "是否调用了不该调用的实质工具"（如对不存在目录的 Glob 探测仍计 extra）。
# 仅作用于 tools 维度；subagents / skills 维度不受影响。
NEUTRAL_TOOLS = {"Read", "Edit"}


def metric(expected, observed, neutral=None):
    exp = set(expected or [])
    obs = set(observed or [])
    if neutral:
        exp -= neutral
        obs -= neutral
    tp = len(exp & obs)
    precision = tp / len(obs) if obs else (1.0 if not exp else 0.0)
    recall = tp / len(exp) if exp else (1.0 if not obs else 0.0)
    f1 = 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)
    return {
        "expected": sorted(exp),
        "observed": sorted(obs),
        "true_positive": sorted(exp & obs),
        "missing": sorted(exp - obs),
        "extra": sorted(obs - exp),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def copy_logs(session_id, sample_dir, project_root):
    src_root = log_root(project_root)
    main_src = src_root / f"{session_id}.jsonl"
    session_src = src_root / session_id
    if not main_src.exists():
        raise FileNotFoundError(f"未找到主日志：{main_src}")

    logs_dir = ensure_dir(sample_dir / "logs")
    shutil.copy2(main_src, logs_dir / "main.jsonl")

    sub_src = session_src / "subagents"
    if sub_src.exists():
        sub_dest = ensure_dir(logs_dir / "subagents")
        for p in sub_src.iterdir():
            if p.is_file():
                shutil.copy2(p, sub_dest / p.name)

    tool_src = session_src / "tool-results"
    if tool_src.exists():
        tool_dest = ensure_dir(logs_dir / "tool-results")
        for p in tool_src.iterdir():
            if p.is_file():
                shutil.copy2(p, tool_dest / p.name)

    return logs_dir


def list_log_files(logs_dir):
    files = [logs_dir / "main.jsonl"]
    sub_dir = logs_dir / "subagents"
    if sub_dir.exists():
        files.extend(sorted(p for p in sub_dir.glob("*.jsonl") if p.is_file()))
    return files


def load_subagent_meta(logs_dir):
    metas = []
    sub_dir = logs_dir / "subagents"
    if not sub_dir.exists():
        return metas
    for p in sorted(sub_dir.glob("*.meta.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        data["_file"] = p.name
        metas.append(data)
    return metas


def known_project_skills():
    skills_dir = ROOT / ".claude" / "skills"
    if not skills_dir.exists():
        return []
    return sorted(p.name for p in skills_dir.iterdir() if p.is_dir())


def extract(logs_dir, final_output_path=None):
    tool_uses = []
    tool_results = {}
    tool_result_rows = []
    writes = []
    readable = []

    for path in list_log_files(logs_dir):
        scope = "main" if path.name == "main.jsonl" else f"subagent:{path.stem}"
        for event in read_jsonl(path):
            timestamp = event.get("timestamp", "")
            if event.get("type") == "assistant":
                for item in content_items(event):
                    if item.get("type") != "tool_use":
                        continue
                    input_obj = item.get("input") or {}
                    row = {
                        "timestamp": timestamp,
                        "scope": scope,
                        "tool_use_id": item.get("id", ""),
                        "tool": item.get("name", ""),
                        "input": input_obj,
                    }
                    tool_uses.append(row)
                    if item.get("name") == "Write" and input_obj.get("content"):
                        writes.append(input_obj.get("content", ""))
                    readable.append(
                        f"- `{timestamp}` `{scope}` 调用 `{item.get('name','')}`: "
                        f"{short_text(input_obj)}"
                    )
            elif event.get("type") == "user":
                for item in content_items(event):
                    if item.get("type") != "tool_result":
                        continue
                    tool_use_id = item.get("tool_use_id", "")
                    content = item.get("content", "")
                    result = {
                        "timestamp": timestamp,
                        "scope": scope,
                        "tool_use_id": tool_use_id,
                        "is_error": bool(item.get("is_error")),
                        "content": content,
                    }
                    tool_results[tool_use_id] = result
                    tool_result_rows.append(result)

    result_seen = 0
    result_errors = 0
    for row in tool_uses:
        res = tool_results.get(row["tool_use_id"])
        row["result_seen"] = bool(res)
        row["is_error"] = bool(res and res.get("is_error"))
        row["result_summary"] = short_text(res.get("content") if res else "")
        if res:
            result_seen += 1
            if res.get("is_error"):
                result_errors += 1

    observed_subagents = set()
    for row in tool_uses:
        if row["tool"] == "Agent":
            subagent_type = (row["input"] or {}).get("subagent_type")
            if subagent_type:
                observed_subagents.add(subagent_type)
    for meta in load_subagent_meta(logs_dir):
        if meta.get("agentType"):
            observed_subagents.add(meta["agentType"])

    direct_skills = {
        (row["input"] or {}).get("skill")
        for row in tool_uses
        if row["tool"] == "Skill" and (row["input"] or {}).get("skill")
    }
    mentioned_skills = set()
    for row in tool_uses:
        text = json.dumps(row.get("input") or {}, ensure_ascii=False)
        for skill in known_project_skills():
            if skill in text:
                mentioned_skills.add(skill)
    observed_skills = sorted(direct_skills | mentioned_skills)
    observed_tools = sorted({
        row["tool"] for row in tool_uses if row["tool"] not in ("Agent", "Skill")
    })
    observed_all_tools = sorted({row["tool"] for row in tool_uses})

    final_output = "\n\n".join(writes).strip()
    if not final_output and final_output_path and Path(final_output_path).exists():
        final_output = Path(final_output_path).read_text(encoding="utf-8")

    return {
        "tool_uses": tool_uses,
        "tool_result_rows": tool_result_rows,
        "readable": readable,
        "final_output": final_output,
        "observed": {
            "subagents": sorted(observed_subagents),
            "skills": observed_skills,
            "skill_sources": {
                "direct_skill_tool": sorted(direct_skills),
                "mentioned_in_tool_inputs": sorted(mentioned_skills),
            },
            "tools": observed_tools,
            "all_tools": observed_all_tools,
        },
        "tool_success": {
            "tool_calls": len(tool_uses),
            "results_seen": result_seen,
            "errors": result_errors,
            "successes": result_seen - result_errors,
            "success_rate": round((result_seen - result_errors) / result_seen, 4) if result_seen else None,
            "unknown_results": len(tool_uses) - result_seen,
        },
    }


def write_outputs(sample_dir, session_id, case_id, expected_route, extracted):
    with open(sample_dir / "tool_calls.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "scope", "tool_use_id", "tool", "input_summary", "result_seen", "is_error", "result_summary"])
        for row in extracted["tool_uses"]:
            w.writerow([
                row["timestamp"],
                row["scope"],
                row["tool_use_id"],
                row["tool"],
                short_text(row["input"], 500),
                row["result_seen"],
                row["is_error"],
                row["result_summary"],
            ])

    with open(sample_dir / "tool_results.jsonl", "w", encoding="utf-8") as f:
        for row in extracted["tool_result_rows"]:
            if not row.get("is_error"):
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    if extracted["final_output"]:
        (sample_dir / "final_output.md").write_text(extracted["final_output"], encoding="utf-8")

    route_metrics = {
        "subagents": metric((expected_route or {}).get("subagents"), extracted["observed"]["subagents"]),
        "skills": metric((expected_route or {}).get("skills"), extracted["observed"]["skills"]),
        "tools": metric((expected_route or {}).get("tools"), extracted["observed"]["tools"], neutral=NEUTRAL_TOOLS),
    }
    summary = {
        "case_id": case_id,
        "session_id": session_id,
        "expected_route": expected_route or {},
        "observed_route": extracted["observed"],
        "route_metrics": route_metrics,
        "tool_success": extracted["tool_success"],
    }
    (sample_dir / "trace-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    readable = [
        f"# Trace {case_id}",
        "",
        f"- session_id: `{session_id}`",
        f"- observed subagents: {', '.join(extracted['observed']['subagents']) or 'none'}",
        f"- observed skills: {', '.join(extracted['observed']['skills']) or 'none'}",
        f"- observed tools: {', '.join(extracted['observed']['all_tools']) or 'none'}",
        f"- tool success: {extracted['tool_success']['successes']}/{extracted['tool_success']['results_seen']} "
        f"(unknown {extracted['tool_success']['unknown_results']})",
        "",
        "## Tool Calls",
        "",
        *extracted["readable"],
    ]
    (sample_dir / "trace-readable.md").write_text("\n".join(readable), encoding="utf-8")
    return summary


def collect_session(session_id, case_id, run_id, expected_route=None, final_output_path=None,
                    samples_dir=DEFAULT_SAMPLES, project_root=ROOT):
    sample_dir = ensure_dir(Path(samples_dir) / run_id / case_id)
    logs_dir = copy_logs(session_id, sample_dir, project_root)
    extracted = extract(logs_dir, final_output_path)
    summary = write_outputs(sample_dir, session_id, case_id, expected_route, extracted)
    return sample_dir, summary


def main():
    ap = argparse.ArgumentParser(description="导出 Claude Code session 日志并生成白盒摘要")
    ap.add_argument("--session-id", required=True)
    ap.add_argument("--case-id", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--expected-route-json", default="{}")
    ap.add_argument("--final-output-path")
    ap.add_argument("--samples-dir", default=str(DEFAULT_SAMPLES))
    ap.add_argument("--project-root", default=str(ROOT))
    args = ap.parse_args()

    expected_route = json.loads(args.expected_route_json) if args.expected_route_json else {}
    sample_dir, summary = collect_session(
        session_id=args.session_id,
        case_id=args.case_id,
        run_id=args.run_id,
        expected_route=expected_route,
        final_output_path=args.final_output_path,
        samples_dir=Path(args.samples_dir),
        project_root=Path(args.project_root),
    )
    print(json.dumps({"sample_dir": str(sample_dir), "summary": summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
