# 数字分身社交 MVP：真身即 Avatar 的极简架构蓝图

## 1. 核心愿景与设计哲学 (Vision & Philosophy)

本 MVP 旨在通过“云端大脑 (AgentMate) + 边缘手臂 (NanoMate)”的二元架构，构建一个兼具极致交互力与绝对隐私安全的数字社交名片。在这次迭代中，我们确立了一个至关重要的底层认知：**“真身即 Avatar，NanoMate 是纯粹的无头机械臂”**。

### 1.1 核心设定：Avatar IS the Human
*   **AgentMate (大脑/嘴巴)**：它既是平时自动应答的 AI 分身，也是主人亲自上线时的“数字肉身”。访客与 Avatar 交流时，不需要关心屏幕背后是 AI 在生成回复，还是真人正好切过来接管了键盘。
*   **NanoMate (无头机械臂)**：它是纯粹的执行层。它只负责干活（比如读取本地文件、部署代码）。**NanoMate 根本不参与任何“人与人的社交交流”**，外部世界也不知道它的存在。

### 1.2 门面模式 (The Facade Pattern) 的绝对主导
*   **对外隔离**：第三方访客或外部 Agent 永远只与 AgentMate 交互。
*   **对内授权**：NanoMate 仅响应来自其配对 AgentMate 的加密意图。所有的物理操作请求都是 AgentMate 出于业务需要，主动向自己的 NanoMate 发起的“内政”通信。

---

## 2. 核心业务流 (Workflows)

基于上述哲学，MVP 阶段的核心交互路径变得极其清晰：

### 场景 A：日常接待 (Routine Chat)
*   访客在 H5 页面输入文字或语音。
*   WebSocket 将意图发送至 AgentMate。
*   AgentMate 利用云端大模型与公开的个人知识库闭环处理，生成拟人回复。
*   AgentMate 将 TTS 音频与 Live2D 动作指令推送给前端展示。
*   *【特点】*：全程极低延迟，纯云端处理，NanoMate 完全不参与。

### 场景 B：访客留言与真身接管 (Human Intervention)
*   访客触发特定意图（如点击“给主人留言”）。
*   AgentMate 将该会话标记为 `needs_attention`，并礼貌回复访客：“我已经给主人留言了，他上线后会第一时间看到。”
*   **真身接管**：主人登录 AgentMate 的 Web 工作台 (Dashboard)，在消息列表中看到了访客的留言。
*   主人直接在工作台输入回复，AgentMate 将这段文字作为 Avatar 的口吻（或带有 `[REAL HUMAN]` 前缀）通过 WebSocket 推送给访客。
*   *【特点】*：不需要通过 NanoMate 在主人的物理机上弹窗。主人的接管体验就像回复微信公众号后台的粉丝留言一样自然，安全且逻辑自洽。

### 场景 C：主从协同工作 (Working with NanoMate - 非访客可见)
*   **创作者视角**：当主人在 AgentMate 工作台需要处理本地任务（例如：“帮我扫描一下电脑里的大文件”）时。
*   AgentMate 向底层的 NanoMate 发发 MQTT 结构化指令。
*   NanoMate 在物理机上默默执行，将结果回传给 AgentMate。
*   *【特点】*：这属于 A2D (Agent-to-Device) 的私有协议，访客完全不感知。

---

## 3. 技术规格与接口对齐 (Technical Alignment)

### 3.1 访客端 (VisitorCard H5)
移除所有不合理的“物理探针”越权按钮（如偷窥屏幕），改为符合正常社交边界的意图：
```json
{
  "event": "visitor_input",
  "payload": {
    "type": "text", 
    "content": "帮我带句话",
    "intent_override": "leave_message"
  }
}
```

### 3.2 纯净的 NanoMate
NanoMate 被剥离了“弹窗客服”的戏份。其 `task_runner.py` 和 `interceptor.py` 仅保留真正属于“物理执行”的工具（如文件读取、脚本执行），不再硬编码任何与“社交接待”或“物理偷窥”相关的花哨功能。

