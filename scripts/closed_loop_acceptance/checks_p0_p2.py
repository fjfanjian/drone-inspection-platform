from __future__ import annotations

from typing import Any, Dict, List

from .common import finish, includes, load_phase, number, parse_timestamp, require, text, whole_count
from .evidence import EvidenceLoader, is_sha256
from .models import CheckResult


def _check_p0_performance(
    manifest: Dict[str, Any], data: Dict[str, Any], errors: List[str]
) -> None:
    baseline = data.get("latency_baseline")
    require(errors, isinstance(baseline, dict), "缺少延迟/丢帧/资源基线")
    baseline = baseline if isinstance(baseline, dict) else {}
    thresholds = manifest.get("phases", {}).get("p0", {}).get("thresholds")
    require(errors, isinstance(thresholds, dict), "P0 清单缺少性能准入阈值")
    thresholds = thresholds if isinstance(thresholds, dict) else {}

    input_fps = number(baseline.get("input_fps_mean"))
    minimum_input_fps = number(thresholds.get("minimum_input_fps"))
    require(errors, input_fps is not None and input_fps > 0, "P0 基线缺少有效 input_fps_mean")
    require(errors, minimum_input_fps is not None and minimum_input_fps > 0,
            "P0 清单缺少有效 minimum_input_fps")
    require(errors, input_fps is not None and minimum_input_fps is not None
            and input_fps >= minimum_input_fps, "P0 输入 FPS 低于准入阈值")

    inference_fps = number(baseline.get("inference_fps_mean"))
    minimum_inference_fps = number(thresholds.get("minimum_inference_fps"))
    require(errors, inference_fps is not None and inference_fps > 0,
            "P0 基线缺少有效 inference_fps_mean")
    require(errors, minimum_inference_fps is not None and minimum_inference_fps > 0,
            "P0 清单缺少有效 minimum_inference_fps")
    require(errors, inference_fps is not None and minimum_inference_fps is not None
            and inference_fps >= minimum_inference_fps, "P0 推理 FPS 低于准入阈值")

    latency_p50 = number(baseline.get("inference_latency_ms_p50"))
    latency_p95 = number(baseline.get("inference_latency_ms_p95"))
    maximum_latency_p95 = number(thresholds.get("maximum_inference_latency_ms_p95"))
    require(errors, latency_p50 is not None and latency_p50 >= 0,
            "P0 基线缺少有效 inference_latency_ms_p50")
    require(errors, latency_p95 is not None and latency_p95 >= 0,
            "P0 基线缺少有效 inference_latency_ms_p95")
    require(errors, latency_p50 is not None and latency_p95 is not None and latency_p50 <= latency_p95,
            "P0 推理延迟 P50 大于 P95")
    require(errors, maximum_latency_p95 is not None and maximum_latency_p95 > 0,
            "P0 清单缺少有效 maximum_inference_latency_ms_p95")
    require(errors, latency_p95 is not None and maximum_latency_p95 is not None
            and latency_p95 <= maximum_latency_p95, "P0 推理延迟 P95 超过准入阈值")

    dropped_rate = number(baseline.get("dropped_frame_rate"))
    maximum_dropped_rate = number(thresholds.get("maximum_dropped_frame_rate"))
    require(errors, dropped_rate is not None and 0 <= dropped_rate <= 1,
            "P0 基线缺少有效 dropped_frame_rate")
    require(errors, maximum_dropped_rate is not None and 0 <= maximum_dropped_rate <= 1,
            "P0 清单缺少有效 maximum_dropped_frame_rate")
    require(errors, dropped_rate is not None and maximum_dropped_rate is not None
            and dropped_rate <= maximum_dropped_rate, "P0 丢帧率超过准入阈值")

    gpu_memory = number(baseline.get("gpu_memory_mb_peak"))
    maximum_gpu_memory = number(thresholds.get("maximum_gpu_memory_mb"))
    require(errors, gpu_memory is not None and gpu_memory > 0,
            "P0 基线缺少有效 gpu_memory_mb_peak")
    require(errors, maximum_gpu_memory is not None and maximum_gpu_memory > 0,
            "P0 清单缺少有效 maximum_gpu_memory_mb")
    require(errors, gpu_memory is not None and maximum_gpu_memory is not None
            and gpu_memory <= maximum_gpu_memory, "P0 峰值显存超过准入阈值")


