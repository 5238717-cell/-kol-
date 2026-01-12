#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Web服务器 - 提供Web界面和API
"""
from flask import Flask, render_template, request, jsonify, Response, stream_with_context
from flask_cors import CORS
import json
import os
import threading
import time
import datetime
from pathlib import Path
import queue

# 导入新模块
from config_manager import get_config_manager
from database import get_database
from analytics import get_analytics
from risk_manager import get_risk_manager

app = Flask(__name__, template_folder='templates', static_folder='static')
CORS(app)

# 初始化配置管理器和数据库
cm = get_config_manager()
db = get_database()

# 配置文件路径（保留兼容性）
CONFIG_DIR = Path(__file__).parent / 'config'
CONFIG_DIR.mkdir(exist_ok=True)
CONFIG_FILE = CONFIG_DIR / 'settings.json'

# 消息队列用于实时推送
message_queue = queue.Queue()
log_queue = queue.Queue()

# 默认配置（用于初始化）
DEFAULT_CONFIG = {
    "ai_config": {
        "api_key": "",
        "base_url": "https://geminiapi.top/v1",
        "model_name": "gemini-3-pro-preview",
        "buffer_delay": 60,
        "deduplicate_window": 3600,
        "proxy_url": "http://127.0.0.1:7897"
    },
    "exchange_config": {
        "okx": {
            "apiKey": "",
            "secret": "",
            "password": "",
            "enabled": False
        },
        "bitget": {
            "apiKey": "",
            "secret": "",
            "password": "",
            "enabled": False
        }
    },
    "kol_config": {
        "premium": ["neil", "sherlock"],
        "ordinary": ["unknown-trader", "soul", "D3LTA", "SaltWayer", "Prestige", "Ken", "Scient Alerts"],
        "mediocre": ["sveezy", "robw00ds", "Trader Gauls", "江华", "cryptoeliz", "john", "Lala  | The Lab", "moritzpike"],
        "btc_whitelist": ["Ken", "soul", "sherlock", "neil"],
        "author_mapping": {
            "@biubiuzz": "魅影",
            "cryptogodjohn": "john"
        },
        "weights": {
            "premium": 1.5,
            "ordinary": 1.0,
            "mediocre": 0.5
        }
    },
    "trading_config": {
        "base_position_pct": 0.04,
        "mainstream_coins": ["BTC", "ETH"],
        "max_lev_mainstream": 50,
        "max_lev_altcoin": 10,
        "chase_threshold": 0.01,
        "exec_buffer": 0.001,
        "max_sl_pct": 0.10,
        "default_sl_pct": 0.07
    },
    "kol_specs": {
        "江华": "1. **高浮盈避险**: 如果图片显示的未实现盈亏(ROI)超过 +50%，**绝对禁止**识别为 ENTRY (开仓/加仓)。\n2. **时间序铁律**: 严格遵守 [先发图 -> 后补文字] 的习惯。",
        "neil": "1. **止盈敏感**: Neil 喜欢发高浮盈的晒单图(ROI > 50%)。\n2. **关键口令**: 文字包含 \"TP hit\", \"TP reached\", \"TP smashed\" 或 \"Enjoy\"。\n3. **防误判**: 如果仅包含 \"TP\" 但没有 \"hit/reached\" 等完成时态动词，**严禁**视为止盈。\n4. **动作定义**: 满足上述 1 或 2 时，识别为 **EXIT (PARTIAL)**。"
    }
}

def load_config():
    """加载配置（使用配置管理器）"""
    return cm.get_config()

def save_config(config):
    """保存配置（使用配置管理器）"""
    return cm.update_config(config) and cm.save_config()

def get_recent_messages(count=100):
    """获取最近的消息（使用数据库）"""
    try:
        messages = db.get_messages(limit=count)
        # 转换格式以兼容前端
        result = []
        for msg in messages:
            result.append({
                'time': msg.get('timestamp', msg.get('created_at', '')),
                'content': msg.get('content', ''),
                'author': msg.get('author', ''),
                'images': json.loads(msg.get('images', '[]')) if isinstance(msg.get('images'), str) else msg.get('images', [])
            })
        return result
    except Exception as e:
        print(f"读取消息失败: {e}")
        # 回退到文件日志
        log_file = Path(__file__).parent / 'ai_decisions.txt'
        if not log_file.exists():
            return []
        try:
            with open(log_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            messages = []
            current_msg = {}
            for line in lines:
                if line.startswith('[') and ']' in line:
                    if current_msg:
                        messages.append(current_msg)
                    current_msg = {'time': line.strip(), 'content': ''}
                elif line.strip() and current_msg:
                    current_msg['content'] += line
            if current_msg:
                messages.append(current_msg)
            return messages[-count:]
        except:
            return []

def get_recent_trades(count=100):
    """获取最近的交易记录（使用数据库）"""
    try:
        trades = db.get_trades(limit=count)
        # 转换格式以兼容前端
        result = []
        for trade in trades:
            result.append({
                'log': f"{trade.get('action', '')} {trade.get('symbol', '')} {trade.get('side', '')} @ {trade.get('price', 0)}",
                'details': [
                    f"状态: {trade.get('status', '')}",
                    f"数量: {trade.get('amount', 0)}",
                    f"杠杆: {trade.get('leverage', 1)}x",
                    f"KOL: {trade.get('kol_name', '')}",
                    f"盈亏: {trade.get('profit_loss', 0)}"
                ],
                'timestamp': trade.get('opened_at', trade.get('created_at', ''))
            })
        return result
    except Exception as e:
        print(f"读取交易记录失败: {e}")
        # 回退到文件日志
        log_file = Path(__file__).parent / 'trade_history.txt'
        if not log_file.exists():
            return []
        try:
            with open(log_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            trades = []
            current_trade = {}
            for line in lines:
                if '🚀' in line or '📉' in line:
                    if current_trade:
                        trades.append(current_trade)
                    current_trade = {'log': line.strip(), 'details': []}
                elif line.strip() and current_trade:
                    current_trade['details'].append(line.strip())
            if current_trade:
                trades.append(current_trade)
            return trades[-count:]
        except:
            return []

@app.route('/')
def index():
    """主页"""
    return render_template('index.html')

@app.route('/api/config', methods=['GET'])
def get_config():
    """获取配置"""
    return jsonify(load_config())

@app.route('/api/config', methods=['POST'])
def update_config():
    """更新配置"""
    try:
        new_config = request.json
        current_config = load_config()
        # 深度合并配置
        for key, value in new_config.items():
            if isinstance(value, dict) and key in current_config:
                current_config[key].update(value)
            else:
                current_config[key] = value
        
        if save_config(current_config):
            return jsonify({"status": "success", "message": "配置已保存"})
        else:
            return jsonify({"status": "error", "message": "保存失败"}), 500
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/messages', methods=['GET'])
def get_messages():
    """获取消息列表"""
    count = request.args.get('count', 100, type=int)
    messages = get_recent_messages(count)
    return jsonify({"messages": messages})

@app.route('/api/trades', methods=['GET'])
def get_trades():
    """获取交易记录（使用数据库）"""
    count = request.args.get('count', 100, type=int)
    status = request.args.get('status', None)
    kol_name = request.args.get('kol_name', None)
    try:
        trades = db.get_trades(status=status, kol_name=kol_name, limit=count)
        # 转换格式
        result = []
        for trade in trades:
            result.append({
                'id': trade.get('id'),
                'log': f"{trade.get('action', '')} {trade.get('symbol', '')} {trade.get('side', '')} @ {trade.get('price', 0)}",
                'details': [
                    f"状态: {trade.get('status', '')}",
                    f"数量: {trade.get('amount', 0)}",
                    f"杠杆: {trade.get('leverage', 1)}x",
                    f"KOL: {trade.get('kol_name', '')}",
                    f"盈亏: {trade.get('profit_loss', 0)}",
                    f"TP: {trade.get('tp', 0)}, SL: {trade.get('sl', 0)}"
                ],
                'timestamp': trade.get('opened_at', trade.get('created_at', ''))
            })
        return jsonify({"trades": result})
    except Exception as e:
        return jsonify({"error": str(e), "trades": get_recent_trades(count)}), 500

@app.route('/api/statistics', methods=['GET'])
def get_statistics():
    """获取系统统计信息"""
    try:
        stats = db.get_statistics()
        kol_stats = db.get_kol_stats()
        return jsonify({
            "system": stats,
            "kol_stats": kol_stats
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/analytics/kol-performance', methods=['GET'])
def get_kol_performance():
    """获取KOL表现分析"""
    try:
        analytics = get_analytics()
        kol_name = request.args.get('kol_name', None)
        days = request.args.get('days', 30, type=int)
        performance = analytics.get_kol_performance(kol_name=kol_name, days=days)
        return jsonify(performance)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/analytics/trade-statistics', methods=['GET'])
def get_trade_statistics():
    """获取交易统计"""
    try:
        analytics = get_analytics()
        days = request.args.get('days', 30, type=int)
        stats = analytics.get_trade_statistics(days=days)
        return jsonify(stats)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/analytics/profit-chart', methods=['GET'])
def get_profit_chart():
    """获取盈亏曲线"""
    try:
        analytics = get_analytics()
        days = request.args.get('days', 30, type=int)
        chart_data = analytics.get_profit_loss_chart(days=days)
        return jsonify({"data": chart_data})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/analytics/kol-ranking', methods=['GET'])
def get_kol_ranking():
    """获取KOL排名"""
    try:
        analytics = get_analytics()
        days = request.args.get('days', 30, type=int)
        ranking = analytics.get_kol_ranking(days=days)
        return jsonify({"ranking": ranking})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/risk/daily-stats', methods=['GET'])
def get_daily_risk_stats():
    """获取每日风控统计"""
    try:
        rm = get_risk_manager()
        date = request.args.get('date', None)
        stats = rm.get_daily_stats(date=date)
        return jsonify(stats)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/kol-stats', methods=['GET'])
def get_kol_statistics():
    """获取KOL统计"""
    kol_name = request.args.get('kol_name', None)
    try:
        stats = db.get_kol_stats(kol_name=kol_name)
        return jsonify({"stats": stats})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/status', methods=['GET'])
def get_status():
    """获取系统状态"""
    import subprocess
    status = {
        "ai_server": False,
        "execution_server": False,
        "ai_port": 5555,
        "execution_port": 6666
    }
    
    try:
        # 检查端口
        result = subprocess.run(['lsof', '-ti:5555'], capture_output=True, text=True)
        status["ai_server"] = result.returncode == 0
        
        result = subprocess.run(['lsof', '-ti:6666'], capture_output=True, text=True)
        status["execution_server"] = result.returncode == 0
    except:
        pass
    
    return jsonify(status)

@app.route('/api/start-ai', methods=['POST'])
def start_ai_server():
    """启动AI服务器"""
    import subprocess
    script_path = Path(__file__).parent / 'Discord_PY.py'
    try:
        subprocess.Popen(['python3', str(script_path)], 
                        stdout=subprocess.PIPE, 
                        stderr=subprocess.PIPE)
        return jsonify({"status": "success", "message": "AI服务器启动中..."})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/stop-ai', methods=['POST'])
def stop_ai_server():
    """停止AI服务器"""
    import subprocess
    try:
        result = subprocess.run(['lsof', '-ti:5555'], capture_output=True, text=True)
        if result.returncode == 0:
            pids = result.stdout.strip().split('\n')
            for pid in pids:
                subprocess.run(['kill', pid])
            return jsonify({"status": "success", "message": "AI服务器已停止"})
        else:
            return jsonify({"status": "error", "message": "未找到运行中的AI服务器"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/start-execution', methods=['POST'])
def start_execution_server():
    """启动执行服务器"""
    import subprocess
    script_path = Path(__file__).parent / 'execution_server.py'
    try:
        subprocess.Popen(['python3', str(script_path)], 
                        stdout=subprocess.PIPE, 
                        stderr=subprocess.PIPE)
        return jsonify({"status": "success", "message": "执行服务器启动中..."})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/stop-execution', methods=['POST'])
def stop_execution_server():
    """停止执行服务器"""
    import subprocess
    try:
        result = subprocess.run(['lsof', '-ti:6666'], capture_output=True, text=True)
        if result.returncode == 0:
            pids = result.stdout.strip().split('\n')
            for pid in pids:
                subprocess.run(['kill', pid])
            return jsonify({"status": "success", "message": "执行服务器已停止"})
        else:
            return jsonify({"status": "error", "message": "未找到运行中的执行服务器"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/logs/stream')
def stream_logs():
    """日志流（SSE）"""
    def generate():
        log_file = Path(__file__).parent / 'ai_decisions.txt'
        last_size = log_file.stat().st_size if log_file.exists() else 0
        
        while True:
            try:
                if log_file.exists():
                    current_size = log_file.stat().st_size
                    if current_size > last_size:
                        with open(log_file, 'r', encoding='utf-8') as f:
                            f.seek(last_size)
                            new_content = f.read()
                            if new_content:
                                yield f"data: {json.dumps({'content': new_content})}\n\n"
                            last_size = current_size
                time.sleep(1)
            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n"
                time.sleep(5)
    
    return Response(stream_with_context(generate()), 
                   mimetype='text/event-stream',
                   headers={'Cache-Control': 'no-cache',
                           'X-Accel-Buffering': 'no'})

@app.route('/api/test-webhook', methods=['POST'])
def test_webhook():
    """测试Webhook"""
    import requests
    data = request.json
    try:
        response = requests.post('http://127.0.0.1:5555/webhook', 
                               json=data, 
                               timeout=5)
        return jsonify({
            "status": "success" if response.status_code == 200 else "error",
            "response": response.text,
            "status_code": response.status_code
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == '__main__':
    # 确保模板和静态文件目录存在
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static', exist_ok=True)
    
    print("="*60)
    print("🌐 Web控制面板启动中...")
    print(f"📝 访问地址: http://127.0.0.1:8080")
    print("="*60)
    
    app.run(host='0.0.0.0', port=8080, debug=True, threaded=True)
