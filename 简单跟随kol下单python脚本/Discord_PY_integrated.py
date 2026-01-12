# ai_brain.py - 整合版
# -*- coding: utf-8 -*-
"""
AI决策服务器 - 整合版
使用配置管理器和数据库存储
"""
import requests
import json
import threading
import re
import base64
import hashlib
import time
import datetime
import httpx 
from flask import Flask, request, jsonify
from openai import OpenAI
import os 

# ================= 导入新模块 =================
from config_manager import get_config_manager
from database import get_database

# ================= 初始化配置和数据库 =================
cm = get_config_manager()
db = get_database()

# ================= 从配置管理器加载配置 =================
def load_config():
    """从配置管理器加载配置"""
    ai_config = cm.get_ai_config()
    kol_config = cm.get_kol_config()
    trading_config = cm.get_trading_config()
    system_config = cm.get_config('system_config') or {}
    kol_specs = cm.get_kol_specs()
    
    return {
        'API_KEY': ai_config.get('api_key', ''),
        'BASE_URL': ai_config.get('base_url', 'https://geminiapi.top/v1'),
        'MODEL_NAME': ai_config.get('model_name', 'gemini-3-pro-preview'),
        'PROXY_URL': ai_config.get('proxy_url', 'http://127.0.0.1:7897'),
        'BUFFER_DELAY': ai_config.get('buffer_delay', 60),
        'DEDUPLICATE_WINDOW': ai_config.get('deduplicate_window', 3600),
        'LIST_PREMIUM': kol_config.get('premium', []),
        'LIST_ORDINARY': kol_config.get('ordinary', []),
        'LIST_MEDIOCRE': kol_config.get('mediocre', []),
        'LIST_BTC_WHITELIST': kol_config.get('btc_whitelist', []),
        'AUTHOR_MAPPING': kol_config.get('author_mapping', {}),
        'WEIGHT_PREMIUM': kol_config.get('weights', {}).get('premium', 1.5),
        'WEIGHT_ORDINARY': kol_config.get('weights', {}).get('ordinary', 1.0),
        'WEIGHT_MEDIOCRE': kol_config.get('weights', {}).get('mediocre', 0.5),
        'KOL_SPECS': kol_specs,
        'EXECUTION_SERVER_URL': system_config.get('execution_server_url', 'http://127.0.0.1:6666/execute')
    }

# 加载配置
config = load_config()

# ================= 配置变量 =================
API_KEY = config['API_KEY']
BASE_URL = config['BASE_URL']
MODEL_NAME = config['MODEL_NAME']
PROXY_URL = config['PROXY_URL']
BUFFER_DELAY = config['BUFFER_DELAY']
DEDUPLICATE_WINDOW = config['DEDUPLICATE_WINDOW']
EXECUTION_SERVER_URL = config['EXECUTION_SERVER_URL']

LIST_PREMIUM = config['LIST_PREMIUM']
LIST_ORDINARY = config['LIST_ORDINARY']
LIST_MEDIOCRE = config['LIST_MEDIOCRE']
LIST_BTC_WHITELIST = config['LIST_BTC_WHITELIST']
AUTHOR_MAPPING = config['AUTHOR_MAPPING']
KOL_SPECS = config['KOL_SPECS']

WEIGHT_PREMIUM = config['WEIGHT_PREMIUM']
WEIGHT_ORDINARY = config['WEIGHT_ORDINARY']
WEIGHT_MEDIOCRE = config['WEIGHT_MEDIOCRE']

# 日志文件（保留作为备份）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILENAME = os.path.join(BASE_DIR, "ai_decisions.txt")

PROXIES = {
    "http": PROXY_URL,
    "https": PROXY_URL
}

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Connection": "keep-alive"
}

http_client = httpx.Client(
    proxy=PROXY_URL, 
    timeout=120.0,
    headers=headers 
)

client = OpenAI(
    api_key=API_KEY, 
    base_url=BASE_URL,
    http_client=http_client
)

