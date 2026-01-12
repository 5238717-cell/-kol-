#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据分析模块
提供KOL表现分析、交易统计、数据分析功能
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from database import get_database
from config_manager import get_config_manager

db = get_database()
cm = get_config_manager()

class Analytics:
    """数据分析类"""
    
    def __init__(self):
        self.db = db
    
    def get_kol_performance(self, kol_name: Optional[str] = None, days: int = 30) -> Dict[str, Any]:
        """获取KOL表现分析"""
        try:
            if kol_name:
                stats = db.get_kol_stats(kol_name=kol_name)
            else:
                stats = db.get_kol_stats()
            
            # 获取最近N天的交易数据
            cutoff_date = (datetime.now() - timedelta(days=days)).isoformat()
            all_trades = db.get_trades(limit=1000)
            recent_trades = [t for t in all_trades if t.get('opened_at', '') >= cutoff_date]
            
            if kol_name:
                recent_trades = [t for t in recent_trades if t.get('kol_name') == kol_name]
            
            # 计算统计数据
            total_trades = len(recent_trades)
            closed_trades = [t for t in recent_trades if t.get('status') == 'closed']
            win_trades = [t for t in closed_trades if float(t.get('profit_loss', 0)) > 0]
            loss_trades = [t for t in closed_trades if float(t.get('profit_loss', 0)) < 0]
            
            total_profit = sum(float(t.get('profit_loss', 0)) for t in closed_trades)
            win_rate = len(win_trades) / len(closed_trades) if closed_trades else 0
            avg_profit = total_profit / len(closed_trades) if closed_trades else 0
            
            return {
                'kol_name': kol_name or 'all',
                'period_days': days,
                'total_trades': total_trades,
                'closed_trades': len(closed_trades),
                'open_trades': len([t for t in recent_trades if t.get('status') == 'open']),
                'win_trades': len(win_trades),
                'loss_trades': len(loss_trades),
                'total_profit': total_profit,
                'win_rate': win_rate,
                'avg_profit': avg_profit,
                'max_profit': max([float(t.get('profit_loss', 0)) for t in closed_trades], default=0),
                'max_loss': min([float(t.get('profit_loss', 0)) for t in closed_trades], default=0)
            }
        except Exception as e:
            print(f"❌ 获取KOL表现失败: {e}")
            return {}
    
    def get_trade_statistics(self, days: int = 30) -> Dict[str, Any]:
        """获取交易统计"""
        try:
            cutoff_date = (datetime.now() - timedelta(days=days)).isoformat()
            all_trades = db.get_trades(limit=1000)
            recent_trades = [t for t in all_trades if t.get('opened_at', '') >= cutoff_date]
            
            # 按币种统计
            by_symbol = {}
            for trade in recent_trades:
                symbol = trade.get('symbol', 'UNKNOWN')
                if symbol not in by_symbol:
                    by_symbol[symbol] = {
                        'total': 0,
                        'profit': 0.0,
                        'win': 0,
                        'loss': 0
                    }
                by_symbol[symbol]['total'] += 1
                if trade.get('status') == 'closed':
                    profit = float(trade.get('profit_loss', 0))
                    by_symbol[symbol]['profit'] += profit
                    if profit > 0:
                        by_symbol[symbol]['win'] += 1
                    elif profit < 0:
                        by_symbol[symbol]['loss'] += 1
            
            # 按KOL统计
            by_kol = {}
            for trade in recent_trades:
                kol = trade.get('kol_name', 'UNKNOWN')
                if kol not in by_kol:
                    by_kol[kol] = {
                        'total': 0,
                        'profit': 0.0,
                        'win': 0,
                        'loss': 0
                    }
                by_kol[kol]['total'] += 1
                if trade.get('status') == 'closed':
                    profit = float(trade.get('profit_loss', 0))
                    by_kol[kol]['profit'] += profit
                    if profit > 0:
                        by_kol[kol]['win'] += 1
                    elif profit < 0:
                        by_kol[kol]['loss'] += 1
            
            # 按方向统计
            by_side = {'LONG': {'total': 0, 'profit': 0.0}, 'SHORT': {'total': 0, 'profit': 0.0}}
            for trade in recent_trades:
                side = trade.get('side', 'UNKNOWN')
                if side in by_side:
                    by_side[side]['total'] += 1
                    if trade.get('status') == 'closed':
                        by_side[side]['profit'] += float(trade.get('profit_loss', 0))
            
            return {
                'period_days': days,
                'total_trades': len(recent_trades),
                'by_symbol': by_symbol,
                'by_kol': by_kol,
                'by_side': by_side
            }
        except Exception as e:
            print(f"❌ 获取交易统计失败: {e}")
            return {}
    
    def get_profit_loss_chart(self, days: int = 30) -> List[Dict[str, Any]]:
        """获取盈亏曲线数据"""
        try:
            cutoff_date = (datetime.now() - timedelta(days=days)).isoformat()
            all_trades = db.get_trades(limit=1000)
            closed_trades = [t for t in all_trades 
                           if t.get('status') == 'closed' and t.get('closed_at', '') >= cutoff_date]
            
            # 按日期分组
            daily_pnl = {}
            for trade in closed_trades:
                closed_at = trade.get('closed_at', '')
                if closed_at:
                    date = closed_at[:10]  # YYYY-MM-DD
                    if date not in daily_pnl:
                        daily_pnl[date] = 0.0
                    daily_pnl[date] += float(trade.get('profit_loss', 0))
            
            # 转换为列表并计算累计盈亏
            chart_data = []
            cumulative = 0.0
            for date in sorted(daily_pnl.keys()):
                daily = daily_pnl[date]
                cumulative += daily
                chart_data.append({
                    'date': date,
                    'daily': daily,
                    'cumulative': cumulative
                })
            
            return chart_data
        except Exception as e:
            print(f"❌ 获取盈亏曲线失败: {e}")
            return []
    
    def get_kol_ranking(self, days: int = 30) -> List[Dict[str, Any]]:
        """获取KOL排名"""
        try:
            all_kols = db.get_kol_stats()
            cutoff_date = (datetime.now() - timedelta(days=days)).isoformat()
            all_trades = db.get_trades(limit=1000)
            recent_trades = [t for t in all_trades if t.get('opened_at', '') >= cutoff_date]
            
            ranking = []
            for kol_stat in all_kols:
                kol_name = kol_stat.get('kol_name', '')
                kol_trades = [t for t in recent_trades if t.get('kol_name') == kol_name]
                closed_trades = [t for t in kol_trades if t.get('status') == 'closed']
                
                if len(closed_trades) > 0:
                    total_profit = sum(float(t.get('profit_loss', 0)) for t in closed_trades)
                    win_trades = [t for t in closed_trades if float(t.get('profit_loss', 0)) > 0]
                    win_rate = len(win_trades) / len(closed_trades)
                    
                    ranking.append({
                        'kol_name': kol_name,
                        'total_trades': len(kol_trades),
                        'closed_trades': len(closed_trades),
                        'win_rate': win_rate,
                        'total_profit': total_profit,
                        'avg_profit': total_profit / len(closed_trades) if closed_trades else 0
                    })
            
            # 按总盈亏排序
            ranking.sort(key=lambda x: x['total_profit'], reverse=True)
            return ranking
        except Exception as e:
            print(f"❌ 获取KOL排名失败: {e}")
            return []

# 全局分析实例
_analytics = None

def get_analytics() -> Analytics:
    """获取全局分析实例"""
    global _analytics
    if _analytics is None:
        _analytics = Analytics()
    return _analytics

if __name__ == '__main__':
    # 测试分析功能
    analytics = Analytics()
    print("✅ 数据分析模块初始化成功")
    
    stats = analytics.get_trade_statistics(days=30)
    print(f"交易统计: {stats}")
