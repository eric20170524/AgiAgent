# NanoMate 产品说明书

## 1. 产品简介
**NanoMate** 是一个专为底层核心 AI Agent 引擎（基于 `nanobot`）打造的全功能 Web GUI 控制中心、API 网关及安全风控扩展层。

它的核心设计哲学是：**“核心引擎绝对不可变，业务逻辑外挂扩展”**。NanoMate 绝不直接修改底层的 `nanobot` 核心代码，而是通过无侵入式的 Monkey Patching 和扩展包（`nanomate_ext`），在保障核心引擎纯粹与可升级性的前提下，为用户提供一个现代化的可视化管理台、多端通信桥接以及企业级的人机协同（HITL）安全护栏。

## 2. 目标用户
- **AI 应用开发者与运营者**：解决底层 Agent 缺乏可视化管理界面的痛点，帮助其免除繁琐的 YAML/JSON 配置，通过 Web UI 一键管理多模型供应商（Providers）和多通信渠道（Channels）。
- **企业系统管理员**：满足对 AI Agent 运行安全的极致诉求，提供强大的 Human-in-the-loop (HITL) 审批流拦截机制，防范高危命令、敏感数据流出及破坏性操作。

## 3. 核心功能特性

### 3.1 现代化 Web 可视化控制台 (Dashboard)
- **多模型供应商管理 (Providers)**：支持可视化配置与切换主流大模型（如 OpenAI、Anthropic、Gemini、本地 vLLM 等）的 API Key 与 Base URL，自动遮罩敏感密钥。
- **定时任务中心 (Cron)**：可视化的定时任务调度台，轻松配置 Agent 的周期性提醒与后台处理任务。
- **流式对话与实时监控 (Chat & Monitor)**：内置类似终端体验的 Web Chat 界面，支持多会话管理与 Markdown 富文本流式渲染。侧边栏提供强大的网关状态监控与基于 Server-Sent Events (SSE) 的实时滚动日志大盘。

### 3.2 多渠道统一接入与桥接 (Omni-Channel Gateway)
- 一键配置并接入全球主流通信平台，涵盖：WhatsApp、Telegram、Discord、飞书 (Feishu)、钉钉 (DingTalk)、企业微信等。
- 针对 WhatsApp 等特殊协议，内置独立的 Node.js WebSocket Bridge，保证跨生态通信的极致稳定。

### 3.3 企业级安全风控与人机协同 (HITL)
- **高危操作拦截**：内置正则与语义风控拦截器。当 Agent 试图调用工具执行如 `rm`, `kill -9`, 敏感 SQL 删除、财务转移或隐私凭证泄露等操作时，执行将被立刻挂起。
- **人工干预流 (Human-in-the-loop)**：系统将高危操作推送至用户的 Web/通信端，只有当主人明确点击授权或回复 "Approve" (批准) 后，Agent 才会继续执行，否则立刻阻断。
- **前置意图预检 (Pre-flight Interceptor)**：来自云端的外部指令，将优先通过向量数据库进行用户历史偏好比对（AUTO_ACCEPT / AUTO_REJECT），自动放行安全习惯指令。

### 3.4 丰富的技能引擎与生态扩展 (Skills Store)
- **本地原生技能库**：内置专属氛围编程技能 `vibe-coder` 等，深度优化 Agent 处理本地代码工程的能力。
- **统一内置精选技能库**：将精选 OpenClaw 技能合并进 `nanobot_core/nanobot/skills`，为 Agent 提供开箱即用的搜索、数据处理、自动化脚本等能力，同时减少外部挂载和路径补丁。

### 3.5 去中心化身份与设备授权 (DID & Security)
- **设备指纹 (DID)**：系统为每台运行的 NanoMate 边缘设备生成独立的 Ed25519 非对称公私钥对，作为设备的唯一去中心化身份凭证。
- **云端配对码 (Pairing PIN)**：抛弃不安全的 `.env` 硬编码，采用动态设备授权 (Device Flow)。首次启动时，Web 界面将展示安全的 6 位 Pairing PIN，用户在云端认领后，端侧接收并持久化租户 `Access Token`，实现严格的多租户隔离与防篡改 MQTT 通信。

## 4. 架构概述
NanoMate 采用严格的单向依赖插件化架构：
`前端 Web UI (React 18 + Vite)` ➡️ `后端网关 (FastAPI)` ➡️ `业务扩展层 (nanomate_ext)` ➡️ `底层核心库 (nanobot_core)`

- **Web (前端)**：采用 Tailwind CSS 提供流畅且响应式的终端级界面体验。
- **Backend (后端)**：FastAPI 封装底层命令行，提供 REST API 和 SSE 流接口，管理子进程生命周期。
- **Ext (扩展层)**：负责核心拦截、记忆增强和专属 AgentMate MQTT 云端协同信道；通用技能由 `nanobot_core/nanobot/skills` 原生管理。

