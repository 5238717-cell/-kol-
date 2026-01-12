#!/bin/bash
# 启动脚本：同时启动AI决策服务器和执行服务器

echo "🚀 启动KOL跟单系统..."
echo "="*60

# 检查Python是否安装
if ! command -v python3 &> /dev/null; then
    echo "❌ 错误: 未找到 python3，请先安装Python"
    exit 1
fi

# 检查依赖是否安装
echo "📦 检查依赖..."
python3 -c "import flask, openai, httpx, ccxt" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "⚠️  依赖未安装，正在安装..."
    pip3 install -r requirements.txt
fi

echo ""
echo "🔧 启动服务..."
echo ""

# 创建日志目录
mkdir -p logs

# 启动执行服务器（后台运行）
echo "1️⃣  启动执行服务器 (端口 6666)..."
python3 execution_server.py > logs/execution_server.log 2>&1 &
EXECUTION_PID=$!
echo "   PID: $EXECUTION_PID"
sleep 2

# 启动AI决策服务器（后台运行）
echo "2️⃣  启动AI决策服务器 (端口 5555)..."
python3 Discord_PY.py > logs/ai_server.log 2>&1 &
AI_PID=$!
echo "   PID: $AI_PID"
sleep 2

echo ""
echo "="*60
echo "✅ 服务启动完成！"
echo ""
echo "📊 服务状态:"
echo "   - AI决策服务器: http://127.0.0.1:5555"
echo "   - 执行服务器: http://127.0.0.1:6666"
echo ""
echo "📝 日志文件:"
echo "   - AI服务器: logs/ai_server.log"
echo "   - 执行服务器: logs/execution_server.log"
echo "   - AI决策: ai_decisions.txt"
echo "   - 交易历史: trade_history.txt"
echo ""
echo "🧪 测试工具:"
echo "   - python3 test_webhook.py      (测试AI决策服务器)"
echo "   - python3 test_execution_server.py  (测试执行服务器)"
echo ""
echo "⏹️  停止服务:"
echo "   kill $EXECUTION_PID $AI_PID"
echo ""
echo "按 Ctrl+C 停止所有服务..."

# 等待用户中断
trap "echo ''; echo '⏹️  正在停止服务...'; kill $EXECUTION_PID $AI_PID 2>/dev/null; exit" INT TERM

# 保持脚本运行
wait
