#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
install_dir=/opt/dronecloud-ops-watchdog
config_dir=/etc/dronecloud
state_dir=/var/lib/dronecloud-ops-watchdog

if [[ ${EUID:-$(id -u)} -ne 0 ]]; then
  printf '请使用 sudo 运行此安装脚本。\n' >&2
  exit 1
fi

install -d -m 0755 "$install_dir" "$config_dir" "$state_dir"
install -m 0755 "$script_dir/ops-watchdog.sh" "$install_dir/ops-watchdog.sh"
install -m 0644 "$script_dir/systemd/dronecloud-ops-watchdog.service" /etc/systemd/system/dronecloud-ops-watchdog.service
install -m 0644 "$script_dir/systemd/dronecloud-ops-watchdog.timer" /etc/systemd/system/dronecloud-ops-watchdog.timer

if [[ ! -f "$config_dir/ops-watchdog.env" ]]; then
  install -m 0600 "$script_dir/systemd/ops-watchdog.env.example" "$config_dir/ops-watchdog.env"
  printf '已创建 %s，请填写真实 webhook 和对端地址后再启动 timer。\n' "$config_dir/ops-watchdog.env"
  systemctl daemon-reload
  exit 2
fi

chmod 0600 "$config_dir/ops-watchdog.env"
systemctl daemon-reload
systemctl enable --now dronecloud-ops-watchdog.timer
systemctl start dronecloud-ops-watchdog.service
systemctl --no-pager status dronecloud-ops-watchdog.timer