app = Flask(__name__)

BUFFER_STORAGE = {}
BUFFER_LOCK = threading.Lock()

# ================= 工具函数 =================

def log(msg):
    print(msg)

def save_decision_log(content):
    """保存日志（文件备份 + 数据库）"""
    try:
        time_tag = datetime.datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
        # 保留文件日志作为备份
        with open(LOG_FILENAME, "a", encoding="utf-8") as f:
            f.write(f"{time_tag}\n")
            f.write(content + "\n")
            f.write("=" * 60 + "\n") 
    except Exception as e:
        print(f"❌ 写入日志文件失败: {e}")

def get_sys_time():
    return datetime.datetime.now().strftime("[%H:%M:%S]")

def format_msg_time(iso_str):
    try:
        if not iso_str: return get_sys_time()
        dt = datetime.datetime.fromisoformat(iso_str.replace('Z', '+00:00'))
        return dt.strftime("[%H:%M:%S]")
    except:
        return get_sys_time()

def extract_json_from_text(text):
    try:
        text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()
        code_block = re.search(r"```json(.*?)```", text, re.DOTALL)
        if code_block:
            clean_json = code_block.group(1).strip()
            return json.loads(clean_json)
        return json.loads(text)
    except:
        match = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
        if match:
            try: return json.loads(match.group())
            except: pass
        return None

def download_image_as_base64(url):
    try:
        import urllib3
        urllib3.disable_warnings()
        resp = requests.get(url, proxies=PROXIES, headers=headers, timeout=15, verify=False)
        if resp.status_code == 200:
            b64_data = base64.b64encode(resp.content).decode('utf-8')
            mime = "image/png" if "png" in url else "image/jpeg"
            return f"data:{mime};base64,{b64_data}"
        return None
    except: 
        return None

def get_kol_weight(author):
    author_lower = author.lower()
    for name in LIST_PREMIUM:
        if name.lower() in author_lower: return WEIGHT_PREMIUM, "优质"
    for name in LIST_ORDINARY:
        if name.lower() in author_lower: return WEIGHT_ORDINARY, "普通"
    for name in LIST_MEDIOCRE:
        if name.lower() in author_lower: return WEIGHT_MEDIOCRE, "平庸"
    return 0, "路人"

def get_kol_personality(author):
    author_lower = author.lower()
    for name, spec in KOL_SPECS.items():
        if name.lower() in author_lower:
            return spec
    return KOL_SPECS.get("DEFAULT", "无特殊记录，按通用规则执行。")

def send_to_execution_server(payload):
    try:
        reason = payload.get("reason", "无")
        log_payload = payload.copy()
        if "reason" in log_payload: del log_payload["reason"]
        
        log(f"📡 发送指令: {json.dumps(log_payload, ensure_ascii=False)}")
        log(f"📝 Reason  : {reason}") 
        
        requests.post(EXECUTION_SERVER_URL, json=payload, proxies=None) 
    except Exception as e:
        log(f"❌ 连接执行端失败: {e}")

# ================= 核心处理函数 =================

