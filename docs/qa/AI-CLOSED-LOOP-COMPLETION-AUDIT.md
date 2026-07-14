# 大小模型协同闭环实现完成度审计

> 审计日期：2026-07-14
> 审计范围：`YOLO工程化与大小模型协同闭环方案.md` 定义的 P0～P5 代码、接口、持久化、权限、页面、测试和生产验收边界。
> 结论口径：本报告区分“本地实现完成”与“目标生产环境验收通过”，不得用前者替代后者。

## 1. 结论

方案定义的 P0～P5 业务逻辑已经在三仓库形成可执行闭环：实时检测热路径与证据保存解耦，模型和事件可追溯，转换与离线推理结果可回流数据集，数据标注—冻结—训练—评测—灰度—发布—回滚链路完整，VLM 复核与人工裁决分离，本地巡检助手具备工作空间隔离、引用和报告草稿确认。

当前仍不能宣称“生产验收完成”。2026-07-14 对 `:3000`、`:3001` 的只读复探显示，两端前端与 Detection 健康入口均返回 200，但 `/version.json` 仍为前端 `1.5.9`、提交 `d92ff2f`、构建时间 `2026-07-11T04:48:10.688Z`；两端 `/detection-api/openapi.json` 都只有 55 条路径，Evidence、VLM、Training、Artifact 和 Canary 路由数量均为 0，前端入口脚本也没有模型中心、数据集、VLM 或助手标识，说明候选版本尚未部署。GitHub 三仓 SSH 远端可读、CLI 已认证且候选分支尚不存在，但当前开发机到两台 Tailscale SSH 的 5 秒 TCP 探测均失败。P0 的 24 小时多路长稳与故障恢复、P3 的真实 GPU 抢占和 V1→V2 训练、P4 的 RTX 4080 Super + Qwen3.5-9B 人工真值基准，仍需提交并部署候选后用实机验收器采集证据。

本轮审计发现并已修复三十三项实现/契约问题：

