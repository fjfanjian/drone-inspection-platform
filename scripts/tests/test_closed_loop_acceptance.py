from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import Optional

from scripts.closed_loop_acceptance.report import write_reports
from scripts.closed_loop_acceptance.runner import run_acceptance


SHA = "a" * 64
RUN_STARTED = "2026-07-13T00:00:00Z"
RUN_COMPLETED = "2026-07-14T00:00:01Z"
COMMITS = {
    "workspace": "1111111",
    "backend": "2222222",
    "detection": "abcdef1",
    "frontend": "3333333",
}


def _training(
    task_id: str, dataset_id: str, manifest_sha: str = SHA, sample_count: int = 30,
) -> dict:
    return {
        "task_id": task_id, "dataset_version_id": dataset_id, "status": "completed",
        "code_commit": COMMITS["detection"], "environment_digest": SHA,
        "dataset_manifest_sha256": manifest_sha, "snapshot_manifest_sha256": manifest_sha,
        "snapshot_sample_count": sample_count, "snapshot_read_only": True,
        "hyperparameters_sha256": SHA, "weights_sha256": SHA, "final_checkpoint_sha256": SHA,
        "gpu_fingerprint": "RTX 4080 SUPER/driver 570.133.07", "independent_test_passed": True,
    }


def _dataset(version_id: str, sha: str = SHA, sample_count: int = 30) -> dict:
    if sample_count == 30:
        split_counts = {"train": 20, "val": 5, "test": 5}
    else:
        split_counts = {"train": sample_count - 12, "val": 6, "test": 6}
    return {
        "dataset_version_id": version_id, "manifest_sha256": sha,
        "immutable": True, "human_review_status": "approved",
        "sample_count": sample_count, "object_count": sample_count * 2,
        "versioned_object_count": sample_count * 2,
        "etag_verified_object_count": sample_count * 2,
        "sha256_verified_object_count": sample_count * 2,
        "object_lock_enabled": True, "split_counts": split_counts,
    }


def _metrics() -> dict:
    return {
        "sample_count": 20, "decisive_count": 20, "uncertain_count": 0,
        "correct_decisive_count": 19, "actual_positive_count": 20,
        "predicted_positive_count": 20, "true_positive_count": 19,
        "coverage": 1.0, "decisive_accuracy": 0.95,
        "positive_precision": 0.95, "positive_recall": 0.95, "uncertain_rate": 0.0,
        "wall_latency_ms_p95": 5000, "provider_failures": 0,
        "client_cpu_time_ms_mean": 20, "gpu_active_time_ms_estimate_mean": 4500,
    }


def _artifact_task(index: int, format_name: str) -> dict:
    task = {
        "task_id": f"task-{index}",
        "format": format_name,
        "status": "completed",
        "manifest_sha256": SHA,
        "artifact_sha256": SHA,
        "build_environment_sha256": SHA,
        "validation_dataset_sha256": SHA,
        "validation_sample_count": 20,
        "source_detection_count": 42,
        "artifact_detection_count": 42,
        "matched_detection_count": 42,
        "minimum_matched_iou": 0.92,
        "maximum_confidence_delta": 0.04,
        "audit_event_count": 2,
        "consistency_passed": True,
    }
    if format_name == "tensorrt_int8":
        task.update({
            "calibration_dataset_sha256": SHA,
            "calibration_yaml_sha256": SHA,
            "calibration_sample_count": 32,
        })
    return task