def process_buffer(author, msg_list, accumulated_images):
    """处理缓冲的消息（整合数据库存储）"""
    weight, level_name = get_kol_weight(author)
    if weight == 0:
        log(f"⚪ [忽略] {author}")
        return

    print("-" * 60)
    log(f"🤖 [AI分析] {author} ({level_name}|权重:{weight}) | 文本:{len(msg_list)} | 图片:{len(accumulated_images)}")

    # 合并消息内容
    combined_text = ""
    timestamp = datetime.datetime.now().isoformat()
    for msg in msg_list:
        if msg['text']:
            combined_text += f"{msg['time']} {msg['text']}\n"
    if not combined_text: combined_text = "（仅图片）"
    
    # 保存消息到数据库
    message_id = db.save_message(author, combined_text, accumulated_images, timestamp)
    if not message_id:
        log("⚠️ 保存消息失败，继续处理...")
    
    # 检查重复（使用数据库）
    if db.is_message_duplicate(author, combined_text, accumulated_images, DEDUPLICATE_WINDOW):
        log(f"👻 [去重拦截] {author} - 已丢弃")
        return

    # 准备AI输入
    final_user_content = [{"type": "text", "text": combined_text}]
    
    if accumulated_images:
        log("🖼️ 正在本地转码图片...")
        for url in accumulated_images:
            b64_img = download_image_as_base64(url)
            if b64_img:
                final_user_content.append({"type": "image_url", "image_url": {"url": b64_img}})

    personality = get_kol_personality(author)
    btc_whitelist_str = ", ".join(LIST_BTC_WHITELIST)

    system_prompt = f"""
    你是一个全自动加密货币交易决策系统。目标是将 KOL 的消息转换为 JSON 指令。
    【当前KOL】: {author}
    
    【KOL 专属性格 (最高优先级)】
    {personality}
    
    【风控铁律 (绝对禁止违反)】
    1. **状态更新 = 减仓信号 (EXIT, PARTIAL)**: 
       - 消息含 "TP1 reached", "TP hit", "Target Hit", "First TP" 等表示**止盈达成**的通知。
       - 或者图片显示高额回报 (ROI > 50%)。
       - **严禁**识别为 ENTRY (开仓)。
       - **必须**识别为 **EXIT (平仓)**，且 `exit_type` 设为 **"PARTIAL"** (减仓)。

    2. **盈亏比(R:R) 逻辑矫正 (防止方向误判)**:
       - 识别出价格后，必须在心里计算盈亏比: `盈利空间 / 亏损空间`。
       - **如果算出的盈亏比 < 0.8 (即亏大赚小)**：
         - KOL 绝不会发这种亏本买卖的单子。这说明你**方向搞反了**。
         - **强制动作**: 立即尝试反转方向（Long变Short，Short变Long），并互换 TP/SL 的逻辑位置。
         - 如果反转后的盈亏比 > 1.0，**必须**输出反转后的方向。

    【通用规则】
    1. **多币种分离**: 文本与图片币种不一致时，分别处理。
    2. **时间序判断**: 根据 [HH:MM:SS] 判断图文关系。
    3. **识别方向**: ENTRY(开仓/持有/移动止损), EXIT(平仓)。
    4. **BTC 专属限制**: 
       - 涉及 BTC (Bitcoin) 的交易指令，**仅接受**以下 KOL: {btc_whitelist_str}。
       - 如果当前 KOL 不在此名单中，却喊单 BTC，请直接认定为"无效信号"。
    
    【输出模板 - 有效信号】
    [
      {{
        "symbol": "ETH", "action": "ENTRY", "side": "LONG",
        "price": 0, "tp": 0, "sl": 0, "exit_type": "FULL",
        "ai_weight": 1.0, "reason": "理由"
      }}
    ]

    【输出模板 - 无效/闲聊/被过滤】
    请务必返回包含 `reason` 的 JSON，让我知道你的思考过程：
    {{ "is_signal": false, "reason": "检测到标的是BTC，但作者{author}不在白名单中，故忽略" }}
    或者
    {{ "is_signal": false, "reason": "这是一条纯闲聊消息，没有提及任何交易标的" }}
    """

    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": final_user_content}],
                temperature=0.01,
                timeout=120.0 
            )
            ai_text = response.choices[0].message.content
            data = extract_json_from_text(ai_text)

            if data is not None:
                if isinstance(data, list) and len(data) == 0:
                    msg = f"⚪ [无信号] AI判定为闲聊或无指令\n(原始返回: {ai_text})"
                    log(msg)
                    save_decision_log(msg)
                    return

                results = data if isinstance(data, list) else [data]
                for item in results:
                    if item.get("is_signal") is False:
                        msg = f"⚪ [AI思考] {item.get('reason')}"
                        log(msg)
                        save_decision_log(msg)
                        continue
                    
                    item['kol_name'] = author
                    item['kol_weight'] = weight
                    
                    # 保存决策到数据库
                    decision_id = db.save_decision(message_id or "", author, item, ai_text)
                    
                    log_payload = item.copy()
                    reason_txt = log_payload.pop("reason", "无")
                    log_content = f"📡 发送指令: {json.dumps(log_payload, ensure_ascii=False)}\n📝 Reason  : {reason_txt}"
                    save_decision_log(log_content)
                    
                    send_to_execution_server(item)
                return 
            else:
                msg = f"⚠️ AI解析失败: {ai_text}"
                log(msg)
                save_decision_log(msg)
                return

        except Exception as e:
            if attempt < max_retries - 1:
                log(f"⚠️ 请求超时/失败 ({e})，正在重试 ({attempt+1}/{max_retries})...")
                time.sleep(2) 
            else:
                msg = f"❌ AI请求彻底失败: {e}"
                log(msg)
                save_decision_log(msg)

