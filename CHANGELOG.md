# Changelog

## [Unreleased]

### Added

- 新增 Linux systemd watchdog 安装资产，支持两台生产服务器每 30 秒交叉监测对端后端与前端入口。
- 新增大小模型协同巡检视频分析文档，沉淀五类协同模式、系统架构证据与本项目借鉴边界。
- 新增 YOLO 工程化与大小模型协同闭环实施方案，覆盖 Producer/Consumer/Saver 解耦、Qwen3.5 本地 VLM、模型与数据集版本、服务器原地训练、GPU 调度及前端页面设计。

### Changed

- 外部 watchdog 默认关闭持续故障重复提醒，并在企业微信消息中标记监控节点和被监控服务。
- PowerShell 质量门禁现在校验 Maven、npm、pip 与 pytest 的退出码，并支持通过 `DETECTION_PYTHON` 指定检测服务 Python 解释器，避免失败后继续生成假绿发布报告。

## 2026-06-14

- 初始化平台级文档仓库
- 新增 `docs/business/` 首版业务文档骨架
- 新增 `docs/versions/联调版本清单.md`
- 新增根目录 `README.md` 与 `.gitignore`