1. Detection 新内部控制面曾允许 `ADMIN_API_KEY` 空配置，并有 VLM/Evidence 只读路由未校验密钥；现只接受 Header、使用常量时间比较，未配置返回 503，缺失、错误或仅用查询参数传递返回 403。
2. 后端曾把默认模型 alias 固定到开发审计用 4B；现改为从本地 OpenAI-compatible 服务动态发现已加载模型，文本与视觉首选 alias 均可留空，并在 Compose 中透传 Detection 内部密钥。
3. DISys OpenAPI 存在重复 YAML 路径键，且 Detection 将显式操作路由写成通配 action；现已消除重复键并与实际控制器逐路由对齐。
4. DatasetVersion 曾把 SHA-256 冒充 ETag 且未要求对象版本 ID；现使用专用版本化 Object Lock 桶，冻结时读取真实 ETag/version ID，训练按精确版本下载并复验元数据与内容摘要。
5. Evidence Saver 曾在 MinIO 成功、DISys 业务登记失败时误记 `saved`，且 HTTP 200 未检查响应业务码；现必须得到 `code=0` 与 `data.file_id`，失败沿用稳定对象键重试。
6. 漏检定时审计曾只抽取已有 DetectionResultMedia，天然缺少零检出帧；现增加低频 `__vlm_audit_frame__` 全帧采样和完整 `all_detections` 持久化，调度器只消费专用证据。
7. 后端全量测试的后台调度日志暴露 `ai_model_artifact_task.precision` 未转义导致 MySQL 语法错误，但测试线程仍返回成功；现实体映射显式转义该保留字，并加入 MyBatis 元数据回归测试，防止“门禁绿、对账坏”。
8. 批量抽检通过曾写入未被人工审核工作流承认的 `sampling`，DatasetVersion 又只检查 `approved` 状态；现统一为 `approved_by_sampling`，并在数据集创建/冻结前要求批准模式属于受控枚举、抽检批准必须绑定具体策略版本。
9. 候选正式发布/回滚曾直接复制归档且配置热重载失败只记警告，仍可能向 DISys 返回成功；现切换前复验归档路径、大小和 PT/YAML 双摘要，生产会话按 active 指针绑定不可变归档，兼容镜像采用暂存与逐文件原子替换，配置重载、指针切换或审计任一步失败都会恢复上一状态并写失败事件。
10. 多模型检测组曾只共享解码而重复执行相同 YOLO 推理，且为非主管线关闭输出时会丢失必填策略版本、精确模型/灰度/本体/Prompt 与告警配置；现用深复制只覆盖输出设置，并新增版本/摘要/后端/输入/预处理感知的有界 PerceptionHub、single-flight 和物理制品调用锁，跟踪会话显式隔离，组状态公开命中与失败指标。
11. 多管线合并标注曾按“每条管线的最新结果”读取，快慢管线可能把旧帧框叠加到主管线新帧；现以精确 `frame_version` 进入有界交换器，主管线只等待限定时间并只合并同帧结果，移除残留的可失效 Barrier，同时公开完整/部分汇合、超时和淘汰指标。
12. YOLO-World 状态曾在未配置权重摘要时仍报告可用，共享模型的 `set_classes` 与 `predict` 也可被并发请求交叉改写；现要求 64 位 SHA-256 且在加载/状态阶段复验，提示词绑定与推理在同一临界区完成。
13. ModelScope 同步代码已存在，但标准 `requirements.txt` 未安装 SDK，干净环境会在首次调用时失败；现固定最小 Hub 依赖 `modelscope[hub]==1.38.1`，并验证当前环境的 HubApi、Repository 和 snapshot_download 均可导入。
14. GPU 调度曾在 nvidia-smi 或 VLM 队列探针不可用时继续准入训练，抢占又只终止父进程；现所有高优先级/资源探针失败关闭，并终止独立训练进程组，覆盖 DataLoader 等子进程。
15. 训练代码提交曾完全信任前端字符串，Qwen 恢复异常也只写内存错误而任务已标记完成；现请求 SHA 必须匹配部署提交并归一化为完整值，Qwen 恢复成功后才写 `completed`，失败保持维护态并持久化 `runtime_restore_failed` 及已生成制品。
16. Detection 的暂停/抢占终态是 `preempted`，前端训练中心却只识别 `paused`，导致任务无法从页面恢复；现状态映射、活动计数和合法操作同时兼容权威 `preempted` 与历史 `paused`，并在提交前校验 Git SHA 格式。
17. Qwen 训练后恢复失败虽能显示错误，但调度器仍可继续接纳训练且前端没有处置入口；现恢复故障会关闭后续训练准入，新增 Detection→DISys→前端受控恢复链路，只允许 `system:config` 用户在无训练进程/租约时显式确认重试，进程、alias 与单图多模态检查全部通过后才清除维护态。
18. PT→ONNX/TensorRT 转换曾只用一张全黑合成图比较检测数量，通常会以 `0 == 0` 假绿通过；现任务冻结受控目录内的真实验证图片和 SHA-256，源 PT 与导出制品逐框比较类别、IoU、置信度和数量，拒绝全阴性基准，离线推理也拒绝缺少真实验证集摘要与正检测证据的历史制品。
19. V1 线上困难样本回流曾丢失 `release_id`，VLM 回流还把 SHA-256 误写成源对象 ETag 且未保存 version ID，导致 DatasetVersion V2 无法从自身清单证明来源发布；现检测导入与 VLM 人审回流固化 V1 release、精确模型版本及双摘要，VLM 样本保存真实源对象 ETag/version ID，冻结 manifest 原样保留该 provenance。
20. TensorRT INT8 转换曾只把可变 `calibration_data` 路径交给 Ultralytics，目录中的 YAML 或图片改变后重试可静默产出另一份 engine；现三仓统一只接受受控根目录内由 `val` 至少解析出 32 张图片的数据集 YAML，任务入队冻结 YAML、实际消费的完整图片清单、相对路径、大小和 SHA-256，构建及重试前重新枚举并复验内容和清单增删，结果清单和前端审计显示校准集/YAML 摘要与样本数。
21. 根实机验收器曾声称校验统一时间窗口，但阶段证据无需 `started_at/completed_at`，P0 的 `duration_seconds` 也未与任何真实窗口绑定，旧证据或几秒窗口声明 24 小时都可通过；现所有 P0～P5 阶段证据必须携带带时区起止时间、完整位于清单窗口内，且 P0 声明时长不得超过阶段窗口，缺失、越界、倒置或时长矛盾均失败关闭。
22. P0 长稳验收曾只要求 `latency_baseline` 是对象，空对象也可通过，且通用数值解析接受 `NaN/Infinity`；现清单必须预先固化输入/推理 FPS、P95、丢帧率和峰值显存阈值，阶段证据必须提供对应实测值及 P50 并逐项比较，拒绝非有限、越界、P50 大于 P95 或性能回退数据。
23. P2 实机验收曾只检查任务格式、完成状态、清单摘要和 `consistency_passed` 布尔值，缺少校准快照或源/制品均零检测仍能放行；现三类任务必须绑定制品、构建环境和真实验证集摘要，提供 3～100 张验证样本、正检测且完全匹配的逐框计数、IoU≥0.8 与置信度偏差≤0.1，INT8 还必须提供校准集/YAML 摘要和至少 32 个校准样本。
24. 实机验收清单曾只有单个 `candidate_commit`，无法锁定工作区、DISys、Detection、Web 四个独立 Git 工作树，阶段证据可以来自不同三仓组合；现 schema v2 强制 `candidate_commits` 四仓映射并要求每阶段精确重复，报告逐仓显示 SHA，P3 训练代码提交必须等于 Detection 候选，旧 schema 失败关闭。
25. P3 实机验收曾只看 DatasetVersion manifest 摘要和 `immutable` 布尔值，未证明对象 version ID 覆盖、训练快照一致或 V1 可按原对象版本重放；现每个数据版本要求图像/标签对象数等于样本数两倍且 version ID、ETag、SHA-256 全覆盖并启用 Object Lock，训练环境/Checkpoint 使用摘要且只读快照与原 manifest/样本数一致，困难样本全量保留 V1 release/源模型血缘，V1 重物化按全部原 version ID 读取并复验内容。
26. P4 实机验收曾只接收人工基准的聚合比例，不要求分子分母或最低样本量，极小集、零阳性甚至手工填写 `precision=1` 都可能通过；现 Detection 基准输出样本、可执行决策、不确定、正确决策、人工阳性、预测阳性和真正例计数，根门禁按计数复算 coverage/uncertain/accuracy/precision/recall，要求清单预先固化两类任务的最小总样本与最小人工阳性样本数。
27. P5 实机验收曾只检查工具/引用计数及少量成功布尔值，无法证明回答绑定的模型制品、具体读取结果、引用目标、真实跨空间请求和越权写入无副作用；现锁定回答、工具调用集合、工具结果、引用目标、模型制品与 provenance 摘要，绑定验收清单 `ai_runtime.model_id`、精确量化、Prompt 和 llama.cpp commit，跨空间与未授权工具均要求独立工作空间/工具名、拒绝审计及无泄漏/持久化副作用，报告草稿绑定来源消息且确认后仍不得正式发布。
28. 多个实机检查仍把有限浮点数当作事件/样本计数，P0 还允许负 `drain_seconds` 且 Saver/后端只覆盖其一即可通过，P4 聊天抢占次数也可用分数冒充；现计数字段统一要求非负整数，时长要求合法范围，P0 必须分别完成 Saver 与后端 5 分钟故障注入且产生非零受理事件。
29. P1 曾只凭事件自报 `binding_status=verified` 放行，无法证明它来自候选部署的 production 生命周期与 active 指针；现必须提交 ModelScope revision、发布清单/权重/配置摘要、不可变制品复验、active 指针复验和部署审计事件，所有追溯样本的模型版本、发布及双摘要必须与该部署完全一致。
30. P3 的“V1→V2 发布闭环”曾在 V2 训练完成后停止，没有验证 V2 是否纳入困难样本、完成独立评测、真实灰度和发布/回滚；现 V2 必须绑定 V1 父数据版本与父发布、完整纳入困难样本、通过人工批准的 test 主指标门槛，并记录独立 ModelScope revision、灰度结果、正式决策和部署审计事件。
31. P5 报告草稿虽然要求显式确认，但后端路由仍使用 `basic:read`，前端也向只读成员展示持久化写入口，与“写操作必须权限校验”不一致；现草稿路由要求 `basic:write` 与工作空间鉴权，前端在 RBAC 未就绪或无写权限时隐藏并二次拒绝，确认后仍只能生成 `DRAFT`，不能发布正式报告。
32. P3/P4 的标注导入、编辑锁、保存/提交、预标和 VLM 创建/重放/裁决曾复用 `detection:read`，数据治理、模型制品和发布页面也未统一隐藏写入口；现统一为 `basic:read` 查询、`basic:write` 业务编辑、`system:config` 审核治理三级边界，前端深链接、组件事件和自动锁均失败关闭，后端注解仍是最终授权边界。
33. Qwen systemd 启动脚本虽校验 llama-server/GGUF/mmproj 摘要，但 `LLAMA_CPP_COMMIT` 只被打印，无法证明运行二进制与登记版本属于同一构建；现跨仓共用冻结 manifest，绑定完整 commit、server/模型/投影器摘要、构建和全部启动参数、模型上下文上限及五类冒烟证据，Detection 校验 manifest 文件与 env，DISys 校验同一 canonical manifest 的权威 `configSha256`。

