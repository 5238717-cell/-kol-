# execution_server_v96_smart_logic.py
# -*- coding: utf-8 -*-
import ccxt
from flask import Flask, request, jsonify
import time
import json
import datetime
import math
import os

# ================= 1. 配置区域 =================
PORT = 6666
PROXY = "http://127.0.0.1:7897" 
LOG_FILE = "trade_history.txt" 

# --- 交易所账户配置 ---
OKX_CONFIG = {
    'apiKey': '#########',
    'secret': '#########',
    'password': '###########',
    'enableRateLimit': True,
    'options': {'defaultType': 'swap'}
}

BITGET_CONFIG = {
    'apiKey': 'bg_###########',
    'secret': '##############',
    'password': '###############',
    'enableRateLimit': True,
    'options': {'defaultType': 'swap'}
}

# --- 资金管理 ---
BASE_POSITION_PCT = 0.04   # 每次使用 4% 余额

# --- 杠杆上限配置 ---
MAINSTREAM_COINS = ['BTC', 'ETH']
MAX_LEV_MAINSTREAM = 50    # 主流币上限 50x
MAX_LEV_ALTCOIN = 10       # 山寨币上限 10x

# --- 核心策略参数 ---
CHASE_THRESHOLD = 0.01     # 追单阈值 (1%)
EXEC_BUFFER = 0.001        # 激进吃单溢价 (0.1%)

# --- 止损风控 ---
MAX_SL_PCT = 0.10      
DEFAULT_SL_PCT = 0.07  

app = Flask(__name__)
exchanges = {}

# ================= 2. 工具函数 =================
def get_time():
    return datetime.datetime.now().strftime("[%H:%M:%S]")

def write_log(text):
    print(text)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception as e:
        print(f"❌ 写入日志文件失败: {e}")

def log(msg):
    write_log(f"{get_time()} {msg}")

def log_separator():
    write_log("=" * 60)

def log_trade_header(kol_name, symbol, side, action_type, ex_name, exit_type=None):
    log_separator()
    emoji = "🚀" if "ENTRY" in action_type else "📉"
    
    if action_type == "ENTRY":
        action_cn = "开仓"
    else:
        if exit_type in ['PARTIAL', 'HALF']:
            action_cn = "平仓(减半)"
        else:
            action_cn = "平仓(全平)"

    side_cn = "做多" if side == "LONG" else "做空"
    msg = f"{get_time()} {emoji} [KOL: {kol_name}] 指令: {action_cn} 币名:{symbol} | {side_cn} | 🏦 交易所: {ex_name.upper()}"
    write_log(msg)

def log_financial_details(margin, notional, ratio, leverage):
    pct_margin = int(ratio * 100)
    pct_notional = int(ratio * leverage * 100)
    write_log(f"{get_time()} 💵 投入保证金: {round(margin, 2)} USDT ({pct_margin}% 余额)")
    write_log(f"{get_time()} 📦 放大后货值: {round(notional, 2)} USDT ({pct_notional}% 余额) (当前杠杆: {leverage}x)")

def log_order_intent(side, is_immediate, price, tp, sl, tp_pnl=0.0, sl_pnl=0.0, r_ratio=0.0):
    action_str = "⚡ 激进吃单" if is_immediate else "⏳ 挂单等待"
    side_str = "买入" if side == "LONG" else "卖出"
    price_str = f"{price}" 
    
    tp_str = str(tp) if tp > 0 else "无"
    if tp > 0 and tp_pnl > 0:
        tp_str += f"(+{int(tp_pnl)}U)"
        
    sl_str = str(sl) if sl > 0 else "无 (风险!)"
    if sl > 0 and sl_pnl != 0:
        sl_str += f"({int(sl_pnl)}U)"

    log_line = f"{get_time()} 🗓️  {action_str}{side_str} | 价格:{price_str} 止盈:{tp_str} 止损:{sl_str}"
    
    if r_ratio > 0:
        r_val = round(r_ratio, 1)
        r_str = f"{int(r_val)}" if r_val.is_integer() else f"{r_val}"
        log_line += f" | ⚖️ 盈亏比: {r_str} R"
        
    write_log(log_line)

