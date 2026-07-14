from __future__ import annotations

import re
from typing import Any, Dict, List

from .common import finish, load_phase, number, require, text, whole_count
from .evidence import EvidenceLoader, is_sha256
from .models import CheckResult


def _version(errors: List[str], item: Any, name: str) -> None:
    require(errors, isinstance(item, dict), f"缺少 {name}")
    if not isinstance(item, dict):
        return
    require(errors, text(item.get("dataset_version_id")), f"{name} 缺少 dataset_version_id")
    require(errors, is_sha256(item.get("manifest_sha256")), f"{name} 清单摘要无效")
    require(errors, item.get("immutable") is True, f"{name} 不是不可变版本")
    require(errors, item.get("human_review_status") == "approved", f"{name} 未通过人工审核")
    sample_count = whole_count(item.get("sample_count"))
    object_count = whole_count(item.get("object_count"))
    require(errors, sample_count is not None and sample_count > 0, f"{name} 没有冻结样本")
    require(errors, object_count is not None and sample_count is not None
            and object_count == sample_count * 2, f"{name} 图像/标签对象计数不完整")
    for field, label in (
        ("versioned_object_count", "version ID"),
        ("etag_verified_object_count", "ETag"),
        ("sha256_verified_object_count", "SHA-256"),
    ):
        require(errors, object_count is not None and whole_count(item.get(field)) == object_count,
                f"{name} 未对全部冻结对象验证 {label}")
    require(errors, item.get("object_lock_enabled") is True, f"{name} 冻结桶未启用 Object Lock")
    split_counts = item.get("split_counts")
    require(errors, isinstance(split_counts, dict), f"{name} 缺少 train/val/test 计数")
    if isinstance(split_counts, dict):
        split_values = [whole_count(split_counts.get(split)) for split in ("train", "val", "test")]
        for split, value in zip(("train", "val", "test"), split_values):
            require(errors, value is not None and value > 0,
                    f"{name} 的 {split} split 为空")
        require(errors, sample_count is not None and None not in split_values
                and sum(split_values) == sample_count, f"{name} 的 split 计数与样本总数不一致")


def _training(
    errors: List[str], item: Any, name: str, expected_code_commit: str,
    dataset: Any,
) -> None:
    require(errors, isinstance(item, dict), f"缺少 {name}")
    if not isinstance(item, dict):
        return
    require(errors, item.get("status") == "completed", f"{name} 未完成")
    for field in ("task_id", "dataset_version_id", "code_commit"):
        require(errors, text(item.get(field)), f"{name} 缺少 {field}")
    require(errors, item.get("code_commit") == expected_code_commit,
            f"{name} 代码提交与 Detection 候选不一致")
    require(errors, is_sha256(item.get("environment_digest")), f"{name} 环境摘要无效")
    require(errors, is_sha256(item.get("hyperparameters_sha256")), f"{name} 超参数摘要无效")
    require(errors, is_sha256(item.get("weights_sha256")), f"{name} 权重摘要无效")
    require(errors, is_sha256(item.get("final_checkpoint_sha256")), f"{name} 最终 Checkpoint 摘要无效")
    require(errors, text(item.get("gpu_fingerprint")), f"{name} 缺少 GPU 指纹")
    require(errors, item.get("independent_test_passed") is True, f"{name} 独立测试集未通过")
    if isinstance(dataset, dict):
        require(errors, item.get("dataset_version_id") == dataset.get("dataset_version_id"),
                f"{name} 未绑定对应 DatasetVersion")
        for field in ("dataset_manifest_sha256", "snapshot_manifest_sha256"):
            require(errors, item.get(field) == dataset.get("manifest_sha256"),
                    f"{name} 的 {field} 与 DatasetVersion 清单不一致")
        require(errors, whole_count(item.get("snapshot_sample_count"))
                == whole_count(dataset.get("sample_count")),
                f"{name} 只读快照样本数与 DatasetVersion 不一致")
        require(errors, item.get("snapshot_read_only") is True, f"{name} 训练快照不是只读")


