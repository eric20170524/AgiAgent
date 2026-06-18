# NanoMate 核心功能与执行链路文档

本文档详细说明了 `NanoMate` 核心机制及底层 `nanobot` 的执行链路。

> **架构更新说明：** 随着架构的演进，历史版本中大量位于 `nanomate_ext` 的 `Monkey-Patching` 注入（如 HITL、Memory Patch、LLM 兼容等）已被彻底废弃，所有通用核心机制已原生迁移至 `nanobot_core` 模块内部。特定业务逻辑（如 `AgentMateChannel` 云端协同）现通过标准 `Registry` 进行合规挂载，实现了“零 Patch”的纯净原生链路。

## 1. 核心架构：原生集成与标准注册
当前架构摒弃了“非侵入式”的黑盒外挂，直接在 `nanobot_core` 中实现了更高效的底层链路，仅将专属的业务层留在应用端：

**原生能力与外挂注册:**
- **LLM 兼容性 (原生)**: `nanobot_core` 的 `Provider` 层原生支持 `merge_consecutive_messages` 以兼容 Gemini 等要求 严格的模型，并自动提取流式输出中的 `reasoning_content` 包裹为 `<think>` 标签。
- **UI 流式渲染 (原生)**: 终端原生实现了纯净文本与 `<think>` 标签流的分离，不再需要外部劫持 `Console`，可直接供前端 Web 终端 (xterm.js) 渲染。
- **AgentLoop 与流式响应 (原生)**: 核心循环直接内建支持 HITL（人工干预机制）、超长上下文自愈与梦境清理，并拥有完全 规范化的 `on_stream` 回调架构。
- **标准组件挂载 (Registry)**: `AgentMateChannel` (MQTT 通道)、云端同步指令等特定于业务的扩展，通过 `nanobot_core` 的 `Registry` 进行标准化挂载，不再修改运行期源码。
- **内置技能 (Skills)**: 原有的外部开源技能和核心常驻技能 (如 `vibe-coder`, `closed-loop-execution`) 均已全部迁移并内置于 `nanobot_core/nanobot/skills/` 下，统一由内置 Loader 管理。

## 2. 任务执行链路 (Flow Chain)

### 2.1 意图预检与拦截 (Pre-flight Interceptor)
1. **入口**: 仅针对 `AgentMateChannel` (MQTT) 收到的 A2A 指令。
2. **职责**: 拦截特定的声明式意图（如 `delegate_task`, `run_script`），将其转化为包含 `[Objective]` 和 `[Context]` 的标准 `SYSTEM INSTRUCTION`，然后统抛入本地 AgentLoop 队列，由大模型自主接管执行。

### 2.2 消息处理 (Inbound Message)
1. **会话管理**: 通过 `SessionManager` 获取或创建会话。
2. **HITL 检查**: 检查是否存在待审批的高风险操作。如果是回复 "Approve/Reject"，则恢复执行。
3. **斜杠命令**: 处理 `/new` (归档并清空)、`/help` (显示帮助)、`/stop` (停止) 等内置命令。
4. **内存整理 (Dream)**: 当未整理消息达到阈值（如 500 条）或进入空闲期时，触发 `_consolidate_memory`（梦境机制）进 行异步的反思、压缩与提炼。

### 2.3 核心代理循环 (_run_agent_loop)
1. **上下文构建**: `ContextBuilder` 构建 LLM 提示词。
2. **LLM 交互**: 调用 `provider.chat_stream_with_retry`。
3. **工具调用处理**:
   - **HITL 拦截**: 若工具触发 `HITLRequiredException`（如 `rm`, `drop` 等高危操作），循环暂停并向用户发送审批请求 。
   - **沙盒执行与自愈 (O-T-A-R)**: 调用 `crucible_executor` 执行复杂代码。若子进程返回非 0 退出码 (stderr报错)，拦 截器自动注入 `[EvoOS Pain Feedback]`，强制 LLM 在下一轮反思重构并重试。
   - **执行流式回调**: 耗时工具执行期间，通过 `bus.publish_outbound` 实时推送带有 `↳ [TERMINAL]` 标识的 stdout/stderr 日志，前端渲染为动态滚动终端。

