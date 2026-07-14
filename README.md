# 无人机智慧巡检平台

平台级文档仓库，用于统一维护三仓库联调场景下的业务文档、跨服务链路说明、联调版本记录和协作约定。

## 适用范围

本仓库不管理各子项目源码，仅管理跨仓库的共享文档与联调资产。

- `DISys/` 继续维护后端代码与后端技术文档
- `DroneCloudSystem-web/` 继续维护前端代码与前端技术文档
- `DroneCloudSystem_detection-server/` 继续维护检测服务代码与服务内部文档

## 文档分层

平台级文档放在根目录 `docs/` 下，解决跨仓库问题。

- `docs/business/`：业务总览、业务流程、业务词汇表、跨服务链路
- `docs/versions/`：联调版本清单、发布对应的三仓库 commit 记录
- `YOLO工程化与大小模型协同闭环方案.md`：YOLO、VLM、数据集、训练与前端工作台的分阶段实施方案
- `analysis_artifacts/video_collab_analysis/视频分析与项目借鉴方案.md`：大小模型协同视频的证据分析与架构借鉴依据
- `docs/qa/CLOSED-LOOP-ACCEPTANCE.md`：P0～P5 生产实机验收证据格式、阈值与阻断规则
- `docs/qa/AI-CLOSED-LOOP-COMPLETION-AUDIT.md`：P0～P5 全局拓扑、关键路径、设计决策、实现证据与生产缺口审计

当前 AI 工程中心已增加 `/ai/assistant` 通用本地 LLM 对话工作台，并保留顶栏快捷抽屉。前端从本地 OpenAI-compatible 服务实时读取已加载模型目录，支持在文本模型间选择并在每次请求前由 DISys 复验；会话与消息按工作空间和用户隔离保存在当前浏览器，提供搜索、重命名、删除、导入导出、流式停止/重试、安全 Markdown、对话参数及 `low/mid/high/xhigh/max` 五档逐请求思考预算。Qwen3.5-9B 只是当前生产候选与验收基线，不是前端或 Gateway 的固定型号。

`analysis_artifacts/` 只提交最终分析结论；抽帧图片、完整转写、临时分析脚本和 Python 缓存保留在本地，不进入 Git。

仓库级文档留在各自子仓库内，解决单仓库实现问题。

- `README.md`：启动、构建、部署
- `docs/openapi.yaml`：接口契约
- `docs/architecture*.md`：本仓库内部架构
- `CHANGELOG.md`：本仓库变更记录

## 当前目录建议

```text
docs/
  business/
    业务总览.md
    业务词汇表.md
    多租户系统业务文档.md
    实时直播与检测流程.md
    告警生成与处理流程.md
    跨服务链路.md
  versions/
    联调版本清单.md
CHANGELOG.md
ARCHITECTURE.md
README.md
YOLO工程化与大小模型协同闭环方案.md
analysis_artifacts/
  video_collab_analysis/
    视频分析与项目借鉴方案.md
```

## 维护规则

- 一个流程只要跨两个及以上仓库，就写入平台级文档。
- 一个变更只影响单个仓库内部实现，就只更新该仓库自己的文档。
- 改动检测、告警、报告、任务、航线、权限、接口路由时，优先检查是否需要同步更新 `docs/business/`。
- 每次形成稳定联调结果后，在 `docs/versions/联调版本清单.md` 记录三仓库对应 commit。

## 双机可用性监控

`scripts/ops-watchdog.sh` 与 `scripts/ops-watchdog.ps1` 用于后端进程之外的入口探测。生产一号机和二号机应通过 Tailscale 地址与公网端口交叉监测对端，默认只发送一次故障通知和一次恢复通知。Linux 使用 `scripts/install-ops-watchdog.sh` 安装 systemd timer，敏感 webhook 仅保存在服务器 `/etc/dronecloud/ops-watchdog.env`。

## 大小模型闭环验收

`scripts/run-closed-loop-acceptance.py` 对 P0～P5 的 24 小时长稳、模型追溯、制品/离线回流、V1→V2 训练发布、候选 VLM 人工真值基准和助手权限证据进行 fail-closed 校验。schema v2 清单通过 `ai_runtime.model_id` 锁定本轮候选型号，并绑定工作区、DISys、Detection、Web 四个独立 Git SHA；每份阶段证据必须携带同一提交映射和带时区起止时间且完整落在本次清单窗口内，P0 声明时长不能超过证据时间窗。P5 还锁定回答、工具结果、引用目标与模型 provenance 摘要，并要求跨空间/越权写入反例无数据泄漏和持久化副作用、报告始终停留在草稿态。未提供阶段证据会返回退出码 2，证据摘要、时间窗或指标不合格返回 1，均不得作为生产验收通过。

```powershell
powershell -ExecutionPolicy Bypass -File scripts/quality-gate.ps1 integration
python scripts/run-closed-loop-acceptance.py --manifest C:\acceptance\manifest.json --output-dir logs\closed-loop-acceptance
```

生产 Release 门禁还要求 `RUN_FRONTEND_E2E=true` 和 `CLOSED_LOOP_ACCEPTANCE_MANIFEST`，连续两次 E2E 与 P0～P5 实机证据验收任一未通过都会失败关闭，且不会生成假绿发布报告。

闭环真实性还依赖四条不可放宽的契约：冻结 DatasetVersion 必须记录并按 MinIO `object_version_id` 读取受保留策略保护的对象；Evidence 必须得到 DISys `{code: 0, data.file_id}` 业务确认才算保存；漏检审计必须来自可覆盖零检出帧的 `__vlm_audit_frame__` 全帧采样，不能只复核已有告警截图；进入 DatasetVersion 的样本必须记录 `manual` 或带策略版本的 `approved_by_sampling` 批准来源。根目录 integration 门禁会静态守卫跨仓约束，后端单元测试守卫批准溯源。

## 平台范围内的主要仓库

- `DISys`：Spring Boot 后端，负责业务主数据、权限、设备管理、媒体与告警持久化
- `DroneCloudSystem-web`：Vue 前端，负责任务编排、飞控展示、检测结果展示与用户交互
- `DroneCloudSystem_detection-server`：FastAPI 检测服务，负责实时检测、离线检测、截图、报告与告警触发