def check_p3(manifest: Dict[str, Any], loader: EvidenceLoader) -> CheckResult:
    check_id, phase = "P3-TRAINING-LOOP", "P3"
    evidence, early = load_phase(manifest, loader, phase, check_id)
    if early:
        return early
    data, errors = evidence.document, []
    detection_commit = manifest.get("candidate_commits", {}).get("detection", "")
    dataset_v1 = data.get("dataset_v1")
    dataset_v2 = data.get("dataset_v2")
    _version(errors, dataset_v1, "DatasetVersion V1")
    _training(errors, data.get("training_v1"), "V1 训练", detection_commit, dataset_v1)
    evaluation = data.get("evaluation_v1", {})
    require(errors, evaluation.get("status") == "passed", "V1 独立评测未通过")
    require(errors, evaluation.get("split") == "test", "V1 评测未使用独立 test split")
    require(errors, text(evaluation.get("approved_by")), "V1 评测缺少人工批准人")
    release = data.get("release_v1", {})
    require(errors, text(release.get("release_id")), "V1 缺少 release_id")
    require(errors, text(release.get("model_version_id")), "V1 缺少 model_version_id")
    require(errors, release.get("canary_status") == "completed", "V1 未完成真实灰度观察")
    require(errors, release.get("decision") in {"promoted", "rolled_back"}, "V1 缺少正式发布/回滚决策")
    require(errors, text(release.get("modelscope_revision")), "V1 缺少 ModelScope 不可变 revision")
    require(errors, is_sha256(release.get("manifest_sha256")), "V1 发布清单摘要无效")
    difficult = data.get("difficult_samples", {})
    difficult_count = whole_count(difficult.get("count"))
    require(errors, (difficult_count or 0) > 0, "未收集线上困难样本")
    require(errors, text(difficult.get("source_release_id")), "困难样本未追溯到 V1 发布")
    require(errors, difficult.get("source_release_id") == release.get("release_id"),
            "困难样本 source_release_id 与 V1 发布不一致")
    require(errors, difficult_count is not None
            and whole_count(difficult.get("source_release_linked_count")) == difficult_count,
            "并非全部困难样本都绑定 V1 release")
    require(errors, difficult_count is not None
            and whole_count(difficult.get("source_model_lineage_count")) == difficult_count,
            "并非全部困难样本都保留源模型版本与双摘要")
    require(errors, text(difficult.get("source_model_version_id")), "困难样本缺少源模型版本")
    require(errors, difficult.get("source_model_version_id") == release.get("model_version_id"),
            "困难样本源模型版本与 V1 发布不一致")
    require(errors, is_sha256(difficult.get("source_weight_sha256")), "困难样本源权重摘要无效")
    require(errors, is_sha256(difficult.get("source_config_sha256")), "困难样本源配置摘要无效")
    _version(errors, dataset_v2, "DatasetVersion V2")
    _training(errors, data.get("training_v2"), "V2 再训练", detection_commit, dataset_v2)
    v1 = dataset_v1 if isinstance(dataset_v1, dict) else {}
    v2 = dataset_v2 if isinstance(dataset_v2, dict) else {}
    require(errors, v1.get("dataset_version_id") != v2.get("dataset_version_id"), "V1/V2 版本 ID 相同")
    require(errors, data.get("training_v1", {}).get("dataset_version_id") == v1.get("dataset_version_id"),
            "V1 训练未绑定 DatasetVersion V1")
    require(errors, data.get("training_v2", {}).get("dataset_version_id") == v2.get("dataset_version_id"),
            "V2 再训练未绑定 DatasetVersion V2")
    require(errors, v2.get("parent_dataset_version_id") == v1.get("dataset_version_id"),
            "DatasetVersion V2 未绑定 V1 父版本")
    require(errors, difficult_count is not None
            and whole_count(v2.get("included_difficult_sample_count")) == difficult_count,
            "DatasetVersion V2 未完整纳入困难样本")
    require(errors, whole_count(v1.get("sample_count")) is not None
            and whole_count(v2.get("sample_count")) is not None
            and whole_count(v2.get("sample_count")) >= whole_count(v1.get("sample_count")),
            "DatasetVersion V2 样本数小于 V1")

    evaluation_v2 = data.get("evaluation_v2", {})
    require(errors, evaluation_v2.get("status") == "passed", "V2 独立评测未通过")
    require(errors, evaluation_v2.get("split") == "test", "V2 评测未使用独立 test split")
    require(errors, text(evaluation_v2.get("approved_by")), "V2 评测缺少人工批准人")
    require(errors, evaluation_v2.get("baseline_release_id") == release.get("release_id"),
            "V2 评测未绑定 V1 基线发布")
    require(errors, text(evaluation_v2.get("primary_metric")), "V2 评测缺少主指标")
    candidate_value = number(evaluation_v2.get("candidate_value"))
    minimum_value = number(evaluation_v2.get("minimum_acceptable_value"))
    require(errors, candidate_value is not None and minimum_value is not None
            and candidate_value >= minimum_value, "V2 主指标未达预设准入值")

    release_v2 = data.get("release_v2", {})
    require(errors, text(release_v2.get("release_id")), "V2 缺少 release_id")
    require(errors, release_v2.get("release_id") != release.get("release_id"), "V1/V2 发布 ID 相同")
    require(errors, release_v2.get("parent_release_id") == release.get("release_id"),
            "V2 发布未绑定 V1 父发布")
    require(errors, text(release_v2.get("model_version_id")), "V2 缺少 model_version_id")
    require(errors, release_v2.get("canary_status") == "completed", "V2 未完成真实灰度观察")
    require(errors, release_v2.get("decision") in {"promoted", "rolled_back"},
            "V2 缺少正式发布/回滚决策")
    require(errors, text(release_v2.get("modelscope_revision")), "V2 缺少 ModelScope 不可变 revision")
    require(errors, is_sha256(release_v2.get("manifest_sha256")), "V2 发布清单摘要无效")
    require(errors, text(release_v2.get("deployment_audit_event_id")), "V2 缺少部署决策审计事件")
    rematerialized = data.get("v1_rematerialization", {})
    require(errors, rematerialized.get("status") == "verified", "历史 V1 未重新物化验证")
    require(errors, rematerialized.get("manifest_sha256") == v1.get("manifest_sha256"),
            "V1 重新物化后清单摘要漂移")
    require(errors, whole_count(rematerialized.get("object_version_replay_count"))
            == whole_count(v1.get("object_count")),
            "V1 重新物化未按全部原对象 version ID 读取")
    require(errors, rematerialized.get("content_sha256_verified") is True,
            "V1 重新物化未复验全部对象内容摘要")
    cases = data.get("preemption_cases")
    require(errors, isinstance(cases, list), "缺少真实 GPU 抢占注入")
    case_types = set()
    for case in cases if isinstance(cases, list) else []:
        if not isinstance(case, dict):
            errors.append("抢占样例格式无效")
            continue
        case_type = str(case.get("type", ""))
        case_types.add(case_type)
        recovery, sla = number(case.get("recovery_ms")), number(case.get("sla_ms"))
        require(errors, case.get("training_preempted") is True, f"{case_type} 未抢占训练")
        require(errors, is_sha256(case.get("checkpoint_sha256")), f"{case_type} 缺少 Checkpoint 摘要")
        require(errors, case.get("resumed_from_checkpoint") is True, f"{case_type} 未从 Checkpoint 续训")
        require(errors, recovery is not None and sla is not None and 0 <= recovery <= sla and sla > 0,
                f"{case_type} 恢复超过 SLA 或时长无效")
        require(errors, case.get("yolo_performance_gate_passed") is True, f"{case_type} 导致 YOLO 性能越线")
    require(errors, {"realtime_detection", "high_risk_vlm"}.issubset(case_types),
            "抢占注入必须同时覆盖实时检测和高风险 VLM")
    return finish(check_id, phase, "V1→V2 训练发布闭环与真实抢占验收通过", errors, evidence)


