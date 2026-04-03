# AgentMate 与 NanoMate MQTT 连接架构与流程详解

AgentMate 作为云端控制台（大脑），NanoMate 作为端侧执行节点（手臂），二者之间通过 MQTT 协议进行实时的双向通信。为了适应不同的网络环境和安全需求，系统支持通过标准 TCP、WebSocket (WS) 以及 WebSocket Secure (WSS) 建立 MQTT 连接。

## 1. 整体架构与身份认证机制

### 1.1 核心概念
- **云端 (AgentMate)**：负责多租户管理、智能体信息配置、可视化界面展示以及发起与端侧设备的配对请求。
- **端侧 (NanoMate)**：本地运行的实际 Agent 进程，负责执行具体的任务。它通过 `nanomate_ext` 动态注入 MQTT 通道插件连接到云端。
- **多租户隔离 (Tenant-based ACL)**：通过 MQTT Topic 划分租户空间，确保不同用户的数据相互隔离。

### 1.2 去中心化身份与动态配对 (Device Flow)
NanoMate 不再使用硬编码的凭证连接云端。
1. **设备标识 (Device ID, DID)**：基于 NanoMate 本地机器特征生成（如 `nm_Geek2024MacBook-Pro_1773061960_8052`）。
2. **配对码 (Pairing PIN)**：NanoMate 首次启动时本地随机生成 6 位 PIN 码（显示在终端控制台或本地 Web 界面）。
3. **认领与握手**：
    - 用户在云端 AgentMate 输入端侧显示的 `Device ID` 和 `Pairing PIN`。
    - 云端生成随机数 (Nonce)，向公共频道的特定设备发起配对挑战 (`agent/{device_id}/pairing/request`)。
    - 端侧接收到 Nonce 后，使用本地存储的 PIN 码与 Nonce 进行 Hash 计算 (`sha256(nonce + pin)`)。
    - 端侧将计算得到的 Hash 以及设备的公钥通过响应频道发送回云端。
    - 云端验证 Hash 无误后，认为设备归属权确认成功，下发 `Device Access Token` 和租户 `user_id`。
    - 端侧收到 Token 后，将其持久化，后续通信均携带此 Token 并使用私钥签名，同时订阅自身的租户私有频道。

---

## 2. 连接方式与协议兼容性 (TCP / WS / WSS)

NanoMate 的 MQTT 通道 (`AgentMateChannel`) 具备智能探测机制，能够根据用户配置的端口号和 Broker 地址前缀自动切换传输层协议。

### 2.1 标准 MQTT (基于 TCP)
- **适用场景**：内网环境、直连云服务器、对性能要求极高且无严格防火墙限制的场景。
- **默认端口**：`1883` (非加密), `8883` (TLS 加密)。
- **配置示例**：
  ```json
  "agentmate": {
    "enabled": true,
    "broker": "www.neosoul.me",
    "port": 1883,
    "use_tls": false
  }
  ```
- **工作原理**：底层 `paho-mqtt` 客户端使用 `transport="tcp"` 建立原生 Socket 连接。如果 `use_tls=true` 且端口为 8883，则在 TCP 握手后进行 TLS 握手。

### 2.2 WebSocket (WS) / WebSocket Secure (WSS)
- **适用场景**：端侧处于严格的防火墙或 NAT 之后，仅开放了 80/443 端口，或者网络环境对非 HTTP 协议进行封杀。
- **常用端口**：`8083` (WS), `8084` (WSS), `443` (WSS)。
- **配置示例 (WSS)**：
  ```json
  "agentmate": {
    "enabled": true,
    "broker": "wss://www.neosoul.me", 
    "port": 8084,
    "use_tls": true
  }
  ```
- **工作原理**：
  在 `nanomate_ext/channels/agentmate.py` 中，初始化客户端时会进行智能判断：
  1. 如果 `port` 是 `8083, 8084, 443`，或者 `broker` 字符串以 `ws://` 或 `wss://` 开头，则自动设置 `transport="websockets"`。
  2. 为了防止 `paho-mqtt` 解析错误，如果 `broker` 包含协议头（如 `wss://`），系统会自动剥离前缀，仅保留域名/IP，并根据前缀自动推断 `use_tls`。
  3. 通过 HTTP 协议发起 WebSocket 升级请求，成功后在此隧道内传输 MQTT 报文。

---

## 3. 详细交互流程与 Topic 规范

### 3.1 阶段一：未绑定状态下的公共寻址 (Pairing Phase)

