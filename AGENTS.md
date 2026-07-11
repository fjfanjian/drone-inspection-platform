# 无人机智慧巡检平台 — AGENTS.md

三仓库工作区。每个子项目有独立 Git 仓库和详细 `CLAUDE.md`，**先读对应 CLAUDE.md 再动手改代码**。

完整架构文档:`ARCHITECTURE.md`

完成工作后**必须**进行回归测试，确保更改没有影响原业务功能。

## 自动化测试门禁（必须执行）

- 任何代码、配置、脚本、API 契约或部署相关改动完成后，必须运行与影响范围匹配的自动化测试门禁，并在最终回复中写明执行命令与结果；失败不得忽略或绕过。
- 根目录统一入口：`powershell -ExecutionPolicy Bypass -File scripts/quality-gate.ps1 <target>` 或 `bash scripts/quality-gate.sh <target>`；`<target>` 可选 `backend`、`frontend`、`detection`、`simulator`、`integration`、`pr`、`release`。
- 单仓改动至少运行对应门禁：后端 `backend`，前端 `frontend`，检测服务 `detection`，虚拟机场 `simulator`。跨仓、检测链路、认证、媒体/报告/告警、航线任务、实时状态相关改动必须额外运行 `integration`；合并前建议运行 `pr`。
- 上线、发布、生产部署或 Release 前必须运行 `release` 门禁，并确认生成 `logs/quality-gate/release-test-report.md` 与 `logs/quality-gate/release-test-report.json`。
- P0/P1 业务链路相关测试失败、跳过或未执行时禁止上线；确实无法运行时，必须在回复和发布报告中说明原因、影响范围、补救命令与风险。
- 前端页面、组件、交互、样式改动除自动化门禁外，仍必须进行浏览器或 webapp-testing 可视化检查。

### 前端设计原型约束

- 进行任何前端页面、组件、交互或样式更改前，必须先查看并遵循已有设计原型、截图、设计稿或 `DroneCloudSystem-web/DESIGN.md`和`DroneCloudSystem-web\design-prototypes\design-system.html` 中的设计系统规范。
- 若用户提供了截图或原型，最终实现必须以该原型为准，保持布局层级、视觉密度、色彩、间距、圆角、字号、状态样式与交互反馈一致；不得仅实现功能而忽略视觉还原。
- 新增或调整 UI 时优先使用项目已有设计 token、Ant Design Vue 组件和既有业务组件样式，避免硬编码颜色、间距、阴影和临时视觉风格。
- 前端修改完成后，除单元/构建回归外，还必须通过浏览器或 webapp-testing 对目标页面进行可视化检查，确认与设计原型一致且无文字溢出、重叠、错位或响应式破版。

## 生产服务器信息

- SSH 调试连接：一号机：`gty@100.102.63.71` 二号机：`gty@100.108.155.124`
- 公网 IP：`120.238.190.91`,一号机的前端端口映射到公网3000，二号机映射到3001
- 各服务端口与本地端口矩阵一致。
- 除非用户同意，否则 **禁止**在生产服务器上直接修改代码。仓库代码更改需要通过在本地修改并测试完成后，通过 GitHub 同步。

## 仓库拓扑

```
DISys/                        # 后端 — Spring Boot 2.7 / Java 11 / MyBatis-Plus
DroneCloudSystem-web/         # 前端 — Vue 3 / Vite 5 / Pinia / Ant Design Vue 4
DroneCloudSystem_detection-server/  # AI 检测 — Python FastAPI / YOLOv11 / OpenCV
DroneCloudSystem_virtual-dock-simulator/ # 虚拟无人机设备模拟器
```

### 端口矩阵（必须熟记）

| 服务             | 端口                | 协议                  | 启动方式                                       |
| ---------------- | ------------------- | --------------------- | ---------------------------------------------- |
| DISys (后端)     | 6789                | HTTP                  | Docker Compose / Maven                         |
| Detection Server | 8000                | HTTP                  | `python main.py` (conda env: detection-server) |
| Detection Server | 8001                | WebSocket             | 同上，双端口统一启动                           |
| SRS (流媒体)     | 1935 / 8081 / 1985  | RTMP / HTTP-FLV / API | Docker Compose                                 |
| MySQL            | 3306                | TCP                   | Docker Compose (root/root)                     |
| Redis            | 6379                | TCP                   | Docker Compose                                 |
| MinIO            | 9000 / 9001         | HTTP (API / Console)  | Docker Compose                                 |
| EMQX (MQTT)      | 1883 / 8083 / 18083 | MQTT / WS / Dashboard | **宿主机安装**，非 Docker                      |
| 前端 dev         | 3000                | HTTP                  | `npm run dev`                                  |

