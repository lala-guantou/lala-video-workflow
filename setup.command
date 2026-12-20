#!/bin/zsh
set -eu
cd "$(dirname "$0")"
if ! command -v python3.11 >/dev/null; then
  echo "需要 Python 3.11。请把本项目的 README.md 发给本机 Codex，按安装指南补齐。"
  exit 1
fi
python3.11 -B install.py wizard