---

## 4. 极致交互演示剧本 (The Demo Script)

### 🎭 场景一：初次见面（云端极速社交）
*   **访客**：发送“你好，介绍下你自己”。
*   **分身**：Live2D 招手，极速播放 TTS 语音：“嘿！我是 XXX 的数字孪生。他是个代码发烧友，我是他的公网代言人。”
*   **看点**：展示毫秒级延迟与丝滑动效，纯云端闭环。

### 📩 场景二：给主人留言 (Asynchronous Social)
*   **访客**：点击按钮 **[Leave a Message]**。
*   **分身**：表情转为开心，提示“I've left a note for my master. He'll see it in his dashboard when he logs in!”
*   **看点**：展示得体的边界感，符合 Facade 架构下的社交礼仪。

### ⚡ 场景三：真身降临 (God Mode via AgentMate)
*   **幕后**：主人登录了 AgentMate 工作台，看到了该会话，直接敲下：“你好，我是本人，刚好在线，找我有什么事吗？”
*   **分身**：形象切换为严肃状态，通过 WebSocket 实时向访客输出 `[REAL HUMAN]: 你好，我是本人，刚好在线，找我有什么事吗？`
*   **看点**：全场高潮。展示了主人如何跨越地域，无需安装任何本地客户端，只要登录 AgentMate 就能直接安全接管公网分身的震撼力。

---

## 5. 架构升级：Agent 与 NanoMate 的显式绑定与多端调度 (Device Routing)

随着应用场景的深入，一个用户可能拥有多个分身（如“工作助理”、“生活管家”），同时也拥有多台物理设备（如“公司电脑”、“家里NAS”）。为此，系统在架构上引入了显式的多对多映射与精准调度机制。

### 5.1 显式绑定关系 (Explicit Binding)
*   **1:N:M 架构映射**：1 个用户可以创建 N 个 AgentMate（数字分身），并可以接入 M 台 NanoMate（边缘设备）。
*   **按需精细化分配**：用户在配置某个 Agent 时，必须**显式勾选**该 Agent 可以调动哪些 NanoMate 设备。
    *   *示例*：工作助理仅关联 `工作电脑 (DID: Mac-Work)`；生活管家关联 `工作电脑` 和 `家庭 NAS (DID: Home-Pi)`。
    *   *安全意义*：这种显式的关联关系确保了特定属性的分身无法越权控制不相关的私人物联网设备，实现了物理维度的权限硬隔离。

### 5.2 标签化能力与大模型上下文感知 (Tags & Context Injection)
*   **设备能力标签 (Capabilities)**：每台 NanoMate 注册时允许自带特征标签，例如 `[printer]`, `[work_env]`, `[macos]`。
*   **动态视野注入**：当云端 Agent 面临复杂的跨端任务时（例如：“帮我查工作电脑的日程，并在家里打印”），后端服务会在唤醒 LLM 前，将该 Agent **已授权绑定且当前在线的 NanoMate 列表及其标签**自动注入到 System Prompt 中。
*   **精准路由调用**：大模型基于这些上下文，结合自身的规划能力（Planning），调用专属调度工具 `dispatch_task_to_nanomate(device_id, task_payload)`，将子任务精确路由到对应的物理设备执行。

### 5.3 跨网络通信与事务状态管理 (MQTT & Transaction)
*   **中心路由长连接**：为了穿透局域网 NAT，NanoMate 启动时会主动向公网的 MQTT Broker 发起长连接（如 WSS 隧道），并订阅属于自己的租户级私有信箱（`tenant/{user_id}/nanomate/{device_id}/inbox`）。
*   **聚合回调 (`process_agent_callback`)**：当多台 NanoMate 异步执行完各自的任务（并在本地通过了前置风控拦截器 HITL 的审核）后，它们会使用本地私钥对结果进行签名，并将结果发布到云端的 `callback` 频道。AgentMate 后端监听到回调后，将**再次唤醒**云端 Agent 综合多端执行结果，最终向用户做闭环状态的统一汇报。