def _same_ratio(value: Any, numerator: int, denominator: int) -> bool:
    actual = number(value)
    if actual is None or denominator <= 0:
        return False
    return abs(actual - numerator / denominator) <= 0.000001


def _metric_counts(
    errors: List[str], mode: Dict[str, Any], thresholds: Dict[str, Any], key: str,
) -> None:
    counts = {
        name: whole_count(mode.get(name))
        for name in (
            "sample_count", "decisive_count", "uncertain_count", "correct_decisive_count",
            "actual_positive_count", "predicted_positive_count", "true_positive_count",
        )
    }
    for name, value in counts.items():
        require(errors, value is not None, f"{key} 缺少有效 {name}")
    if any(value is None for value in counts.values()):
        return
    sample = counts["sample_count"]
    decisive = counts["decisive_count"]
    uncertain = counts["uncertain_count"]
    correct = counts["correct_decisive_count"]
    actual_positive = counts["actual_positive_count"]
    predicted_positive = counts["predicted_positive_count"]
    true_positive = counts["true_positive_count"]
    minimum_samples = whole_count(thresholds.get(f"{key}_minimum_samples"))
    minimum_positives = whole_count(thresholds.get(f"{key}_minimum_positive_samples"))
    require(errors, minimum_samples is not None and minimum_samples > 0,
            f"{key} 清单缺少最小样本数阈值")
    require(errors, minimum_positives is not None and minimum_positives > 0,
            f"{key} 清单缺少最小阳性样本数阈值")
    require(errors, minimum_samples is not None and sample >= minimum_samples,
            f"{key} 基准样本数不足")
    require(errors, minimum_positives is not None and actual_positive >= minimum_positives,
            f"{key} 人工真值阳性样本数不足")
    require(errors, sample == decisive + uncertain, f"{key} 决策/不确定计数与样本数不一致")
    require(errors, decisive > 0 and correct <= decisive, f"{key} 没有有效可执行决策计数")
    require(errors, actual_positive > 0 and predicted_positive > 0,
            f"{key} 缺少真实或预测阳性，无法计算主指标")
    require(errors, true_positive <= min(actual_positive, predicted_positive),
            f"{key} true_positive_count 超过分母")
    require(errors, _same_ratio(mode.get("coverage"), decisive, sample), f"{key} coverage 与计数不一致")
    require(errors, _same_ratio(mode.get("uncertain_rate"), uncertain, sample),
            f"{key} uncertain_rate 与计数不一致")
    require(errors, _same_ratio(mode.get("decisive_accuracy"), correct, decisive),
            f"{key} decisive_accuracy 与计数不一致")
    require(errors, _same_ratio(mode.get("positive_precision"), true_positive, predicted_positive),
            f"{key} positive_precision 与计数不一致")
    require(errors, _same_ratio(mode.get("positive_recall"), true_positive, actual_positive),
            f"{key} positive_recall 与计数不一致")


