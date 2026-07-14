from __future__ import annotations

from datetime import datetime
import math
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .evidence import EvidenceError, EvidenceLoader, LoadedEvidence
from .models import CheckResult, failed, not_run

SCHEMA_VERSION = 2
REQUIRED_CANDIDATE_REPOS = ("workspace", "backend", "detection", "frontend")


def load_phase(
    manifest: Dict[str, Any], loader: EvidenceLoader, phase: str, check_id: str
) -> Tuple[Optional[LoadedEvidence], Optional[CheckResult]]:
    section = manifest.get("phases", {}).get(phase.lower())
    if not isinstance(section, dict) or not section.get("evidence"):
        return None, not_run(check_id, phase, f"{phase} 未提供实机验收证据")
    try:
        evidence = loader.load(section["evidence"])
    except EvidenceError as exc:
        return None, failed(check_id, phase, f"{phase} 证据校验失败", [str(exc)])
    envelope_errors = []
    if evidence.document.get("schema_version") != SCHEMA_VERSION:
        envelope_errors.append(f"阶段证据 schema_version 必须为 {SCHEMA_VERSION}")
    for field in ("run_id", "target_environment"):
        if evidence.document.get(field) != manifest.get(field):
            envelope_errors.append(f"阶段证据 {field} 与验收清单不一致")
    if evidence.document.get("candidate_commits") != manifest.get("candidate_commits"):
        envelope_errors.append("阶段证据 candidate_commits 与验收清单不一致")
    try:
        phase_started = parse_timestamp(evidence.document.get("started_at"))
        phase_completed = parse_timestamp(evidence.document.get("completed_at"))
        manifest_started = parse_timestamp(manifest.get("started_at"))
        manifest_completed = parse_timestamp(manifest.get("completed_at"))
        if phase_completed <= phase_started:
            envelope_errors.append("阶段证据 completed_at 必须晚于 started_at")
        if phase_started < manifest_started or phase_completed > manifest_completed:
            envelope_errors.append("阶段证据时间窗必须完整位于本次验收清单时间窗内")
    except ValueError:
        envelope_errors.append("阶段证据 started_at/completed_at 必须是带时区的 ISO-8601 时间")
    if envelope_errors:
        return None, failed(
            check_id, phase, f"{phase} 证据与本次候选不匹配",
            envelope_errors, evidence.sha256,
        )
    return evidence, None


def require(errors: List[str], condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


def text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) else None
    except (TypeError, ValueError):
        return None


def whole_count(value: Any) -> Optional[int]:
    parsed = number(value)
    if parsed is None or parsed < 0 or not parsed.is_integer():
        return None
    return int(parsed)


def parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp required")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timezone required")
    return parsed


def includes(values: Any, required: Iterable[str]) -> bool:
    normalized = {str(item).lower() for item in values} if isinstance(values, list) else set()
    return set(required).issubset(normalized)


def finish(
    check_id: str, phase: str, summary: str, errors: List[str], evidence: LoadedEvidence
) -> CheckResult:
    if errors:
        return failed(check_id, phase, f"{phase} 验收未通过", errors, evidence.sha256)
    from .models import passed

    return passed(check_id, phase, summary, evidence.sha256)