def check_p0(manifest: Dict[str, Any], loader: EvidenceLoader) -> CheckResult:
    check_id, phase = "P0-HOTPATH", "P0"
    evidence, early = load_phase(manifest, loader, phase, check_id)
    if early:
        return early
    data, errors = evidence.document, []
    duration = number(data.get("duration_seconds"))
    streams = whole_count(data.get("stream_count"))
    require(errors, duration is not None and duration >= 86_400, "连续运行时长未达 24 小时")
    evidence_window = (
        parse_timestamp(data.get("completed_at")) - parse_timestamp(data.get("started_at"))
    ).total_seconds()
    require(errors, duration is not None and duration <= evidence_window,
            "声明的连续运行时长超过阶段证据起止时间窗")
    require(errors, streams is not None and 1 <= streams <= 4, "代表性视频流必须为 1～4 路")
    require(errors, (whole_count(data.get("sample_count")) or 0) > 0, "缺少有效定时采样数")
    require(errors, whole_count(data.get("yolo_worker_exits")) == 0,
            "YOLO Worker 在验收窗口内退出")
    require(errors, whole_count(data.get("duplicate_terminal_events")) == 0,
            "发现重复最终事件")
    accepted = whole_count(data.get("accepted_events"))
    terminal = whole_count(data.get("terminal_events"))
    require(errors, accepted is not None and accepted > 0 and terminal is not None,
            "缺少有效已受理/终态事件计数")
    require(errors, accepted == terminal if accepted is not None and terminal is not None else False,
            "已受理事件尚未全部进入终态")
    faults = data.get("fault_injections")
    require(errors, isinstance(faults, list) and bool(faults), "缺少 Saver/后端真实故障注入")
    if isinstance(faults, list):
        dependencies = set()
        for index, fault in enumerate(faults):
            if not isinstance(fault, dict):
                errors.append(f"故障注入 #{index + 1} 格式无效")
                continue
            dependency = str(fault.get("dependency", "")).lower()
            dependencies.add(dependency)
            outage = number(fault.get("outage_seconds"))
            drain = number(fault.get("drain_seconds"))
            require(errors, dependency in {"saver", "backend"},
                    f"故障注入 #{index + 1} dependency 必须为 saver 或 backend")
            require(errors, outage is not None and outage >= 300,
                    f"{dependency or '#'+str(index + 1)} 中断未达 5 分钟")
            require(errors, whole_count(fault.get("yolo_worker_exits")) == 0,
                    f"{dependency or '#'+str(index + 1)} 中断导致 YOLO Worker 退出")
            require(errors, drain is not None and 0 <= drain <= 600,
                    f"{dependency or '#'+str(index + 1)} 恢复后积压未在 10 分钟内排空")
        require(errors, {"saver", "backend"}.issubset(dependencies),
                "故障注入必须同时覆盖 saver 和 backend")
    _check_p0_performance(manifest, data, errors)
    return finish(check_id, phase, "24h 热路与依赖中断验收通过", errors, evidence)


def check_p1(manifest: Dict[str, Any], loader: EvidenceLoader) -> CheckResult:
    check_id, phase = "P1-TRACEABILITY", "P1"
    evidence, early = load_phase(manifest, loader, phase, check_id)
    if early:
        return early
    data, errors = evidence.document, []
    deployment = data.get("deployment", {})
    for field, label in (
        ("model_version_id", "模型版本"), ("release_id", "发布"),
        ("modelscope_revision", "ModelScope revision"),
        ("deployment_audit_event_id", "部署审计事件"),
    ):
        require(errors, text(deployment.get(field)), f"P1 部署证据缺少{label}")
    require(errors, deployment.get("lifecycle_status") == "production",
            "P1 模型生命周期不是 production")
    for field, label in (
        ("manifest_sha256", "发布清单"), ("weights_sha256", "权重"),
        ("config_sha256", "配置"),
    ):
        require(errors, is_sha256(deployment.get(field)), f"P1 部署{label}摘要无效")
    require(errors, deployment.get("immutable_artifact_verified") is True,
            "P1 部署未复验不可变制品")
    require(errors, deployment.get("active_pointer_verified") is True,
            "P1 运行时 active 指针未复验")

    events = data.get("events")
    require(errors, isinstance(events, list) and bool(events), "缺少真实检测事件追溯样本")
    seen = set()
    for index, event in enumerate(events if isinstance(events, list) else []):
        prefix = f"事件 #{index + 1}"
        if not isinstance(event, dict):
            errors.append(f"{prefix} 格式无效")
            continue
        event_id = event.get("event_id")
        require(errors, text(event_id), f"{prefix} 缺少 event_id")
        require(errors, event_id not in seen, f"{prefix} event_id 重复")
        seen.add(event_id)
        for field in (
            "workspace_id", "model_version_id", "release_id", "model_name",
            "model_version", "policy_version", "runtime_backend",
        ):
            require(errors, text(event.get(field)), f"{prefix} 缺少 {field}")
        require(errors, is_sha256(event.get("weights_sha256")), f"{prefix} 权重摘要无效")
        require(errors, is_sha256(event.get("config_sha256")), f"{prefix} 配置摘要无效")
        require(errors, is_sha256(event.get("ontology_sha256")), f"{prefix} 本体摘要无效")
        require(errors, event.get("binding_status") == "verified", f"{prefix} 绑定未经运行时校验")
        require(errors, event.get("model_version_id") == deployment.get("model_version_id"),
                f"{prefix} 未绑定当前 production 模型版本")
        require(errors, event.get("release_id") == deployment.get("release_id"),
                f"{prefix} 未绑定当前 production 发布")
        require(errors, event.get("weights_sha256") == deployment.get("weights_sha256"),
                f"{prefix} 权重摘要与 production 发布不一致")
        require(errors, event.get("config_sha256") == deployment.get("config_sha256"),
                f"{prefix} 配置摘要与 production 发布不一致")
    return finish(check_id, phase, "事件可追溯到唯一不可变模型与配置", errors, evidence)