def init_exchanges():
    write_log(f"{get_time()} 🔌 正在连接交易所...")
    try:
        okx = ccxt.okx(OKX_CONFIG)
        if PROXY: okx.proxies = {'http': PROXY, 'https': PROXY}
        okx.load_markets()
        exchanges['okx'] = okx
        write_log(f"{get_time()} ✅ OKX 连接成功! (加载 {len(okx.markets)} 对)")
    except Exception as e:
        write_log(f"{get_time()} ❌ OKX 连接失败: {e}")

    try:
        bitget = ccxt.bitget(BITGET_CONFIG)
        if PROXY: bitget.proxies = {'http': PROXY, 'https': PROXY}
        bitget.load_markets()
        exchanges['bitget'] = bitget
        write_log(f"{get_time()} ✅ Bitget 连接成功! (加载 {len(bitget.markets)} 对)")
    except Exception as e:
        write_log(f"{get_time()} ❌ Bitget 连接失败: {e}")

def get_target_exchange(symbol):
    possible_symbols = [
        f"{symbol}/USDT:USDT",
        f"1000{symbol}/USDT:USDT",
        f"k{symbol}/USDT:USDT"
    ]
    if 'okx' in exchanges:
        for s in possible_symbols:
            if s in exchanges['okx'].markets:
                if s != possible_symbols[0]: log(f"🔍 模糊匹配: {symbol} -> {s} (OKX)")
                return exchanges['okx'], s, 'okx'
    if 'bitget' in exchanges:
        for s in possible_symbols:
            if s in exchanges['bitget'].markets:
                if s != possible_symbols[0]: log(f"🔍 模糊匹配: {symbol} -> {s} (Bitget)")
                return exchanges['bitget'], s, 'bitget'
    return None, None, None

# 🔥 恢复了撤单功能，供逻辑调用
def cancel_pending_orders(exchange, symbol):
    try:
        orders = exchange.fetch_open_orders(symbol)
        if orders:
            ids = [o['id'] for o in orders]
            log(f"🧹 撤销 {len(ids)} 个旧挂单...")
            for oid in ids:
                try: exchange.cancel_order(oid, symbol)
                except: pass
    except Exception as e: log(f"⚠️ 撤单失败: {e}")

def get_position_details(exchange, symbol):
    try:
        positions = exchange.fetch_positions([symbol])
        for pos in positions:
            if pos['symbol'] == symbol and float(pos['contracts']) != 0:
                return float(pos['contracts']), pos['side'], float(pos['entryPrice'] or 0)
        return 0.0, None, 0.0
    except: return 0.0, None, 0.0

def get_market_precision_price(exchange, symbol, raw_price):
    if raw_price <= 0: return 0.0
    try:
        clean_price_str = exchange.price_to_precision(symbol, raw_price)
        return float(clean_price_str)
    except:
        return raw_price

def get_market_precision_amount(exchange, symbol, raw_amount):
    try: return exchange.amount_to_precision(symbol, raw_amount)
    except: return str(int(raw_amount))

def calculate_dynamic_leverage(symbol_raw, entry_price, sl_price):
    max_cap = MAX_LEV_MAINSTREAM if symbol_raw in MAINSTREAM_COINS else MAX_LEV_ALTCOIN
    
    if sl_price <= 0:
        log(f"⚠️ 未提供止损价，使用该币种最大上限: {max_cap}x")
        return max_cap
    
    loss_dist_pct = abs(entry_price - sl_price) / entry_price
    
    if loss_dist_pct == 0: 
        return max_cap
        
    raw_leverage = 1 / loss_dist_pct
    final_leverage = min(raw_leverage, max_cap)
    final_leverage = int(final_leverage)
    final_leverage = max(final_leverage, 1)
    
    log(f"🧮 动态杠杆计算: 止损幅 {loss_dist_pct*100:.2f}% | 安全杠杆 {raw_leverage:.2f}x | 最终执行 {final_leverage}x")
    return final_leverage

