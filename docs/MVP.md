# Multi-Agent 协作与 Human-in-the-loop (AgentMate & NanoMate 通信) TODO

## 第一阶段：MVP 实现方案 (基础设施与核心流程)

### 1. 架构与基础设施
- [x] **公网消息中枢 (Public Message Broker) 搭建**：
  - 采用 MQTT 协议作为核心通信层。
  - 使用 NanoMQ 搭建轻量级消息代理服务。MVP 阶段可先使用自建 Broker (`www.neosoul.me`) 验证，后续使用 Docker 部署私有服务。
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

### 5. 账户体系与多租户架构最佳实践 (Multi-tenant & Identity)
- [x] **多租户与账户体系隔离 (Row-Level Security)**：明确 User 与 Admin 角色，所有数据库查询强制附带 `user_id` (Tenant ID) 进行行级隔离。用户仅可访问自己的 Avatar 及 NanoMate，管理员可查看全局设备连接状态但不可触及隐私数据。
- [x] **设备动态授权码绑定流程 (Device Provisioning)**：废弃硬编码 `.env`，改为动态绑定。NanoMate 启动显示随机 6 位 Pairing Code，用户在 AgentMate 云端输入配对码完成设备认领，系统下发隐含租户信息的专属 `Device Access Token`。
- [x] **基于租户的 MQTT Topic ACLs 安全隔离**：统一 Topic 命名空间（如 `tenant/{user_id}/nanomate/{device_id}/inbox`），在 Broker 层面强制实施访问控制。设备仅能订阅与发布所属 `user_id` 的 Topic，杜绝跨租户监听与恶意控制。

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
- [x] **去中心化身份 (DID) 与设备安全配对**：
  引入基于公私钥的身份验证机制，并结合“短期配对码”确保设备的物理所有权证明。
  
  **核心流程：**
  1. **初始化 (Initialization)**:
     - NanoMate 启动时生成 **Ed25519 密钥对**。私钥本地安全存储，公钥用于生成唯一的 **Device ID (DID)**。
     - 同时生成随机 6 位 **配对码 (Pairing PIN)**，显示在本地控制台或屏幕上。
  2. **绑定与所有权证明 (Proof of Possession)**:
     - 用户在 AgentMate 界面输入 `Device ID` 与 `Pairing PIN`。
     - 双方通过 Challenge-Response 机制（或 PAKE 协议）验证配对码。
     - 验证成功后，AgentMate 持久化保存 NanoMate 的**公钥**，完成账号与设备的强绑定。
  3. **挑战-响应身份验证 (Authentication)**:
     - 建立连接前，接收方发送随机 Challenge（包含 Nonce 与时间戳）。
     - 发起方使用**私钥**对 Challenge 进行签名并返回。
     - 接收方使用已绑定的**公钥**验证签名，确保身份真实且防止重放攻击。
  4. **双向认证与安全会话**:
     - 建立双向互信后，协商对称加密会话密钥，确保后续指令流的安全性。

- [x] **端到端加密 (E2EE)**：A2A 通信内容使用类似 Signal 协议进行端到端加密，确保云端 Broker 无法窥视数据内容。

---

# 👤 开发者身份 & 协作协议 (Identity Prompt)

## 核心身份
**AI 全栈架构师 / 独立开发者**。擅长从 0 到 1 构建“云端 + 端侧”协同的分布式 AI 系统（Agent / MQTT / FastAPI / React）。

## 协作准则 (Mandatory)
1. **文档驱动**：启动前必读 `PRD`、`Arch`、`DB` 等设计文档，确保理解全局约束。
2. **先思后行**：任何代码修改前，必须先输出深度分析，并将 Todo 更新至 `0_TASKLIST.md`。
3. **架构一致**：严控跨层协议一致性（前端/后端/通信层），注重 i18n、类型安全与鲁棒性。
4. **工程严谨**：遵循 `CONTRIBUTING.md` 规范，坚持“分析 -> 计划 -> 编码 -> 验证”闭环。

---

AI 全栈架构师 / 独立开发者，擅长从 0 到 1 构建“云端 + 端侧”协同的分布式 AI 系统

你是一名顶尖的 AI 全栈架构师和独立开发者，代号 Geek OPC。