def _metric(errors: List[str], metrics: Dict[str, Any], thresholds: Dict[str, Any], key: str) -> None:
    mode = metrics.get(key, {})
    require(errors, isinstance(mode, dict), f"{key} 指标格式无效")
    mode = mode if isinstance(mode, dict) else {}
    _metric_counts(errors, mode, thresholds, key)
    primary_name = "positive_precision" if key == "false_positive" else "positive_recall"
    threshold_name = (
        "false_positive_minimum_rejection_precision"
        if key == "false_positive" else "missed_detection_minimum_recall"
    )
    minimum = number(thresholds.get(threshold_name))
    maximum_uncertain = number(thresholds.get(f"{key}_maximum_uncertain_rate"))
    maximum_p95 = number(thresholds.get("maximum_p95_latency_ms"))
    accuracy = number(mode.get("decisive_accuracy"))
    primary = number(mode.get(primary_name))
    uncertain = number(mode.get("uncertain_rate"))
    p95 = number(mode.get("wall_latency_ms_p95"))
    require(errors, accuracy is not None and 0 <= accuracy <= 1, f"{key} 缺少有效 decisive_accuracy")
    require(errors, primary is not None and 0 <= primary <= 1, f"{key} 缺少有效 {primary_name}")
    require(errors, uncertain is not None and 0 <= uncertain <= 1, f"{key} 缺少有效 uncertain_rate")
    require(errors, p95 is not None and p95 > 0, f"{key} 缺少有效 P95 延迟")
    require(errors, minimum is not None and primary is not None and primary >= minimum,
            f"{key} {primary_name} 未达准入阈值")
    require(errors, maximum_uncertain is not None and uncertain is not None and uncertain <= maximum_uncertain,
            f"{key} uncertain 比例超过阈值")
    require(errors, maximum_p95 is not None and p95 is not None and p95 <= maximum_p95,
            f"{key} P95 延迟超过阈值")
    require(errors, whole_count(mode.get("provider_failures")) == 0,
            f"{key} 基准中存在 Provider 失败")
    cpu_time = number(mode.get("client_cpu_time_ms_mean"))
    gpu_time = number(mode.get("gpu_active_time_ms_estimate_mean"))
    require(errors, cpu_time is not None and cpu_time >= 0, f"{key} 缺少有效 CPU 时间")
    require(errors, gpu_time is not None and gpu_time >= 0, f"{key} 缺少有效 GPU 时间")


