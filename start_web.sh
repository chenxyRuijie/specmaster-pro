#!/bin/bash
# SpecMaster Web 启动脚本

cd "$(dirname "$0")"

# 激活虚拟环境
source venv_web/bin/activate

echo "========================================"
echo "  SpecMaster Web 管理系统"
echo "========================================"
echo ""
echo "正在启动服务..."
echo "访问地址: http://localhost:5000"
echo ""
echo "按 Ctrl+C 停止服务"
echo "========================================"
echo ""

# 启动 Flask
python3 web_app.py
