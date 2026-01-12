#!/bin/bash
# 启动Web控制面板

echo "🌐 启动KOL跟单系统Web控制面板..."
echo "="*60

cd "$(dirname "$0")"

# 检查Python是否安装
if ! command -v python3 &> /dev/null; then
    echo "❌ 错误: 未找到 python3，请先安装Python"
    exit 1
fi

# 检查依赖
echo "📦 检查依赖..."
python3 -c "import flask, flask_cors" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "⚠️  依赖未安装，正在安装..."
    pip3 install flask flask-cors
fi

echo ""
echo "🚀 启动Web服务器..."
echo ""
echo "📝 访问地址: http://127.0.0.1:8080"
echo ""

python3 web_server.py
