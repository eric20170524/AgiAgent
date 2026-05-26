import json
import uuid
import time
import sys
try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("❌ 缺少 paho-mqtt 依赖，请在运行前执行: uv pip install paho-mqtt")
    sys.exit(1)

# === 配置信息 (已根据你的日志提取默认值) ===
BROKER = "www.neosoul.me"
PORT = 1883
USER_ID = "1774060543614_ja0mSrrd"
DEVICE_ID = "nm-95608550356961"

# 生成本次测试的唯一 Task ID
TASK_ID = str(uuid.uuid4())
INBOX_TOPIC = f"tenant/{USER_ID}/nanomate/{DEVICE_ID}/inbox"
CALLBACK_TOPIC = f"tenant/{USER_ID}/agentmate/callback"

def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print(f"✅ 成功连接到 MQTT Broker: {BROKER}:{PORT}")
        
        # 1. 订阅云端接收回调的话题
        client.subscribe(CALLBACK_TOPIC, qos=1)
        print(f"📡 已订阅回调话题等待响应: {CALLBACK_TOPIC}")

        # 2. 构造委派任务载荷 (明文方式，跳过加密和签名以便快速联调)
        payload = {
            "task_id": TASK_ID,
            "sender": "test_script_agentmate",
            "receiver": DEVICE_ID,
            "msg_type": "request",
            "content": {
                "intent": "delegate_task",
                "payload": {
                    "objective": "使用 Gemini-cli 对 /Users/lm/Documents/Games/ParrotForestAdventure 这个游戏进行修复和增强可玩性。请评估并执行修复操作。"
                }
            }
        }
        
        print(f"\n🚀 发送委托任务到 NanoMate Inbox:\n   话题: {INBOX_TOPIC}")
        print(f"   任务ID: {TASK_ID}")
        client.publish(INBOX_TOPIC, json.dumps(payload, ensure_ascii=False), qos=1)
    else:
        print(f"❌ 连接失败，返回码: {rc}")

def on_message(client, userdata, msg):
    print(f"\n📩 [收到来自 NanoMate 的回复] 话题: {msg.topic}")
    try:
        data = json.loads(msg.payload.decode('utf-8'))
        print(json.dumps(data, indent=2, ensure_ascii=False))
        
        # 判断是否是针对本次测试的回复
        if data.get("task_id") == TASK_ID or data.get("content", {}).get("intent") == "reply":
            print("\n🎉 联调成功！NanoMate 已成功接收任务、绕过阻塞并在事件循环中开始了处理。")
    except Exception as e:
        print(f"解析消息失败: {e}\n原始内容: {msg.payload}")

def main():
    print("="*60)
    print("🤖 NanoMate <-> AgentMate A2A 委派任务联调工具")
    print("="*60)
    
    # 兼容 paho-mqtt 2.x 和 1.x
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"TestScript_{uuid.uuid4().hex[:8]}")
    except AttributeError:
        client = mqtt.Client(client_id=f"TestScript_{uuid.uuid4().hex[:8]}")
        
    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(BROKER, PORT, 60)
        client.loop_start()
        
        # 保持运行等待 NanoMate 处理和回复
        timeout = 60
        print(f"⏳ 等待 NanoMate 响应 (最长 {timeout} 秒)...\n")
        for _ in range(timeout):
            time.sleep(1)
            
        print("\n⏳ 脚本超时退出。请检查 NanoMate 后台日志是否已开始执行任务。")
    except KeyboardInterrupt:
        print("\n⏹ 测试手动中止。")
    finally:
        client.loop_stop()
        client.disconnect()

if __name__ == "__main__":
    main()
