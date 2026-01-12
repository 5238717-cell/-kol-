# ai_brain.py
# -*- coding: utf-8 -*-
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

# ================= 1. 配置区域 =================

# ✅ 你的最新 Key
API_KEY = "sk-#############"

# ✅ 你的最新地址
BASE_URL = "https://geminiapi.top/v1"

# 🔥 模型: Pro
MODEL_NAME = "gemini-3-pro-preview"

EXECUTION_SERVER_URL = "http://127.0.0.1:6666/execute"
# 🔥 缓冲时间: 60秒
BUFFER_DELAY = 60  
DEDUPLICATE_WINDOW = 3600 

# 🔥 [修改] 自动定位到当前脚本所在的文件夹
# 无论你在哪运行，日志都会生成在 .py 文件旁边
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILENAME = os.path.join(BASE_DIR, "ai_decisions.txt")

# 如果你想强制指定 G:\PY，可以解把下面这行前面的 # 去掉，注释掉上面两行
# LOG_FILENAME = r"G:\PY\ai_decisions.txt"

# 你的 VPN 端口
PROXY_URL = "http://127.0.0.1:7897"

PROXIES = {
    "http": PROXY_URL,
    "https": PROXY_URL
}

# ================= 2. KOL 名单与权重 =================

WEIGHT_PREMIUM = 1.5 
WEIGHT_ORDINARY = 1.0 
WEIGHT_MEDIOCRE = 0.5

# ✅ 优质
LIST_PREMIUM = ["neil", "sherlock"]
# ✅ 普通
LIST_ORDINARY = ["unknown-trader", "soul","D3LTA", "SaltWayer", "Prestige","Ken","Scient Alerts"]
# ✅ 平庸
LIST_MEDIOCRE = ["sveezy", "robw00ds", "Trader Gauls", "江华","cryptoeliz","john","Lala  | The Lab","moritzpike"
                 #,"魅影"
                 ]

# 🔥 BTC 专属白名单
LIST_BTC_WHITELIST = ["Ken","soul","sherlock","neil"]

# 昵称映射表
AUTHOR_MAPPING = {
    "@biubiuzz": "魅影",
    "cryptogodjohn": "john",
}

# KOL 性格档案
KOL_SPECS = {
    "江华": """
    1. **高浮盈避险**: 如果图片显示的未实现盈亏(ROI)超过 +50%，**绝对禁止**识别为 ENTRY (开仓/加仓)。不管文字说什么“加仓/补车”，一律视为高位风险或单纯晒单，忽略之。
    2. **时间序铁律**: 严格遵守 [先发图 -> 后补文字] 的习惯。
    """,
    "neil": """
    1. **止盈敏感**: Neil 喜欢发高浮盈的晒单图(ROI > 50%)。
    2. **关键口令**: 文字包含 "TP hit", "TP reached", "TP smashed" (动词表示已发生) 或 "Enjoy" (享受利润)。
    3. **防误判**: 如果仅包含 "TP" 但没有 "hit/reached" 等完成时态动词(例如 "TP at ...")，**严禁**视为止盈，保持原有状态即可。
    4. **动作定义**: 满足上述 1 或 2 时，识别为 **EXIT (PARTIAL)**。
    """,
    "DEFAULT": "无特殊记录，按通用规则执行。"
}

# ======================================================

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

class DuplicateFilter:
    def __init__(self, expiry_seconds=3600):
        self.cache = {}
        self.expiry = expiry_seconds
        self.lock = threading.Lock()

    def is_duplicate(self, author, content, images):
        raw_data = f"{author}|{content}|{str(images)}"
        msg_hash = hashlib.md5(raw_data.encode('utf-8')).hexdigest()
        now = time.time()

        with self.lock:
            keys_to_remove = [k for k, v in self.cache.items() if now - v > self.expiry]
            for k in keys_to_remove: del self.cache[k]

            if msg_hash in self.cache: return True, msg_hash
            self.cache[msg_hash] = now
            return False, msg_hash

msg_filter = DuplicateFilter(DEDUPLICATE_WINDOW)

# ======================================================

def log(msg):
    print(msg)

def save_decision_log(content):
    # 极简写入模式，路径由 BASE_DIR 自动决定
    try:
        time_tag = datetime.datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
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

# 🔥 [修改] 升级版解析函数，专门处理 Pro 模型的 <think> 标签
def extract_json_from_text(text):
    try:
        # 1. 切除 <think>...</think> 思考过程
        text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()

        # 2. 优先尝试提取 Markdown 代码块
        code_block = re.search(r"```json(.*?)```", text, re.DOTALL)
        if code_block:
            clean_json = code_block.group(1).strip()
            return json.loads(clean_json)

        # 3. 尝试直接解析
        return json.loads(text)

    except:
        # 4. 暴力兜底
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
    except: return None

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
    return KOL_SPECS["DEFAULT"]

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

def process_buffer(author, msg_list, accumulated_images):
    weight, level_name = get_kol_weight(author)
    if weight == 0:
        log(f"⚪ [忽略] {author}")
        return

    print("-" * 60)
    log(f"🤖 [AI分析] {author} ({level_name}|权重:{weight}) | 文本:{len(msg_list)} | 图片:{len(accumulated_images)}")

    final_user_content = []
    combined_text = ""
    for msg in msg_list:
        if msg['text']:
            combined_text += f"{msg['time']} {msg['text']}\n"
    if not combined_text: combined_text = "（仅图片）"
    
    final_user_content.append({"type": "text", "text": combined_text})
    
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
       - 如果当前 KOL 不在此名单中，却喊单 BTC，请直接认定为“无效信号”。
    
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
            # 🔥 调用升级后的解析函数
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
    real_author = AUTHOR_MAPPING.get(author, author)
    
    weight, _ = get_kol_weight(real_author)
    if weight == 0: 
        log(f"⚪ [非白名单] {real_author} ({author}) - 已忽略")
        return

    is_dup, msg_hash = msg_filter.is_duplicate(real_author, content, images)
    if is_dup:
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
    print(f"🤖 AI 决策 v41 (路径锁定+Pro修复版) 已启动 | 端口: 5555")
    
    # 立即测试写入
    save_decision_log(f"=== 系统启动 (Pro模型) | 日志路径: {LOG_FILENAME} ===")
    print(f"📝 日志文件位置: {LOG_FILENAME}")

    print(f"🏆 优质(1.5): {LIST_PREMIUM}")
    print(f"😐 普通(1.0): {LIST_ORDINARY}")
    print(f"🥱 平庸(0.5): {LIST_MEDIOCRE}")
    print(f"🛡️  BTC白名单: {LIST_BTC_WHITELIST}")
    print("="*40)
    app.run(port=5555, debug=False)