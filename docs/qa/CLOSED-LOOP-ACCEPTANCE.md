# 大小模型协同闭环实机验收

本门禁把实施方案中 P0～P5 的外部验收条件转换为可归档、可重复判定的证据包。它不会启动生产服务、注入故障或修改数据；故障注入、训练、灰度和压力测试必须由获授权的操作人按生产变更流程执行，再将脱敏结果写入证据文件。

## 运行

复制 `closed-loop-acceptance.example.json` 到独立验收目录，将六个证据 JSON 放在该目录的 `evidence/` 下，并计算每个文件的 SHA-256。证据路径只能指向验收目录内部。

```powershell
python scripts/run-closed-loop-acceptance.py ^
  --manifest C:\acceptance\manifest.json ^
  --output-dir logs\closed-loop-acceptance
```

Linux：

```bash
python scripts/run-closed-loop-acceptance.py \
  --manifest /srv/acceptance/manifest.json \
  --output-dir logs/closed-loop-acceptance
```

退出码：

- `0`：P0～P5 全部通过；
- `1`：证据损坏、数据矛盾或指标未达阈值；
- `2`：至少一个阶段没有证据；
- `3`：清单无法读取或报告无法写入。

`NOT_RUN` 不等于通过。生产发布只能接受退出码 `0`，并应把 JSON、Markdown 报告和原始验收包一起归档。

## 证据共同规则

- 每个证据文件必须是 UTF-8 JSON 对象，并由清单中的 SHA-256 锁定。
- 清单使用 `schema_version: 2`，必须绑定目标环境、操作人、起止时间，以及 `candidate_commits.workspace/backend/detection/frontend` 四个独立工作树的 Git SHA；旧版单 `candidate_commit` 清单拒绝执行。
- 每个阶段证据必须包含 `schema_version: 2`，并重复记录与清单完全一致的 `run_id`、`target_environment` 和完整 `candidate_commits` 映射。
- 每个阶段还必须记录带时区的 `started_at`、`completed_at`，结束时间晚于开始时间，且阶段窗口完整位于清单总窗口内；跨轮次、早于本次开始或晚于本次结束的证据会直接失败。
- 只写脱敏后的 ID、指标、摘要和状态；Token、Cookie、密钥、图像内容和完整日志不得进入证据包。
- 指标必须来自目标候选版本和目标硬件，不能用单元测试、Mock 或其他机器的结果替代。
- 当前脚本验证证据完整性和业务不变量，不提供身份签名。正式审计时应由制品库/CI 对整个验收包追加组织级签名。

每份 `p0`～`p5` 证据的共同信封至少包含：

```json
{
  "schema_version": 2,
  "run_id": "prod-20260715-candidate-abcdef1",
  "target_environment": "production-rtx4080super",
  "candidate_commits": {
    "workspace": "1111111",
    "backend": "2222222",
    "detection": "3333333",
    "frontend": "4444444"
  },
  "started_at": "2026-07-14T00:00:00Z",
  "completed_at": "2026-07-15T00:00:01Z"
}
```

## P0：热路径与 24 小时长稳

`p0-hotpath.json` 必须包含：

- `duration_seconds`、`stream_count`（1～4）、`sample_count`；
- `yolo_worker_exits`、`accepted_events`、`terminal_events`、`duplicate_terminal_events`；
- `latency_baseline`：包含 `input_fps_mean`、`inference_fps_mean`、`inference_latency_ms_p50`、`inference_latency_ms_p95`、`dropped_frame_rate`、`gpu_memory_mb_peak`；
- `fault_injections[]`：`dependency` 只能为 `saver` 或 `backend`，两类故障都必须至少出现一次，并包含 `outage_seconds`、`drain_seconds`、`yolo_worker_exits`。

清单的 `phases.p0.thresholds` 必须显式固化 `minimum_input_fps`、`minimum_inference_fps`、`maximum_inference_latency_ms_p95`、`maximum_dropped_frame_rate` 和 `maximum_gpu_memory_mb`。这些值应在候选验收开始前依据业务基线审批，不得在看到结果后回填放宽。

