from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class CheckResult:
    check_id: str
    phase: str
    status: str
    summary: str
    details: List[str] = field(default_factory=list)
    evidence_sha256: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def passed(check_id: str, phase: str, summary: str, sha: str) -> CheckResult:
    return CheckResult(check_id, phase, "PASSED", summary, evidence_sha256=sha)


def failed(
    check_id: str, phase: str, summary: str, details: List[str], sha: Optional[str] = None
) -> CheckResult:
    return CheckResult(check_id, phase, "FAILED", summary, details, sha)


def not_run(check_id: str, phase: str, reason: str) -> CheckResult:
    return CheckResult(check_id, phase, "NOT_RUN", reason)
