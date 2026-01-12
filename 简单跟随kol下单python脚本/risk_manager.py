#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
风控管理模块
增强的风控系统：仓位管理、交易限制、风险检查
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from config_manager import get_config_manager
from database import get_database
import threading

cm = get_config_manager()
db = get_database()

class RiskManager:
    """风控管理器"""
    
    def __init__(self):
        self.lock = threading.Lock()
        self.daily_trades = {}  # {date: count}
        self.daily_loss = {}    # {date: loss_amount}
        self._load_daily_stats()
    
    def _load_daily_stats(self):
        """加载每日统计数据"""
        today = datetime.now().date().isoformat()
        try:
            # 从数据库获取今日交易数
            trades = db.get_trades(status=None, limit=1000)
            today_trades = [t for t in trades if t.get('opened_at', '').startswith(today)]
            self.daily_trades[today] = len(today_trades)
            
            # 计算今日盈亏
            today_loss = sum(float(t.get('profit_loss', 0)) for t in today_trades if t.get('profit_loss'))
            self.daily_loss[today] = today_loss
        except:
            self.daily_trades[today] = 0
            self.daily_loss[today] = 0.0
    
    def check_risk(self, trade_data: Dict[str, Any], balance: float) -> tuple[bool, str]:
        """
        检查交易风险
        返回: (是否允许, 拒绝原因)
        """
        risk_config = cm.get_risk_config()
        
        # 1. 检查总仓位限制
        if risk_config.get('enable_position_limit', True):
            total_position_pct = risk_config.get('max_total_position_pct', 0.20)
            # 这里需要从数据库或交易所获取当前总仓位
            # 简化实现：检查是否有其他持仓
            current_positions = self._get_current_positions()
            if len(current_positions) > 0:
                total_position_value = sum(p.get('notional', 0) for p in current_positions)
                total_position_pct_actual = total_position_value / balance if balance > 0 else 0
                if total_position_pct_actual >= total_position_pct:
                    return False, f"总仓位已达上限 ({total_position_pct_actual*100:.2f}% >= {total_position_pct*100}%)"
        
        # 2. 检查单币种仓位限制
        symbol = trade_data.get('symbol', '')
        single_position_pct = risk_config.get('max_single_position_pct', 0.08)
        symbol_positions = [p for p in self._get_current_positions() if p.get('symbol') == symbol]
        if symbol_positions:
            symbol_position_value = sum(p.get('notional', 0) for p in symbol_positions)
            symbol_position_pct_actual = symbol_position_value / balance if balance > 0 else 0
            if symbol_position_pct_actual >= single_position_pct:
                return False, f"单币种仓位已达上限 ({symbol_position_pct_actual*100:.2f}% >= {single_position_pct*100}%)"
        
        # 3. 检查每日交易次数限制
        if risk_config.get('enable_trade_limit', True):
            max_daily_trades = risk_config.get('max_daily_trades', 50)
            today = datetime.now().date().isoformat()
            today_count = self.daily_trades.get(today, 0)
            if today_count >= max_daily_trades:
                return False, f"今日交易次数已达上限 ({today_count} >= {max_daily_trades})"
        
        # 4. 检查每日亏损限制
        max_daily_loss_pct = risk_config.get('max_daily_loss_pct', 0.05)
        today = datetime.now().date().isoformat()
        today_loss = self.daily_loss.get(today, 0.0)
        max_loss_amount = balance * max_daily_loss_pct
        if today_loss <= -max_loss_amount:
            return False, f"今日亏损已达上限 ({today_loss:.2f} <= -{max_loss_amount:.2f})"
        
        return True, ""
    
    def _get_current_positions(self) -> List[Dict[str, Any]]:
        """获取当前持仓（从数据库）"""
        try:
            trades = db.get_trades(status='open', limit=100)
            positions = []
            for trade in trades:
                positions.append({
                    'symbol': trade.get('symbol', ''),
                    'side': trade.get('side', ''),
                    'amount': float(trade.get('amount', 0)),
                    'price': float(trade.get('price', 0)),
                    'leverage': int(trade.get('leverage', 1)),
                    'notional': float(trade.get('amount', 0)) * float(trade.get('price', 0)) * int(trade.get('leverage', 1))
                })
            return positions
        except:
            return []
    
    def record_trade(self, trade_data: Dict[str, Any]):
        """记录交易（更新每日统计）"""
        today = datetime.now().date().isoformat()
        with self.lock:
            self.daily_trades[today] = self.daily_trades.get(today, 0) + 1
    
    def record_loss(self, loss_amount: float):
        """记录亏损（更新每日统计）"""
        today = datetime.now().date().isoformat()
        with self.lock:
            self.daily_loss[today] = self.daily_loss.get(today, 0.0) + loss_amount
    
    def get_daily_stats(self, date: Optional[str] = None) -> Dict[str, Any]:
        """获取每日统计"""
        if date is None:
            date = datetime.now().date().isoformat()
        return {
            'date': date,
            'trades_count': self.daily_trades.get(date, 0),
            'total_loss': self.daily_loss.get(date, 0.0)
        }

# 全局风控管理器实例
_risk_manager = None

def get_risk_manager() -> RiskManager:
    """获取全局风控管理器实例"""
    global _risk_manager
    if _risk_manager is None:
        _risk_manager = RiskManager()
    return _risk_manager

if __name__ == '__main__':
    # 测试风控管理器
    rm = RiskManager()
    print("✅ 风控管理器初始化成功")
    
    # 测试风险检查
    test_trade = {
        'symbol': 'ETH',
        'action': 'ENTRY',
        'side': 'LONG',
        'price': 2500,
        'amount': 0.1
    }
    allowed, reason = rm.check_risk(test_trade, 10000.0)
    print(f"风险检查: {'通过' if allowed else '拒绝'} - {reason}")