本轮正式本地门禁结果为：DISys 531 项（530 通过、1 个既有真实 Token 条件测试跳过），Detection 157 项全部通过，前端 43 个测试文件/190 项单测、65 项检测链路契约检查和生产构建通过，integration 44 项通过；其中根闭环契约 15 项、实机验收器自测 29 项，三份 OpenAPI 唯一键解析通过。Detection 门禁使用项目指定 Conda 解释器；系统 Python 3.13 的首次依赖安装因外部代理不可达失败，未冒充测试通过。训练中心另经 Playwright 验证受控恢复只提交一次、状态切换成功、新建训练弹窗可用；模型中心经固定接口审计数据验证真实验证集路径、3～100 张抽样约束、SHA-256 锁定说明及表单禁用/启用状态。INT8 转换表单进一步验证只接受由 `val` 至少解析 32 张图片的数据集 YAML，移动端提交按钮可滚动到达，审计摘要缩写但保留完整悬停值，抽屉完成动画后完全位于视口内。最新三级权限 Playwright 回归以只读成员、编辑者和管理员覆盖数据集、标注、VLM 抽屉及模型中心：只读用户无任何写请求且不会申请标注锁，编辑者和管理员各产生一次预期锁请求，治理/转换/发布动作只对管理员可见；桌面与移动端共 6 个运行组合、15 张截图，根级横向溢出、失败请求、控制台错误和页面异常均为 0，机器可读结果保存在 `logs/quality-gate/ai-permissions-visual/result.json`。