1. **端侧就绪**：
   NanoMate 启动，连接 MQTT Broker。由于此时没有 `user_id` 和 `access_token`，它只能订阅属于自己的公共配对频道：
   - 监听：`agent/{device_id}/pairing/request`
   - 监听：`agent/{device_id}/pairing/success`

2. **云端发起挑战**：
   用户在 AgentMate 前端输入 DID 和 PIN 码点击绑定。
   - AgentMate 后端向 `agent/{device_id}/pairing/request` 发送 JSON 格式的配对挑战：
     ```json
     {
       "nonce": "22c29add-8222-43cb-983a-9b8a1c5cfd81", 
       "user_id": "mock_user"
     }
     ```

3. **端侧计算与响应**：
   NanoMate 收到挑战后，读取本地 PIN，计算 `Hash = SHA256(Nonce + PIN)`。
   - NanoMate 将响应结果发送回云端的响应频道：
   - 发送至：`tenant/{user_id}/agentmate/pairing/response`
     ```json
     {
       "device_id": "nm_...",
       "pin_hash": "e3b0c44298fc1c14...",
       "public_key": "<base64_ed25519_pubkey>"
     }
     ```

4. **云端验证与下发 Token**：
   AgentMate 后端验证 `pin_hash` 是否匹配。如果匹配，生成 `access_token`，并通知端侧。
   - 发送至：`agent/{device_id}/pairing/success`
     ```json
     {
       "device_id": "nm_...",
       "user_id": "mock_user",
       "token": "nm_token_..."
     }
     ```
   端侧收到 Token 后，将其写入 `~/.nanobot/workspace/.keys/pairing_info.json`。

### 3.2 阶段二：绑定后的租户隔离通信 (Operational Phase)

配对成功后，NanoMate 将重启或刷新订阅，进入正式工作状态。此时通信严格遵循 `tenant/{user_id}/...` 的隔离规范。

1. **端侧重新订阅**：
   NanoMate 携带 `user_id`，订阅自己所属租户的私有信箱：
   - 监听：`tenant/{user_id}/nanomate/{device_id}/inbox` （接收专属命令）
   - 监听：`tenant/{user_id}/nanomate/all/inbox` （接收租户内广播）
   - 监听：`tenant/{user_id}/nanomate/{device_id}/probe/request` （接收健康检查请求）
   - 监听：`tenant/{user_id}/nanomate/{device_id}/probe/cloud_response` （接收云端健康检查响应）

2. **端侧上线广播与状态同步 (Handshake)**：
   每次连接成功，NanoMate 会向云端发送握手包，上报自己的公钥。
   - 发送至：`tenant/{user_id}/agentmate/handshake`
   - **云端状态兜底**：AgentMate 后端收到此握手包后，除了记录端侧公钥外，还会通过异步调度将该设备在数据库中的状态主动更新为 `online`，并回复 `handshake_reply` 包含云端自身的公钥。

3. **任务下发与执行回调**：
   - **下发指令**：AgentMate 云端将任务发送到端侧的 inbox：`tenant/{user_id}/nanomate/{device_id}/inbox`
   - **执行回调**：端侧执行完毕后，将结果（通过私钥签名防篡改）发送到云端的回调频道：`tenant/{user_id}/agentmate/callback`

---

## 4. 前后端代码分布说明

### 4.1 云端 (AgentMate)
- **MQTT 服务初始化与线程安全**：`backend/app/services/mqtt.py`。管理全局的 `paho-mqtt` 客户端，处理与 Broker 的连接，订阅所有租户的 `handshake`、`callback`、`presence` 和 `pairing/response` 频道。由于 MQTT 运行在独立线程，服务会在 FastAPI 的 `lifespan` 阶段（主线程）主动捕获 `asyncio.get_running_loop()`，以便在收到回调时（如 `update_device` 数据库状态更新、WebSocket 消息广播）能使用 `asyncio.run_coroutine_threadsafe` 将异步任务安全地派发回主事件循环执行，避免因“找不到当前循环”而崩溃。
- **配对业务逻辑**：`backend/app/api/v1/endpoints/nanomates.py`。接收前端的设备绑定请求，生成 Nonce，发送 Challenge 到公共频道。
- **状态通知**：验证成功后，通过 WebSocket `WSManager` 将绑定成功状态 (`pairing_success`) 实时推送到 AgentMate 的前端页面。