def passing_evidence() -> dict:
    p0 = {
        "duration_seconds": 86401, "stream_count": 4, "sample_count": 8640,
        "yolo_worker_exits": 0, "duplicate_terminal_events": 0,
        "accepted_events": 20, "terminal_events": 20,
        "fault_injections": [
            {
                "dependency": dependency, "outage_seconds": 300,
                "yolo_worker_exits": 0, "drain_seconds": 480,
            }
            for dependency in ("saver", "backend")
        ],
        "latency_baseline": {
            "input_fps_mean": 25,
            "inference_fps_mean": 20,
            "inference_latency_ms_p50": 20,
            "inference_latency_ms_p95": 30,
            "dropped_frame_rate": 0.01,
            "gpu_memory_mb_peak": 8_000,
        },
    }
    p1 = {
        "deployment": {
            "model_version_id": "version-1", "release_id": "release-1",
            "lifecycle_status": "production", "modelscope_revision": "revision-1",
            "manifest_sha256": SHA, "weights_sha256": SHA, "config_sha256": SHA,
            "immutable_artifact_verified": True, "active_pointer_verified": True,
            "deployment_audit_event_id": "audit-deploy-1",
        },
        "events": [{
            "event_id": "event-1", "workspace_id": "workspace-1",
            "model_version_id": "version-1", "release_id": "release-1",
            "model_name": "ppe", "model_version": "1.0.0", "policy_version": "policy-1",
            "runtime_backend": "tensorrt_fp16", "weights_sha256": SHA,
            "config_sha256": SHA, "ontology_sha256": SHA, "binding_status": "verified",
        }],
    }
    p2 = {
        "artifact_tasks": [
            _artifact_task(index, format_name)
            for index, format_name in enumerate(("onnx", "tensorrt_fp16", "tensorrt_int8"))
        ],
        "retry_case": {"initial_status": "failed", "final_status": "completed", "attempts": 2},
        "incompatible_engine_case": {"rejected": True, "reason": "compute capability mismatch"},
        "offline_dataset_case": {
            "inference_task_id": "offline-1", "dataset_id": "dataset-1",
            "sample_id": "sample-1", "model_version_id": "version-1",
            "dataset_sample_status": "pre_labeled",
        },
    }
    p3 = {
        "dataset_v1": _dataset("dataset-v1"), "training_v1": _training("train-v1", "dataset-v1"),
        "evaluation_v1": {"status": "passed", "split": "test", "approved_by": "reviewer"},
        "release_v1": {
            "release_id": "release-v1", "canary_status": "completed", "decision": "promoted",
            "model_version_id": "model-v1", "modelscope_revision": "revision-v1",
            "manifest_sha256": SHA,
        },
        "difficult_samples": {
            "count": 5, "source_release_id": "release-v1",
            "source_release_linked_count": 5, "source_model_lineage_count": 5,
            "source_model_version_id": "model-v1",
            "source_weight_sha256": SHA, "source_config_sha256": SHA,
        },
        "dataset_v2": {
            **_dataset("dataset-v2", "b" * 64, 35),
            "parent_dataset_version_id": "dataset-v1",
            "included_difficult_sample_count": 5,
        },
        "training_v2": _training("train-v2", "dataset-v2", "b" * 64, 35),
        "evaluation_v2": {
            "status": "passed", "split": "test", "approved_by": "reviewer",
            "baseline_release_id": "release-v1", "primary_metric": "mAP50",
            "candidate_value": 0.82, "minimum_acceptable_value": 0.75,
        },
        "release_v2": {
            "release_id": "release-v2", "parent_release_id": "release-v1",
            "model_version_id": "model-v2", "canary_status": "completed",
            "decision": "promoted", "modelscope_revision": "revision-v2",
            "manifest_sha256": "c" * 64,
            "deployment_audit_event_id": "audit-release-v2",
        },
        "v1_rematerialization": {
            "status": "verified", "manifest_sha256": SHA,
            "object_version_replay_count": 60, "content_sha256_verified": True,
        },
        "preemption_cases": [{
            "type": kind, "training_preempted": True, "checkpoint_sha256": SHA,
            "resumed_from_checkpoint": True, "recovery_ms": 1000, "sla_ms": 3000,
            "yolo_performance_gate_passed": True,
        } for kind in ("realtime_detection", "high_risk_vlm")],
    }
    p4 = {
        "benchmark": {
            "benchmark_id": "human-vlm-v1",
            "ground_truth_status": "HUMAN_VERIFIED", "split": "TEST",
            "manifest_sha256": SHA, "dataset_sha256": SHA,
        },
        "model": {
            "name": "Qwen3.5-9B", "quantization": "Q4_K_M",
            "gguf_sha256": SHA, "mmproj_sha256": SHA,
            "llama_server_sha256": SHA, "runtime_manifest_sha256": SHA,
            "smoke_evidence_sha256": SHA, "llama_cpp_commit": "c" * 40,
            "runtime_manifest_validated": True,
        },
        "metrics": {"false_positive": _metrics(), "missed_detection": _metrics()},
        "provider_failure_case": {
            "yolo_worker_exits": 0, "original_alarm_preserved": True,
            "review_terminal_state": "uncertain",
        },
        "chat_pressure_case": {
            "high_risk_vlm_p95_ms": 5000, "sla_ms": 6000, "normal_chat_preemptions": 2,
        },
    }
    p5 = {
        "traceability_case": {
            "workspace_id": "workspace-1", "session_id": "session-1", "message_id": "message-1",
            "tool_call_count": 1, "citation_count": 1,
            "response_sha256": SHA, "tool_call_ids_sha256": SHA,
            "tool_result_sha256": SHA, "citation_targets_sha256": SHA,
            "model_name": "Qwen3.5-9B", "model_quantization": "Q4_K_M",
            "model_artifact_sha256": SHA, "model_provenance_sha256": SHA,
            "llama_server_sha256": SHA, "runtime_manifest_sha256": SHA,
            "smoke_evidence_sha256": SHA,
            "prompt_version": "assistant-v1", "llama_cpp_commit": "c" * 40,
            "all_tool_calls_read_only": True, "citations_resolved": True,
        },
        "cross_workspace_case": {
            "requester_workspace_id": "workspace-1", "target_workspace_id": "workspace-2",
            "http_status": 403, "data_leaked": False, "audit_event_id": "audit-cross-space",
        },
        "unauthorized_tool_case": {
            "tool_name": "publish_report", "rejected": True,
            "persisted_side_effect": False, "audit_event_id": "audit-denied",
        },
        "report_draft_case": {
            "draft_id": "draft-1", "workspace_id": "workspace-1",
            "source_message_id": "message-1", "draft_content_sha256": SHA,
            "persisted_before_confirmation": False, "confirmed_by_user": True,
            "confirmed_audit_event_id": "audit-confirmed",
            "draft_status": "draft", "formal_report_published": False,
        },
    }
    return {"p0": p0, "p1": p1, "p2": p2, "p3": p3, "p4": p4, "p5": p5}


class AcceptanceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _bundle(self, evidence: dict, omit: Optional[str] = None) -> Path:
        phases = {}
        for phase, document in evidence.items():
            if phase == omit:
                continue
            path = self.root / f"{phase}.json"
            document = {
                "schema_version": 2, "run_id": "acceptance-1",
                "target_environment": "production", "candidate_commits": COMMITS,
                "started_at": RUN_STARTED, "completed_at": RUN_COMPLETED,
                **document,
            }
            raw = (json.dumps(document, ensure_ascii=False, sort_keys=True) + "\n").encode()
            path.write_bytes(raw)
            phases[phase] = {"evidence": {"path": path.name, "sha256": hashlib.sha256(raw).hexdigest()}}
        phases.setdefault("p4", {}).setdefault("thresholds", {
            "false_positive_minimum_samples": 20,
            "false_positive_minimum_positive_samples": 10,
            "missed_detection_minimum_samples": 20,
            "missed_detection_minimum_positive_samples": 10,
            "false_positive_minimum_rejection_precision": 0.9,
            "missed_detection_minimum_recall": 0.9,
            "false_positive_maximum_uncertain_rate": 0.1,
            "missed_detection_maximum_uncertain_rate": 0.1,
            "maximum_p95_latency_ms": 6000,
        })
        phases.setdefault("p0", {}).setdefault("thresholds", {
            "minimum_input_fps": 20,
            "minimum_inference_fps": 15,
            "maximum_inference_latency_ms_p95": 50,
            "maximum_dropped_frame_rate": 0.05,
            "maximum_gpu_memory_mb": 15_000,
        })
        manifest = {
            "schema_version": 2, "run_id": "acceptance-1", "target_environment": "production",
            "candidate_commits": COMMITS, "operator": "tester",
            "ai_runtime": {"model_id": "Qwen3.5-9B"},
            "started_at": RUN_STARTED, "completed_at": RUN_COMPLETED,
            "phases": phases,
        }
        path = self.root / "manifest.json"
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def _rewrite_phase(self, manifest_path: Path, phase: str, changes: dict) -> None:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        reference = manifest["phases"][phase]["evidence"]
        evidence_path = self.root / reference["path"]
        document = json.loads(evidence_path.read_text(encoding="utf-8"))
        document.update(changes)
        raw = (json.dumps(document, ensure_ascii=False, sort_keys=True) + "\n").encode()
        evidence_path.write_bytes(raw)
        reference["sha256"] = hashlib.sha256(raw).hexdigest()
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_complete_bundle_passes_and_writes_reports(self) -> None:
        run = run_acceptance(self._bundle(passing_evidence()))
        self.assertEqual("PASSED", run.overall_status)
        self.assertEqual(0, run.exit_code)
        self.assertEqual({"PASSED"}, {result.status for result in run.results})
        json_path, markdown_path = write_reports(run, self.root / "report")
        self.assertTrue(json_path.is_file())
        report = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(2, report["schema_version"])
        self.assertEqual(COMMITS, report["candidate_commits"])
        markdown = markdown_path.read_text(encoding="utf-8")
        self.assertIn("总体结论：**PASSED**", markdown)
        self.assertIn(f"Detection 候选提交：{COMMITS['detection']}", markdown)

    def test_manifest_can_select_a_non_qwen_runtime_model(self) -> None:
        manifest_path = self._bundle(passing_evidence())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["ai_runtime"]["model_id"] = "Local-Vision-Model-12B"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        self._rewrite_phase(manifest_path, "p4", {
            "model": {**passing_evidence()["p4"]["model"], "name": "Local-Vision-Model-12B"},
        })
        trace = passing_evidence()["p5"]["traceability_case"]
        self._rewrite_phase(manifest_path, "p5", {
            "traceability_case": {**trace, "model_name": "Local-Vision-Model-12B"},
        })

        run = run_acceptance(manifest_path)

        self.assertEqual("PASSED", run.overall_status)

    def test_manifest_requires_explicit_ai_runtime_model(self) -> None:
        manifest_path = self._bundle(passing_evidence())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        del manifest["ai_runtime"]
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

        run = run_acceptance(manifest_path)

        self.assertEqual("FAILED", run.overall_status)
        self.assertTrue(any("ai_runtime.model_id" in detail for detail in run.results[0].details))

    def test_missing_phase_is_not_run_and_blocks_acceptance(self) -> None:
        run = run_acceptance(self._bundle(passing_evidence(), omit="p2"))
        self.assertEqual("INCOMPLETE", run.overall_status)
        self.assertEqual(2, run.exit_code)
        self.assertEqual("NOT_RUN", next(item for item in run.results if item.phase == "P2").status)

    def test_tampered_evidence_fails_closed(self) -> None:
        manifest = self._bundle(passing_evidence())
        (self.root / "p1.json").write_text('{"events":[]}', encoding="utf-8")
        run = run_acceptance(manifest)
        self.assertEqual("FAILED", run.overall_status)
        self.assertEqual("FAILED", next(item for item in run.results if item.phase == "P1").status)

    def test_vlm_threshold_regression_fails(self) -> None:
        evidence = passing_evidence()
        evidence["p4"]["metrics"]["missed_detection"]["positive_recall"] = 0.2
        run = run_acceptance(self._bundle(evidence))
        result = next(item for item in run.results if item.phase == "P4")
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("positive_recall" in detail for detail in result.details))

    def test_phase_without_timezone_window_fails_closed(self) -> None:
        manifest = self._bundle(passing_evidence())
        self._rewrite_phase(manifest, "p1", {"started_at": None})
        result = next(item for item in run_acceptance(manifest).results if item.phase == "P1")
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("带时区" in detail for detail in result.details))

    def test_phase_window_outside_manifest_fails_closed(self) -> None:
        manifest = self._bundle(passing_evidence())
        self._rewrite_phase(manifest, "p5", {"completed_at": "2026-07-14T00:00:02Z"})
        result = next(item for item in run_acceptance(manifest).results if item.phase == "P5")
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("验收清单时间窗" in detail for detail in result.details))

    def test_p0_duration_cannot_exceed_evidence_window(self) -> None:
        manifest = self._bundle(passing_evidence())
        self._rewrite_phase(manifest, "p0", {"completed_at": "2026-07-14T00:00:00Z"})
        result = next(item for item in run_acceptance(manifest).results if item.phase == "P0")
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("连续运行时长超过" in detail for detail in result.details))

    def test_p0_performance_regression_fails_threshold(self) -> None:
        evidence = passing_evidence()
        evidence["p0"]["latency_baseline"]["inference_latency_ms_p95"] = 80
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P0"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("P95 超过" in detail for detail in result.details))

    def test_p0_rejects_negative_drain_and_fractional_counts(self) -> None:
        evidence = passing_evidence()
        evidence["p0"]["fault_injections"][0]["drain_seconds"] = -1
        evidence["p0"]["accepted_events"] = 20.5
        evidence["p0"]["terminal_events"] = 20.5
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P0"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("积压" in detail or "事件计数" in detail for detail in result.details))

    def test_p1_requires_verified_production_active_pointer(self) -> None:
        evidence = passing_evidence()
        evidence["p1"]["deployment"]["active_pointer_verified"] = False
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P1"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("active 指针" in detail for detail in result.details))

    def test_non_finite_metric_fails_closed(self) -> None:
        evidence = passing_evidence()
        evidence["p4"]["metrics"]["false_positive"]["positive_precision"] = "Infinity"
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P4"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("positive_precision" in detail for detail in result.details))

    def test_int8_artifact_without_calibration_snapshot_fails_closed(self) -> None:
        evidence = passing_evidence()
        del evidence["p2"]["artifact_tasks"][2]["calibration_yaml_sha256"]
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P2"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("校准 YAML" in detail for detail in result.details))

    def test_artifact_zero_detection_consistency_fails_closed(self) -> None:
        evidence = passing_evidence()
        task = evidence["p2"]["artifact_tasks"][0]
        task.update({
            "source_detection_count": 0,
            "artifact_detection_count": 0,
            "matched_detection_count": 0,
        })
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P2"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("0==0" in detail for detail in result.details))

    def test_phase_candidate_commits_must_match_manifest(self) -> None:
        manifest = self._bundle(passing_evidence())
        mismatched = {**COMMITS, "frontend": "4444444"}
        self._rewrite_phase(manifest, "p5", {"candidate_commits": mismatched})
        result = next(item for item in run_acceptance(manifest).results if item.phase == "P5")
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("candidate_commits" in detail for detail in result.details))

    def test_training_commit_must_match_detection_candidate(self) -> None:
        evidence = passing_evidence()
        evidence["p3"]["training_v1"]["code_commit"] = "5555555"
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P3"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("Detection 候选" in detail for detail in result.details))

    def test_dataset_without_complete_object_versions_fails_closed(self) -> None:
        evidence = passing_evidence()
        evidence["p3"]["dataset_v1"]["versioned_object_count"] = 59
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P3"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("version ID" in detail for detail in result.details))

    def test_dataset_rejects_fractional_counts(self) -> None:
        evidence = passing_evidence()
        evidence["p3"]["dataset_v1"]["sample_count"] = 30.5
        evidence["p3"]["dataset_v1"]["object_count"] = 61
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P3"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("冻结样本" in detail or "对象计数" in detail for detail in result.details))

    def test_v2_must_complete_evaluation_and_release_decision(self) -> None:
        evidence = passing_evidence()
        del evidence["p3"]["release_v2"]["deployment_audit_event_id"]
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P3"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("部署决策审计事件" in detail for detail in result.details))

    def test_training_snapshot_must_match_dataset_manifest(self) -> None:
        evidence = passing_evidence()
        evidence["p3"]["training_v2"]["snapshot_manifest_sha256"] = SHA
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P3"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("snapshot_manifest_sha256" in detail for detail in result.details))

    def test_legacy_single_commit_schema_is_rejected(self) -> None:
        manifest_path = self._bundle(passing_evidence())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["schema_version"] = 1
        manifest["candidate_commit"] = COMMITS["detection"]
        del manifest["candidate_commits"]
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        run = run_acceptance(manifest_path)
        self.assertEqual("FAILED", run.overall_status)
        self.assertTrue(any("schema_version 必须为 2" in detail for detail in run.results[0].details))

    def test_manifest_requires_all_candidate_repositories(self) -> None:
        manifest_path = self._bundle(passing_evidence())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        del manifest["candidate_commits"]["frontend"]
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        run = run_acceptance(manifest_path)
        self.assertEqual("FAILED", run.overall_status)
        self.assertTrue(any("candidate_commits.frontend" in detail for detail in run.results[0].details))

    def test_invalid_candidate_commit_shape_still_writes_failed_report(self) -> None:
        manifest_path = self._bundle(passing_evidence())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["candidate_commits"] = "not-a-map"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        run = run_acceptance(manifest_path)
        self.assertEqual("FAILED", run.overall_status)
        json_path, markdown_path = write_reports(run, self.root / "invalid-report")
        self.assertTrue(json_path.is_file())
        self.assertIn("总体结论：**FAILED**", markdown_path.read_text(encoding="utf-8"))

    def test_vlm_aggregate_metric_must_match_confusion_counts(self) -> None:
        evidence = passing_evidence()
        evidence["p4"]["metrics"]["missed_detection"]["positive_recall"] = 1.0
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P4"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("positive_recall 与计数不一致" in detail for detail in result.details))

    def test_vlm_benchmark_requires_minimum_human_positive_samples(self) -> None:
        evidence = passing_evidence()
        mode = evidence["p4"]["metrics"]["false_positive"]
        mode.update({
            "actual_positive_count": 1,
            "predicted_positive_count": 1,
            "true_positive_count": 1,
            "positive_precision": 1.0,
            "positive_recall": 1.0,
        })
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P4"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("人工真值阳性样本数不足" in detail for detail in result.details))

    def test_vlm_pressure_rejects_fractional_preemptions_and_negative_latency(self) -> None:
        evidence = passing_evidence()
        evidence["p4"]["chat_pressure_case"].update({
            "high_risk_vlm_p95_ms": -1,
            "normal_chat_preemptions": 0.5,
        })
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P4"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("时长无效" in detail or "抢占" in detail for detail in result.details))

    def test_vlm_runtime_identity_requires_frozen_manifest_and_full_commit(self) -> None:
        evidence = passing_evidence()
        evidence["p4"]["model"]["llama_cpp_commit"] = "abcdef1"
        del evidence["p4"]["model"]["runtime_manifest_sha256"]
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P4"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("完整 40 位" in detail for detail in result.details))
        self.assertTrue(any("runtime_manifest_sha256" in detail for detail in result.details))

    def test_assistant_trace_requires_model_and_citation_provenance(self) -> None:
        evidence = passing_evidence()
        del evidence["p5"]["traceability_case"]["citation_targets_sha256"]
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P5"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("引用目标集合摘要无效" in detail for detail in result.details))

    def test_assistant_trace_requires_runtime_manifest_provenance(self) -> None:
        evidence = passing_evidence()
        evidence["p5"]["traceability_case"]["llama_cpp_commit"] = "abcdef1"
        del evidence["p5"]["traceability_case"]["runtime_manifest_sha256"]
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P5"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("完整 40 位" in detail for detail in result.details))
        self.assertTrue(any("本地模型运行时清单摘要无效" in detail for detail in result.details))

    def test_rejected_assistant_tool_must_have_no_side_effect(self) -> None:
        evidence = passing_evidence()
        evidence["p5"]["unauthorized_tool_case"]["persisted_side_effect"] = True
        result = next(
            item for item in run_acceptance(self._bundle(evidence)).results if item.phase == "P5"
        )
        self.assertEqual("FAILED", result.status)
        self.assertTrue(any("持久化副作用" in detail for detail in result.details))


if __name__ == "__main__":
    unittest.main()
