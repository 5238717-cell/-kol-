#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一配置管理系统
支持配置文件读写、热重载、配置验证
"""
import json
import os
from pathlib import Path
from typing import Dict, Any, Optional
import threading
from datetime import datetime

CONFIG_DIR = Path(__file__).parent / 'config'
CONFIG_DIR.mkdir(exist_ok=True)
CONFIG_FILE = CONFIG_DIR / 'settings.json'
CONFIG_LOCK = threading.Lock()

# 默认配置（完整版）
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
        "江华": "1. **高浮盈避险**: 如果图片显示的未实现盈亏(ROI)超过 +50%，**绝对禁止**识别为 ENTRY (开仓/加仓)。不管文字说什么'加仓/补车'，一律视为高位风险或单纯晒单，忽略之。\\n2. **时间序铁律**: 严格遵守 [先发图 -> 后补文字] 的习惯。",
        "neil": "1. **止盈敏感**: Neil 喜欢发高浮盈的晒单图(ROI > 50%)。\\n2. **关键口令**: 文字包含 'TP hit', 'TP reached', 'TP smashed' (动词表示已发生) 或 'Enjoy' (享受利润)。\\n3. **防误判**: 如果仅包含 'TP' 但没有 'hit/reached' 等完成时态动词(例如 'TP at ...')，**严禁**视为止盈，保持原有状态即可。\\n4. **动作定义**: 满足上述 1 或 2 时，识别为 **EXIT (PARTIAL)**。",
        "DEFAULT": "无特殊记录，按通用规则执行。"
    },
    "risk_config": {
        "max_total_position_pct": 0.20,  # 总仓位不超过20%
        "max_single_position_pct": 0.08,  # 单币种仓位不超过8%
        "max_daily_trades": 50,  # 每日最大交易次数
        "max_daily_loss_pct": 0.05,  # 每日最大亏损比例
        "enable_position_limit": True,
        "enable_trade_limit": True
    },
    "system_config": {
        "execution_server_url": "http://127.0.0.1:6666/execute",
        "log_level": "INFO",
        "log_file_max_size_mb": 100,
        "log_retention_days": 30
    }
}

class ConfigManager:
    """配置管理器"""
    
    def __init__(self, config_file: Path = CONFIG_FILE):
        self.config_file = config_file
        self._config = None
        self._load_config()
    
    def _load_config(self) -> Dict[str, Any]:
        """加载配置"""
        with CONFIG_LOCK:
            if self.config_file.exists():
                try:
                    with open(self.config_file, 'r', encoding='utf-8') as f:
                        config = json.load(f)
                    # 深度合并默认配置
                    merged_config = self._deep_merge(DEFAULT_CONFIG.copy(), config)
                    self._config = merged_config
                    return merged_config
                except Exception as e:
                    print(f"⚠️ 加载配置失败: {e}，使用默认配置")
                    self._config = DEFAULT_CONFIG.copy()
                    return self._config
            else:
                # 首次运行，创建默认配置
                self._config = DEFAULT_CONFIG.copy()
                self.save_config()
                return self._config
    
    def _deep_merge(self, base: Dict, update: Dict) -> Dict:
        """深度合并配置"""
        result = base.copy()
        for key, value in update.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result
    
    def get_config(self, key: Optional[str] = None) -> Any:
        """获取配置"""
        if self._config is None:
            self._load_config()
        
        if key is None:
            return self._config
        
        keys = key.split('.')
        value = self._config
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return None
        return value
    
    def set_config(self, key: str, value: Any) -> bool:
        """设置配置值"""
        if self._config is None:
            self._load_config()
        
        keys = key.split('.')
        config = self._config
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        config[keys[-1]] = value
        return self.save_config()
    
    def update_config(self, updates: Dict[str, Any]) -> bool:
        """批量更新配置"""
        if self._config is None:
            self._load_config()
        
        self._config = self._deep_merge(self._config, updates)
        return self.save_config()
    
    def save_config(self) -> bool:
        """保存配置到文件"""
        with CONFIG_LOCK:
            try:
                # 备份旧配置
                if self.config_file.exists():
                    backup_file = self.config_file.parent / f"settings.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                    import shutil
                    shutil.copy2(self.config_file, backup_file)
                
                with open(self.config_file, 'w', encoding='utf-8') as f:
                    json.dump(self._config, f, indent=2, ensure_ascii=False)
                return True
            except Exception as e:
                print(f"❌ 保存配置失败: {e}")
                return False
    
    def reload(self) -> Dict[str, Any]:
        """重新加载配置"""
        return self._load_config()
    
    def get_ai_config(self) -> Dict[str, Any]:
        """获取AI配置"""
        return self.get_config('ai_config') or {}
    
    def get_kol_config(self) -> Dict[str, Any]:
        """获取KOL配置"""
        return self.get_config('kol_config') or {}
    
    def get_trading_config(self) -> Dict[str, Any]:
        """获取交易配置"""
        return self.get_config('trading_config') or {}
    
    def get_exchange_config(self, exchange: str = None) -> Dict[str, Any]:
        """获取交易所配置"""
        exchange_config = self.get_config('exchange_config') or {}
        if exchange:
            return exchange_config.get(exchange, {})
        return exchange_config
    
    def get_risk_config(self) -> Dict[str, Any]:
        """获取风控配置"""
        return self.get_config('risk_config') or {}
    
    def get_kol_specs(self) -> Dict[str, str]:
        """获取KOL性格配置"""
        return self.get_config('kol_specs') or {}

# 全局配置管理器实例
_config_manager = None

def get_config_manager() -> ConfigManager:
    """获取全局配置管理器实例"""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager

# 便捷函数
def load_config(key: Optional[str] = None) -> Any:
    """便捷函数：加载配置"""
    return get_config_manager().get_config(key)

def save_config(updates: Dict[str, Any]) -> bool:
    """便捷函数：保存配置"""
    return get_config_manager().update_config(updates)

if __name__ == '__main__':
    # 测试配置管理器
    cm = ConfigManager()
    print("配置加载成功！")
    print(f"AI配置: {cm.get_ai_config()}")
    print(f"KOL配置: {cm.get_kol_config()}")
