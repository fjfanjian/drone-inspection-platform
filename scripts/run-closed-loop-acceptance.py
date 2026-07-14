#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from closed_loop_acceptance.report import write_reports
from closed_loop_acceptance.runner import run_acceptance


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验 P0～P5 真实环境验收证据并生成不可静默放行的报告"
    )
    parser.add_argument("--manifest", required=True, type=Path, help="验收包中的 manifest.json")
    parser.add_argument("--output-dir", required=True, type=Path, help="报告输出目录")
    args = parser.parse_args()
    try:
        run = run_acceptance(args.manifest.resolve())
        json_path, markdown_path = write_reports(run, args.output_dir.resolve())
    except (OSError, ValueError) as exc:
        print(f"验收器启动失败: {exc}", file=sys.stderr)
        return 3
    print(f"总体结论: {run.overall_status}")
    print(f"JSON: {json_path}")
    print(f"Markdown: {markdown_path}")
    return run.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
