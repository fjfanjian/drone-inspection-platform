# Changelog

## [Unreleased]

### Added

- 新增 Linux systemd watchdog 安装资产，支持两台生产服务器每 30 秒交叉监测对端后端与前端入口。

### Changed

- 外部 watchdog 默认关闭持续故障重复提醒，并在企业微信消息中标记监控节点和被监控服务。

## 2026-06-14

- 初始化平台级文档仓库
- 新增 `docs/business/` 首版业务文档骨架
- 新增 `docs/versions/联调版本清单.md`
- 新增根目录 `README.md` 与 `.gitignore`
