# 发布候选门禁

生产发布前必须满足本文件的全部阻断条件。任何例外都必须写入发布报告，并且只能豁免 P2 以下非核心缺陷。

## 必过命令

```bash
scripts/quality-gate.sh release
```

Windows:

```powershell
.\scripts\quality-gate.ps1 release
```

Release 门禁失败关闭，执行前必须同时配置：

```powershell
$env:RUN_FRONTEND_E2E = "true"
$env:CLOSED_LOOP_ACCEPTANCE_MANIFEST = "C:\acceptance\manifest.json"
$env:CLOSED_LOOP_ACCEPTANCE_OUTPUT_DIR = "logs\closed-loop-acceptance" # 可选
```

门禁会连续执行两次前端 P0/P1 E2E；任一轮失败或全部跳过均不会生成发布通过报告。随后自动运行 P0～P5 实机验收器，只有验收器退出码为 `0` 才写入 `release-test-report.*`。因此不能先运行无证据的 Release 再把报告人工解释为通过。

涉及大小模型协同 P0～P5 的生产候选还必须使用真实环境证据执行：

```powershell
python scripts/run-closed-loop-acceptance.py --manifest C:\acceptance\manifest.json --output-dir logs\closed-loop-acceptance
```

Release 门禁会自动执行该命令；单独执行仅用于预检。只有退出码 `0` 才能放行，`FAILED` 和 `INCOMPLETE` 都是发布阻断。证据字段和操作流程见 [大小模型协同闭环实机验收](./CLOSED-LOOP-ACCEPTANCE.md)。

## P0 阻断场景

| 编号 | 场景 | 责任仓库 |
| --- | --- | --- |
| P0-AUTH-001 | 登录、Token、workspace 获取、普通用户越权访问 | DISys, Web |
| P0-TENANT-001 | 跨租户数据读取被拒绝 | DISys, Detection |
| P0-DEVICE-001 | 设备上线/离线、OSD WebSocket/MQTT 状态刷新 | DISys, Web, Simulator |
| P0-WAYLINE-001 | 航线创建、航点保存、任务下发、任务状态流转 | DISys, Web |
| P0-DETECTION-001 | AI 检测配置保存读取、航点触发检测启动/停止 | DISys, Web, Detection |
| P0-MEDIA-001 | 截图、录像、报告上传 MinIO 并回调 DISys | DISys, Detection |
| P0-ALARM-001 | 告警规则触发、告警记录、前端展示、通知降级 | DISys, Web, Detection |
| P0-BUILD-001 | 生产构建产物可启动，前端代理和 nginx 路由正确 | Web, DISys |

## 质量阈值

- 测试执行率：100%。
- 通过率：100%。
- 未关闭 P0/P1 缺陷：0。
- 同一发布候选 E2E 至少连续 2 次通过。
- 生产发布必须产出 `logs/quality-gate/release-test-report.md` 和 `logs/quality-gate/release-test-report.json`。
- 大小模型协同候选必须额外归档 `closed-loop-acceptance-report.md`、`closed-loop-acceptance-report.json` 及其 SHA-256 锁定的原始证据包。

## 手动豁免

只允许 P2 以下非核心缺陷。豁免项必须记录影响范围、回滚方式、负责人和补测日期。P0/P1 不允许豁免。