# ================= 4. 核心执行入口 (v96 智能逻辑版) =================
@app.route('/execute', methods=['POST'])
def execute_trade():
    try:
        data = request.json
        symbol_raw = data.get('symbol', '').upper().replace('USDT', '')
        action = data.get('action') 
        side_raw = data.get('side', '').upper() 
        kol_name = data.get('kol_name', 'Unknown')
        kol_weight = float(data.get('kol_weight', 1.0))
        ai_weight = float(data.get('ai_weight', 1.0))
        input_price = float(data.get('price', 0)) 
        tp_price = float(data.get('tp', 0))
        sl_price = float(data.get('sl', 0))
        exit_type = data.get('exit_type', 'FULL')

        exchange, symbol_ccxt, ex_name = get_target_exchange(symbol_raw)
        if not exchange: return jsonify({"status": "error", "msg": "找不到交易所连接"}), 404
        
        current_qty, current_side, _ = get_position_details(exchange, symbol_ccxt)
        
        # ------------------------------------------------------------------
        # 🟢 开仓逻辑 (ENTRY) 
        # ------------------------------------------------------------------
        if action == "ENTRY":
            log_trade_header(kol_name, symbol_raw, side_raw, "ENTRY", ex_name)
            target_side_ccxt = 'long' if side_raw == 'LONG' else 'short'
            
            # 🔥 风控A：有持仓 -> 拦截且不撤单
            if current_qty != 0:
                log(f"⛔ [风控拦截] 检测到 {symbol_raw} 已有持仓，保持现状(不撤单)，跳过本次开仓。")
                return jsonify({"status": "ignored", "msg": "Has Existing Position"}), 200

            # ✅ 无持仓 -> 先撤单(清扫战场) -> 再开仓
            cancel_pending_orders(exchange, symbol_ccxt)

            # 2. 获取行情
            ticker = exchange.fetch_ticker(symbol_ccxt)
            current_price = ticker['last']
            
            # 3. 价格判定
            should_enter_immediately = False
            place_pending_order = False 
            signal_price = input_price
            
            if side_raw == 'LONG': aggressive_price_raw = current_price * (1 + EXEC_BUFFER)
            else: aggressive_price_raw = current_price * (1 - EXEC_BUFFER)
            aggressive_price = get_market_precision_price(exchange, symbol_ccxt, aggressive_price_raw)

            if signal_price <= 0:
                log("⚡ 信号未指定价格，启用市价逻辑进场")
                should_enter_immediately = True
                calc_base_price = current_price
            else:
                calc_base_price = signal_price
                diff = 0.0
                is_better = False
                
                if side_raw == 'LONG': 
                    if current_price <= signal_price: is_better = True 
                    else: diff = (current_price - signal_price) / signal_price
                else: 
                    if current_price >= signal_price: is_better = True 
                    else: diff = (signal_price - current_price) / signal_price
                
                if is_better:
                    log(f"✅ 价格优势 (当前 {current_price} 优于 {signal_price})，直接进场！")
                    should_enter_immediately = True
                elif diff <= CHASE_THRESHOLD:
                    log(f"⚠️ 价格劣势 {diff*100:.2f}% (在 {CHASE_THRESHOLD*100}% 允许范围内)，激进追单！")
                    should_enter_immediately = True
                else:
                    log(f"⏳ 价格劣势 {diff*100:.2f}% 过大 (> {CHASE_THRESHOLD*100}%)，不追高，改为挂单等待回调。")
                    place_pending_order = True

            if not should_enter_immediately and not place_pending_order:
                return jsonify({"status": "skipped", "msg": "逻辑异常"}), 200

            # 4. 🔥 动态杠杆计算
            final_leverage = calculate_dynamic_leverage(symbol_raw, calc_base_price, sl_price)
            
            try:
                if ex_name == 'okx': exchange.set_leverage(final_leverage, symbol_ccxt, params={'mgnMode': 'cross'})
                elif ex_name == 'bitget': exchange.set_leverage(final_leverage, symbol_ccxt)
                log(f"🔧 杠杆已设置为: {final_leverage}x")
            except Exception as e:
                log(f"⚠️ 设置杠杆失败 (可能是已设置或API限制): {e}")

            # 5. 计算资金
            balance = exchange.fetch_balance()
            usdt = float(balance['USDT']['free'])
            final_ratio = BASE_POSITION_PCT * kol_weight * ai_weight
            margin = usdt * final_ratio
            notional = margin * final_leverage
            
            log_financial_details(margin, notional, final_ratio, final_leverage)

            # 6. 计算数量 
            market_info = exchange.market(symbol_ccxt)
            contract_size = float(market_info.get('contractSize', 1.0))
            order_exec_price = aggressive_price if should_enter_immediately else signal_price
            order_exec_price = get_market_precision_price(exchange, symbol_ccxt, order_exec_price)
            
            amount_calc_price = order_exec_price if order_exec_price > 0 else current_price
            amount_raw = (notional / amount_calc_price) / contract_size if ex_name=='okx' else notional / amount_calc_price
            final_amount = get_market_precision_amount(exchange, symbol_ccxt, amount_raw)
            
            if float(final_amount) == 0:
                log("⛔ 数量不足，忽略")
                return jsonify({"status": "error", "msg": "下单数量太小"})

            # 7. 止损计算 & 精度清洗
            if sl_price <= 0:
                if side_raw == 'LONG': sl_price = calc_base_price * (1 - DEFAULT_SL_PCT)
                else: sl_price = calc_base_price * (1 + DEFAULT_SL_PCT)
            
            sl_price = get_market_precision_price(exchange, symbol_ccxt, sl_price)
            tp_price = get_market_precision_price(exchange, symbol_ccxt, tp_price)

            # 8. 构建参数
            params = {}
            if ex_name == 'okx': 
                params['tdMode'] = 'cross'
                attach_algo = []
                algo_item = {}
                has_algo = False
                if tp_price > 0:
                    algo_item['tpTriggerPx'] = str(tp_price)
                    algo_item['tpOrdPx'] = '-1' 
                    has_algo = True
                if sl_price > 0:
                    algo_item['slTriggerPx'] = str(sl_price)
                    algo_item['slOrdPx'] = '-1' 
                    has_algo = True
                if has_algo:
                    attach_algo.append(algo_item)
                    params['attachAlgoOrds'] = attach_algo

            elif ex_name == 'bitget':
                params['marginMode'] = 'isolated' 
                if tp_price > 0: params['presetStopSurplusPrice'] = str(tp_price)
                if sl_price > 0: params['presetStopLossPrice'] = str(sl_price)

            # 9. 发送订单
            order_side = 'buy' if side_raw == 'LONG' else 'sell'
            
            est_pnl_tp = 0.0
            est_pnl_sl = 0.0
            amount_val = float(final_amount)
            r_ratio = 0.0
            
            if tp_price > 0:
                diff_tp = abs(tp_price - order_exec_price)
                est_pnl_tp = diff_tp * amount_val * contract_size
            
            if sl_price > 0:
                diff_sl = abs(order_exec_price - sl_price)
                est_pnl_sl = -1 * diff_sl * amount_val * contract_size
            
            if tp_price > 0 and sl_price > 0:
                risk = abs(order_exec_price - sl_price)
                reward = abs(tp_price - order_exec_price)
                if risk > 0:
                    r_ratio = reward / risk

            log_order_intent(side_raw, should_enter_immediately, order_exec_price, tp_price, sl_price, est_pnl_tp, est_pnl_sl, r_ratio)
            
            try:
                order = exchange.create_order(symbol_ccxt, 'limit', order_side, float(final_amount), price=order_exec_price, params=params)
                log(f"✅ 下单成功: {order['id']}")
                return jsonify({"status": "ok", "id": order['id']})
            except Exception as e:
                log(f"❌ 下单失败: {e}")
                return jsonify({"error": str(e)}), 500

        # ------------------------------------------------------------------
        # 🔴 平仓逻辑 (EXIT)
        # ------------------------------------------------------------------
        elif action == "EXIT":
            log_trade_header(kol_name, symbol_raw, side_raw, "EXIT", ex_name, exit_type)
            
            # 🔥 撤单逻辑分支
            if exit_type not in ['PARTIAL', 'HALF']:
                # 情况A: 全平 -> 强制撤销所有挂单 (无论当前有没有仓位)
                cancel_pending_orders(exchange, symbol_ccxt)
            else:
                # 情况B: 减半/部分 -> 不撤单 (保留挂单)
                pass

            if current_qty == 0: 
                log(f"⏹️ 无持仓")
                return jsonify({"status": "ok", "msg": "当前无持仓"})
            
            if exit_type in ['PARTIAL', 'HALF']:
                close_qty = current_qty * 0.5
                log_type = "减半"
            else:
                close_qty = current_qty
                log_type = "清仓"

            final_close_amount = get_market_precision_amount(exchange, symbol_ccxt, close_qty)
            close_side = 'sell' if current_side == 'long' else 'buy'
            params = {'reduceOnly': True}
            if ex_name == 'okx': params['tdMode'] = 'cross'

            log(f"📉 执行: {log_type} | 数量: {final_close_amount}")
            
            try:
                order = exchange.create_order(symbol_ccxt, 'market', close_side, float(final_close_amount), params=params)
                log(f"✅ 平仓成功: {order['id']}")
                return jsonify({"status": "ok", "id": order['id']})
            except Exception as e:
                log(f"❌ 平仓失败: {e}")
                return jsonify({"error": str(e)}), 500

    except Exception as e:
        log(f"❌ 交易异常: {e}")
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    write_log(f"{get_time()} 🚀 智能交易 v96 (撤单逻辑精细化) | 端口: {PORT}")
    init_exchanges()
    app.run(host='0.0.0.0', port=PORT, debug=False)