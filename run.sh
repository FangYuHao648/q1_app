#!/usr/bin/env bash
set -e

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SDK_DIR="/home/yuhaofang/q1_ws/q1-sdk"

# 1. 加载 ROS 2 Humble 基础环境与隔壁编译好的 Q1 SDK
source /opt/ros/humble/setup.bash
source "${SDK_DIR}/install/setup.bash"

# 2. 注入官方 Python 工具模块路径（含 McActionSwitcher 与 ruckig_for_qyro）
export PYTHONPATH="${APP_DIR}/src:${SDK_DIR}/examples/python:${PYTHONPATH}"

# 3. 激活本项目独立虚拟环境（创建时需带 --system-site-packages）
if [ -f "${APP_DIR}/.venv/bin/activate" ]; then
    source "${APP_DIR}/.venv/bin/activate"
fi

# 4. 启动主程序并透传所有命令行参数
exec python3 "${APP_DIR}/src/main.py" "$@"
