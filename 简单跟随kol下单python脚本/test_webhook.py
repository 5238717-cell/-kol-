#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试脚本：模拟Discord消息，测试AI决策服务器
"""
import requests
import json
import time
import sys

WEBHOOK_URL = "http://127.0.0.1:5555/webhook"

def test_webhook(author, content, images=None):
    """发送测试消息到webhook"""
    if images is None:
        images = []
    
    payload = {
        "author": author,
        "content": content,
        "images": images,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")
    }
    
    try:
        print(f"\n{'='*60}")
        print(f"📤 发送测试消息:")
        print(f"   作者: {author}")
        print(f"   内容: {content[:50]}...")
        print(f"   图片数: {len(images)}")
        print(f"{'='*60}\n")
        
        response = requests.post(WEBHOOK_URL, json=payload, timeout=5)
        print(f"✅ 响应状态: {response.status_code}")
        print(f"📝 响应内容: {response.text}\n")
        return response.status_code == 200
    except requests.exceptions.ConnectionError:
        print(f"❌ 连接失败: 请确保 AI决策服务器 (Discord_PY.py) 正在运行在端口 5555")
        return False
    except Exception as e:
        print(f"❌ 错误: {e}")
        return False

def main():
    print("🧪 KOL跟单系统测试工具")
    print("="*60)
    
    # 检查服务器是否运行
    try:
        response = requests.get("http://127.0.0.1:5555/webhook", timeout=2)
        print("⚠️  警告: webhook端点响应了GET请求（应该是POST）")
    except requests.exceptions.ConnectionError:
        print("❌ AI决策服务器未运行！")
        print("   请先运行: python Discord_PY.py")
        sys.exit(1)
    except:
        pass  # 正常情况，GET请求会被拒绝
    
    print("✅ 检测到服务器运行中\n")
    
    # 测试用例
    test_cases = [
        {
            "author": "neil",
            "content": "ETH LONG @ 2500, TP 2600, SL 2450",
            "description": "测试1: neil优质KOL - ETH开多单"
        },
        {
            "author": "sherlock",
            "content": "BTC SHORT @ 45000, TP 44000, SL 45500",
            "description": "测试2: sherlock优质KOL - BTC开空单（BTC白名单）"
        },
        {
            "author": "unknown-trader",
            "content": "SOL LONG @ 100, TP 110, SL 95",
            "description": "测试3: unknown-trader普通KOL - SOL开多单"
        },
        {
            "author": "江华",
            "content": "TP hit! Enjoy the profits 🎉",
            "description": "测试4: 江华 - 止盈信号（应识别为EXIT）"
        },
        {
            "author": "路人甲",
            "content": "DOGE to the moon!",
            "description": "测试5: 非白名单KOL（应被忽略）"
        },
        {
            "author": "Ken",
            "content": "BTC LONG @ 45000",
            "description": "测试6: Ken - BTC信号（在BTC白名单中）"
        }
    ]
    
    print("选择测试模式:")
    print("1. 运行所有测试用例")
    print("2. 自定义测试")
    print("3. 退出")
    
    choice = input("\n请选择 (1-3): ").strip()
    
    if choice == "1":
        print("\n🚀 开始运行所有测试用例...\n")
        for i, test in enumerate(test_cases, 1):
            print(f"\n【{test['description']}】")
            test_webhook(test['author'], test['content'])
            if i < len(test_cases):
                print("⏳ 等待3秒后继续下一个测试...")
                time.sleep(3)
    
    elif choice == "2":
        author = input("输入KOL名称: ").strip()
        content = input("输入消息内容: ").strip()
        images_input = input("输入图片URL（多个用逗号分隔，直接回车跳过）: ").strip()
        images = [url.strip() for url in images_input.split(',') if url.strip()] if images_input else []
        test_webhook(author, content, images)
        
        print("\n💡 提示: 消息会在60秒缓冲后处理，请查看:")
        print("   - 控制台输出")
        print("   - ai_decisions.txt 日志文件")
    
    elif choice == "3":
        print("退出")
        sys.exit(0)
    else:
        print("❌ 无效选择")
        sys.exit(1)
    
    print("\n" + "="*60)
    print("✅ 测试完成！")
    print("\n📝 查看日志:")
    print("   - AI决策日志: ai_decisions.txt")
    print("   - 交易日志: trade_history.txt (需要执行服务器运行)")
    print("\n⏰ 注意: 由于60秒缓冲机制，AI处理结果会在60秒后出现")

if __name__ == "__main__":
    main()