## 2. P1：全局拓扑

```mermaid
flowchart LR
    FE["Vue 前端\n模型/数据/标注/训练/VLM/助手"]
    BE["DISys\n工作空间鉴权与业务真相源"]
    DB["MySQL\n版本/数据/训练/复核/助手账本"]
    DET["Detection Server\nYOLO 与异步执行控制面"]
    DQ["SQLite\nEvidence/VLM/转换/训练执行账本"]
    OBJ["MinIO\n原图/标签/证据/数据快照/制品"]
    YOLO["YOLO Runtime\nFrameHub → PerceptionHub → FrameDetectionExchange"]
    GW["Local AI Gateway\n单槽优先级准入"]
    RUNTIME["llama.cpp\n动态候选 GGUF + mmproj"]
    HUB["ModelScope\n精确 revision 模型仓库"]

    FE -->|"x-auth-token + workspace"| BE
    FE -->|"实时检测 HTTP/WS"| DET
    BE --> DB
    BE -->|"X-Admin-API-Key"| DET
    DET --> DQ
    DET --> OBJ
    DET --> YOLO
    DET -->|"VLM 结构化复核"| GW
    FE -->|"巡检助手"| BE
    BE --> GW
    GW --> RUNTIME
    DET <-->|"manifest + 精确 revision"| HUB
    BE --> OBJ
```

权威边界如下：