### 2.4 响应返回 (Outbound Message)
- 结果通过 `bus.publish_outbound` 发布。
- 使用 `_save_turn` 将完整对话（含推理过程、工具结果、Token 消耗）持久化。

## 3. 核心功能点

### 3.1 人工干预 (HITL)
- **管理器**: `HITLManager` 维护审批状态。
- **异常捕获**: `HITLPendingException` 挂起执行现场，等待用户响应后恢复现场。
- **主动询问**: `AskHumanForDecisionTool` 允许 Agent 主动停下来问人。

### 3.2 增强内存管理与心智模型 (Memory Architecture)
NanoMate 构建了多维度的记忆与心智演化机制，使 Agent 具备自我反思与持久化学习的能力：

- **记忆分层结构 (Memory Hierarchy)**: 
  1. `profile.json` (核心系统记忆): 存储 Agent 的基础设定、全局规则和核心偏好。
  2. `SimpleVectorDB` (长期语义记忆): 存储经过沉淀的经验片段、事实知识和历史方案，通过向量检索在上下文中动态召回。
  3. `HISTORY.md` (短期情景记忆): 记录近期发生的事件日志与流水，作为上下文窗口中的“工作记忆”。
- **梦境机制 (Dream / Consolidation)**: 当 Agent 处于空闲状态或未整理的短期流水记忆达到一定阈值（如 500 条）时，会 触发后台异步的“梦境”过程。这是一个自我反思与压缩的过程，专属的“记忆整理 Agent”会像做梦一样回顾近期的对话流水，提炼 核心事实，抽取成功或失败的经验教训，将有价值的信息转化为长期向量记忆（入库），甚至反向修正核心系统记忆（`profile.json`），以保持主循环上下文的整洁和思维的连贯。
- **熔炉机制 (Crucible Sandbox & Working Memory)**: 熔炉不仅提供了一个跨轮次、有状态的持久化 Python REPL 执行环境，更是 Agent 的“思维练兵场”和活跃工作区。在“熔炉”中执行代码时，Agent 能够保留复杂的运行期变量状态。若执行失败，报错信息会转化为“痛觉反馈 (Pain Feedback)”直接刺激 Agent，强制其在当前工作记忆中立刻反思、重构并重试，直至提炼出正确的解 决方案。
- **技能固化 (Skill Chip)**: 在熔炉中经历了多轮试错并成功解决复杂问题后，Agent 可通过自主调用 `save_skill` 工具，提炼出可复用的经验生成 Markdown 格式的技能包并存入本地，同时向云端 AgentMate 上报 `skill_acquired` 意图，实现能力的永久性扩展。

### 3.3 技能与外部扩展 (Skills Extension)
- **Vibe-Coder & Closed-Loop**: 核心稳定性守护技能与闭环验证技能，被标记为常驻 (`always: true`)。
- **Bundled Skills**: 精选 OpenClaw 技能已合并进 `nanobot_core/nanobot/skills`，由核心加载器原生管理，丰富 Agent 的原子操作。

## 4. 关键库引用

### 核心运行时依赖 (Shadow Imports)
- **Web/API**: `fastapi`, `pydantic`, `paho.mqtt.client` (MQTT 3.1.1/5.0)。
- **LLM/AI**: `litellm` (多模型聚合), `json_repair` (修复非标 JSON), `openai` (及适配器), `tiktoken` (Token 计数)。
- **CLI/UI**: `rich`, `prompt_toolkit`, `croniter` (Cron 表达式解析), `loguru` (异步日志)。

### 内部组件
- `nanobot.agent.*`: 核心代理逻辑，已原生内建记忆整理、HITL 风控状态机与执行拦截器。
- `nanobot.agent.tools.*`: 内置原生专用工具集（涵盖 `Crucible` 执行器与各种业务 Tools）。
- `nanobot.utils.llm_compat`: 原生实现针对 Gemini 等多模型的 Role 顺序适配与容错处理。

