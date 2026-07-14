from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from .checks_p0_p2 import check_p0, check_p1, check_p2
from .checks_p3_p5 import check_p3, check_p4, check_p5
from .common import REQUIRED_CANDIDATE_REPOS, SCHEMA_VERSION, parse_timestamp
from .evidence import EvidenceLoader
from .models import CheckResult, failed


@dataclass(frozen=True)
class AcceptanceRun:
    manifest: Dict[str, Any]
    manifest_sha256: str
    generated_at: str
    overall_status: str
    results: List[CheckResult]

    @property
    def exit_code(self) -> int:
        if any(item.status == "FAILED" for item in self.results):
            return 1
        if any(item.status == "NOT_RUN" for item in self.results):
            return 2
        return 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "run_id": self.manifest.get("run_id"),
            "target_environment": self.manifest.get("target_environment"),
            "candidate_commits": self.manifest.get("candidate_commits"),
            "manifest_sha256": self.manifest_sha256,
            "generated_at": self.generated_at,
            "overall_status": self.overall_status,
            "counts": {
                status: sum(result.status == status for result in self.results)
                for status in ("PASSED", "FAILED", "NOT_RUN")
            },
            "results": [result.to_dict() for result in self.results],
        }


def run_acceptance(manifest_path: Path) -> AcceptanceRun:
    raw = manifest_path.read_bytes()
    manifest_sha = hashlib.sha256(raw).hexdigest()
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("验收清单必须是有效 UTF-8 JSON") from exc
    if not isinstance(manifest, dict):
        raise ValueError("验收清单根节点必须是对象")
    manifest_errors = _validate_manifest(manifest)
    if manifest_errors:
        results = [failed("MANIFEST", "GLOBAL", "验收清单无效", manifest_errors, manifest_sha)]
    else:
        loader = EvidenceLoader(manifest_path.parent)
        results = [
            check_p0(manifest, loader),
            check_p1(manifest, loader),
            check_p2(manifest, loader),
            check_p3(manifest, loader),
            check_p4(manifest, loader),
            check_p5(manifest, loader),
        ]
    return AcceptanceRun(
        manifest=manifest,
        manifest_sha256=manifest_sha,
        generated_at=datetime.now(timezone.utc).isoformat(),
        overall_status=_overall(results),
        results=results,
    )


def _validate_manifest(manifest: Dict[str, Any]) -> List[str]:
    errors = []
    if manifest.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version 必须为 {SCHEMA_VERSION}")
    for field in ("run_id", "target_environment", "operator", "started_at", "completed_at"):
        if not isinstance(manifest.get(field), str) or not manifest[field].strip():
            errors.append(f"缺少 {field}")
    commits = manifest.get("candidate_commits")
    if not isinstance(commits, dict):
        errors.append("candidate_commits 必须是四工作树 Git 提交映射")
    else:
        for repository in REQUIRED_CANDIDATE_REPOS:
            commit = str(commits.get(repository, ""))
            if not re.fullmatch(r"[0-9a-fA-F]{7,64}", commit):
                errors.append(f"candidate_commits.{repository} 必须是 7～64 位 Git 提交摘要")
    if not isinstance(manifest.get("phases"), dict):
        errors.append("缺少 phases")
    ai_runtime = manifest.get("ai_runtime")
    if not isinstance(ai_runtime, dict) or not isinstance(ai_runtime.get("model_id"), str) \
            or not ai_runtime["model_id"].strip():
        errors.append("ai_runtime.model_id 必须声明本次验收的候选模型")
    try:
        started = parse_timestamp(manifest.get("started_at"))
        completed = parse_timestamp(manifest.get("completed_at"))
        if completed <= started:
            errors.append("completed_at 必须晚于 started_at")
    except ValueError:
        errors.append("started_at/completed_at 必须是带时区的 ISO-8601 时间")
    return errors
def _overall(results: List[CheckResult]) -> str:
    if any(result.status == "FAILED" for result in results):
        return "FAILED"
    if any(result.status == "NOT_RUN" for result in results):
        return "INCOMPLETE"
    return "PASSED"