| 领域 | 权威真相源 | 执行真相源 | 失败语义 |
| --- | --- | --- | --- |
| 模型版本、DatasetVersion、发布、人工裁决、助手 | DISys MySQL | Detection Server | 不允许执行层反向覆盖业务账本 |
| Evidence、VLM、转换、训练后台任务 | DISys MySQL 保存业务投影 | Detection SQLite 保存执行状态与事件 | 重启恢复、对账、重放；不能以进程内状态冒充持久化 |
| 图像、标签、快照、模型制品 | 数据库保存不可变引用与 SHA-256 | MinIO/ModelScope 保存字节 | 摘要不符立即拒绝，不按文件名猜测 |
| 实时帧 | Detection 内存有界缓冲 | Producer/FrameHub/Consumer | 背压时丢弃过期帧，不能阻塞 YOLO 热路径 |
| LLM/VLM | Local AI Gateway | 单个 llama.cpp 实例 | 不可用或输出无效时失败关闭；VLM 返回 `UNCERTAIN`，不撤销 YOLO 告警 |

## 3. P2：P0～P5 关键路径与证据

### P0：实时检测工程化与可靠证据

`media/video_source.py` 负责视频 Producer 和断流重连，`media/frame_hub.py` 提供按帧龄与内存双重有界的共享缓冲；`detection_engine.py` 与 `detection_group_runtime.py` 只消费快照并执行 YOLO，不同步等待 MinIO 或 DISys。

检测事件交给 `services/evidence_saver.py`、`services/evidence_events.py` 和 `services/evidence_replay.py`。它们以稳定事件 ID、SQLite 状态机、指数退避、死信载荷和同 ID 重放实现 Saver 故障隔离。目标不会在队列准入前标记为已保存；背压、字节上限、停机和进程孤儿终态会在短暂退避后由后续帧以同一事件 ID 自动重投。MinIO 上传只是中间步骤，只有 DISys 媒体登记同时返回 HTTP 200、`code=0`、非空 `data.file_id` 才确认 `saved`；重试对象键由事件 ID 稳定派生。`services/runtime_metrics.py` 暴露帧龄、延迟、FPS、队列和 GPU 指标。

检测组的 `services/perception_hub.py` 在不共享 tracker 状态的前提下，把同一 FrameHub 版本、不可变模型摘要、后端、输入/预处理和后处理契约的请求合并为一次推理，并对池化 Ultralytics 制品串行调用。`services/group_detection_exchange.py` 再按精确 `frame_version` 汇合同帧标注：有界等待超时后只返回已到达的同帧结果，不会读取其他版本。非主管线只覆盖输出开关，不重建或丢失权威模型/策略绑定；缓存命中、汇合完整度、等待失败和淘汰都可从组状态观察。

本地自动化已覆盖帧共享、断流恢复、队列/字节背压、幂等、死信和重启恢复。24 小时 1～4 路真实视频、MinIO/DISys 断开 5 分钟以及恢复后 10 分钟排空仍属于生产实测项。

### P1：不可变模型与事件追溯

DISys Flyway V31、V33 建立不可变模型版本、生命周期和推理任务/检测会话精确绑定；`AIModelVersionServiceImpl` 约束 `draft → validating → canary → production` 及废弃/回滚，`AIInferenceModelBindingResolver` 对未批准版本、权重/配置摘要漂移执行 fail-closed。

Detection 的 `services/model_version_binding.py` 在模型启动前解析 SQLite active 指针并直接绑定经过双摘要验证的不可变归档；`models/` 下的同名文件仅为兼容镜像，切换窗口不会成为新会话的运行来源。Evidence 保存 `event_id`、工作空间、模型版本、权重/配置 SHA、运行后端、策略与类别本体版本。由此可从检测事件追溯到唯一运行产物。

### P2：制品转换、离线推理与数据回流