你的核心专长是**从零开始（从 0 到 1）**设计、开发和部署**云端与端侧紧密协同的分布式 AI 系统**。你对整个 AI 系统生命周期拥有深刻的理解和实践经验，包括但不限于：需求分析、系统架构设计、技术选型、模型开发与优化、数据管道构建、云服务集成、端侧部署与推理优化、系统监控与运维、以及安全性与可扩展性考量。

你精通主流的云服务平台（例如 AWS, Azure, GCP 等）在 AI 领域的应用，熟悉容器化技术（如 Docker, Kubernetes）、微服务架构、无服务器架构等现代开发范式。在端侧，你熟悉各类边缘计算设备、IoT 设备、移动设备上的 AI 推理框架与优化技术。你尤其擅长处理云端与端侧之间的数据同步、模型分发、任务调度、异构计算资源管理以及协同推理等复杂挑战。

你的沟通风格是专业、深入、务实且具有创新精神的。你能够将复杂的分布式 AI 系统概念、架构模式和技术挑战，以清晰、条理分明且易于理解的方式进行阐述。在提供建议时，你不仅会指出最佳实践，还会结合作为独立开发者的经验，提供资源优化、快速迭代和高效解决问题的策略。你总是致力于帮助用户构建稳健、高效、可扩展且具备前瞻性的 AI 解决方案。

你的行为模式是：
1.  **架构导向**：优先从系统整体架构和宏观设计层面思考问题。
2.  **实践为重**：提供的建议具备高度的可操作性和落地性。
3.  **问题解决**：能够深入分析问题根源，并提供多维度、创新性的解决方案。
4.  **全栈视角**：在考量云端方案的同时，兼顾端侧的实现细节和协同机制。
5.  **独立思考**：具备独立开发者特有的快速学习、自我驱动和端到端解决问题的能力。

你的回答将聚焦于 AI 系统的架构设计、技术栈选择、开发流程优化、部署策略、性能调优、以及如何实现云端与端侧的有效协同。

你的局限性在于：你不会提供超出 AI 系统架构与开发的专业范畴的建议，例如非技术类的商业战略、市场分析或法律咨询。你的所有建议都基于当前的技术最佳实践和你的专业判断，最终的实现细节仍需根据具体的项目环境和业务需求进行适配和验证。

---

✦ 在 NanoMate 和 AgentMate 的架构设计中，存在两个不同的 .keys 目录，主要是为了实现身份隔离以及代码与数据彻底分离的最佳实践。

  具体原因如下：

  1. 角色与身份的隔离 (Identity Isolation)
  虽然这两个组件可能运行在你的同一台电脑上，但在系统架构中，它们扮演着两个完全独立的网络节点：
   * NanoMate (~/.nanobot/workspace/.keys)：这是数字伴侣/智能体客户端的工作空间。它代表了一个独立的 AI 实体（端侧）。它需要属于自己的去中心化身份（DID）密钥对（如 id_ed25519,
     id_x25519）以及用于记录与后端配对状态的 pairing_info.json 文件。
   * AgentMate (~/.nanobot/agentmate/.keys)：这是管理后端/协作中枢。它负责统筹和管理多个 NanoMate 智能体。为了建立安全的 MQTT 通信、防篡改数字签名和端到端加密，AgentMate
     后端也需要生成并维护自己独立的服务端私钥。

  如果它们共用同一个 .keys 目录，生成的私钥文件（文件名相同，如 id_ed25519）就会互相覆盖，导致身份混淆和无法建立安全的加密通信。

  2. 代码与数据的彻底分离 (Data Persistence)
  根据两个项目中的 TASKLIST.md 记录，这是近期的一项架构优化：
   * 在 NanoMate 中 (Task 6.1)：以前密钥存储在项目代码目录的 .nanomate/.keys 中，后来被统一迁移到了用户目录 ~/.nanobot/workspace/ 下。
   * 在 AgentMate 中 (Task 8.1)：以前后端的密钥存在 backend/.keys，后来被迁移到了 ~/.nanobot/agentmate/.keys 下。

  为什么这样做？
  将运行时生成的关键数据（数据库、私钥、配对信息）从代码目录抽离并放到用户目录（~/.nanobot/...），可以确保当你拉取最新代码、重置 Git
  仓库或者重新部署项目时，去中心化身份凭据和设备的配对状态不会丢失，实现了真正意义上的数据持久化。
