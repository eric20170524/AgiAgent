# AgentMate SDK for Python 🤖

欢迎使用 **Python 版 AgentMate SDK**。本 SDK 旨在帮助开发者将任何第三方 Python 应用、脚本或 IoT 设备无缝转化为受 **AgentMate 云平台** 控制的智能端点。

它提供了与 AgentMate 通信所需的一切功能，采用与官方 `NanoMate` 客户端相同的安全、端到端加密 (E2EE) 以及动态配对架构。

---

## 🌟 核心特性

- **零配置配对**：自动生成唯一的设备 ID (DID) 和配对 PIN 码。
- **端到端加密 (E2EE)**：内置 `Ed25519` 签名和 `X25519 + AES-GCM` 加密。所有任务载荷在经过 MQTT Broker 传输之前都会被高强度加密。
- **协议灵活**：原生支持 `TCP (1883/8883)`、`WebSocket (WS, 8083)` 和 `WebSocket Secure (WSS, 443/8084)` 连接。
- **智能探针响应**：自动响应云端的健康检查 (`probe/request`) 并上报主机的基本系统指标。
- **基于装饰器的路由**：提供简洁、直观的 API，设计风格类似于现代 Web 框架（如 FastAPI, Flask）。

---

## 📦 安装指南

本 SDK 设计为标准 Python 包，可通过 `pip` 轻松安装。

```bash
# 在 SDK 目录内执行
pip install .
```

**依赖项**:
- `paho-mqtt`
- `cryptography`

---

## 🚀 快速入门指南

了解该 SDK 最简单的方法是查看一个简单的 Bot 实现。

### 1. 初始化 Bot (`simple_bot.py`)

```python
import time
from agentmate_sdk import AgentMateClient

client = AgentMateClient(
    app_name="DataProcessorBot",
    broker="www.neosoul.me",   # 或者是您私有 AgentMate MQTT Broker 的 IP (也可以用 wss://...)
    port=8883,
    use_tls=True,
    storage_path="./.agentmate_data"  # 用于存储密钥和 Token 的本地文件夹
)

@client.on_connected
def on_ready():
    print("🚀 Bot 已成功连接并配对至云端！")

@client.on_task
def handle_task(task_id: str, payload: dict):
    print(f"\n[收到云端指令] 任务 ID: {task_id}")
    print(f"指令数据: {payload}")
    
    # 1. 向云端汇报中间进度（可选）
    client.send_progress(task_id, "正在开始数据处理...")
    time.sleep(2)
    client.send_progress(task_id, "正在提取特征...")
    time.sleep(1)
    
    # 2. 完成任务并将最终结果发送回云端
    client.send_reply(task_id, {
        "status": "success",
        "extracted_features": ["f1", "f2", "f3"]
    })

if __name__ == "__main__":
    client.connect_and_loop()
```

### 2. 配对流程（首次运行）

当您首次运行 Bot 时，它还没有连接到任何用户工作区的权限。它会在控制台打印如下信息并等待您的授权：

```bash
$ python simple_bot.py

==================================================
 🤖 AgentMate SDK - DataProcessorBot
==================================================
 Device ID (DID): dataprocessorbot-189382001
 Pairing PIN:     830192
 💡 Action Required: Go to AgentMate Dashboard to bind this device.
 Broker:          www.neosoul.me:8883
==================================================
```

**后续步骤**：
1. 打开您的 AgentMate 云端控制台 (Dashboard)。
2. 进入 **设备管理 (Device Management)** 或 **添加 NanoMate** 页面。
3. 输入控制台中显示的 **Device ID** (`dataprocessorbot-189382001`) 和 **Pairing PIN** (`830192`)。
4. 点击“绑定 (Bind)”后，云端将发送一个密码学挑战。SDK 会自动处理该挑战，验证 PIN Hash，保存持久化的 `access_token`，并立即订阅您专属的租户频道！

### 3. 连接已建立

从第二次运行开始，Bot 会记住它的 `access_token`（存储在 `./.agentmate_data/.keys/pairing_info.json` 中）。它将跳过配对阶段，立即与后端执行 E2EE 密钥交换握手，并向云端报告其在线状态 (`online`)。

---

## 🛠 高阶功能

### 处理 WSS (WebSocket Secure)

如果您的设备处于严格的企业防火墙之后，屏蔽了 `8883/1883` 端口，您可以无缝切换到基于 HTTPS 端口的 WebSocket (端口 443 或 8084)。

```python
client = AgentMateClient(
    app_name="FirewallBot",
    broker="wss://www.neosoul.me",  # 加上 wss:// 前缀
    port=443,                       # 使用标准的 HTTPS 端口
    use_tls=True,
)
```
*SDK 会自动检测 `wss://` 前缀，并配置底层的 `paho-mqtt` 使用 Websocket 传输层。*

### 安全与持久化

所有敏感数据都保存在 `storage_path` 参数指定的目录中。
- `id_ed25519` / `id_ed25519.pub`: 身份标识与签名密钥。
- `id_x25519` / `id_x25519.pub`: 载荷加密解密密钥。
- `pairing_info.json`: 您的云端访问 Token、设备 ID 和 PIN 码。

> ⚠️ **重要提示**：请务必将您的 `storage_path` 目录（例如 `./.agentmate_data`）添加到代码库的 `.gitignore` 中。切勿将这些私钥提交到代码仓库！

---

## 📚 API 参考

### `AgentMateClient`
- `connect_and_loop()`: 连接到 MQTT Broker 并阻塞主线程，持续监听传入的任务。
- `send_progress(task_id: str, payload: Any)`: 发送一条 `msg_type="progress"`（进度）消息给 AgentMate。适用于向云端 UI 实时更新日志或中间执行结果，该调用不会触发云端 LLM 总结。
- `send_reply(task_id: str, payload: Any)`: 发送一条 `msg_type="reply"`（回复）消息。这会在云端将该任务标记为已完成，并将结果喂给大模型（如果适用）。

### 装饰器
- `@client.on_connected`: 在 MQTT 成功连接到 Broker 时被调用（可用于做初始化准备工作）。
- `@client.on_task`: 当在 `inbox` (信箱) 主题上收到新任务载荷时被调用。被装饰的函数必须接受两个参数 `(task_id: str, payload: dict)`。

---

## 🏛 架构背景
本 SDK 是从官方 `nanobot_core` 框架内置的 `agentmate` 通道中轻量级提取而来。它严格遵循去中心化的配对流程 (Topic: `agent/{did}/pairing/request`) 以及多租户隔离的数据通信策略 (Topic: `tenant/{uid}/...`)，确保第三方应用接入的安全性和合规性。