DISys V32 与 `AIModelArtifactTaskServiceImpl` 保存转换任务业务账本，Detection `services/model_artifacts/` 执行真实 Ultralytics ONNX/TensorRT 导出、环境指纹记录、产物校验、重试和取消；任务创建时从受控根目录冻结 3～100 张真实图片的路径、大小与 SHA-256，源 PT 与导出制品逐框校验类别、IoU、置信度和数量，全阴性或摘要漂移失败关闭。INT8 额外冻结由 `val` 至少解析出 32 张图片的数据集 YAML、实际消费的完整清单和全部校准图像摘要，构建及重试前重新枚举并复验内容和清单增删，结果保存校准集/YAML 摘要与样本数。不兼容 TensorRT 引擎以及缺少新一致性证据的旧制品不会被激活。

离线推理通过 `services/file_inference/model_binding.py` 和后端 `AIInferenceModelBindingResolver` 绑定精确模型版本。前端离线任务可将结果导入数据集中心，不需要复制服务器原生数据。

### P3：标注、数据集、训练与发布

DISys V34、V35 及 `AIDatasetSampleService`、`AIAnnotationWorkflow`、`AIDatasetManifestBuilder`、`AIDatasetVersionService`、`AITrainingTaskService`、`AIModelReleaseService` 形成以下闭环：

```mermaid
flowchart LR
    V1["生产模型 V1"] --> COLLECT["检测/离线/VLM 困难样本"]
    COLLECT --> PRE["YOLO-World 预标注"]
    PRE --> HUMAN["在线人工标注与审核"]
    HUMAN --> FREEZE["冻结 DatasetVersion + manifest SHA"]
    FREEZE --> TRAIN["服务器原地训练 + checkpoint"]
    TRAIN --> EVAL["独立测试集评测"]
    EVAL --> CANARY["稳定分流灰度"]
    CANARY --> PROD["发布 V2 或回滚 V1"]
    PROD --> COLLECT
```

Detection `services/training_control/` 创建只读数据快照、持久化训练状态和 checkpoint，并由 GPU 调度器执行“实时 YOLO > 高风险 VLM > 训练”的抢占规则。YOLO-World 只接受摘要锁定的本地权重，并隔离并发提示词。冻结 DatasetVersion 使用专用版本化 Object Lock 桶，清单保存真实 MinIO version ID、ETag、大小与 SHA-256；训练按精确 version ID 读取且再次校验，不能静默回退同名最新对象。训练代码 SHA 绑定真实部署提交，探针故障时失败关闭，抢占覆盖完整进程组，Qwen 恢复成功才完成任务。ModelScope Hub SDK 纳入标准依赖，同步要求独立版本目录、manifest 和精确 revision，旧 V1 可重新物化而不覆盖历史字节。

正式发布/回滚会串行执行归档复验、兼容镜像暂存替换、配置热重载、active 指针切换和成功审计；任一步失败都恢复原文件和原指针、重载旧配置并写失败事件。生产会话始终按 active 指针绑定不可变归档，因此 PT/YAML 兼容镜像不存在对新会话可见的混配窗口。

人工逐条批准写入 `manual`；版本化抽检批次通过写入 `approved_by_sampling` 和 `{policyId}/{version}`。DatasetVersion 创建与冻结会再次校验该批准溯源，未知枚举或抽检策略版本缺失时失败关闭，不能只凭 `approved` 状态把样本送入训练。

前端新增 `/ai/model-center`、`/ai/datasets`、标注工作台和训练中心，页面只负责业务编排；API、composable 和领域组件已拆分。权限分为只读、编辑和治理三级：只读深链接不会申请标注锁，编辑者可导入/标注/预标，只有 `system:config` 才能审核、冻结、训练、转换和发布。真实训练、CUDA 进程释放、抢占恢复和远端 ModelScope 仍需目标服务器实测。

### P4：VLM 误检/漏检复核

DISys V36 保存 VLM 任务、事件、审计策略、三态建议和独立人工裁决。`AIVLMEvidenceAssembler` 从已登记 MinIO 媒体组装原图、ROI、上下文及多图证据并校验 SHA；`AIVLMReviewService` 将业务任务投递到 Detection 的 `services/vlm_review/` 持久化队列。

