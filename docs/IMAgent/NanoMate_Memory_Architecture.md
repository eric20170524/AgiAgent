# NanoMate 分层记忆架构设计与 RBAC 前置拦截计划

基于 NanoMate 现有的双层文件记忆系统（`MEMORY.md` 全量上下文 + `HISTORY.md` 纯文本追加）以及业界先进的 **分层记忆机制 (Hierarchical Memory)**，为了实现高效的“Multi-Agent 协作与个性化前置拦截”，制定以下重构与演进计划。

## 一、 分层记忆架构设计 (Hierarchical Memory)

我们将 NanoMate 的记忆系统重构为更接近人类认知模型的三层架构，既保留了纯文本可解释性强的优点，又引入了结构化和向量化的高效检索。

### 1. 第一层：核心工作记忆 / 偏好画像 (Profile & Habits) —— **高频极速访问**
*   **介质**：本地纯文本文件（推荐升级为 `profile.json` 或约定格式的 `MEMORY.md` 头部区块）。
*   **内容**：主人的基本信息、性格偏好、固定习惯（如“午休时间”、“对外正式语气”）、核心原则（如“绝不自动同意资金转账”）。
*   **使用方式**：**全量加载**，每次 Agent 唤醒时无条件注入 System Prompt。这保证了 Agent 始终具有稳定的人设和底线。
*   **更新机制**：赋予 NanoMate `update_profile` 工具。当在长期交互中发现主人明确表达了新的长期偏好时，Agent 自动调用工具修改此文件。

### 2. 第二层：短期记忆 / 上下文 (Short-term Context) —— **滑动窗口管理**
*   **介质**：现有的 `session` 内存管理机制（基于 JSON/SQLite 存储近期记录）。
*   **内容**：最近几天的对话内容、正在进行中的跨端协同任务状态。
*   **使用方式**：**按滑动窗口传递**（如保留最近 10-20 轮对话），保证多轮沟通的连贯性。
*   **更新机制**：原有的 Session Manager 直接负责追加和截断。

### 3. 第三层：长期情景记忆与知识库 (Episodic Memory & KB) —— **向量检索与兜底日志**
*   **介质**：
    1.  **纯文本日志兜底**：现有的 `HISTORY.md`，用于人类审查和基础的 `grep` 搜索。
    2.  **轻量级本地向量库 (Vector DB)**：如 `chromadb` 或简单的本地 Embedding + Faiss 索引。
*   **内容**：所有的历史对话摘要、过去完成的复杂决策过程、结构化的授权规则明细。
*   **使用方式**：**平时不加载**。
    *   **被动检索**：作为前置拦截器（Interceptor）的知识源。
    *   **主动检索**：赋予 Agent `search_history` 工具。当 Agent 发现当前任务需要参考历史经验时，主动去召回相关片段。

---

## 二、 RBAC 前置拦截器设计 (Pre-flight Interceptor)

这是实现 NanoMate 作为“隐私守护者”和“过滤网”的核心机制。我们不在主 Agent 循环中处理所有请求，而是在消息入口处增加一个极轻量的中间件。

**执行流程：**

1.  **消息接收**：`AgentMateChannel` 收到来自云端的 MQTT 消息（例如：`{"intent": "schedule_meeting", "time": "14:00"}`）。
2.  **意图提炼与快速检索**：
    *   拦截器提取关键信息，转换为 Query（如 "meeting at 14:00"）。
    *   去第一层的 `Profile` 和第三层的 `Vector DB` 中快速召回相关的偏好或历史决策。
3.  **规则匹配与决策 (Rule Evaluation)**：
    *   将召回的信息和当前请求，送入一个**极其轻量、快速、低成本**的本地判别逻辑（可以是硬编码规则，或者是一个专门做分类的本地小模型/快速 API 调用）。
    *   判定选项：
        *   🔴 `AUTO_REJECT`（明确冲突，如在午休时间）：拦截器**直接**通过 MQTT 发送 `reply_to_agent`，拒绝请求。主 Agent 不被唤醒。
        *   🟢 `AUTO_ACCEPT`（明确白名单，如内部同事）：拦截器**直接**发送同意回复，并可选择静默通知人类。
        *   🟡 `REQUIRE_HUMAN`（敏感、高危或无明确规则）：拦截器放行。消息进入主 Agent `loop`，主 Agent 根据内置的高危操作检测（HITL），主动调用 `ask_human_for_decision` 弹窗询问人类。

---

## 三、 实施步骤 (Phase 2 TODOs)

1.  **记忆分层重构**
    *   拆分现有的 `MEMORY.md` 逻辑，建立明确的 `Profile` 加载机制。
    *   实现 `update_profile` 工具，替代原有的全局重写工具。
2.  **本地向量库引入**
    *   选型并集成极轻量的本地向量库。
    *   改造现有的 `consolidate` (记忆挤水) 逻辑：摘要不仅写入 `HISTORY.md`，同时将其 Embedding 并 Upsert 到向量库。
    *   提供 `search_history` 向量检索工具供主 Agent 调用。
3.  **前置拦截器 (Interceptor) 开发**
    *   在 `channels/agentmate.py` 与 `agent/loop.py` 之间插入拦截层。
    *   实现意图与本地记忆的快速比对逻辑。
    *   实现拦截后的快捷响应通道（绕过大模型复杂思考流程）。
4.  **RBAC 权限配置**
    *   在 `Profile` 或配置文件中定义标准的 Level 1/2/3 权限分级矩阵。