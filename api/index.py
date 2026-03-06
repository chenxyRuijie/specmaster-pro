# Vercel Serverless 入口
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from web_app_pro import app

# Vercel 需要这个 handler
handler = app

if __name__ == "__main__":
    app.run(debug=True)