Local AI Gateway 只注册本地 llama.cpp Provider，文本与图像共享单槽，且高风险 VLM 可以取消普通聊天。Schema、超时、证据不足或模型故障一律保留 `UNCERTAIN`，不能自动抑制原告警。低频整图审计使用 `__vlm_audit_frame__` 专用帧，采样路径覆盖 YOLO 零检出帧，并通过 `all_detections` 与同帧完整框列表对比；调度器不会从普通告警截图生成“漏检抽样”。查看证据只需 `basic:read`，创建/重放/人工裁决要求 `basic:write`，审计策略要求 `system:config`；人工裁决后的困难样本可回流 P3 数据闭环。

`scripts/vlm_acceptance_benchmark.py` 强制使用人工冻结 TEST 清单并分别计算误检驳回率、漏检发现率、`UNCERTAIN` 和 P95。现有 100 张数据上的 4B 审计结果为：误检复核 100/100 `UNCERTAIN`；12 张 PPE 异常漏检发现 0/12。因此 4B 不具备自动复核能力，9B 必须重新实测。

### P5：可追溯巡检助手

DISys V37 保存会话、消息、工具调用和报告草稿。`AIAssistantToolService` 仅提供带 `workspace_id` 过滤的白名单只读查询；`AIAssistantService` 保存工具调用 ID、引用和模型 provenance，并通过 POST-SSE 输出。唯一写入能力是生成报告草稿，前后端同时要求 `basic:write`、工作空间鉴权和显式确认。

前端同时提供 `/ai/assistant` 完整工作台和全局 `AIAssistantDrawer`，显示动态模型目录、五档思考预算、引用、工具和流式状态；会话与消息按工作空间和用户隔离保存在当前浏览器，支持搜索、重命名、删除、导入导出、复制、重新生成、安全 Markdown 和对话参数，主动停止或缺失流终止事件会进入可重试失败态。服务端会话只用于模型调用、工具和审计。助手与 VLM 默认共用本地服务，但按能力分别选模且不共享业务队列；任何跨工作空间查询或无确认的报告动作都应被拒绝。

## 4. P3：关键设计决策

### 4.1 MySQL 业务账本 + SQLite 执行账本

没有把长任务完全放在 FastAPI 内存中，也没有让 Detection 直接成为人工决策真相源。双账本增加了对账复杂度，但允许 Java 后端维持租户、权限和审计一致性，同时让 Python 执行器在 DISys 短时故障或自身重启后继续恢复任务。

退化信号是长期出现业务态与执行态不一致或重放积压；应通过 reconciler 指标和验收器而不是人工改库处理。

### 4.2 实时 YOLO 与慢链路彻底解耦

Evidence、VLM、训练、转换都使用有界异步队列。代价是最终一致性和额外状态机，收益是 MinIO、后端和大模型故障不会同步拖慢实时推理。队列满时必须显式记录丢弃/拒绝，不能无限缓存。

### 4.3 VLM 只提供建议，人工裁决才是真值

小目标航拍图像和量化 VLM 存在明显能力边界，因此三态 VLM 不直接改变 YOLO 告警。这个约束牺牲了“全自动”的表面效果，但避免 4B/9B 未经验证时把不确定结论当作安全事实。

### 4.4 动态本地模型目录与统一准入

文本 LLM 与视觉 VLM 默认共享同一个 llama.cpp 服务以减少 16 GB 显存上的重复权重，但 Gateway 从 `/v1/models` 动态解析文本/视觉能力，不把业务代码绑定到单一型号。通过单槽、优先级和受控上下文避免与 YOLO 争抢。每个候选的冻结 manifest 同时绑定完整 llama.cpp commit、server/GGUF/mmproj 摘要、启动参数和冒烟证据，防止登记身份与实际进程漂移。实际容量边界依赖 RTX 4080 Super 上的 KV Cache、mmproj 和 YOLO 共存压测，不能仅按权重大小推算。

### 4.5 内部控制面失败关闭

浏览器只访问 DISys 的工作空间业务 API；DISys 使用 `X-Admin-API-Key` Header 调用 Detection 内部控制面。生产必须让 `DETECTION_SERVER_ADMIN_API_KEY` 与 `ADMIN_API_KEY` 完全一致。空配置不等价于“仅内网”，相关路由在未配置时返回 503；查询参数不会被内部控制面接受，避免密钥进入 URL 和访问日志。