def add_to_buffer(author, content, images, timestamp_str):
    """添加消息到缓冲（整合数据库去重）"""
    real_author = AUTHOR_MAPPING.get(author, author)
    
    weight, _ = get_kol_weight(real_author)
    if weight == 0: 
        log(f"⚪ [非白名单] {real_author} ({author}) - 已忽略")
        return

    # 使用数据库检查重复
    if db.is_message_duplicate(real_author, content, images, DEDUPLICATE_WINDOW):
        log(f"👻 [去重拦截] {real_author} - 已丢弃")
        return

    with BUFFER_LOCK:
        if real_author not in BUFFER_STORAGE:
            BUFFER_STORAGE[real_author] = {"msgs": [], "images": [], "timer": None}
        
        if BUFFER_STORAGE[real_author]["timer"]:
            BUFFER_STORAGE[real_author]["timer"].cancel()
        
        fmt_time = format_msg_time(timestamp_str)
        BUFFER_STORAGE[real_author]["msgs"].append({'text': content, 'time': fmt_time})
        if images: BUFFER_STORAGE[real_author]["images"].extend(images)
            
        print(f"⏳ [缓冲] {real_author} | 等待 {BUFFER_DELAY}s...")

        def flush():
            with BUFFER_LOCK:
                if real_author not in BUFFER_STORAGE: return
                data = BUFFER_STORAGE.pop(real_author)
            process_buffer(real_author, data["msgs"], data["images"])

        t = threading.Timer(BUFFER_DELAY, flush)
        t.start()
        BUFFER_STORAGE[real_author]["timer"] = t

@app.route('/webhook', methods=['POST'])
def receive_message():
    print("\n" + "=" * 60)
    print(f"{get_sys_time()} 📩 收到消息...")
    try:
        data = request.json
        ts = data.get('timestamp', '')
        add_to_buffer(data.get('author'), data.get('content'), data.get('images', []), ts)
        return jsonify({"status": "received"}), 200
    except Exception as e:
        return jsonify({"status": "error"}), 500

if __name__ == '__main__':
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    print("="*40)
    print(f"🤖 AI 决策 v42 (整合版-配置管理+数据库) 已启动 | 端口: 5555")
    
    save_decision_log(f"=== 系统启动 (整合版) | 日志路径: {LOG_FILENAME} ===")
    print(f"📝 日志文件位置: {LOG_FILENAME}")
    print(f"💾 数据库位置: {db.db_file}")

    print(f"🏆 优质({WEIGHT_PREMIUM}): {LIST_PREMIUM}")
    print(f"😐 普通({WEIGHT_ORDINARY}): {LIST_ORDINARY}")
    print(f"🥱 平庸({WEIGHT_MEDIOCRE}): {LIST_MEDIOCRE}")
    print(f"🛡️  BTC白名单: {LIST_BTC_WHITELIST}")
    print("="*40)
    app.run(port=5555, debug=False)
