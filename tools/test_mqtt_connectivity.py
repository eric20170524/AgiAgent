import paho.mqtt.client as mqtt
import threading
import time
import sys

BROKER = "www.chuangyi.chat"
TIMEOUT = 5

def test_connection(port, transport="tcp", use_tls=False):
    result = {"success": False, "rc": None, "error": None}
    connected_event = threading.Event()

    def on_connect(client, userdata, flags, rc, *args):
        result["rc"] = rc
        if rc == 0:
            result["success"] = True
        else:
            result["error"] = f"Connection Refused, Return Code: {rc}"
        connected_event.set()

    def on_disconnect(client, userdata, rc, *args):
        pass # Ignore intentional disconnects

    try:
        client_id = f"Test_Diagnostic_{port}_{int(time.time())}"
        
        # 兼容不同版本的 paho-mqtt
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=client_id, transport=transport)
        except AttributeError:
            client = mqtt.Client(client_id=client_id, transport=transport)

        if use_tls:
            client.tls_set()

        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        
        client.connect(BROKER, port, 60)
        client.loop_start()
        
        # 等待连接结果或超时
        is_set = connected_event.wait(TIMEOUT)
        
        client.loop_stop()
        client.disconnect()
        
        if not is_set:
            result["error"] = f"Timeout ({TIMEOUT}s) - No response from broker."
            
    except Exception as e:
        result["error"] = str(e)
        
    return result

def draw_status_tree(tcp_res, wss_res):
    print("\n\n📊 MQTT Connectivity Status Report 📊")
    print("=" * 50)
    
    tcp_status = "🟢 SUCCESS" if tcp_res["success"] else "🔴 FAILED"
    wss_status = "🟢 SUCCESS" if wss_res["success"] else "🔴 FAILED"
    
    tcp_detail = "Connected cleanly (rc=0)" if tcp_res["success"] else f"Error: {tcp_res['error']}"
    wss_detail = "Connected cleanly (rc=0)" if wss_res["success"] else f"Error: {wss_res['error']}"

    print("                 [ Local Machine ]")
    print("                        |")
    print("                        |")
    print(f"      +-----------------+-----------------+")
    print("      |                                   |")
    print("   (TCP Protocol)                 (WebSocket Protocol)")
    print(f"      |                                   |")
    print(f" [ Port 1883 ] {tcp_status:<10}         [ Port 8084 ] {wss_status}")
    print(f"      |                                   |")
    print(f"      └─ {tcp_detail:<28}     └─ {wss_detail}")
    print("\n=" * 5)
    
    if tcp_res["success"] and wss_res["success"]:
        print("💡 Conclusion: Your network is fully open. Both TCP and WSS routes are working perfectly.")
    elif wss_res["success"] and not tcp_res["success"]:
        print("💡 Conclusion: TCP is blocked (likely by a strict firewall), but WSS successfully bypassed it.")
    elif tcp_res["success"] and not wss_res["success"]:
        print("💡 Conclusion: TCP works, but WSS failed. Check if the Broker has port 8084 / WSS listener enabled and TLS certs configured.")
    else:
        print("💡 Conclusion: ALL connections failed. The broker might be down, or your internet connection is blocking traffic to this host.")
    print("=" * 20 + "\n")

if __name__ == "__main__":
    print(f"🌐 Initiating MQTT Diagnostics to Broker: {BROKER} 🌐")
    print("-" * 50)
    
    print("Testing TCP Connection on Port 1883...")
    tcp_result = test_connection(1883, transport="tcp", use_tls=False)
    
    print("Testing WSS (WebSocket Secure) Connection on Port 8084...")
    wss_result = test_connection(8084, transport="websockets", use_tls=True)
    
    draw_status_tree(tcp_result, wss_result)
