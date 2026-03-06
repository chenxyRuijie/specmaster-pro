#!/bin/bash
# SpecMaster Pro 启动脚本

echo "========================================"
echo "  SpecMaster Pro - 规格管理及测试系统"
echo "========================================"
echo ""

cd "$(dirname "$0")"

# 检查虚拟环境
if [ ! -d "venv_web" ]; then
    echo "创建虚拟环境..."
    python3 -m venv venv_web
fi

# 激活虚拟环境
source venv_web/bin/activate

# 安装依赖
echo "检查依赖..."
pip install flask pandas -q

# 加载数据
echo ""
echo "加载数据中..."
python3 -c "
import sys
sys.path.insert(0, '.')
from specmaster_pro import SpecMasterPro
system = SpecMasterPro('.')
print(f'✓ 数据加载完成')
print(f'  母表规格: {len(system.master_df) if system.master_df is not None else 0} 条')
print(f'  测试用例: {len(system.test_cases)} 条')
print(f'  测试计划: {len(system.test_plans)} 个')
"

echo ""
echo "启动 Web 服务..."
echo "访问地址: http://localhost"
echo "默认账号: admin"
echo "默认密码: admin123"
echo ""
echo "按 Ctrl+C 停止服务"
echo "========================================"
echo ""

# 启动服务
sudo python3 web_app_pro.py