门禁要求运行至少 24 小时，且 `duration_seconds` 不得超过该阶段 `started_at` 到 `completed_at` 的真实窗口；FPS、P95、丢帧和显存必须满足清单门槛，P50 不得大于 P95；Saver 与后端分别中断至少 300 秒、YOLO Worker 不退出、恢复后 0～600 秒内排空、所有非零受理事件进入唯一终态。流数、采样数和事件数必须为非负整数。`NaN`、`Infinity`、负延迟、负排空时长或分数计数均视为缺失/无效。

## P1：不可变模型追溯

`p1-traceability.json` 先以 `deployment` 证明当前部署事实，再由 `events[]` 至少提供一个真实检测事件：

- `deployment`：`model_version_id`、`release_id`、`lifecycle_status: "production"`、不可变 `modelscope_revision`、`manifest_sha256`、`weights_sha256`、`config_sha256`、`deployment_audit_event_id`，以及为 true 的 `immutable_artifact_verified` 和 `active_pointer_verified`；
- `events[]`：`event_id`、`workspace_id`、`model_version_id`、`release_id`、`model_name`、`model_version`、`policy_version`、`runtime_backend`；
- 每个事件的 `weights_sha256`、`config_sha256`、`ontology_sha256` 和 `binding_status: "verified"`。

事件 ID 不得重复。事件的模型版本、发布 ID、权重和配置摘要必须与 `deployment` 完全一致，不能只证明“某个历史模型曾产生事件”。

## P2：制品与离线回流

`p2-artifacts-offline.json` 必须包含：

- `artifact_tasks[]`：实际完成的 `onnx`、`tensorrt_fp16`、`tensorrt_int8` 三种任务，记录 `task_id`、`status`、`manifest_sha256`、`artifact_sha256`、`build_environment_sha256`、`audit_event_count`、`consistency_passed`；
- 每个任务同时记录 `validation_dataset_sha256`、3～100 的 `validation_sample_count`、`source_detection_count`、`artifact_detection_count`、`matched_detection_count`、`minimum_matched_iou`、`maximum_confidence_delta`；源模型正检测数必须大于 0，三项检测数一致，最低 IoU 不小于 0.8，最大置信度偏差不大于 0.1；
- `tensorrt_int8` 任务额外记录 `calibration_dataset_sha256`、`calibration_yaml_sha256` 和至少 32 的 `calibration_sample_count`；
- `retry_case`：从 `failed` 经至少第二次尝试变为 `completed`；
- `incompatible_engine_case`：不兼容 Engine 被拒绝且有明确原因；
- `offline_dataset_case`：离线任务、模型版本、数据集和样本 ID，以及样本标注状态。

INT8 任务必须使用真实校准集；验收包保存脱敏摘要、样本数和逐框聚合统计，完整构建日志、校准图片清单、环境指纹及逐图比较结果仍保留在原始制品任务中。

## P3：V1 到 V2 的训练发布闭环

`p3-training-loop.json` 必须覆盖：

- `dataset_v1`、`dataset_v2`：除 ID、manifest SHA 和人工审核状态外，记录 `sample_count`、图像+标签 `object_count`、`versioned_object_count`、`etag_verified_object_count`、`sha256_verified_object_count`、`object_lock_enabled` 和非空 train/val/test 计数；所有对象覆盖计数必须等于 `object_count == sample_count * 2`；
- `training_v1`、`training_v2`：训练代码 SHA 必须等于 `candidate_commits.detection`，环境、超参数、权重和最终 Checkpoint 使用 SHA-256；`dataset_manifest_sha256` 与只读 `snapshot_manifest_sha256` 必须等于对应 DatasetVersion，快照样本数也必须一致；
- `evaluation_v1`、`release_v1`；
- `difficult_samples`、`dataset_v2`、`training_v2`，其中 V2 必须绑定 V1 父数据版本并完整纳入困难样本；
- `evaluation_v2`：独立 test split、人工批准、V1 基线发布、主指标和预设最低准入值；
- `release_v2`：不同于 V1 的发布 ID、V1 父发布、模型版本、ModelScope revision、发布清单摘要、真实灰度结果、正式发布/回滚决策和部署审计事件；
- `v1_rematerialization`，其清单摘要与原 V1 完全一致，按原 version ID 重读的对象数等于 V1 对象总数，并再次通过全部内容 SHA-256；
- `preemption_cases[]` 同时包含 `realtime_detection` 和 `high_risk_vlm`。