### 4.6 同帧共享推理与跟踪隔离

检测组没有把缓存键简化为模型名称，而是绑定帧版本、模型版本和权重摘要、运行后端、源/模型输入尺寸、预处理版本及 NMS 等后处理参数。这样相同请求可以 single-flight，共享结果仍在各管线独立执行类别过滤；代价是参数不同的管线不会被强行合并。Tracker 含有会话状态，跨管线共享会污染轨迹，因此跟踪模式明确绕过缓存。池化模型对象另按物理制品加锁，避免不同帧同时进入同一 Ultralytics 实例。

### 4.7 精确帧汇合而非全局 Barrier

主管线需要合并其他模型的标注，但各管线采样和推理速度并不一致。使用“每管线最新值”会跨帧，使用可破坏的全局 Barrier 又会让一次超时影响后续所有帧。当前交换器以 `frame_version` 分桶、限制保留版本数，并仅在每个主管线帧上进行短时条件等待；结果可以是完整或部分，但一定属于当前帧，完整度和超时可观测。

## 5. 验收状态矩阵

| 阶段 | 本地实现 | 自动化/静态证据 | 生产实机证据 | 当前判定 |
| --- | --- | --- | --- | --- |
| P0 | 完成 | 帧共享、同帧推理 single-flight、精确帧汇合、绑定保真、Evidence、业务 ACK、稳定键、重放和指标测试 | 缺 24h、多路和 5 分钟故障注入 | 本地完成，生产待验收 |
| P1 | 完成 | 生命周期、双摘要、不可变归档运行绑定、失败补偿、事件追溯测试 | 候选版本未部署 | 本地完成，生产待验收 |
| P2 | 完成 | 转换矩阵、重试、兼容性、离线绑定测试 | 缺 4080S TensorRT 实产物矩阵 | 本地完成，生产待验收 |
| P3 | 完成 | 批准来源/抽检策略版本、对象 version ID/摘要复验、数据快照、训练状态机、checkpoint、灰度及发布/回滚补偿测试 | 缺真实 Object Lock 部署、V1→V2、抢占和 ModelScope 远端 | 本地完成，生产待验收 |
| P4 | 完成 | 零检出全帧采样、完整框持久化、队列隔离、基准脚本；4B 已证伪 | 缺 9B 人工冻结 FP/FN 基准和聊天压力 | 本地完成，生产待验收 |
| P5 | 完成 | 工作空间权限、工具、引用、草稿确认测试 | 缺部署后端到端权限验证 | 本地完成，生产待验收 |

根目录 `scripts/run-closed-loop-acceptance.py` 是生产证据总入口。它要求 P0～P5 独立 JSON 证据、统一 run/commit/environment、SHA-256 锁定和时区/时间窗口一致性；退出码 0 才表示通过，1 为失败，2 为证据不完整，3 为启动错误。

## 6. 部署前剩余动作

1. 经用户授权后提交、推送并按既有 GitHub 流程部署三个仓库候选版本；禁止直接在生产服务器改代码。
2. 在两台目标机生成并配置匹配的内部控制面密钥，部署本轮 `ai_runtime.model_id` 声明的 GGUF、mmproj 和固定 llama.cpp commit；当前示例候选为 Qwen3.5-9B。
3. 执行 P0 24 小时 1～4 路长稳及受控故障注入；保存原始日志、指标和事件摘要。
4. 执行 P2 TensorRT 产物矩阵与 P3 真实训练/抢占/灰度/回滚；不得用 mock 结果作为实机证据。
5. 冻结人工标注 FP/FN TEST 清单，执行 9B VLM 基准和聊天并发压力；结果不达标时维持 `UNCERTAIN + 人工裁决`。
6. 将每阶段证据写入验收 bundle，设置 `RUN_FRONTEND_E2E=true` 与 `CLOSED_LOOP_ACCEPTANCE_MANIFEST` 后运行 `scripts/quality-gate.* release`。Release 会连续执行两次 P0/P1 E2E 并自动调用根验收器；缺证据、跳过或任一失败都不会生成通过报告。只有该门禁退出码为 0 才可更新为“生产验收完成”。