## 5. 流程图示 (逻辑层)
```text
[用户输入] -> [Channel] -> [InboundMessage]
                               |
                               v
                    [AgentLoop._process_message]
                               |
                    (1) HITL 状态恢复
                    (2) 斜杠命令分发
                               |
                               v
                    [AgentLoop._run_agent_loop]
                               |
                    (1) Context 构建 (含 Memory Context)
                    (2) LLM 推理 (Provider)
                    (3) 工具调用 (含 HITL 风险拦截)
                               |
                               v
[OutboundMessage] <- [结果持久化] <- [结果汇总]
```

## 6. Gemini 与 Vertex AI 调用链路对比分析

NanoMate 统一使用 `LiteLLMProvider` 作为大模型代理中枢，但对于直连 Gemini (Google AI Studio) 与通过 Vertex AI 网关调用 Gemini 模型的处理流程有明显区别：

### 6.1 直连 Gemini (Google AI Studio)
- **配置特征**: 在 NanoMate 配置文件中，`api_base` 通常为空，模型指定为类似 `gemini/gemini-1.5-pro` 或通过 `get_provider_name` 返回 `gemini`。
- **环境初始化**: `_setup_env` 会提取配置文件中的 `api_key` 并将其注入环境变量 `GEMINI_API_KEY` 中（依赖于 `registry.py` 中 `gemini` 提供商定义的 `env_key="GEMINI_API_KEY"`）。
- **模型路由解析 (`_resolve_model`)**:
  - `registry.py` 中 `gemini` 被定义为标准提供商 (`is_gateway=False`)。
  - 模型解析时检查到 `litellm_prefix="gemini"`，若模型名称不是以 `gemini/` 开头，会自动为其添加前缀（如 `gemini-1.5-pro` 变为 `gemini/gemini-1.5-pro`）。若自带了，则不再重复添加（由于 `skip_prefixes=("gemini/",)` 配置）。
- **LiteLLM 发送请求**: `acompletion` 接收到 `model="gemini/gemini-1.5-pro"`，LiteLLM 内部的 `gemini` 适配器将请求转发至公网 Google AI Studio 端点 (`generativelanguage.googleapis.com`) 并使用传入的 `api_key` 进行 HTTP Bearer 或 Query Parameter 鉴权。

### 6.2 通过 Vertex AI 网关调用
- **配置特征**: `provider_name` 明确指定为 `vertexai`（网关模式）。即使不填 `api_key`（期望走 Application Default Credentials ADC 鉴权），也会正常走该流程。
- **环境初始化 (`_setup_env`)**:
  - `vertexai` 被 `registry.py` 定义为 `is_gateway=True`。
  - **环境提取**: `_setup_env` 不论 `api_key` 是否为空都会执行。若用户配置了 `api_key`，会注入到 `VERTEXAI_PROJECT`。
  - **消除鉴权噪音**: 特别注入环境变量 `GOOGLE_CLOUD_QUOTA_PROJECT` 以压制 google-auth 库回退时产生的配额警告。
  - **自定义位置**: 会将 `api_base`（如 `us-central1`）通过 `env_extras` 注入为 `VERTEXAI_LOCATION`，告知 LiteLLM 必须往哪个 GCP Region 发请求。
- **模型路由解析 (`_resolve_model` 强清洗)**:
  - 重点行为：**前缀剥离 (`strip_model_prefix=True`)**。如果上层传递了 `gemini/gemini-3.1-pro-preview`，网关路由机制会**强行截断剥离掉第一段提供商前缀**，提取出最纯粹的底座名称 `gemini-3.1-pro-preview`。
  - 重点行为：**网关包裹**。随后，网关配置将自身的 `litellm_prefix="vertex_ai"` 套在这个纯净模型之上，生成了 `vertex_ai/gemini-3.1-pro-preview`。
- **LiteLLM 发送请求**: `acompletion` 收到 `model="vertex_ai/gemini-3.1-pro-preview"`。此时 LiteLLM 内部的 `vertex_ai` 适配器接管，它会去读取 `VERTEXAI_PROJECT` 和 `VERTEXAI_LOCATION` 环境变量，构造向 `https://us-central1-aiplatform.googleapis.com/...` 的请求。如果环境未配置显式的 Service Account JSON 或 Key，则使用原生的 Google SDK 走本地 ADC 鉴权。
