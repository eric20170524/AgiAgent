# Avatar 与 NanoMate：功能现状与设计思路

本文档总结了当前 AGI Agent 系统中 **Avatar (云端数字分身)** 与 **NanoMate (边缘执行智能体)** 的已实现功能及核心设计思路，为构建 Avatar 社交网络提供技术基石。

## 1. 核心架构：云端分身与边缘代理的二元论

系统采用“云端大脑 + 边缘手臂”的架构：
- **Avatar (AgentMate):** 部署于云端，作为用户的“数字面具”和“策略中枢”。它负责托管视觉形象 (Live2D)、语音合成 (TTS)、长期规划，并作为公网上的唯一身份标识。
- **NanoMate:** 部署于用户本地设备（Mac/PC/服务器），作为“物理触手”和“隐私守卫”。它负责文件操作、本地脚本运行、环境感知，并根据用户预设的 RBAC 策略拦截或执行云端指令。

### 1.1 网络架构与通信拓扑

为解决边缘节点（NanoMate）通常位于局域网 NAT 背后且缺乏公网 IP 的问题，系统设计了基于公网 MQTT Broker 的星型/发布-订阅（Pub/Sub）网络拓扑：

1. **公网消息总线 (MQTT Broker):** 
   - 部署在公网的中心化/半中心化节点（如 EMQX/NanoMQ），通过 MQTTS (TLS) 提供安全的实时消息转发服务。
   - 它是纯粹的通道，不存储数据，由于 E2EE 的存在，Broker 无法解密载荷内容。
2. **主动长连接 (NAT 穿透):** 
   - 无论 NanoMate 部署在家庭网络还是企业内网，它在启动时都会**主动向上**建立连接（Outbound）至公网 Broker，从而天然穿透防火墙。
3. **基于租户的 Topic 隔离 (Tenant ACLs):** 
   - 采用严格的命名空间隔离机制。设备配对成功后，只能订阅和发布至 `tenant/{user_id}/...` 路径。
   - 例如，云端下发任务的寻址路径为：`tenant/{user_id}/nanomate/{device_id}/inbox`。
   - NanoMate 异步回调云端的路径为：`tenant/{user_id}/agentmate/callback`。
4. **端云协同链路:** 
   - **Frontend <-> AgentMate:** 通过 WebSocket 保持双向流式通信（用于界面更新、Live2D 驱动）。
   - **AgentMate <-> MQTT <-> NanoMate:** 通过 MQTT 协议下发结构化意图（Intent）及回收执行结果。执行结果传回后，会唤醒云端 LLM 进行摘要汇总，再通过 WebSocket 推送给前端。

---

## 2. 已实现功能清单

### 2.1 Avatar (表现层与交互)
- **Live2D 动态渲染:** 支持 `.model3.json` 格式的实时渲染，具备呼吸、眨眼等基础动效。
- **情感/动作驱动:** 能够根据 LLM 输出的情感标签（如 `joy`, `sadness`, `anger`）切换 Live2D 表情和动作触发。
- **语音同步 (Lip-sync):** 集成 TTS 引擎，支持音频驱动的口型同步，让 Avatar “开口说话”。
- **多端一致性:** 无论通过 Web 还是移动端接入，用户看到的 Avatar 状态与记忆保持高度同步。

### 2.2 NanoMate (执行层与隐私)
- **主动长连接 (Outbound Connection):** 通过 MQTT 协议主动连接公网 Broker，绕过复杂的局域网防火墙和 NAT 限制。
- **去中心化身份 (DID):** 每台 NanoMate 在启动时生成 Ed25519 密钥对，DID 由公钥衍生，不依赖中心化注册。
- **安全配对 (Secure Pairing):** 采用 6 位 PIN 码 + Nonce 挑战响应机制，确保设备只能被其合法所有者绑定。
- **分层记忆机制:**
  - **L1 Profile:** 存储用户核心偏好和硬性规则（如“禁止访问金融文件夹”）。
  - **L2 Vector DB:** 存储情景记忆和决策历史，支持相似度检索。
  - **L3 Audit Log:** `HISTORY.md` 记录所有操作流水，供人类回溯。

### 2.3 A2A 通信与安全
- **结构化消息协议:** 定义了标准的 JSON 帧头（`task_id`, `sender`, `receiver`, `msg_type`）。
- **端到端加密 (E2EE):** 基于 X25519 协商会话密钥，确保 A2A 的 Payload 在云端 Broker 处不可见。
- **数字签名验证:** 每条发往云端或从云端收到的指令均经过 Ed25519 签名，防篡改、防伪造。
- **RBAC 前置拦截器:** 在 NanoMate 内部实现的中间件，能在 LLM 唤醒前自动处理符合白名单的请求（Auto-Accept）或拒绝非法请求（Auto-Reject）。

---

## 3. 核心设计思路

### 3.1 隐私第一 (Privacy by Design)
所有的敏感原始数据（本地文件、私钥、原始生物特征）绝不离开 NanoMate 的物理边界。Avatar 只接收处理后的结构化结果或执行摘要。

### 3.2 结构化意图路由
Agent 之间不推荐使用纯自然语言交互。我们倾向于将意图 (Intent) 结构化（例如：`schedule_meeting` 代替 "帮我约个会"），以便于拦截器进行精确的规则比对和冲突检测。

### 3.3 人机在环 (Human-in-the-loop, HITL)
对于高风险操作（Level 3），NanoMate 会挂起任务并通过本地通知或弹窗征求人类许可。这种“拒绝默认”的设计确保了系统的安全性。

### 3.4 异步协同
利用 MQTT 的发布/订阅模型，Agent 之间的协作是异步且解耦的。一个 Avatar 可以同时指挥分布在不同地理位置的多台 NanoMate，也能与其他用户的 Avatar 发起异步会话。

---

## 4. 迈向社交网络：后续设计思考
1. **身份名片 (Digital Business Card):** Avatar 需要一套公开的“名片”协议，允许在加密隧道建立前展示基本信息、社交偏好和开放的 API 能力。
2. **共识协议:** 当两个 Avatar 协作时，如何基于各自 NanoMate 的记忆达成决策共识？
3. **社交激励:** 引入算力或 Token 激励机制，使 A2A 的技能交换具备经济可行性。