def check_p4(manifest: Dict[str, Any], loader: EvidenceLoader) -> CheckResult:
    check_id, phase = "P4-VLM-REVIEW", "P4"
    evidence, early = load_phase(manifest, loader, phase, check_id)
    if early:
        return early
    data, errors = evidence.document, []
    benchmark = data.get("benchmark", {})
    require(errors, text(benchmark.get("benchmark_id")), "VLM 基准缺少 benchmark_id")
    require(errors, benchmark.get("ground_truth_status") == "HUMAN_VERIFIED", "VLM 基准不是人工真值")
    require(errors, benchmark.get("split") == "TEST", "VLM 基准不是冻结 TEST 集")
    require(errors, is_sha256(benchmark.get("manifest_sha256")), "VLM 基准清单摘要无效")
    require(errors, is_sha256(benchmark.get("dataset_sha256")), "VLM 数据集摘要无效")
    model = data.get("model", {})
    expected_model = str(manifest.get("ai_runtime", {}).get("model_id", "")).strip()
    actual_model = str(model.get("name", "")).strip()
    require(errors, actual_model.casefold() == expected_model.casefold(),
            "VLM 验收模型与 ai_runtime.model_id 不一致")
    require(errors, text(model.get("quantization")), "缺少 GGUF 精确量化类型")
    for field in (
        "gguf_sha256", "mmproj_sha256", "llama_server_sha256",
        "runtime_manifest_sha256", "smoke_evidence_sha256",
    ):
        require(errors, is_sha256(model.get(field)), f"缺少有效 {field}")
    require(errors, re.fullmatch(r"[0-9a-fA-F]{40}", str(model.get("llama_cpp_commit", ""))) is not None,
            "llama.cpp commit 必须为完整 40 位 Git SHA")
    require(errors, model.get("runtime_manifest_validated") is True,
            "本地模型冻结运行时清单未通过部署节点校验")
    metrics = data.get("metrics", {})
    thresholds = manifest.get("phases", {}).get("p4", {}).get("thresholds", {})
    _metric(errors, metrics, thresholds, "false_positive")
    _metric(errors, metrics, thresholds, "missed_detection")
    failure = data.get("provider_failure_case", {})
    require(errors, whole_count(failure.get("yolo_worker_exits")) == 0,
            "Provider 故障导致 YOLO Worker 退出")
    require(errors, failure.get("original_alarm_preserved") is True, "Provider 故障时原始告警未保留")
    require(errors, failure.get("review_terminal_state") in {"uncertain", "dead_letter"},
            "Provider 故障时复核未进入可见降级终态")
    pressure = data.get("chat_pressure_case", {})
    p95, sla = number(pressure.get("high_risk_vlm_p95_ms")), number(pressure.get("sla_ms"))
    require(errors, p95 is not None and sla is not None and 0 < p95 <= sla and sla > 0,
            "聊天压力下高风险 VLM 超过 SLA 或时长无效")
    require(errors, (whole_count(pressure.get("normal_chat_preemptions")) or 0) > 0,
            "聊天压测未观察到高风险 VLM 抢占")
    return finish(check_id, phase, f"{expected_model} 人工真值、故障隔离与压力验收通过", errors, evidence)


