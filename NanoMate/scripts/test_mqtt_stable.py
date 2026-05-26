import paho.mqtt.client as mqtt
import time
import sys

def on_connect(client, userdata, flags, rc):
    print(f"Connected with result code {rc}")
    client.subscribe("test/stability")

def on_disconnect(client, userdata, rc):
    print(f"Disconnected with result code {rc}")

client = mqtt.Client()
client.on_connect = on_connect
client.on_disconnect = on_disconnect

try:
    print("Connecting to www.neosoul.me...")
    client.connect("www.neosoul.me", 1883, 60)
    client.loop_start()
    
    for i in range(30):
        print(f"Still connected... {i}")
        time.sleep(1)
        if not client.is_connected():
            print("Connection lost!")
            break
            
    client.loop_stop()
    client.disconnect()
except Exception as e:
    print(f"Error: {e}")
