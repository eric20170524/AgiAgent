import sys
import os
from unittest.mock import patch

# Set up PYTHONPATH so backend can be imported
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'backend')))

from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.v1.endpoints.terminal import terminal_router
from app.utils.pty_wrapper import PTYWrapper

app = FastAPI()
app.include_router(terminal_router)

def test_ws_binary_passthrough():
    print("🚀 Starting PTY Binary Passthrough Test...")
    client = TestClient(app)
    
    original_init = PTYWrapper.__init__
    
    def mock_init(self, command, env=None, dimensions=(24, 80)):
        # Override command to output a specific UTF-8 string including Emojis
        test_cmd = [sys.executable, "-c", "import sys; sys.stdout.buffer.write('Testing 中文/Emoji: 🌍🚀\\r\\n'.encode('utf-8'))"]
        original_init(self, test_cmd, env, dimensions)
        
    with patch('app.utils.pty_wrapper.PTYWrapper.__init__', new=mock_init):
        try:
            with client.websocket_connect("/ws") as websocket:
                received_bytes = b""
                try:
                    # Read until connection closes
                    while True:
                        data = websocket.receive_bytes()
                        received_bytes += data
                except Exception as e:
                    pass # Connection closed
                
                output_str = received_bytes.decode('utf-8', errors='replace')
                print(f"📦 Received Raw Bytes: {received_bytes}")
                print(f"📝 Decoded String: {output_str.strip()}")
                
                assert b"Testing" in received_bytes, "Missing 'Testing' in output"
                assert "中文/Emoji: 🌍🚀" in output_str, "Missing or mangled Chinese/Emoji"
                print("✅ WebSocket Binary Passthrough verified successfully!")
        except Exception as e:
            print(f"❌ Test failed: {e}")
            sys.exit(1)

if __name__ == "__main__":
    test_ws_binary_passthrough()