### 跨服务数据流方向（单向依赖，无循环）

```
前端 ─HTTP──▶ DISys ◀──HTTP回调── Detection Server
前端 ─HTTP──▶ Detection Server
前端 ─WebSocket──▶ Detection Server (:8001)
前端 ─STOMP WS──▶ DISys (:6789)
前端 ─MQTT──▶ EMQX ◀──MQTT── DJI 设备
Detection Server ─HTTP──▶ SRS (拉流/推流)
Detection Server ─HTTP──▶ DISys (会话/告警/媒体注册)
Detection Server ─S3──▶ MinIO (截图/视频/报告)
```

## 跨仓库联调关键点

### 1. 检测链路改任何一环，三个仓库都要核对

改检测会话/报告/告警链路时，必须同步检查：

- `DroneCloudSystem_detection-server/backend_api_client.py` — HTTP 回调 DISys 的接口
- `DISys/.../media/controller/` — 会话注册、报告、媒体回调
- `DroneCloudSystem-web/src/views/DetectionDisplay.vue` — 前端检测面板
- `DroneCloudSystem-web/src/api/detection.js` — 前端检测 API

### 2. 认证 Token 约定

- DISys 和前端之间：Header `x-auth-token`（不是 Bearer）
- Detection Server → DISys：JWT Token，`backend_api_client.py` 的 `AuthTokenManager` 自动刷新（20h 间隔，24h 有效期）
- 前端 Token 存储：`localStorage` 或 `sessionStorage`，前缀 `drone_cloud_`
- 前端 API 调用必须先获取 `workspaceId`：`djiCloudAPI.getCurrentWorkspace()`

### 3. API 路由前缀映射

前端通过 Vite 代理（开发）或 nginx 反代（生产）访问后端：

| 前端代理路径       | 目标            | 前缀               |
| ------------------ | --------------- | ------------------ |
| `/manage/*`        | DISys :6789     | `/manage/api/v1/`  |
| `/wayline/*`       | DISys :6789     | `/wayline/api/v1/` |
| `/media/*`         | DISys :6789     | `/media/api/v1/`   |
| `/map/*`           | DISys :6789     | `/map/api/v1/`     |
| `/control/*`       | DISys :6789     | `/control/api/v1/` |
| `/detection-api/*` | Detection :8000 | `/api/v1/`         |
| `/detection-ws/*`  | Detection :8001 | `/ws`              |

### 4. 响应格式统一

DISys 后端返回：`{ code, message, data }` — 新增接口必须保持同一结构。

## 快速启动命令

```bash
# 后端 (DISys) — 推荐 Docker 一键
cd DISys
docker compose up -d          # 启动全部基础设施
sh scripts/rebuild_and_restart_backend.sh  # 构建并重启后端

# 前端
cd DroneCloudSystem-web
npm run dev                    # 开发 :3000

# AI 检测服务 — 需要 conda 环境
cd DroneCloudSystem_detection-server
conda activate detection-server
python main.py                 # HTTP :8000 + WS :8001
```

## 基础设施注意事项

- **EMQX 在宿主机上运行**（不在 Docker 里），通过 `docker-compose.yml` 的 `extra_hosts: host-gateway` 桥接
- Docker 自定义桥接网络 `192.168.6.0/24`（在 DISys/docker-compose.yml 定义）
- 数据库迁移用 Flyway，baseline-version=3，迁移脚本在 `DISys/source/backend_service/sample/src/main/resources/db/migration/`
- Detection Server 会话状态全内存，**重启即丢失**（已知技术债）

## 已知技术债 & 陷阱