def _check_artifact_task(task: Dict[str, Any], errors: List[str]) -> str:
    task_id = task.get("task_id")
    prefix = f"转换任务 {task_id}"
    format_name = str(task.get("format", "")).lower()
    require(errors, task.get("status") == "completed", f"{prefix} 未完成")
    for field, label in (
        ("manifest_sha256", "清单"),
        ("artifact_sha256", "制品"),
        ("build_environment_sha256", "构建环境"),
        ("validation_dataset_sha256", "验证集"),
    ):
        require(errors, is_sha256(task.get(field)), f"{prefix} {label}摘要无效")
    require(errors, text(task_id), "转换任务缺少 task_id")
    audit_events = whole_count(task.get("audit_event_count"))
    require(errors, audit_events is not None and audit_events > 0, f"{prefix} 缺少审计事件")
    require(errors, task.get("consistency_passed") is True, f"{prefix} 一致性未通过")

    validation_samples = whole_count(task.get("validation_sample_count"))
    source_count = whole_count(task.get("source_detection_count"))
    artifact_count = whole_count(task.get("artifact_detection_count"))
    matched_count = whole_count(task.get("matched_detection_count"))
    require(errors, validation_samples is not None and 3 <= validation_samples <= 100,
            f"{prefix} 真实验证样本数不在 3～100")
    require(errors, source_count is not None and source_count > 0,
            f"{prefix} 源模型没有正检测，存在 0==0 假绿风险")
    require(errors, artifact_count is not None and artifact_count == source_count,
            f"{prefix} 源模型与制品检测数量不一致")
    require(errors, matched_count is not None and matched_count == source_count,
            f"{prefix} 逐框匹配数量不完整")
    minimum_iou = number(task.get("minimum_matched_iou"))
    maximum_delta = number(task.get("maximum_confidence_delta"))
    require(errors, minimum_iou is not None and 0.8 <= minimum_iou <= 1,
            f"{prefix} 最低匹配 IoU 未达 0.8")
    require(errors, maximum_delta is not None and 0 <= maximum_delta <= 0.1,
            f"{prefix} 最大置信度偏差超过 0.1")

    if format_name == "tensorrt_int8":
        require(errors, is_sha256(task.get("calibration_dataset_sha256")),
                f"{prefix} INT8 校准集摘要无效")
        require(errors, is_sha256(task.get("calibration_yaml_sha256")),
                f"{prefix} INT8 校准 YAML 摘要无效")
        calibration_samples = whole_count(task.get("calibration_sample_count"))
        require(errors, calibration_samples is not None and calibration_samples >= 32,
                f"{prefix} INT8 校准样本少于 32")
    return format_name


def check_p2(manifest: Dict[str, Any], loader: EvidenceLoader) -> CheckResult:
    check_id, phase = "P2-ARTIFACT-OFFLINE", "P2"
    evidence, early = load_phase(manifest, loader, phase, check_id)
    if early:
        return early
    data, errors = evidence.document, []
    tasks = data.get("artifact_tasks")
    require(errors, isinstance(tasks, list) and bool(tasks), "缺少真实模型转换任务")
    formats: List[str] = []
    task_ids = set()
    for task in tasks if isinstance(tasks, list) else []:
        if not isinstance(task, dict):
            errors.append("转换任务格式无效")
            continue
        task_id = task.get("task_id")
        require(errors, task_id not in task_ids, f"转换任务 {task_id} 重复")
        task_ids.add(task_id)
        formats.append(_check_artifact_task(task, errors))
    require(errors, includes(formats, ("onnx", "tensorrt_fp16", "tensorrt_int8")),
            "未完成 ONNX、TensorRT FP16、TensorRT INT8 实机构建矩阵")
    retry = data.get("retry_case", {})
    require(errors, retry.get("initial_status") == "failed", "重试样例未记录初始失败")
    require(errors, retry.get("final_status") == "completed", "转换任务重试后未完成")
    require(errors, (whole_count(retry.get("attempts")) or 0) >= 2, "重试样例 attempts 小于 2")
    incompatible = data.get("incompatible_engine_case", {})
    require(errors, incompatible.get("rejected") is True and text(incompatible.get("reason")),
            "不兼容 TensorRT Engine 未被明确拒绝")
    offline = data.get("offline_dataset_case", {})
    for field in ("inference_task_id", "dataset_id", "sample_id", "model_version_id"):
        require(errors, text(offline.get(field)), f"离线结果回流缺少 {field}")
    require(errors, offline.get("dataset_sample_status") in {"unlabeled", "pre_labeled", "in_review", "approved"},
            "离线结果未进入数据集标注状态机")
    return finish(check_id, phase, "制品矩阵、重试、兼容拒绝和离线回流通过", errors, evidence)