## 5. 快速上手指南

### 第一步：启动核心网关服务
在项目根目录运行以下命令以启动后台守护进程（包含通道监听、Cron 任务和 Heartbeat 服务）：
```bash
# 开发环境推荐
python run_nanomate.py gateway
```
*(如果是发布版本，请运行系统对应的 `start_mac.sh` 或 `start_win.bat` 脚本)*

### 第二步：访问 Web 控制中心
随后启动或访问前端服务，你将看到 NanoMate 的控制大盘。
- **配置 Providers**：在 Dashboard 中输入你的大模型 API Key（例如配置 OpenAI 或 Anthropic）。
- **设备配对**：在 AgentMate 通道配置上方，查看自动生成的 `6 位 Pairing PIN`，并在你的云端管理账号中完成设备认领。

### 第三步：交互与监控
- 点击进入 **Chat** 界面。
- 在下方输入框输入指令（支持 Shift+Enter 多行输入，Cmd+Enter 发送）。
- 如果触发耗时操作或文件修改，右侧日志面板 (Logs) 和对话框内 (Terminal) 将实时滚动反馈底层执行细节与思考过程 (`<think>` 标签折叠面板)。
- 若触发安全拦截，界面会弹出 `[Action Required]`，需审批后才继续执行。

---

# 在 NanoMate 的架构中，所有的上下文连贯性、记忆的长短期转换以及多端隔离，都是由底层 nanobot 的 Session 机制驱动的。

以下是 nanobot 中 Session 机制的核心实现逻辑：

1. 会话的身份标识 (Session Key)
在 nanobot_core/nanobot/bus/events.py 中，所有外部输入都被包装为 InboundMessage。每个消息都会生成一个唯一的
session_key，默认规则是 {channel}:{chat_id}。
 - 如果你在 Web 终端/本地命令行对话，默认 key 可能是 cli:direct 或 unified:default。
 - 如果你的 Agent 接入了 Telegram，key 可能是 telegram:123456789。
 - 如果通过 AgentMate 云端协同下发任务，key 可能是 agentmate:nm-9560...。
> 逻辑： AgentLoop 会根据这个 Key 自动实现多租户/多渠道的上下文物理隔离。不同的通道和用户在同时和 Agent
说话时，绝不会串线。

2. 会话的持久化存储 (JSONL 落地)
Session 管理器 (SessionManager) 实现在 nanobot_core/nanobot/session/manager.py 中。
 - 存储格式：每个 Session 被持久化为 ~/.nanobot/workspace/sessions/{key}.jsonl 文件（JSON Lines 格式）。
 - 结构：文件的第一行总是这个 Session 的 Metadata（包含创建时间、截断指针等），后面的每一行都是一条完整的消息（包括 user,
   assistant 甚至 tool 调用的中间结果）。
 - 优势：JSONL 格式支持流式追加写入（Append-only），Agent 每思考完一轮，只需在文件末尾追加几行即可，极大降低了本地 I/O
   开销，不需要引入复杂的 SQLite 数据库。

3. 会话的核心能力：动态上下文截断与“合法性边界”
不同于简单的“保存聊天记录”，大模型 API（尤其是 OpenAI 和 Gemini）对消息格式要求极其严格（比如 tool 结果必须紧跟在
assistant 之后，且同角色消息不能连续出现等）。

Session.get_history() 的实现非常精妙：
 - Token 预算防爆 (Consolidation)：后台有一个异步的 Consolidator 机制。当 .jsonl 文件里的对话越来越长，超过了大模型（如
   128K 或 8K）的安全 Context Window
   限制时，底层引擎会自动将最老的对话“挤出”活跃滑动窗口，并提取摘要存入长期记忆（如向量数据库或 HISTORY.md），同时向后拨动
   last_consolidated 指针。
 - 孤儿调用消除 (Legal Boundary)：在截取最近的 N 条消息送给 LLM 时，算法会调用
   find_legal_message_start，确保截断的位置绝不会刚好落在一次未完成的工具调用中间（防止向 LLM
   发送了一个“工具执行结果”，却没有包含上一句“我要调用这个工具”的请求，从而引发 400 报错）。

## 总结
在 NanoMate 中：
 - 前端界面的 Web 聊天室其实只是一个“纯显示层”。
 - 真正的“大脑海马体”在后端的 ~/.nanobot/workspace/sessions/*.jsonl 里。每次你按回车发送消息，底层都会加载对应的 Session
   文件，提取最近合法的 Token 窗口，附带上 System Prompt 丢给大模型，拿到回复后再原样追加回这个 JSONL 文件中。
