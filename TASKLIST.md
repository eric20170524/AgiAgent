# Multi-Agent 协作与 Human-in-the-loop (AgentMate & NanoMate 通信) TODO

## 第一阶段：MVP 实现方案 (基础设施与核心流程)

### 1. 架构与基础设施
- [x] **公网消息中枢 (Public Message Broker) 搭建**：
  - 采用 MQTT 协议作为核心通信层。
  - 使用 NanoMQ 搭建轻量级消息代理服务。MVP 阶段可先使用自建 Broker (`www.chuangyi.chat`) 验证，后续使用 Docker 部署私有服务。
- [x] **通信安全基线保障**：
  - 强制使用 TLS 加密连接 (MQTTS/WSS)，杜绝明文传输。
  - Broker 端增加身份鉴权机制 (JWT 或预设 API Key)，防止恶意连接与监听。
  - 建立基础的数据脱敏策略，避免 Payload 中传输高敏感个人隐私信息。

### 2. 核心协议与寻址设计
- [x] **统一 A2A 消息协议 (JSON)**：设计标准的 JSON 消息体格式，至少包含 `task_id`, `sender`, `receiver`, `msg_type` (request, reply, ask_confirm, confirm_result), `content`。
- [x] **Topic 路由设计**：基于发布/订阅模型设计 MQTT Topic，例如每个 Agent 订阅自己的独立收件箱 `agent/{agent_id}/inbox`。
- [x] **全局唯一 ID 生成**：为部署在本地的 NanoMate 生成唯一的 Agent ID（基于硬件信息 + 时间戳绑定）。

### 3. AgentMate (云端管理者/智能分身) 功能开发
- [x] **管理与归属模型 (Device Registry)**：
  - 在 `models.py` 中新增 `NanoMateDevice` 模型，建立 `User/Agent -> 1:N -> NanoMate` 的从属绑定关系。
  - 记录设备的基础信息 (ID, 归属者, 名称)、能力标签 (Capabilities) 与在线状态 (心跳)。
- [x] **“指挥官”视野 (Context Injection)**：
  - 在 LLM 接收人类指令前，动态获取该用户当前所有在线的 NanoMate 列表及其能力，并将其作为上下文注入到 System Prompt 中。
- [x] **核心工具注册与分发 (Function Calling)**：
  - `list_online_nanomates()`: 供云端 LLM 查询当前在线的可用端侧设备及其状态。
  - `dispatch_task_to_nanomate(device_id, intent, task_payload)`: 核心下发工具。将具体的结构化任务发送给指定的 NanoMate。
  - `broadcast_task(intent, task_payload)`: 广播工具，让所有在线的 NanoMate 同时执行某项任务。
  - `send_message_to_agent(target_agent_id, message)`：向外部 NanoMate 或其他分身发送消息。
  - `reply_to_human(human_id, message)`：向人类用户汇报结果。
- [x] **通信路由与异步回调机制**：
  - **调度链路**：将下发的指令打包为 JSON 并发布到特定的 MQTT Topic (例如 `user/{user_id}/nanomate/{device_id}/inbox`)。
  - [x] **聚合链路 (回调)**：监听端侧 NanoMate 执行完毕后的回调 Topic (例如 `user/{user_id}/agentmate/callback`)，唤醒云端大模型汇总执行结果。

### 4. NanoMate (本地/端侧 Agent) 功能开发
- [x] **主动长连接机制 (Outbound)**：NanoMate 启动时主动连接云端 MQTT Broker 并保持长连接，绕过局域网防火墙/NAT限制。
- [x] **工具调用 (Function Calling) 支持**：
  - [x] `ask_human_for_decision(human_id, message, options)`：向本地主人发起决策请求（弹窗/通知等交互界面）。
  - [x] `reply_to_agent(target_agent_id, message)`：处理完毕后，回复云端或其他 Agent。

---

## 第二阶段：进阶与演进路线 (结构化、自动化与分层记忆)

### 1. 结构化 A2A 通信
- [x] **意图协议代替自然语言**：定义标准化的 API Payload (如 `intent`, `time`, `participants` 等)，Agent 之间底层直接通过解析 JSON 并对比本地数据状态进行决策，减少 Token 消耗与幻觉，仅在必要时打扰人类。