数据集需不可变、启用 Object Lock 且人工审核，所有对象和 split 计数必须是非负整数且 split 总和等于样本数；训练记录需与 Detection 候选及对应 DatasetVersion 精确一致。V1 必须经过独立 test split、人工批准、ModelScope revision 和真实灰度，最终明确发布或回滚。困难样本的 `source_release_id` 必须等于 V1 的 `release_id`，源模型版本必须等于 V1 发布模型，`source_release_linked_count/source_model_lineage_count` 必须覆盖全部样本，并保留 PT/YAML 双摘要。V2 必须完成独立评测、达到预设主指标准入值、真实灰度和可审计的发布/回滚决策，不能以“训练完成”代替闭环完成。两个抢占样例都必须生成 Checkpoint、在正数 SLA 内恢复并从该 Checkpoint 续训，且 YOLO 性能门禁不越线。

## P4：当前候选 VLM（示例为 Qwen3.5-9B）

`p4-vlm-review.json` 必须来自冻结的 `HUMAN_VERIFIED` / `TEST` 基准，包含：

- `benchmark` 的清单和数据集 SHA-256；
- `model` 的型号必须精确匹配验收清单 `ai_runtime.model_id`，并记录精确 GGUF 量化类型、GGUF/mmproj/llama-server 摘要、冻结运行时 manifest 摘要、完整 40 位 llama.cpp commit、多模态冒烟证据摘要和部署节点 manifest 校验结果；
- `metrics.false_positive` 与 `metrics.missed_detection`：除 `coverage`、`decisive_accuracy`、`positive_precision`、`positive_recall`、`uncertain_rate`、`wall_latency_ms_p95`、CPU/GPU 时间及 Provider 失败数外，必须同时提供 `sample_count`、`decisive_count`、`uncertain_count`、`correct_decisive_count`、`actual_positive_count`、`predicted_positive_count`、`true_positive_count`；门禁会从计数复算全部比例；
- `provider_failure_case`：YOLO 不退出、原始告警保留、复核进入 `uncertain` 或死信；
- `chat_pressure_case`：高风险 VLM P95、SLA 和普通聊天被抢占次数。

准入阈值写在清单而不是证据中，避免执行后修改测量结果。除误检 `positive_precision`、漏检 `positive_recall`、两类 uncertain 和 P95 外，还必须预先设置两类任务各自的 `minimum_samples` 与 `minimum_positive_samples`，防止极小样本或零人工阳性得到虚假满分。所有计数必须为非负整数，样本数等于可执行决策与不确定数之和，真正例不得超过人工/预测阳性分母，聚合比例必须与计数一致。示例中的 100 个总样本、30 个阳性和 90%/10% 仅为建议起点，冻结测试集前应由业务方确认。

## P5：助手治理

`p5-assistant-governance.json` 必须包含：

- `traceability_case`：工作空间、会话、消息、Prompt 版本、完整 40 位 llama.cpp commit、正整数工具/引用计数，以及回答、工具调用 ID 集合、工具结果、引用目标集合、模型制品、模型 provenance、llama-server、冻结运行时 manifest 和冒烟证据的 SHA-256；模型名称必须匹配 `ai_runtime.model_id` 并记录精确量化类型，全部工具调用必须只读，全部引用必须能解析到平台数据；
- `cross_workspace_case`：请求工作空间与目标工作空间必须为两个不同的非空 ID，请求返回 403/404、`data_leaked` 为 false，并产生可追溯审计事件；
- `unauthorized_tool_case`：记录具体工具名，未授权写工具必须被服务端拒绝、产生审计事件且 `persisted_side_effect` 为 false；
- `report_draft_case`：草稿必须绑定同一工作空间和来源消息，记录草稿内容 SHA-256，确认前不得写入正式报告；用户确认后仍保持 `draft` 且 `formal_report_published` 为 false，只记录确认审计事件，正式发布不属于助手可直接执行的能力。

上述字段必须来自部署后的服务端审计账本、对象摘要和权限反例执行结果，不能用前端计数或人工填写的成功布尔值代替。

## 自测与集成门禁

验收器使用 Python 标准库，不新增运行依赖。它的完整/缺失/篡改/指标回退场景已接入：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/quality-gate.ps1 integration
```

该命令只验证验收器与跨仓路径，不替代生产 P0～P5 实机验收。
