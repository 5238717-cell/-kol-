#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库存储模块
支持SQLite数据库和Redis缓存
"""
import sqlite3
import json
import threading
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
import hashlib
import time

# Redis可选导入
try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    print("⚠️ Redis未安装，将只使用SQLite")

DATA_DIR = Path(__file__).parent / 'data'
DATA_DIR.mkdir(exist_ok=True)
DB_FILE = DATA_DIR / 'kol_trading.db'

class Database:
    """数据库管理类"""
    
    def __init__(self, db_file: Path = DB_FILE):
        self.db_file = db_file
        self.lock = threading.Lock()
        self._init_database()
        self.redis_client = None
        self._init_redis()
    
    def _init_database(self):
        """初始化SQLite数据库"""
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # 消息表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id TEXT UNIQUE,
                    author TEXT,
                    content TEXT,
                    images TEXT,
                    timestamp TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # AI决策表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS ai_decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id TEXT,
                    author TEXT,
                    symbol TEXT,
                    action TEXT,
                    side TEXT,
                    price REAL,
                    tp REAL,
                    sl REAL,
                    exit_type TEXT,
                    ai_weight REAL,
                    kol_weight REAL,
                    reason TEXT,
                    raw_response TEXT,
                    timestamp TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(message_id) REFERENCES messages(message_id)
                )
            ''')
            
            # 交易记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    decision_id INTEGER,
                    symbol TEXT,
                    action TEXT,
                    side TEXT,
                    price REAL,
                    tp REAL,
                    sl REAL,
                    amount REAL,
                    leverage INTEGER,
                    status TEXT,
                    order_id TEXT,
                    kol_name TEXT,
                    profit_loss REAL DEFAULT 0,
                    opened_at TEXT,
                    closed_at TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(decision_id) REFERENCES ai_decisions(id)
                )
            ''')
            
            # KOL统计表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS kol_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kol_name TEXT UNIQUE,
                    total_signals INTEGER DEFAULT 0,
                    total_trades INTEGER DEFAULT 0,
                    win_trades INTEGER DEFAULT 0,
                    loss_trades INTEGER DEFAULT 0,
                    total_profit REAL DEFAULT 0,
                    win_rate REAL DEFAULT 0,
                    avg_profit REAL DEFAULT 0,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 索引
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_author ON messages(author)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_decisions_author ON ai_decisions(author)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_decisions_timestamp ON ai_decisions(timestamp)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_trades_opened_at ON trades(opened_at)')
            
            conn.commit()
            conn.close()
    
    def _init_redis(self):
        """初始化Redis连接（可选）"""
        if REDIS_AVAILABLE:
            try:
                self.redis_client = redis.Redis(
                    host='localhost',
                    port=6379,
                    db=0,
                    decode_responses=True,
                    socket_connect_timeout=2
                )
                self.redis_client.ping()
                print("✅ Redis连接成功")
            except:
                print("⚠️ Redis连接失败，将只使用SQLite")
                self.redis_client = None
    
    def get_connection(self):
        """获取数据库连接"""
        conn = sqlite3.connect(self.db_file, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn
    
    # ==================== 消息管理 ====================
    
    def save_message(self, author: str, content: str, images: List[str], timestamp: str) -> Optional[str]:
        """保存消息"""
        message_id = hashlib.md5(f"{author}|{content}|{json.dumps(images)}".encode()).hexdigest()
        
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    INSERT OR IGNORE INTO messages (message_id, author, content, images, timestamp)
                    VALUES (?, ?, ?, ?, ?)
                ''', (message_id, author, content, json.dumps(images), timestamp))
                conn.commit()
                return message_id
            except Exception as e:
                print(f"❌ 保存消息失败: {e}")
                return None
            finally:
                conn.close()
    
    def get_messages(self, author: str = None, limit: int = 100, offset: int = 0) -> List[Dict]:
        """获取消息列表"""
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            if author:
                cursor.execute('''
                    SELECT * FROM messages WHERE author = ? 
                    ORDER BY timestamp DESC LIMIT ? OFFSET ?
                ''', (author, limit, offset))
            else:
                cursor.execute('''
                    SELECT * FROM messages 
                    ORDER BY timestamp DESC LIMIT ? OFFSET ?
                ''', (limit, offset))
            
            rows = cursor.fetchall()
            conn.close()
            
            return [dict(row) for row in rows]
    
    def is_message_duplicate(self, author: str, content: str, images: List[str], window_seconds: int = 3600) -> bool:
        """检查消息是否重复（使用Redis或SQLite）"""
        message_id = hashlib.md5(f"{author}|{content}|{json.dumps(images)}".encode()).hexdigest()
        
        # 尝试使用Redis
        if self.redis_client:
            try:
                key = f"message:{message_id}"
                if self.redis_client.exists(key):
                    return True
                self.redis_client.setex(key, window_seconds, "1")
                return False
            except:
                pass
        
        # 回退到SQLite
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute('''
                SELECT COUNT(*) FROM messages 
                WHERE message_id = ? AND timestamp > datetime('now', '-' || ? || ' seconds')
            ''', (message_id, window_seconds))
            count = cursor.fetchone()[0]
            conn.close()
            return count > 0
    
    # ==================== AI决策管理 ====================
    
    def save_decision(self, message_id: str, author: str, decision_data: Dict[str, Any], raw_response: str = "") -> Optional[int]:
        """保存AI决策"""
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    INSERT INTO ai_decisions (
                        message_id, author, symbol, action, side, price, tp, sl,
                        exit_type, ai_weight, kol_weight, reason, raw_response, timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    message_id,
                    author,
                    decision_data.get('symbol'),
                    decision_data.get('action'),
                    decision_data.get('side'),
                    decision_data.get('price', 0),
                    decision_data.get('tp', 0),
                    decision_data.get('sl', 0),
                    decision_data.get('exit_type', 'FULL'),
                    decision_data.get('ai_weight', 1.0),
                    decision_data.get('kol_weight', 1.0),
                    decision_data.get('reason', ''),
                    raw_response,
                    datetime.now().isoformat()
                ))
                conn.commit()
                return cursor.lastrowid
            except Exception as e:
                print(f"❌ 保存决策失败: {e}")
                return None
            finally:
                conn.close()
    
    def get_decisions(self, author: str = None, limit: int = 100) -> List[Dict]:
        """获取AI决策列表"""
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            if author:
                cursor.execute('''
                    SELECT * FROM ai_decisions WHERE author = ?
                    ORDER BY timestamp DESC LIMIT ?
                ''', (author, limit))
            else:
                cursor.execute('''
                    SELECT * FROM ai_decisions
                    ORDER BY timestamp DESC LIMIT ?
                ''', (limit,))
            
            rows = cursor.fetchall()
            conn.close()
            return [dict(row) for row in rows]
    
    # ==================== 交易记录管理 ====================
    
    def save_trade(self, decision_id: int, trade_data: Dict[str, Any]) -> Optional[int]:
        """保存交易记录"""
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    INSERT INTO trades (
                        decision_id, symbol, action, side, price, tp, sl,
                        amount, leverage, status, order_id, kol_name, opened_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    decision_id,
                    trade_data.get('symbol'),
                    trade_data.get('action'),
                    trade_data.get('side'),
                    trade_data.get('price', 0),
                    trade_data.get('tp', 0),
                    trade_data.get('sl', 0),
                    trade_data.get('amount', 0),
                    trade_data.get('leverage', 1),
                    trade_data.get('status', 'pending'),
                    trade_data.get('order_id', ''),
                    trade_data.get('kol_name', ''),
                    datetime.now().isoformat()
                ))
                conn.commit()
                return cursor.lastrowid
            except Exception as e:
                print(f"❌ 保存交易失败: {e}")
                return None
            finally:
                conn.close()
    
    def update_trade(self, trade_id: int, updates: Dict[str, Any]) -> bool:
        """更新交易记录"""
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            try:
                set_clauses = []
                values = []
                for key, value in updates.items():
                    set_clauses.append(f"{key} = ?")
                    values.append(value)
                
                values.append(trade_id)
                cursor.execute(f'''
                    UPDATE trades SET {', '.join(set_clauses)} WHERE id = ?
                ''', values)
                conn.commit()
                return True
            except Exception as e:
                print(f"❌ 更新交易失败: {e}")
                return False
            finally:
                conn.close()
    
    def get_trades(self, status: str = None, kol_name: str = None, limit: int = 100) -> List[Dict]:
        """获取交易记录"""
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            conditions = []
            params = []
            
            if status:
                conditions.append("status = ?")
                params.append(status)
            if kol_name:
                conditions.append("kol_name = ?")
                params.append(kol_name)
            
            where_clause = " AND ".join(conditions) if conditions else "1=1"
            params.append(limit)
            
            cursor.execute(f'''
                SELECT * FROM trades WHERE {where_clause}
                ORDER BY opened_at DESC LIMIT ?
            ''', params)
            
            rows = cursor.fetchall()
            conn.close()
            return [dict(row) for row in rows]
    
    # ==================== KOL统计 ====================
    
    def update_kol_stats(self, kol_name: str, stats: Dict[str, Any]):
        """更新KOL统计"""
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            try:
                cursor.execute('''
                    INSERT INTO kol_stats (kol_name, total_signals, total_trades, win_trades,
                                          loss_trades, total_profit, win_rate, avg_profit, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(kol_name) DO UPDATE SET
                        total_signals = total_signals + ?,
                        total_trades = total_trades + ?,
                        win_trades = win_trades + ?,
                        loss_trades = loss_trades + ?,
                        total_profit = total_profit + ?,
                        win_rate = CASE 
                            WHEN (total_trades + ?) > 0 
                            THEN CAST((win_trades + ?) AS REAL) / (total_trades + ?)
                            ELSE 0
                        END,
                        avg_profit = CASE
                            WHEN (total_trades + ?) > 0
                            THEN (total_profit + ?) / (total_trades + ?)
                            ELSE 0
                        END,
                        updated_at = ?
                ''', (
                    kol_name,
                    stats.get('total_signals', 0),
                    stats.get('total_trades', 0),
                    stats.get('win_trades', 0),
                    stats.get('loss_trades', 0),
                    stats.get('total_profit', 0),
                    stats.get('win_rate', 0),
                    stats.get('avg_profit', 0),
                    datetime.now().isoformat(),
                    stats.get('total_signals', 0),
                    stats.get('total_trades', 0),
                    stats.get('win_trades', 0),
                    stats.get('loss_trades', 0),
                    stats.get('total_profit', 0),
                    stats.get('total_trades', 0),
                    stats.get('win_trades', 0),
                    stats.get('total_trades', 0),
                    stats.get('total_trades', 0),
                    stats.get('total_profit', 0),
                    stats.get('total_trades', 0),
                    datetime.now().isoformat()
                ))
                conn.commit()
            except Exception as e:
                print(f"❌ 更新KOL统计失败: {e}")
            finally:
                conn.close()
    
    def get_kol_stats(self, kol_name: str = None) -> List[Dict]:
        """获取KOL统计"""
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            if kol_name:
                cursor.execute('SELECT * FROM kol_stats WHERE kol_name = ?', (kol_name,))
            else:
                cursor.execute('SELECT * FROM kol_stats ORDER BY total_profit DESC')
            
            rows = cursor.fetchall()
            conn.close()
            return [dict(row) for row in rows]
    
    # ==================== 统计查询 ====================
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取系统统计信息"""
        with self.lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            stats = {}
            
            # 消息统计
            cursor.execute('SELECT COUNT(*) as count FROM messages')
            stats['total_messages'] = cursor.fetchone()[0]
            
            # 决策统计
            cursor.execute('SELECT COUNT(*) as count FROM ai_decisions')
            stats['total_decisions'] = cursor.fetchone()[0]
            
            # 交易统计
            cursor.execute('SELECT COUNT(*) as count FROM trades')
            stats['total_trades'] = cursor.fetchone()[0]
            
            cursor.execute('SELECT COUNT(*) as count FROM trades WHERE status = "open"')
            stats['open_trades'] = cursor.fetchone()[0]
            
            cursor.execute('SELECT SUM(profit_loss) as total FROM trades WHERE status = "closed"')
            result = cursor.fetchone()[0]
            stats['total_profit_loss'] = result if result else 0
            
            # KOL数量
            cursor.execute('SELECT COUNT(DISTINCT author) as count FROM messages')
            stats['total_kols'] = cursor.fetchone()[0]
            
            conn.close()
            return stats

# 全局数据库实例
_db_instance = None

def get_database() -> Database:
    """获取全局数据库实例"""
    global _db_instance
    if _db_instance is None:
        _db_instance = Database()
    return _db_instance

if __name__ == '__main__':
    # 测试数据库
    db = Database()
    print("✅ 数据库初始化成功！")
    stats = db.get_statistics()
    print(f"统计信息: {stats}")
