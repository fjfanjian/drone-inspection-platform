from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Tuple

from .runner import AcceptanceRun


def write_reports(run: AcceptanceRun, output_dir: Path) -> Tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "closed-loop-acceptance-report.json"
    markdown_path = output_dir / "closed-loop-acceptance-report.md"
    payload = run.to_dict()
    json_bytes = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    json_path.write_bytes(json_bytes)
    report_sha = hashlib.sha256(json_bytes).hexdigest()
    markdown_path.write_text(_markdown(run, report_sha), encoding="utf-8")
    return json_path, markdown_path


def _markdown(run: AcceptanceRun, report_sha: str) -> str:
    candidate_commits = run.manifest.get("candidate_commits")
    commits = candidate_commits if isinstance(candidate_commits, dict) else {}
    lines = [
        "# 大小模型协同闭环验收报告",
        "",
        f"- 运行 ID：{run.manifest.get('run_id', '-')}",
        f"- 目标环境：{run.manifest.get('target_environment', '-')}",
        f"- 工作区候选提交：{commits.get('workspace', '-')}",
        f"- DISys 候选提交：{commits.get('backend', '-')}",
        f"- Detection 候选提交：{commits.get('detection', '-')}",
        f"- Web 候选提交：{commits.get('frontend', '-')}",
        f"- 清单 SHA-256：{run.manifest_sha256}",
        f"- JSON 报告 SHA-256：{report_sha}",
        f"- 生成时间：{run.generated_at}",
        f"- 总体结论：**{run.overall_status}**",
        "",
        "| 阶段 | 检查 | 结论 | 说明 |",
        "| --- | --- | --- | --- |",
    ]
    for result in run.results:
        lines.append(
            f"| {result.phase} | {result.check_id} | **{result.status}** | {result.summary} |"
        )
    for result in run.results:
        if not result.details:
            continue
        lines.extend(["", f"## {result.phase} / {result.check_id}", ""])
        lines.extend(f"- {detail}" for detail in result.details)
    lines.extend([
        "",
        "## 判定规则",
        "",
        "- PASSED：全部 P0～P5 实机证据存在、摘要一致且满足阈值。",
        "- FAILED：证据损坏、字段矛盾或任一强制阈值不满足。",
        "- INCOMPLETE：至少一个阶段没有提供证据；不得视为生产验收完成。",
        "",
    ])
    return "\n".join(lines)
