#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试脚本：测试交易执行服务器
注意：这个脚本会发送真实的交易指令，请谨慎使用！
"""
import requests
import json
import sys

EXECUTION_URL = "http://127.0.0.1:6666/execute"

def test_execution(payload, dry_run=True):
    """测试执行服务器"""
    if dry_run:
        print("\n🔍 [DRY RUN模式] 以下是指令内容（未实际发送）:")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        print("\n⚠️  实际发送需要设置 dry_run=False")
        return
    
    try:
        print(f"\n{'='*60}")
        print(f"📤 发送交易指令:")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        print(f"{'='*60}\n")
        
        response = requests.post(EXECUTION_URL, json=payload, timeout=10)
        print(f"✅ 响应状态: {response.status_code}")
        print(f"📝 响应内容: {response.text}\n")
        return response.status_code == 200
    except requests.exceptions.ConnectionError:
        print(f"❌ 连接失败: 请确保执行服务器 (execution_server.py) 正在运行在端口 6666")
        return False
    except Exception as e:
        print(f"❌ 错误: {e}")
        return False

def main():
    print("🧪 交易执行服务器测试工具")
    print("="*60)
    print("⚠️  警告: 此工具会发送真实交易指令，请谨慎使用！\n")
    
    # 检查服务器是否运行
    try:
        # 发送一个测试请求检查连接
        test_payload = {
            "symbol": "TEST",
            "action": "ENTRY",
            "side": "LONG",
            "price": 0,
            "kol_name": "test",
            "kol_weight": 1.0
        }
        response = requests.post(EXECUTION_URL, json=test_payload, timeout=2)
        # 即使返回错误，也说明服务器在运行
    except requests.exceptions.ConnectionError:
        print("❌ 执行服务器未运行！")
        print("   请先运行: python execution_server.py")
        sys.exit(1)
    except:
        pass  # 其他错误说明服务器在运行
    
    print("✅ 检测到服务器运行中\n")
    
    # 测试用例（DRY RUN模式）
    test_cases = [
        {
            "name": "测试1: ETH开多单",
            "payload": {
                "symbol": "ETH",
                "action": "ENTRY",
                "side": "LONG",
                "price": 2500,
                "tp": 2600,
                "sl": 2450,
                "kol_name": "neil",
                "kol_weight": 1.5,
                "ai_weight": 1.0,
                "exit_type": "FULL"
            }
        },
        {
            "name": "测试2: BTC开空单",
            "payload": {
                "symbol": "BTC",
                "action": "ENTRY",
                "side": "SHORT",
                "price": 45000,
                "tp": 44000,
                "sl": 45500,
                "kol_name": "sherlock",
                "kol_weight": 1.5,
                "ai_weight": 1.0,
                "exit_type": "FULL"
            }
        },
        {
            "name": "测试3: 平仓（减半）",
            "payload": {
                "symbol": "ETH",
                "action": "EXIT",
                "side": "LONG",
                "kol_name": "neil",
                "exit_type": "PARTIAL"
            }
        },
        {
            "name": "测试4: 全平",
            "payload": {
                "symbol": "BTC",
                "action": "EXIT",
                "side": "SHORT",
                "kol_name": "sherlock",
                "exit_type": "FULL"
            }
        }
    ]
    
    print("选择测试模式:")
    print("1. 查看测试用例（DRY RUN）")
    print("2. 自定义测试（DRY RUN）")
    print("3. ⚠️  实际发送指令（需要确认）")
    print("4. 退出")
    
    choice = input("\n请选择 (1-4): ").strip()
    
    if choice == "1":
        print("\n📋 测试用例列表（DRY RUN模式）:\n")
        for i, test in enumerate(test_cases, 1):
            print(f"【{test['name']}】")
            test_execution(test['payload'], dry_run=True)
            print()
    
    elif choice == "2":
        print("\n📝 自定义测试（DRY RUN模式）")
        symbol = input("币种 (如 ETH): ").strip().upper()
        action = input("动作 (ENTRY/EXIT): ").strip().upper()
        side = input("方向 (LONG/SHORT): ").strip().upper()
        kol_name = input("KOL名称: ").strip()
        kol_weight = float(input("KOL权重 (默认1.0): ").strip() or "1.0")
        
        payload = {
            "symbol": symbol,
            "action": action,
            "side": side,
            "kol_name": kol_name,
            "kol_weight": kol_weight,
            "ai_weight": 1.0,
            "exit_type": "FULL"
        }
        
        if action == "ENTRY":
            price = input("开仓价格 (默认0=市价): ").strip()
            tp = input("止盈价格 (默认0): ").strip()
            sl = input("止损价格 (默认0): ").strip()
            payload.update({
                "price": float(price) if price else 0,
                "tp": float(tp) if tp else 0,
                "sl": float(sl) if sl else 0
            })
        else:
            exit_type = input("平仓类型 (FULL/PARTIAL, 默认FULL): ").strip() or "FULL"
            payload["exit_type"] = exit_type
        
        test_execution(payload, dry_run=True)
    
    elif choice == "3":
        print("\n⚠️  警告: 这将发送真实交易指令！")
        confirm = input("确认继续? (yes/no): ").strip().lower()
        if confirm != "yes":
            print("已取消")
            sys.exit(0)
        
        print("\n选择要执行的测试用例:")
        for i, test in enumerate(test_cases, 1):
            print(f"{i}. {test['name']}")
        
        test_num = int(input("\n请选择 (1-{}): ".format(len(test_cases))).strip())
        if 1 <= test_num <= len(test_cases):
            test_execution(test_cases[test_num-1]['payload'], dry_run=False)
        else:
            print("❌ 无效选择")
    
    elif choice == "4":
        print("退出")
        sys.exit(0)
    else:
        print("❌ 无效选择")
        sys.exit(1)
    
    print("\n" + "="*60)
    print("✅ 测试完成！")
    print("\n📝 查看日志: trade_history.txt")

if __name__ == "__main__":
    main()
