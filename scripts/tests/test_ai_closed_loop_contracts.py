import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DETECTION = ROOT / "DroneCloudSystem_detection-server"
BACKEND = ROOT / "DISys"
WEB = ROOT / "DroneCloudSystem-web"
PATH_KEY = re.compile(r"^  (/[^:]+):\s*$", re.MULTILINE)
FASTAPI_ROUTE = re.compile(r'@router\.(?:get|post|put|delete)\(\s*["\']([^"\']+)')


class AIClosedLoopContractsTest(unittest.TestCase):
    def test_openapi_documents_do_not_contain_duplicate_path_keys(self):
        for document in (BACKEND / "docs/openapi.yaml", DETECTION / "docs/openapi.yaml"):
            paths = PATH_KEY.findall(document.read_text(encoding="utf-8"))
            duplicates = sorted({path for path in paths if paths.count(path) > 1})
            self.assertFalse(duplicates, f"{document} contains duplicate paths: {duplicates}")

    def test_detection_internal_routes_are_documented_exactly(self):
        router_files = (
            "evidence.py",
            "vlm_review.py",
            "model_artifacts.py",
            "training_control.py",
            "model_canary.py",
        )
        source_routes = set()
        for filename in router_files:
            source = (DETECTION / "api/routers" / filename).read_text(encoding="utf-8")
            source_routes.update(FASTAPI_ROUTE.findall(source))
            self.assertNotIn("verify_admin_key", source)
            self.assertEqual(
                len(FASTAPI_ROUTE.findall(source)),
                source.count("verify_internal_control_key(request, admin_api_key)"),
                f"{filename} must fail closed on every route",
            )

        documented = set(PATH_KEY.findall((DETECTION / "docs/openapi.yaml").read_text(encoding="utf-8")))
        self.assertEqual(set(), source_routes - documented)

    def test_dynamic_local_model_catalog_and_internal_key_propagation_are_consistent(self):
        application = (
            BACKEND
            / "source/backend_service/sample/src/main/resources/application.yml"
        ).read_text(encoding="utf-8")
        java_config = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/ai/model/config/AIConfig.java"
        ).read_text(encoding="utf-8")
        compose = (BACKEND / "docker-compose.yml").read_text(encoding="utf-8")
        catalog = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/ai/provider/LocalAIModelCatalog.java"
        ).read_text(encoding="utf-8")
        assistant_controller = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/ai/controller/AIAssistantController.java"
        ).read_text(encoding="utf-8")
        frontend_api = (WEB / "src/api/assistant.js").read_text(encoding="utf-8")
        frontend_workspace = (
            WEB / "src/components/assistant/AIAssistantWorkspace.vue"
        ).read_text(encoding="utf-8")
        frontend_storage = (
            WEB / "src/services/assistantLocalStorage.js"
        ).read_text(encoding="utf-8")

        for binding in (
            "model: ${LOCAL_AI_MODEL:}",
            "text-model: ${LOCAL_AI_TEXT_MODEL:}",
            "vision-model: ${LOCAL_AI_VISION_MODEL:}",
        ):
            self.assertIn(binding, application)
        for field in (
            'private String model = ""',
            'private String textModel = ""',
            'private String visionModel = ""',
        ):
            self.assertIn(field, java_config)
        for binding in (
            "LOCAL_AI_MODEL=${LOCAL_AI_MODEL:-}",
            "LOCAL_AI_TEXT_MODEL=${LOCAL_AI_TEXT_MODEL:-}",
            "LOCAL_AI_VISION_MODEL=${LOCAL_AI_VISION_MODEL:-}",
        ):
            self.assertIn(binding, compose)
        self.assertIn('getJson("/v1/models")', catalog)
        self.assertIn('@GetMapping("/models")', assistant_controller)
        self.assertIn("listModels(workspaceId)", frontend_api)
        self.assertIn("normalizeAssistantModelCatalog", frontend_api)
        self.assertIn("text_capable", frontend_api)
        self.assertIn(":value=\"selectedModelId || undefined\"", frontend_workspace)
        self.assertIn("drone_cloud_assistant_state_v2", frontend_storage)
        self.assertIn(
            "DETECTION_SERVER_ADMIN_API_KEY=${DETECTION_SERVER_ADMIN_API_KEY:-}",
            compose,
        )

    def test_assistant_reasoning_effort_reaches_llama_cpp_request(self):
        request = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/ai/model/dto/AIAssistantChatRequest.java"
        ).read_text(encoding="utf-8")
        provider = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/ai/provider/LocalLlamaCppProvider.java"
        ).read_text(encoding="utf-8")
        frontend_config = (
            WEB / "src/components/assistant/assistant-config.js"
        ).read_text(encoding="utf-8")
        frontend_api = (WEB / "src/api/assistant.js").read_text(encoding="utf-8")

        self.assertIn('"low|mid|high|xhigh|max"', request)
        self.assertIn('root.put("thinking_budget_tokens", thinkingBudget)', provider)
        for effort in ("low", "mid", "high", "xhigh", "max"):
            self.assertIn(f"value: '{effort}'", frontend_config)
        self.assertIn("reasoning_effort: payload.reasoningEffort", frontend_api)

    def test_atomic_governance_and_frontend_routes_are_wired_end_to_end(self):
        backend_paths = set(
            PATH_KEY.findall((BACKEND / "docs/openapi.yaml").read_text(encoding="utf-8"))
        )
        expected_paths = {
            "/ai/api/v1/admin/runtime/maintenance",
            "/ai/api/v1/admin/runtime/training-admission",
            "/media/api/v1/workspaces/{workspace_id}/ai-engineering/governance/prompt-versions",
            "/media/api/v1/workspaces/{workspace_id}/ai-engineering/governance/prompt-versions/{id}/freeze",
            "/media/api/v1/workspaces/{workspace_id}/ai-engineering/governance/detection-policy-versions",
            "/media/api/v1/workspaces/{workspace_id}/ai-engineering/governance/detection-policy-versions/{id}/freeze",
        }
        self.assertEqual(set(), expected_paths - backend_paths)

        frontend_api = (WEB / "src/api/aiEngineering.js").read_text(encoding="utf-8")
        governance_panel = (
            WEB / "src/components/ai-engineering/DataGovernancePanel.vue"
        ).read_text(encoding="utf-8")
        for contract in (
            "listPromptVersions",
            "createPromptVersion",
            "freezePromptVersion",
            "listDetectionPolicyVersions",
            "createDetectionPolicyVersion",
            "freezeDetectionPolicyVersion",
        ):
            self.assertIn(contract, frontend_api)
        self.assertIn("PromptVersionPanel", governance_panel)
        self.assertIn("DetectionPolicyVersionPanel", governance_panel)

    def test_dataset_split_and_training_runtime_fail_closed_contracts_exist(self):
        backend_manifest = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/service/impl/AIDatasetManifestBuilder.java"
        ).read_text(encoding="utf-8")
        detection_snapshot = (
            DETECTION / "services/training_control/snapshot.py"
        ).read_text(encoding="utf-8")
        detection_env = (DETECTION / ".env.example").read_text(encoding="utf-8")
        training_worker = (
            DETECTION / "services/training_control/worker.py"
        ).read_text(encoding="utf-8")
        gpu_scheduler = (
            DETECTION / "services/training_control/gpu_scheduler.py"
        ).read_text(encoding="utf-8")
        open_vocabulary = (
            DETECTION / "services/training_control/open_vocabulary.py"
        ).read_text(encoding="utf-8")
        requirements = (DETECTION / "requirements.txt").read_text(encoding="utf-8")
        frontend_dataset = (
            WEB / "src/composables/ai-engineering/useDatasetCenter.js"
        ).read_text(encoding="utf-8")
        frontend_training = (
            WEB / "src/services/aiEngineering.js"
        ).read_text(encoding="utf-8")
        frontend_training_api = (
            WEB / "src/api/aiEngineering.js"
        ).read_text(encoding="utf-8")
        frontend_training_page = (
            WEB / "src/views/ai-engineering/TrainingCenter.vue"
        ).read_text(encoding="utf-8")
        backend_training = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/service/impl/AITrainingTaskService.java"
        ).read_text(encoding="utf-8")

        for source in (backend_manifest, detection_snapshot, frontend_dataset):
            self.assertIn("perceptual_hash_max_hamming_distance", source)
        for required in (
            "GPU_REQUIRE_QWEN_UNLOAD=true",
            "GPU_REQUIRE_PLANNED_FLIGHT_GUARD=true",
            "TRAINING_PYTHON=/opt/conda/envs/yolo-training/bin/python",
            "TRAINING_REQUIRE_ISOLATED_ENV=true",
            "TRAINING_CODE_COMMIT=",
            "OPEN_VOCAB_MODEL_SHA256=",
        ):
            self.assertIn(required, detection_env)
        self.assertIn("stop_process_tree", training_worker)
        self.assertIn("runtime_restore_failed", training_worker)
        self.assertIn("_require_code_commit", training_worker)
        self.assertIn("high_risk_vlm_guard_unavailable", gpu_scheduler)
        self.assertIn("model.set_classes", open_vocabulary)
        self.assertIn("with self._lock", open_vocabulary)
        self.assertIn("modelscope[hub]==1.38.1", requirements)
        self.assertIn("preempted: { label: '等待恢复'", frontend_training)
        self.assertIn("['preempted', 'paused']", frontend_training)
        self.assertIn("training/runtime/restore", backend_training)
        self.assertIn("restoreTrainingRuntime", frontend_training_api)
        self.assertIn("restoreRuntime", frontend_training_page)
        self.assertIn("system:config", frontend_training_page)

    def test_dataset_evidence_and_missed_detection_close_on_real_acknowledgements(self):
        dataset_store = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/service/impl/AIDatasetObjectStore.java"
        ).read_text(encoding="utf-8")
        training_snapshot = (
            DETECTION / "services/training_control/snapshot.py"
        ).read_text(encoding="utf-8")
        media_callback = (
            DETECTION / "integrations/minio_client.py"
        ).read_text(encoding="utf-8")
        sampler = (
            DETECTION / "services/vlm_audit_sampling.py"
        ).read_text(encoding="utf-8")
        scheduler = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/service/impl/AIVLMMissedDetectionScheduler.java"
        ).read_text(encoding="utf-8")
        compose = (BACKEND / "docker-compose.yml").read_text(encoding="utf-8")

        self.assertIn('reference.put("object_version_id", metadata.getVersionId())', dataset_store)
        self.assertIn('reference.get("object_version_id")', training_snapshot)
        self.assertIn('result.get("code") != 0', media_callback)
        self.assertIn("file_id", media_callback)
        self.assertIn('AUDIT_FRAME_CLASS = "__vlm_audit_frame__"', sampler)
        self.assertIn('AUDIT_FRAME_CLASS = "__vlm_audit_frame__"', scheduler)
        self.assertIn("all_detections", media_callback)
        self.assertIn("mc version enable", compose)
        self.assertIn("mc retention set --default GOVERNANCE", compose)

    def test_difficult_samples_preserve_release_lineage_into_frozen_manifests(self):
        detection_import = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/service/impl/AIDatasetSampleService.java"
        ).read_text(encoding="utf-8")
        vlm_feedback = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/service/impl/AIVLMFeedbackSampleService.java"
        ).read_text(encoding="utf-8")
        manifest = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/service/impl/AIDatasetManifestBuilder.java"
        ).read_text(encoding="utf-8")

        for source in (detection_import, vlm_feedback):
            self.assertIn('metadata.put("source_release_id", source.getReleaseId())', source)
            self.assertIn('metadata.put("source_model_version_id", source.getModelVersionId())', source)
            self.assertIn('metadata.put("source_weight_sha256", source.getModelWeightSha256())', source)
            self.assertIn('metadata.put("source_config_sha256", source.getModelConfigSha256())', source)
        self.assertIn(".originalObjectVersionId(fingerprint.getVersionId())", vlm_feedback)
        self.assertIn(".originalEtag(fingerprint.getEtag())", vlm_feedback)
        self.assertNotIn(".originalEtag(fingerprint.getSha256())", vlm_feedback)
        self.assertIn('item.put("metadata", readMap(sample.getMetadataJson()))', manifest)

    def test_model_activation_uses_verified_immutable_artifacts_and_compensation(self):
        operations = (
            DETECTION / "services/model_registry/operations.py"
        ).read_text(encoding="utf-8")
        binding = (
            DETECTION / "services/model_version_binding.py"
        ).read_text(encoding="utf-8")

        for contract in (
            "_verified_archived_artifacts",
            "_ACTIVATION_LOCK",
            "os.replace",
            '"immutable_runtime_binding": True',
            '"compensation_enabled": True',
            '"config_reload_verified": True',
            'f"{action}_failed"',
        ):
            self.assertIn(contract, operations)
        self.assertIn("archived_artifacts(record)", binding)
        self.assertNotIn("loader.get_model_file_path(model_name)", binding)

    def test_model_artifact_consistency_uses_frozen_real_validation_images(self):
        validation = (
            DETECTION / "services/model_artifacts/validation.py"
        ).read_text(encoding="utf-8")
        builder = (
            DETECTION / "services/model_artifacts/builder.py"
        ).read_text(encoding="utf-8")
        inference_binding = (
            DETECTION / "services/file_inference/model_binding.py"
        ).read_text(encoding="utf-8")
        detection_env = (DETECTION / ".env.example").read_text(encoding="utf-8")
        requirements = (DETECTION / "requirements.txt").read_text(encoding="utf-8")
        backend_dto = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/model/dto/AIModelArtifactTaskCreateRequest.java"
        ).read_text(encoding="utf-8")
        backend_service = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/service/impl/AIModelArtifactTaskServiceImpl.java"
        ).read_text(encoding="utf-8")
        frontend_panel = (
            WEB / "src/components/ai-engineering/ModelArtifactTasks.vue"
        ).read_text(encoding="utf-8")

        self.assertIn("MODEL_VALIDATION_DATA_ROOT=", detection_env)
        self.assertIn("PyYAML==6.0.2", requirements)
        self.assertIn("snapshot_validation_dataset", validation)
        self.assertIn("validate_validation_snapshot", validation)
        self.assertIn('"sha256": _sha256(path)', validation)
        self.assertIn("compare_detection_sets", builder)
        self.assertIn("validation_dataset_sha256", builder)
        self.assertIn("拒绝使用全阴性假绿基准", builder)
        self.assertIn("_validate_consistency_evidence", inference_binding)
        self.assertIn("source_detection_count", inference_binding)
        for contract in ("validationData", "validationSamples"):
            self.assertIn(contract, backend_dto)
            self.assertIn(contract, frontend_panel)
        for contract in ("getValidationData", "getValidationSamples"):
            self.assertIn(contract, backend_service)
        for contract in ('"validation_data"', '"validation_samples"'):
            self.assertIn(contract, backend_service)

    def test_int8_calibration_is_frozen_and_revalidated_across_control_planes(self):
        validation = (
            DETECTION / "services/model_artifacts/validation.py"
        ).read_text(encoding="utf-8")
        worker = (
            DETECTION / "services/model_artifacts/worker.py"
        ).read_text(encoding="utf-8")
        builder = (
            DETECTION / "services/model_artifacts/builder.py"
        ).read_text(encoding="utf-8")
        backend_service = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/service/impl/AIModelArtifactTaskServiceImpl.java"
        ).read_text(encoding="utf-8")
        frontend_panel = (
            WEB / "src/components/ai-engineering/ModelArtifactTasks.vue"
        ).read_text(encoding="utf-8")
        frontend_service = (
            WEB / "src/services/modelArtifactTasks.js"
        ).read_text(encoding="utf-8")

        for contract in (
            "MIN_CALIBRATION_IMAGES = 32",
            "snapshot_calibration_dataset",
            "validate_calibration_snapshot",
            "_calibration_manifest_digest",
        ):
            self.assertIn(contract, validation)
        for contract in (
            "snapshot_calibration_dataset(request)",
            "validate_calibration_snapshot(original_request.get(\"calibration_manifest\"))",
        ):
            self.assertIn(contract, worker)
        for contract in (
            "validate_calibration_snapshot",
            '"dataset_sha256"',
            '"dataset_yaml_sha256"',
            '"sample_count"',
        ):
            self.assertIn(contract, builder)
        self.assertIn("normalizeCalibrationData", backend_service)
        self.assertIn('lower.endsWith(".yaml")', backend_service)
        self.assertIn("isCalibrationDatasetYaml", frontend_service)
        self.assertIn("至少解析出 32 张图片", frontend_panel)
        self.assertIn("detail.task.result?.calibration", frontend_panel)

    def test_detection_group_preserves_bindings_and_shares_identical_inference(self):
        runtime = (DETECTION / "detection_group_runtime.py").read_text(encoding="utf-8")
        perception = (
            DETECTION / "services/perception_hub.py"
        ).read_text(encoding="utf-8")
        exchange = (
            DETECTION / "services/group_detection_exchange.py"
        ).read_text(encoding="utf-8")
        models = (DETECTION / "models.py").read_text(encoding="utf-8")

        self.assertIn("config.model_copy", runtime)
        self.assertIn("_secondary_pipeline_config(pipeline_config)", runtime)
        self.assertIn("PerceptionCacheKey", runtime)
        self.assertIn("model_weight_sha256=self.model_binding.model_weight_sha256", runtime)
        self.assertIn("preprocessing_version=app_config.DETECTION_PREPROCESSING_VERSION", runtime)
        self.assertIn("get_or_compute", perception)
        self.assertIn("resource_lock", perception)
        self.assertIn("perception_hub: Dict[str, Any]", models)
        self.assertIn("frame_version", exchange)
        self.assertIn("expected_pipeline_ids.issubset", exchange)
        self.assertIn("detection_exchange: Dict[str, Any]", models)
        self.assertNotIn("threading.Barrier", runtime)

    def test_qwen_runtime_is_pinned_to_multimodal_9b_artifacts(self):
        runtime_script = (
            DETECTION / "scripts/start_qwen_runtime.sh"
        ).read_text(encoding="utf-8")
        runtime_env = (
            DETECTION / "deploy/qwen-runtime.env.example"
        ).read_text(encoding="utf-8")
        unit = (
            DETECTION / "deploy/systemd/qwen-llama-server.service"
        ).read_text(encoding="utf-8")
        manifest = (
            DETECTION / "deploy/qwen-runtime.manifest.example.json"
        ).read_text(encoding="utf-8")
        validator = (
            DETECTION / "scripts/verify_qwen_runtime_manifest.py"
        ).read_text(encoding="utf-8")

        for flag in ("--model", "--mmproj", "--alias", "--ctx-size", "--parallel"):
            self.assertIn(flag, runtime_script)
        self.assertIn("QWEN_GGUF_SHA256", runtime_env)
        self.assertIn("QWEN_MMPROJ_SHA256", runtime_env)
        self.assertIn("QWEN_RUNTIME_MANIFEST_SHA256", runtime_env)
        self.assertIn("qwen3.5-9b-q4_k_m-local", runtime_env)
        self.assertIn("verify_qwen_runtime_manifest.py", runtime_script)
        self.assertIn("完整 40 位 Git SHA", runtime_script)
        for field in (
            '"llamaServerSha256"', '"llamaCppCommit"', '"smokeEvidenceSha256"',
            '"modelMaxContextLength"', '"singleImage"', '"multiImage"',
        ):
            self.assertIn(field, manifest)
        self.assertIn("string_bindings", validator)
        self.assertIn("integer_bindings", validator)
        self.assertIn("REQUIRED_SMOKE_TESTS", validator)
        self.assertIn("ExecStart=", unit)

    def test_release_gate_cannot_pass_with_skipped_e2e_or_missing_evidence(self):
        powershell_gate = (ROOT / "scripts/quality-gate.ps1").read_text(encoding="utf-8")
        bash_gate = (ROOT / "scripts/quality-gate.sh").read_text(encoding="utf-8")
        for source in (powershell_gate, bash_gate):
            self.assertIn("RUN_FRONTEND_E2E", source)
            self.assertIn("CLOSED_LOOP_ACCEPTANCE_MANIFEST", source)
            self.assertIn("run-closed-loop-acceptance.py", source)
            self.assertGreaterEqual(source.count("test:e2e"), 2)

    def test_assistant_report_draft_requires_write_permission_end_to_end(self):
        backend_controller = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/ai/controller/AIAssistantController.java"
        ).read_text(encoding="utf-8")
        frontend_drawer = (
            WEB / "src/components/assistant/AIAssistantDrawer.vue"
        ).read_text(encoding="utf-8")
        frontend_workspace = (
            WEB / "src/components/assistant/AIAssistantWorkspace.vue"
        ).read_text(encoding="utf-8")
        frontend_messages = (
            WEB / "src/components/assistant/AssistantMessageList.vue"
        ).read_text(encoding="utf-8")

        route_index = backend_controller.index(
            '@PostMapping("/sessions/{session_id}/messages/{message_id}/report-draft")'
        )
        route_contract = backend_controller[route_index:route_index + 220]
        self.assertIn('@RequirePermission("basic:write")', route_contract)
        self.assertIn("AIAssistantWorkspace", frontend_drawer)
        self.assertIn("rbacStore.hasPermission('basic:write')", frontend_workspace)
        self.assertIn('v-if="canCreateDraft', frontend_messages)

    def test_ai_engineering_mutations_are_fail_closed_across_backend_and_frontend(self):
        data_controller = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/controller/AIDataEngineeringController.java"
        ).read_text(encoding="utf-8")
        vlm_controller = (
            BACKEND
            / "source/backend_service/sample/src/main/java/com/dji/sample/media/controller/AIVLMReviewController.java"
        ).read_text(encoding="utf-8")
        annotation = (
            WEB / "src/composables/ai-engineering/useAnnotationWorkspace.js"
        ).read_text(encoding="utf-8")
        dataset_page = (
            WEB / "src/views/ai-engineering/DatasetCenter.vue"
        ).read_text(encoding="utf-8")
        vlm_page = (
            WEB / "src/views/ai-engineering/VLMReviewCenter.vue"
        ).read_text(encoding="utf-8")
        model_page = (
            WEB / "src/views/ai-engineering/ModelCenter.vue"
        ).read_text(encoding="utf-8")

        self.assertEqual(5, data_controller.count('@RequirePermission("basic:write")'))
        self.assertEqual(3, vlm_controller.count('@RequirePermission("basic:write")'))
        self.assertNotIn('@RequirePermission("detection:read")', data_controller)
        self.assertNotIn('@RequirePermission("detection:read")', vlm_controller)
        self.assertIn("options.canEdit === undefined", annotation)
        self.assertIn("editAllowed.value &&", annotation)
        self.assertIn("if (editAllowed.value &&", annotation)
        self.assertIn("rbacStore.hasPermission('basic:write')", dataset_page)
        self.assertIn("rbacStore.hasPermission('system:config')", dataset_page)
        self.assertIn(':can-manage="canManage"', dataset_page)
        self.assertIn(':can-edit="canEdit"', vlm_page)
        self.assertIn("rbacStore.hasPermission('system:config')", model_page)
        self.assertIn(':can-manage="canManage"', model_page)


if __name__ == "__main__":
    unittest.main()