| 问题                                                          | 影响                               | 位置                             |
| ------------------------------------------------------------- | ---------------------------------- | -------------------------------- |
| Detection Server `main.py` 1804行，God Module                 | 维护困难                           | detection-server/main.py         |
| 前端 `store/` 和 `stores/` 两目录并存                         | 迁移遗留，新增 store 应放 `store/` | web/src/store/ vs stores/        |
| 告警规则引擎前端 IndexedDB 实现                               | 无法跨设备同步，数据可能丢失       | web/src/services/alarmRuleEngine |
| Detection Server 无测试文件                                   | 回归风险高                         | detection-server/                |
| 前端 MissionPlanning.vue 6263行 / DetectionDisplay.vue 5278行 | 组件过大                           | web/src/views/                   |
| DISys manage 模块 9037行 / 162文件                            | 最大模块                           | DISys source                     |

## Git 提交规范（Conventional Commits + 文档门禁）

三个仓库均遵循以下提交规范。提交前必须以 Git 检查为依据分析已暂存和未暂存改动，不得仅凭文件名猜测变更内容。

### 提交前检查

- 使用 `git rev-parse --is-inside-work-tree` 确认当前目录属于目标仓库，并检查当前分支与 HEAD 状态。
- 使用 `git status --porcelain`、`git diff`、`git diff --cached` 和 `git diff --stat` 核对改动范围；处于 merge/rebase 冲突或 detached HEAD 状态时，必须先处理或明确确认风险。
- 默认仅提交已暂存内容。需要纳入全部改动时才执行 `git add -A`；误暂存使用 `git restore --staged <paths>` 撤回，不得修改工作区内容。
- 提交前检查最近提交主题（如 `git log -n 50 --pretty=%s`），沿用仓库主要提交语言；无法判断时使用仓库主要语言或英文。
- 默认运行 `pre-commit`、`commit-msg` 等本地 Git 钩子。只有用户明确要求或已确认风险时才可使用 `--no-verify`，不得为绕过失败而擅自跳过钩子。

### 原子提交与拆分

- 一次提交只处理一个可独立理解、审阅和回滚的关注点。
- 互不相关的功能或模块、不同改动类型（如 `feat`、`fix`、`refactor`）、源代码与独立文档/测试/配置改动应拆分提交。
- diff 规模过大（参考阈值：超过 300 行）或跨多个顶级目录时，必须评估并优先拆分；拆分时按明确 pathspec 分组暂存。
- 每个拆分后的提交都应保持逻辑完整，并尽可能通过对应测试或检查。

### 提交信息格式

- 遵循 Conventional Commits：`<type>(<scope>)?: <subject>`；破坏性变更可使用 `<type>(<scope>)!: <subject>`。
- 常用 `type`：`feat`、`fix`、`docs`、`refactor`、`test`、`chore`、`perf`、`style`、`ci`、`revert`。
- `scope` 应简短并对应模块或领域，如 `ui`、`api`、`auth`、`media`、`detection`；无必要时省略。
- `subject` 使用祈使语气，准确描述结果，首行不超过 72 个字符。
- Emoji 默认不使用；仅在明确要求时添加，并放在提交头最前方。
- 需要正文时，在 subject 后空一行，以 `-` 开头列出不超过 3 项的动词开头祈使句，说明动机、实现要点或影响范围；禁止使用 `Feature: description`、`Impl: content` 等冒号分隔式正文。
- 脚注与正文之间空一行。破坏性变更必须包含 `BREAKING CHANGE: <description>`；其他脚注使用 Git trailer 格式，如 `Closes #123`、`Refs: #456`、`Reviewed-by: Name`。
- 使用 DCO 时添加 `Signed-off-by`；修补上次提交时使用 `--amend`，不得借此混入无关改动。

示例：

```text
feat(auth): add OAuth2 login flow

- implement third-party login entry points
- add authorization callback handling
- improve login state persistence

Closes #42
```

### 文档与 CHANGELOG 门禁

生成最终提交信息或执行提交前，必须根据完整 diff 评估并同步以下文件（各子仓库存在时）：

- `README.md`：安装方式、运行命令、目录结构、功能概览或对外使用方式发生变化时更新。
- `docs/开发交接指南.md`：部署流程、环境变量、系统架构、联调/排障流程、脚本用法或开发约束发生变化时更新。
- `docs/openapi.yaml`：接口路径、参数、响应、鉴权、错误码、回调、WebSocket 契约或示例发生变化时更新。
- `CHANGELOG.md`：所有用户、研发、测试、运维或集成方可感知的变更都记录到 `## [Unreleased]`；不存在时按 Keep a Changelog 风格创建。

