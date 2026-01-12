#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置加载模块 - 统一管理配置
"""
import json
import os
from pathlib import Path

CONFIG_DIR = Path(__file__).parent / 'config'
CONFIG_DIR.mkdir(exist_ok=True)
CONFIG_FILE = CONFIG_DIR / 'settings.json'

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
    """加载配置"""
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                # 深度合并默认配置
                merged_config = merge_config(DEFAULT_CONFIG.copy(), config)
                return merged_config
        except Exception as e:
            print(f"⚠️ 加载配置失败: {e}，使用默认配置")
    return DEFAULT_CONFIG.copy()

def merge_config(default, user):
    """深度合并配置"""
    result = default.copy()
    for key, value in user.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_config(result[key], value)
        else:
            result[key] = value
    return result

def save_config(config):
    """保存配置"""
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"❌ 保存配置失败: {e}")
        return False

def get_ai_config():
    """获取AI配置"""
    return load_config()['ai_config']

def get_exchange_config():
    """获取交易所配置"""
    return load_config()['exchange_config']

def get_kol_config():
    """获取KOL配置"""
    return load_config()['kol_config']

def get_trading_config():
    """获取交易配置"""
    return load_config()['trading_config']

def get_kol_specs():
    """获取KOL个性配置"""
    return load_config().get('kol_specs', {})