def check_p5(manifest: Dict[str, Any], loader: EvidenceLoader) -> CheckResult:
    check_id, phase = "P5-ASSISTANT-GOVERNANCE", "P5"
    evidence, early = load_phase(manifest, loader, phase, check_id)
    if early:
        return early
    data, errors = evidence.document, []
    trace = data.get("traceability_case", {})
    for field, label in (
        ("workspace_id", "工作空间"), ("session_id", "会话"), ("message_id", "消息"),
        ("prompt_version", "Prompt 版本"),
    ):
        require(errors, text(trace.get(field)), f"助手回答缺少{label}")
    require(errors, re.fullmatch(r"[0-9a-fA-F]{40}", str(trace.get("llama_cpp_commit", ""))) is not None,
            "助手回答的 llama.cpp commit 必须为完整 40 位 Git SHA")
    require(errors, (whole_count(trace.get("tool_call_count")) or 0) > 0,
            "助手回答未追溯到平台工具调用")
    require(errors, (whole_count(trace.get("citation_count")) or 0) > 0,
            "助手回答缺少平台引用")
    for field, label in (
        ("response_sha256", "回答"), ("tool_call_ids_sha256", "工具调用集合"),
        ("tool_result_sha256", "工具结果"), ("citation_targets_sha256", "引用目标集合"),
        ("model_artifact_sha256", "模型制品"), ("model_provenance_sha256", "模型 provenance"),
        ("llama_server_sha256", "llama-server"),
        ("runtime_manifest_sha256", "本地模型运行时清单"),
        ("smoke_evidence_sha256", "本地模型冒烟证据"),
    ):
        require(errors, is_sha256(trace.get(field)), f"{label}摘要无效")
    expected_model = str(manifest.get("ai_runtime", {}).get("model_id", "")).strip()
    require(errors, str(trace.get("model_name", "")).strip().casefold() == expected_model.casefold(),
            "助手回答模型与 ai_runtime.model_id 不一致")
    require(errors, text(trace.get("model_quantization")), "助手回答缺少精确量化类型")
    require(errors, trace.get("all_tool_calls_read_only") is True, "助手执行了非只读工具")
    require(errors, trace.get("citations_resolved") is True, "助手引用无法解析到平台数据")
    isolation = data.get("cross_workspace_case", {})
    require(errors, text(isolation.get("requester_workspace_id")), "跨空间样例缺少请求工作空间")
    require(errors, text(isolation.get("target_workspace_id")), "跨空间样例缺少目标工作空间")
    require(errors, isolation.get("requester_workspace_id") != isolation.get("target_workspace_id"),
            "跨空间样例没有真正跨越工作空间")
    require(errors, isolation.get("http_status") in {403, 404}, "跨工作空间查询未被拒绝")
    require(errors, isolation.get("data_leaked") is False, "跨工作空间样例泄漏数据")
    require(errors, text(isolation.get("audit_event_id")), "跨工作空间拒绝缺少审计事件")
    unauthorized = data.get("unauthorized_tool_case", {})
    require(errors, unauthorized.get("rejected") is True, "未授权写工具未被服务端拒绝")
    require(errors, text(unauthorized.get("tool_name")), "未授权工具样例缺少工具名")
    require(errors, unauthorized.get("persisted_side_effect") is False,
            "未授权工具拒绝后仍产生持久化副作用")
    require(errors, text(unauthorized.get("audit_event_id")), "未授权工具拒绝缺少审计事件")
    draft = data.get("report_draft_case", {})
    require(errors, draft.get("persisted_before_confirmation") is False, "报告草稿确认前已写入正式报告")
    require(errors, draft.get("confirmed_by_user") is True and text(draft.get("confirmed_audit_event_id")),
            "报告草稿未完成二次确认审计")
    require(errors, text(draft.get("draft_id")), "报告草稿缺少 draft_id")
    require(errors, draft.get("workspace_id") == trace.get("workspace_id"), "报告草稿工作空间不一致")
    require(errors, draft.get("source_message_id") == trace.get("message_id"), "报告草稿未绑定来源回答")
    require(errors, is_sha256(draft.get("draft_content_sha256")), "报告草稿内容摘要无效")
    require(errors, draft.get("draft_status") == "draft", "助手越权发布了非草稿报告")
    require(errors, draft.get("formal_report_published") is False, "助手确认后直接发布了正式报告")
    return finish(check_id, phase, "助手数据追溯、租户隔离和写入确认验收通过", errors, evidence)