### 2. 分层记忆机制 (Hierarchical Memory)
- [x] **核心工作记忆 (Profile) 提取**：拆分现有 `MEMORY.md`，将主人的固定偏好、习惯与底线原则存入专用 `profile.json`，每次全量注入 System Prompt。
- [x] **长期情景记忆 (Vector DB) 集成**：引入轻量级本地向量库（如 `chromadb` 或本地 Faiss 实现）。
- [x] **记忆挤水与向量化重构**：修改 Memory Consolidation，将历史摘要不仅追加到 `HISTORY.md`，同时向量化存入 Vector DB。提供 `search_history` 工具供主动召回。

### 3. RBAC 前置拦截器 (Pre-flight Interceptor)
- [x] **拦截中间件开发**：在 `channels/agentmate.py` 与主 Agent 循环之间插入拦截层。
- [x] **意图向量检索**：将云端结构化请求转化为查询，在 Vector DB 和 Profile 中快速检索相关偏好。
- [x] **自动化授权判定 (Rule Evaluation)**：基于检索结果与内置权限矩阵进行判定：
  - **Level 1 (Auto-Accept)**：完全符合白名单或偏好，拦截器直接调用 MQTT 回复同意，不唤醒大模型。
  - **Level 2 (Auto-Reject)**：明确冲突（如午休），拦截器直接回复拒绝。
  - **Level 3 (Require Human)**：高危或不确定操作，放行至主 Agent，走 HITL 弹窗决策。

### 4. 去中心化与极致隐私保护
- [ ] **去中心化身份 (DID)**：引入公私钥签名验证，建立连接前校验对方 Agent 身份真实性。
- 
- [ ] **端到端加密 (E2EE)**：A2A 通信内容使用类似 Signal 协议进行端到端加密，确保云端 Broker 无法窥视数据内容。

## 第三阶段：替换公共 MQTT Broker 为自建 NanoMQ
- [x] 将所有 `broker.emqx.io` 替换为 `www.chuangyi.chat`
- [x] 检查并更新 NanoMate 的连接配置
- [x] 修复频道 AgentMate 无法开启和编辑的问题

## 第四阶段：AgentMate 频道修复
- [x] 修复 AgentMate 频道无法开启和编辑的问题
    - [x] 分析后端日志，定位 `GET /api/v1/nanobot/channels/agentmate` 500 错误的根本原因。
    - [x] 找到处理 `agentmate` 频道配置的后端代码。
    - [x] 修复导致频道加载失败的 Bug。
    - [x] 验证修复，确保频道可以在 AgentMate 用户界面中正常启用和编辑。

## 第五阶段：AgentMate 频道 UI 开关修复
- [x] 分析“页面上 频道AgentMate 开关无法点击”的根本原因。
- [x] 在 `nanobot channels status` CLI 命令输出中补充对 `Matrix` 和 `AgentMate` 通道状态的打印 (`NanoMate/nanobot/cli/commands.py`)。
- [x] 验证修复，确保在前端可以正常响应开关状态并持久化。

## 第六阶段：NanoMate 核心架构文档更新
- [x] 将 NanoMate 的最新设计思想“核心库依赖化 + 插件化扩展”更新至 `NanoMate/doc/Nanobot.md`。
- [x] 更新设计原则，阐明框架基础能力（Agent, Memory, Bus）与外围业务定制（Channels, Providers, Tools）的解耦分离，以及如何利用 `nanomate_ext/` 目录进行无侵入式的扩展开发。
- [x] 确保文档中对组件职责（例如核心代码与插件配置的划分）描述清晰、规范。

## 第七阶段：重塑设计原则（修复硬编码侵入核心库问题）
- [x] **撤销对核心库的破坏**：完全回退 `NanoMate/nanobot/cli/commands.py` 中的修改。遵循 "Core as a Dependency" 准则，保证核心基础库（CLI/Agent/Config等）对具体业务（如 AgentMate 插件通道）完全无感知。
- [x] **重构 UI Backend 适配层**：修改 `NanoMate/backend/app/services/nanobot/__init__.py` (业务服务层)。
  - 重写 `channels_status()`：弃用“解析 CLI 终端打印输出”的老旧逻辑，改为直接加载 `config.channels` 并利用反射 (`model_fields`) 动态组装开关状态。
  - 重写 `channel_get()` 和 `channel_update()`：彻底移除内部写死的 `channel_map` 字典映射，改为基于 Pydantic 字段名称的动态匹配。
- [x] 验证修复：前端依然可以正常感知所有插件通道（包含 AgentMate 等）并触发开关控制，同时保证了底层核心库源码真正实现了与业务完全解耦。