### 4.2 端侧 (NanoMate)
- **通道插件**：`nanomate_ext/channels/agentmate.py`。
  - 核心逻辑：拦截底层的 Event Bus，将事件序列化后通过 MQTT 发送。
  - 动态修补：使用 `patch_all()` 将自身无侵入式地注入到 `nanobot` 核心中。由于 `nanobot` 的入口保护，必须通过 `run_nanomate.py` 启动网关，确保补丁生效。
  - 传输层自适应：根据配置智能识别 TCP / WS，剥离 `ws://` 等协议头，启用对应传输协议。
- **安全拦截器 (HITL)**：配合通道，防止云端下发的危险命令直接执行。
- **通信状态上报**：将 MQTT 连接状态实时写入本地 `channel_status.json`，供 NanoMate 的本地 Web 管理后台读取展示。

---

## 5. MQTT 通信协议详细规格

### 5.1 配对阶段 (Pairing Phase)

| 主题 (Topic) | 方向 | 说明 | 载荷内容 (Payload) |
| :--- | :--- | :--- | :--- |
| `agent/{device_id}/pairing/request` | 云 -> 端 | 下发配对挑战 (Nonce) | `{"nonce": "...", "user_id": "...", "device_id": "..."}` |
| `tenant/{user_id}/agentmate/pairing/response` | 端 -> 云 | 提交 PIN Hash 验证 | `{"device_id": "...", "pin_hash": "...", "public_key": "..."}` |
| `agent/{device_id}/pairing/success` | 云 -> 端 | 下发 Device Access Token | `{"device_id": "...", "user_id": "...", "token": "..."}` |

> **安全逻辑**：`pin_hash = SHA256(nonce + device_pairing_pin)`。`pairing_pin` 仅存在于端侧本地和用户视野中，云端不持久化存储 PIN。

### 5.2 运行阶段 (Operational Phase)

| 主题 (Topic) | 方向 | 说明 | 载荷内容 (Payload) |
| :--- | :--- | :--- | :--- |
| `tenant/{user_id}/nanomate/{device_id}/presence` | 端 -> 云 | 存活状态 (LWT) | `"online"` 或 `"offline"` (Retained) |
| `tenant/{user_id}/agentmate/handshake` | 端 -> 云 | 密钥交换 (E2EE 初始化) | `{"device_id": "...", "msg_type": "handshake", "public_keys": {"sign": "...", "enc": "..."}}` |
| `tenant/{user_id}/nanomate/{device_id}/inbox` | 云 -> 端 | 指令下发/握手回复 | `{"task_id": "...", "sender": "agentmate", "msg_type": "task", "encrypted_content": "...", "signature": "..."}` |
| `tenant/{user_id}/nanomate/all/inbox` | 云 -> 端 | 租户内全局广播 | 与 inbox 载荷格式相同 |
| `tenant/{user_id}/agentmate/callback` | 端 -> 云 | 任务结果或进度回调 | `{"task_id": "...", "sender": "nm_...", "receiver": "agentmate", "msg_type": "reply", "encrypted_content": "...", "signature": "..."}` |

> **消息类型 (msg_type) 扩展说明**：
> - `reply`: 最终执行结果。云端收到后会触发 LLM 总结并回复用户。
> - `progress`: 中间进度上报（如终端日志、步骤提示）。云端收到后仅通过 WebSocket 实时推送到前端展示，不触发 LLM 总结，避免重复语音。

> **加密说明**：`encrypted_content` 是使用对方公钥加密后的 JSON 载荷；`signature` 是发送方对自己原始载荷的 Ed25519 签名。


### 5.3 监控与探测 (Monitoring Phase)

| 主题 (Topic) | 方向 | 说明 | 载荷内容 (Payload) |
| :--- | :--- | :--- | :--- |
| `tenant/{user_id}/nanomate/{device_id}/probe/request` | 云 -> 端 | 发起实时探测 (Probe) | `{"probe_id": "...", "timestamp": 17...}` |
| `tenant/{user_id}/nanomate/{device_id}/probe/response` | 端 -> 云 | 回复探测与系统状态 | `{"probe_id": "...", "device_id": "...", "status": "online", "system_info": {"os": "...", "cpu_count": 8, "disk_free_gb": 100, ...}}` |
| `tenant/{user_id}/agentmate/probe/request` | 端 -> 云 | 端侧探测云端是否在线 | `{"probe_id": "...", "device_id": "...", "timestamp": 17...}` |
| `tenant/{user_id}/nanomate/{device_id}/probe/cloud_response` | 云 -> 端 | 云端回复探测请求 | `{"probe_id": "...", "status": "online", "cloud_info": {"service": "AgentMate Cloud API", "version": "1.0.0", "timestamp": 17...}}` |