具体规则：

- 功能新增或调整至少检查 `README.md` 与 `CHANGELOG.md`。
- API 契约变化必须更新 `docs/openapi.yaml`，并按影响同步 `README.md` 与 `docs/开发交接指南.md`。
- 部署、配置、环境变量或脚本变化必须更新 `docs/开发交接指南.md`，必要时同步 `README.md`。
- 纯内部重构无外部行为变化时可不更新 README/OpenAPI；若影响维护、排障或交接，仍需更新交接指南。
- 纯文档改动若补齐了历史遗漏，也应更新 `CHANGELOG.md`；纯错别字或格式修复可不记录。
- `CHANGELOG.md` 顶部保留 `## [Unreleased]`，优先使用 `Added`、`Changed`、`Fixed`、`Removed`、`Security` 分类；条目描述可感知结果与影响，不伪造版本号或发布日期。
- 无法判断文档是否需要更新时，默认按“需要更新”处理。发现应更新却未更新的文档时必须暂停提交，列出缺失项与原因，先补齐再继续。

DISys 的 CI（`.github/workflows/check-docs.yml`）与本地 pre-commit hook 会检查相关文档门禁。

## 详细文档索引

每个子项目的 `CLAUDE.md` 是最权威的开发指南，包含完整模块清单、API 路由表、代码约定和常见命令。

- `DISys/CLAUDE.md` — 后端模块架构、Maven 结构、Docker 部署、Flyway 迁移
- `DISys/docs/architecture.md` — 后端架构详细文档（P1/P2/P3）
- `DroneCloudSystem-web/CLAUDE.md` — 前端架构、路由、状态管理、实时通信
- `DroneCloudSystem-web/docs/architecture-analysis.md` — 前端架构详细文档
- `DroneCloudSystem_detection-server/CLAUDE.md` — 检测服务架构、API 端点、ML Pipeline
- `DroneCloudSystem_detection-server/docs/architecture.md` — 检测服务架构详细文档


- ### 代码拆分与可维护性约束
  - 禁止新增“全能型”巨型文件。新增或大改文件前，先判断职责边界：页面负责编排，组件负责展示与交互，composable 负责状态与副作用，service/api 负责业务调用与协议细节。
  - Vue 页面组件不得承载大量业务逻辑。若页面内出现复杂数据处理、WebSocket/MQTT、地图渲染、权限判断、表单流程、轮询、任务状态机等逻辑，应提取到 `composables/`、`services/`、`store/` 或领域组件中。
  - 不允许在 `src/views/` 中直接写散落的 axios/fetch 请求；接口调用必须进入 `src/api/` 或已有业务 API 封装层。
  - 不允许把 Pinia store 写成业务垃圾桶。store 只管理领域状态、派生状态和跨页面动作；UI 展示状态、弹窗状态、临时表单状态优先留在组件或 composable。
  - 单个函数应只做一件事。若函数同时包含数据获取、转换、权限判断、UI 通知、异常处理和状态写入，应拆分为命名清晰的小函数。
  - 出现第三处相似逻辑时必须抽取公共实现；地图渲染、设备状态映射、任务状态映射、时间/坐标/告警格式化等不得复制粘贴。
  - 新增组件时优先设计清晰 props/emits，不直接依赖全局 store 或路由，除非它本身就是页面级容器组件。
  - 文件明显变大时必须主动拆分。软阈值：Vue SFC 超过 400 行、普通 JS/TS 文件超过 300 行、函数超过 80 行、嵌套超过 3 层时，应优先拆分；确需保留必须在代码或回复中说明原因。
  - 不为“复用”过早抽象，但一旦抽象能消除真实重复、隔离副作用、降低页面复杂度，就必须抽取。
  - 每次修改后检查是否引入新的架构倒挂：`views` 不反向承担 service 职责，`components` 不直接拼接 API 协议，`utils` 不塞业务流程。
  - 修改已有臃肿文件时，不得继续往文件底部堆功能；应优先在当前改动范围内顺手拆出稳定边界。
  - 提交前自查：新增代码是否有明确所属层级、是否能被单独测试、是否减少而不是增加页面复杂度。
