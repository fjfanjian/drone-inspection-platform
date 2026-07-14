from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict


@dataclass(frozen=True)
class LoadedEvidence:
    document: Dict[str, Any]
    path: Path
    sha256: str


class EvidenceError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class EvidenceLoader:
    def __init__(self, bundle_root: Path) -> None:
        self.bundle_root = bundle_root.resolve()

    def load(self, reference: Any) -> LoadedEvidence:
        if not isinstance(reference, dict):
            raise EvidenceError("证据引用必须包含 path 和 sha256")
        relative = str(reference.get("path", "")).strip()
        expected = str(reference.get("sha256", "")).strip().lower()
        if not relative or not _is_sha256(expected):
            raise EvidenceError("证据路径或 SHA-256 不完整")
        candidate = (self.bundle_root / relative).resolve()
        try:
            candidate.relative_to(self.bundle_root)
        except ValueError as exc:
            raise EvidenceError("证据路径越出验收包目录") from exc
        if not candidate.is_file():
            raise EvidenceError(f"证据文件不存在: {relative}")
        actual = sha256_file(candidate)
        if actual != expected:
            raise EvidenceError(f"证据 SHA-256 漂移: {relative}")
        try:
            document = json.loads(candidate.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise EvidenceError(f"证据不是有效 UTF-8 JSON: {relative}") from exc
        if not isinstance(document, dict):
            raise EvidenceError(f"证据根节点必须是对象: {relative}")
        return LoadedEvidence(document, candidate, actual)


def _is_sha256(value: str) -> bool:
    return len(value) == 64 and all(char in "0123456789abcdef" for char in value)


def is_sha256(value: Any) -> bool:
    return _is_sha256(str(value or "").lower())
