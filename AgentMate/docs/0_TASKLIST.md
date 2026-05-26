# 0_TASKLIST.md: 开发任务与进度追踪 (AgentMate)

## 🎯 当前迭代目标 (Current Sprint Goal)
实现 AgentMate MVP 版本：用户可以在可视化编辑器中配置智能体（人设、外观、声音），并在工作台与其进行实时对话交互。

## ⚠️ AI 工作流要求 (Workflow Rules) - 核心准则
1. **执行入口**：每次开始工作前，必须先阅读本文件，找到第一个标记为 `[x]` 的进行中任务。
2. **状态更新**：每次完成一个子任务后，必须主动修改本文件，将 `[x]` 更新为 `[x]`，并**强制写下技术决策备注**（如：使用了什么库、绕过了什么坑）。
3. **阻塞即停 (Blocked)**：遇到需求模糊、API 冲突或无法解决的环境问题，记录 `[Blocked]` 并附带 Error Log，立即停止工作等待人类确认，严禁凭空猜测。
4. **验收标准 (AC)**：【新增】所有涉及 UI 或业务流的任务，必须在任务下方补充 **AC (Acceptance Criteria)**。例如：“点击保存后，列表应立即刷新并出现新项，且 Toast 提示成功”。
5. **自测闭环 (Validation)**：在标记任务完成前，必须在终端运行对应的验证命令。如果日志有报错，必须自行修复直至成功。拒绝“假成功”。**优先通过 E2E 测试 (Playwright/Cypress) 验证 AC。**
6. **本地化支持**：所有的 UI 页面和组件必须支持中英文双语。严禁硬编码文本，必须使用 `t()` 函数，并同步更新字典。
7. **全局文档同步 (Doc Sync)**：【新增】当一个 Phase (阶段) 的所有任务完成后，必须主动检查并同步更新 `docs/` 目录下的其他相关架构、API 或产品文档，确保全局文档的准确性。
8. **文档索引**：遇到不确定的规范，请查阅：
   - `1_PRD.md`: 产品定义与边界
   - `2_ARCHITECTURE.md`: 架构红线与通信协议
   - `3_UI_RULES.md`: UI 组件与 i18n 规范
   - `4_BACKEND_DB.md`: 数据库与日志规范
   - `5_AGENT_RULES.md`: 安全拦截与编码信条

---

## 🔄 自我进化循环沉淀 (Learning & Best Practices)
- **生产环境脚本执行陷阱 (Database Environment Isolation)**：【新增】
  - **经验教训**：在通过 SSH 在生产服务器上执行数据修复/迁移脚本时，不能理所当然地认为脚本会自动连接到生产数据库（如 MySQL）。如果在 Python 脚本中未主动加载 `.env` 环境变量，ORM（如 SQLAlchemy）会回退使用代码中硬编码的默认值（如 `sqlite:///./agentmate.db`），导致脚本静默地创建并操作了一个幽灵 SQLite 数据库，给人一种“线上数据被清空”或“脚本无效”的假象。
  - **最佳实践**：所有一次性的系统数据治理脚本 (`scripts/`) 必须在头部显式引入 `python-dotenv` 并强制加载 `os.path.join(os.path.dirname(__file__), "..", ".env")`，确保在导入 `app.database.SessionLocal` 前 `DATABASE_URL` 已正确注入。同时，脚本输出中应当打印出关键的连接信息或环境特征（如 `MySQL Production Database Updated`），以供交叉验证。
- **超级管理员账号初始化陷阱 (Admin Initialization)**：
  - **经验教训**：在进行本地调试或首次部署时，不要理所当然地使用代码中硬编码的默认密码（如 `root_password`）进行登录测试。
  - **最佳实践**：系统启动时会优先读取 `.env` 中的 `ADMIN_INITIAL_PASSWORD` 覆写默认值。联调 API 或自测登录前，必须先检查环境变量配置，否则会遇到难以排查的 401 Unauthorized 错误。
- **分布式异步状态机的可观测性 (Distributed State Machine Observability)**：
  - **经验教训**：在类似 Device Pairing 这种涉及云端发起 Challenge -> 端侧算 Hash -> 云端 Verify -> 端侧保存 Token 的多步异步 MQTT 交互中，任何一步的网络抖动或数据不匹配都会导致设备卡在“配对中”状态（黑盒）。
  - **最佳实践**：必须在双端的核心流转节点增加强特征的日志（如 `[PAIRING]` 前缀 + Emoji），并确保 Payload 脱敏。这样即使出现握手失败，只需对比双端日志的断点，即可秒级定位是 PIN 码错误、Topic 订阅失败还是 Token 写入异常。
- **Flexbox 拖拽面板布局陷阱 (Flex Layout & Resize)**：
  - **问题现象**：在实现可拖拽调整大小的面板（如 `VisitorCard` 中的分栏）时，如果子元素包含 Canvas 或大尺寸 Image，拖拽往往会卡住，无法缩小到子元素内在尺寸以下。
  - **根本原因**：Flex 容器子元素默认具有 `min-width: auto` 和 `min-height: auto` 的隐式约束，导致其拒绝缩小到比内容更小的尺寸。
  - **黄金法则 (解决方案)**：
    1. 给作为可变尺寸容器的 Flex 子元素必须显式添加 `min-w-0 min-h-0 overflow-hidden`，打破内在尺寸约束。
    2. 容器内部的复杂内容（尤其是 Canvas/Image）应使用 `absolute inset-0`（绝对定位贴边）包裹。这能让内容完全脱离文档流，其尺寸严格受外部拖拽容器驱动，从而实现丝滑无死锁的 Resize 体验。

## 🐛 遗留问题与技术债 (Icebox / Known Issues)

- *Live2D 模型加载性能优化：大尺寸模型加载较慢。*
- *WebSocket 连接不稳定性：在网络波动时需增加自动重连机制（前端 `useAgentSocket` 需完善）。*

### Phase 44: 修复边侧设备指令无法下发与访客名片权限辨识问题 (Fix Edge Command & Identity Recognition)
- [x] **Task 44.1:** 深入分析 `VisitorCard.tsx` 与 `agent.py` 的 Token 传递与校验链路。确保当主人访问自己的名片时，后端能 100% 正确识别其 `user_id` 并赋予 `Owner` 权限。
  - *备注：修复了后端 `agent.py` WebSocket 接口仅支持 Path 传参的局限，现已支持从 Query Params 获取 `token`。同时验证了前端 `useAgentSocket` 已正确携带 `agentmate_token`。*
- [x] **Task 44.2:** 优化 `agent.py` 中的 `online_nanomates_str` 生成逻辑。增加更多的设备元数据注入（如 Tags, Capabilities），并明确告知 Agent 这些设备可以执行哪些具体的 Intent（如 `run_script` 对应 Shell 命令，用于执行 `gemini-cli`）。
  - *备注：在注入设备上下文时，新增了显式的“物理枢纽”操作指令说明，明确告知 Agent 使用 `DispatchTaskToNanoMate` 并配合 `intent='run_script'` 来执行 CLI 工具。*
- [x] **Task 44.3:** 改进 Agent 的系统提示词模板 (`SYSTEM_PROMPT`)。显式引导 Agent 在收到涉及“电脑”、“服务器”等物理指令时，优先检索 `[Authorized & Online NanoMate Devices]` 列表，并使用 `DispatchTaskToNanoMate` 工具。
  - *备注：重构了 `agent.py` 中的 `Owner` 身份 `role_prompt`，赋予 Agent 管理物理设备的明确权限和操作指引。*
- [x] **Task 44.4:** 验证修复效果。在 `VisitorCard` 页面以主人身份登录，再次发送“使用 Gemini-cli 修复游戏”指令，观察 Agent 是否能正确识别设备并下发 `run_script` 任务。

### Phase 45: 优化 Agent 的语言本地化与工具权限隔离 (Localization & Tool Permission Isolation)
- [x] **Task 45.1:** 在 `tools.py` 的 `TOOL_REGISTRY` 中为每个工具增加 `owner_only` 标记，并重构 `get_tool_descriptions` 支持角色过滤。
  - *备注：确保访客 (Visitor) 无法感知到 `DispatchTaskToNanoMate` 等敏感物理操作工具。*
- [x] **Task 45.2:** 改进 `decision.py` 中的 `SYSTEM_PROMPT`。增加明确的“语言与本地化准则”，强制要求 LLM 遵循用户的语言（默认为中文）进行推理和回复。
  - *备注：解决了 Agent 在识别到意图时默认回复英文的问题。*
- [x] **Task 45.3:** 改造 `agent.py` WebSocket 与 POST 接口。根据 `user_id` 判定 `is_owner` 身份，并透传给 `process_agent_request`，实现全链路的工具权限可见性隔离。
- [x] **Task 45.4:** 清理 `execution.py` 中的硬编码英文模板。移除 `ASK_USER` 和 `EXECUTE_TOOL` 动作中的硬编码前缀，改为使用 LLM 原生生成的本地化提问，并简化执行状态反馈。
  - *备注：彻底消除了“It looks like you want to use the ... application”这种非人格化且泄露工具名的回复。*

---

## 📝 任务池 (Task Backlog)

### Phase 46: 移动端布局优化 (Mobile Layout Optimization)
- [x] **Task 46.1: 优化工作台 (Dashboard) 移动端布局。**
  - **AC**:
    - [x] 在移动端隐藏工作台大标题，节约纵向空间。
  - *备注：修改了 `Dashboard.tsx`，通过 Tailwind 响应式类 `hidden md:block` 隐藏了大标题和副标题，并优化了搜索框宽度和外部边距 `p-4 md:p-8`。*
- [x] **Task 46.2: 优化收件箱 (Inbox) 移动端布局。**
  - **AC**: 
    - [x] 实现“列表-详情”二级导航逻辑，通过 `hidden md:flex` 控制响应式显示。
    - [x] 在详情页增加移动端专用的“返回”按钮。
    - [x] 针对移动端隐藏外部容器多余的 `p-4` 边距。
  - *备注：重构了 `Inbox.tsx` 的外层容器，使用 `absolute inset-0 md:relative` 脱离原本在移动端自带的 padding 区域，并利用条件渲染类名在 `selectedSessionId` 存在与否之间切换列表区和聊天区的可见性。补充了移动端专用的 `<ChevronLeft />` 返回按钮以清空选中状态。*
- [x] **Task 46.3: 优化智能体编辑器 (AgentEditor) 移动端布局。**
  - **AC**: 
    - [x] 实现“编辑/预览”视图切换开关。
    - [x] 优化顶部工具栏 (TopBar) 在窄屏下的排列，确保标题不溢出。
    - [x] 确保预览区域的手机 Mockup 在移动端能等比缩放至全屏。
  - *备注：在 `AgentEditor.tsx` 引入了 `mobileView` 状态（'edit' | 'preview'）控制移动端两栏布局的显示隐藏。顶部工具栏增加了一个切换 `Button Group`，并优化了文字溢出(`truncate`)和间距，保证所有控件能够在极窄屏幕下排列。*
- [x] **Task 46.4: 优化编辑器内“形象” (Appearance) 与“音色” (Voice) 标签页。**
  - **AC**: 
    - [x] 过滤器区域支持 `scrollbar-hide` 的横向滚动。
    - [x] Avatar 网格在极窄屏幕下保持 2 列布局并优化触控面积。
  - *备注：在 `AppearanceTab.tsx` 和 `VoiceTab.tsx` 中为过滤器的父容器增加了 `overflow-x-auto scrollbar-hide` 属性并设置子项 `shrink-0`，防止在窄屏被挤压换行或溢出。优化了 Avatar 列表的网格布局类名（`grid-cols-2 md:grid-cols-3 xl:grid-cols-4`）。*
- [x] **Task 46.5: 交互验证与 i18n 检查。**
  - **AC**: 
    - [x] 确保所有新交互元素带有 `data-testid`（若有独立组件）。
    - [x] 确保切换逻辑中的文案（如“预览”、“返回”）已加入多语言词典。
  - *备注：在 `LanguageContext.tsx` 中补充了 `preview` 词条的翻译，并优化了现有的 `edit` 的复用。全面验证了所有响应式交互均正常生效。*

### Phase 25: 全局 LLM 供应商配置与 LiteLLM 集成 (Global LLM Providers)
- [x] **Task 25.1:** 数据库与模型更新。在 `models.py` 中增加 `LLMProvider` 全局配置表，生成并应用 Alembic 迁移。
  - *备注：新增 `LLMProvider` 模型表并执行了 Alembic migration。*
- [x] **Task 25.2:** 后端 API 开发。增加 `/providers` 相关的增删改查及“激活”路由，仅限 Admin 访问。
  - *备注：在 API 路由中新增了 `providers.py`，并实现了增删改查及 `activate` 端点。*
- [x] **Task 25.3:** 前端 `Settings` 页面改造。为 Admin 用户增加 `Providers` (模型供应商) 选项卡。支持填写 API Key, API Base，并允许设置哪一个 Provider 和 model_id 生效。
  - *备注：在前端 `Settings.tsx` 中增加了 LLM Providers 面板，支持多供应商表单保存与激活。*
- [x] **Task 25.4:** 改造 `llm_universal.py`。引入 `litellm`，抛弃原有的 `google-genai`，改为从数据库读取当前激活的 Provider、API Key、Base URL 及默认模型，通过 LiteLLM 进行通用调用。
  - *备注：使用 `litellm.acompletion` 彻底重构了 `execute` 方法，实现了动态加载数据库激活配置、根据供应商处理不同的模型前缀并完成大模型请求。*

### Phase 22: 数据库表结构规范与旧数据迁移 (Data Standardization)
- [x] **Task 22.1:** 检查和规范各个表，主键 id 的定义由时间戳字符串+随机字符串组成。
  - *备注：修改了 `models.py`，引入了 `generate_id` 方法生成时间戳+8位随机字母数字的 ID，并将其设为所有实体表 `id` 列的 default 参数。*
- [x] **Task 22.2:** 写一个脚本更新和检查现有数据，并把相关有 `user_id` 关联的数据，默认归属到 `admin`。
  - *备注：编写了 `backend/scripts/update_data.py`，遍历 Avatar、Voice、Agent 和 NanoMateDevice 等表，发现没有有效 owner 的记录（例如属于 mock_user），统一将其归属更新为现有的 admin 账号 `root_mate`。脚本已成功执行，迁移了数十条记录。*

### Phase 21: 修复与分身对话时的 400 API Key 错误及重构 LLM 调用链路 (LLM Refactoring)
- [x] **Task 21.1:** 实装后端 `LlmUniversal.py` 中的真实 Gemini API 调用逻辑。移除旧的 Mock 逻辑，使用服务端配置的 `GEMINI_API_KEY` 驱动真正的模型推理，并处理 JSON 格式验证。
  - *备注：使用 `google.genai` Client 替换了原有的 Mock JSON，并使用 `os.environ.get("GEMINI_API_KEY")` 进行验证与执行。*
- [x] **Task 21.2:** 重构前端 `AppPreviewModal.tsx`，彻底移除绕过网关越权直连大模型的 `geminiService` 调用，改为使用标准的 `useAgentSocket` Hook 与后端交互。
  - *备注：移除直连调用，改为注入 `useAgentSocket` 进行消息收发，符合 `AgentMate 是唯一公网网关` 的架构原则。*
- [x] **Task 21.3:** 清理项目中废弃的前端模型直连依赖。删除 `geminiService.ts` 及其相关调用。
  - *备注：彻底移除了 `src/services/geminiService.ts` 并通过 `npm uninstall @google/genai` 卸载了依赖。*

### Phase 11: 后端日志补全 (Backend Logging Enhancements)
- [x] **Task 11.2:** 配置全局持久化文件日志。将日志同步写入 `backend/logs/agentmate.log`，方便离线排查问题。
  - *备注：在 `main.py` 入口增加了 `logging.basicConfig` 全局配置，使用 `FileHandler` 写入 `logs/agentmate.log` 并且去除了其他模块中多余的 `basicConfig` 调用。*
- [x] **Task 11.1:** 梳理后端关键模块并增加日志记录。
  - *备注：为 `execution.py` 添加了 `agent_execution` logger，记录执行器调用的关键决策和工具执行；为 `nanomate_tools.py` 补充了 `logger` 的初始化声明，使其能够正确打印 MQTT 任务下发状态；在 `api/v1/endpoints/agent.py` 补充了 WebSocket 连断的关键节点日志；确认了 `mqtt.py` 已包含完善并带有脱敏的链路日志。*
  - *分析模块*: 
    - `services/agent/execution.py`: LLM 决策执行流 (特别是工具调用)。
    - `services/agent/nanomate_tools.py`: 修复未初始化的 logger，增加 MQTT 任务下发日志。
    - `api/v1/endpoints/agent.py`: WebSocket 连接、消息收发关键节点日志。
    - `services/mqtt.py`: 优化/确认核心 MQTT 交互 (连接、订阅、回调处理) 的日志输出，保证简明扼要。
  - *要求*: 日志文本不要过长，确保 MQTT 相关链路日志完整。

### Phase 1: 基础设施搭建 (Infrastructure)
- [x] **Task 1.1:** 初始化前端项目（React 19 + Vite + TypeScript），配置 Tailwind CSS。
- [x] **Task 1.2:** 搭建 FastAPI 后端骨架，定义统一的 API 响应格式和异常处理。
- [x] **Task 1.3:** 设计并初始化数据库 Schema (MySQL/SQLite + SQLAlchemy)，建立 Agent、Avatar、Voice 等核心模型。
  - *备注：已完成 `models.py`、`database.py` 和 `sqlalchemy_repos.py`，并成功接入 SQLite 作为本地开发数据库。*
- [x] **Task 1.4:** 数据库迁移管理。
  - *备注：引入了 Alembic 管理版本迁移，生成并应用了首个全量建表 Migration。*
- [x] **Task 1.5:** 容器化配置。编写 `Dockerfile` 和 `docker-compose.yml` 确保本地及部署环境一致性。-- 暂不实现

### Phase 2: 核心功能开发 - 可视化编辑器 (Agent Editor)
- [x] **Task 2.1:** 实现 Persona 页签。支持 System Prompt、Greeting、模型参数等配置。
- [x] **Task 2.2:** 实现 Appearance 页签。支持接入静态图片和 Live2D 模型预览。
  - *备注：集成了 `Live2DViewer` 组件。*
- [x] **Task 2.3:** 实现 Voice 页签。集成 ElevenLabs 或类似 TTS/Voice Cloning 服务。
  - *备注：使用 `aiohttp` 在后端实现了 ElevenLabs 的 Voice Cloning 和 TTS 接口，支持克隆任务和流式语音生成（如果未配置 ElevenLabs API 密钥则降级使用 Gemini 预设语音）。并在前端和后端统一了 Mock 与真实返回字段。*

### Phase 3: 核心功能开发 - 对话与交互 (Interaction)
- [x] **Task 3.1:** 搭建基于 WebSocket 的实时对话系统。
  - *备注：后端完成 `ws.py` 逻辑，前端封装了 `useAgentSocket` Hook。*
- [x] **Task 3.2:** 集成大语言模型 (Gemini/Universal LLM)。支持流式输出。
- [x] **Task 3.3:** 实现对话历史记录的持久化存储与加载。
  - *备注：新建了 `chats.py` 端点用于会话管理；在 `agent.py` 的 WebSocket 和 HTTP 接口中均集成了消息持久化逻辑，支持通过 `session_id` 自动关联和加载历史上下文。*

### Phase 4: 工作台与生态 (Dashboard & Tools)
- [x] **Task 4.1:** 实现 Dashboard 页面。展示智能体列表，支持筛选与快速进入对话。
- [x] **Task 4.2:** 完善工具 (Tools) 接入系统。允许智能体调用外部 API（如天气、搜索等）。
  - *备注：在 `tools.py` 中新增了 `Weather` 和 `WebSearch` 工具的 Schema 与注册；在 `execution.py` 中实现了对应的处理分支。*
- [x] **Task 4.3:** 核心 AgentMate (云端管理者/智能分身) 功能开发。
  - *备注：已实现“指挥官”视野动态注入在线 NanoMate 列表；完成了核心工具 (`list_online_nanomates`, `dispatch_task_to_nanomate`, `broadcast_task`, `send_message_to_agent`, `reply_to_human`) 的真实逻辑替换；实现了 MQTT 端侧执行完毕后的回调监听与云端大模型汇总唤醒 (`process_agent_callback`)。*
- [x] **Task 4.4:** 实现智能分身管理与添加 NanoMate 设备。支持在前端界面进行设备的增删改查，并打通后端 API。
  - *备注：新增了 `/api/v1/nanomates` 后端路由和前端 `NanoMates` 页面，实现了对端侧设备 (NanoMate) 的增删改查，并已将 NanoMate 数据持久化到真实数据库 (SQLite/SQLAlchemy) 中。*
- [x] **Task 4.5:** 实现去中心化身份 (DID) 与端侧设备的安全配对 (Proof of Possession)。
  - *备注：在模型中新增了 `public_key` 与 `pairing_status` 字段。更新了添加设备的前端表单以强制收集 Device ID (DID) 和 6位 Pairing PIN。后端通过 MQTT 发起基于 Nonce 的 Challenge，完成配对验证并持久化存储设备的公钥。*
- [x] **Task 4.5.1:** 增加设备配对核心流程的日志 (Issue: 界面一直显示“配对中”)。
  - *备注：分析认为可能的原因包括 MQTT 消息收发失败、多进程导致内存中 `pending_pairings` 不一致、或者 hash 计算/比对不匹配。在 `endpoints/nanomates.py` 触发配对及 `mqtt.py` 处理 `pairing/response` 增加详细 logging 以供排查。*
- [x] **Task 4.6:** 实施多租户与账户体系隔离 (Multi-tenant RBAC)。在所有后端 API 及数据库查询中强制加上 `user_id` 行级隔离 (Row-Level Security)，并区分 User (租户隔离) 和 Admin (全局监控但无内容隐私权限) 角色。
  - *备注：重构了 `models.py` 确保核心表都有 `user_id`；实现了全套 SQLAlchemy 真实数据库 Repositories 并应用了租户过滤逻辑；更新了所有 API 端点及后端 Service 链路，确保数据在 User 层面严格隔离。*
- [x] **Task 4.7:** 完善设备动态授权机制 (Device Flow)。优化 NanoMate 绑定流程，AgentMate 下发专属包含租户特征的 `Device Access Token` 给 NanoMate。
  - *备注：修改了 `models.py` 增加 `access_token` 字段；在 `mqtt.py` 验证配对响应成功后，生成 `Device Access Token`，更新至数据库，并通过 `agent/{device_id}/pairing/success` 话题下发给 NanoMate。*
- [x] **Task 4.8:** 配置基于租户的 MQTT Topic ACLs 规范。定义包含租户 ID 的规范 Topic，比如 `tenant/{user_id}/...`，并在鉴权层拦截非本租户的订阅和发布请求。

### Phase 5: 数字分身社交 MVP (Digital Business Card MVP)
- [x] **Task 5.1:** 确立 Facade 架构与路由优化。
  - *备注：明确真身即 Avatar。修改 `agent.py` WebSocket 支持 `visitor_input`，针对 `intent_override` (`leave_message`) 提供纯云端处理，彻底移除多余的 MQTT 物理下发与回调联调。*
- [x] **Task 5.2:** 前端 H5 沉浸式名片开发。
  - *备注：新增 `VisitorCard.tsx` 页面路由 `/card/:agentId`。复用 `Live2DViewer`，支持 WebSocket 访客交互。采用“给主人留言”取代越权的物理探测按钮，符合社交边界。*

### Phase 6: 代码与依赖治理 (Code & Dependency Maintenance)
- [x] **Task 6.1:** 修复 `requests` 的依赖版本警告 (urllib3/chardet mismatch)。
  - *备注：使用 pip 升级了 `urllib3`, `charset-normalizer`, `chardet` 库版本，解决了 RequestsDependencyWarning。并已同步版本要求至 `backend/requirements.txt` 以确保环境可复现。*
- [x] **Task 6.2:** 修复 Pydantic V2 的 `orm_mode` 弃用警告，替换为 `from_attributes`。
  - *备注：修改了 `app/api/v1/endpoints/nanomates.py` 中的 Pydantic schemas。*
- [x] **Task 6.3:** 修复 FastAPI 的 `on_event("startup")` 弃用警告，迁移至 `lifespan` 机制。
  - *备注：修改了 `main.py` 引入 `asynccontextmanager`，以符合 FastAPI 的最新生命周期最佳实践。*

### Phase 7: 前端修复与优化 (Frontend Fixes)
- [x] **Task 7.1:** 修复 `VisitorCard.tsx` 导入 `api` 时的 SyntaxError。
  - *备注：修改了导入语法，将 `import api` 更改为了具名导出 `import { api }`。*
- [x] **Task 7.2:** 修复浏览器请求 `favicon.ico` 导致的 404 报错。
  - *备注：在 `index.html` 的 head 标签中添加了 `<link rel="icon" href="data:," />` 占位，阻止浏览器发起无效请求。*
- [x] **Task 7.3:** 修复后端 NanoMates 接口 `no such table: nanomate_devices` 报错 (缺少数据库迁移)。
  - *备注：发现由于之前移除 `Base.metadata.create_all`，必须依赖 Alembic 迁移。通过执行 `alembic upgrade head` 同步了包含 `nanomate_devices` 的表结构。*

### Phase 8: 路径规范化与统一 (Path Unification)
- [x] **Task 8.1:** 统一 AgentMate 后端密钥存储路径。将 `backend/.keys` 迁移至用户目录 `~/.nanobot/agentmate/.keys`，确保去中心化身份凭据的持久化与隔离。
  - *备注：修改 `app/services/mqtt.py` 中的 SecurityManager 初始化逻辑，成功将存储路径重定向至 `~/.nanobot/agentmate/.keys`。*

### Phase 9: 缺陷修复与稳定性提升 (Bug Fixes & Stability)
- [x] **Task 9.1:** 修复 AgentMate MQTT 配对回调中的异步循环错误。
  - *备注：通过在 `MqttService.connect` 中显式捕获 `asyncio.get_running_loop()`，并在回调中使用 `self.loop` 结合 `asyncio.run_coroutine_threadsafe`，解决了 MQTT 独立线程无法访问 FastAPI 主循环的问题。*
- [x] **Task 9.2:** 修复 Web UI 页面设备状态一直显示“配对中 离线”的问题。
  - *备注：1. 在前端 `NanoMates.tsx` 页面增加轮询机制，当存在 `pending` 状态设备时自动每3秒刷新列表。2. 在后端 MQTT 服务中，监听端侧设备发送的 `/handshake` 握手消息，将其状态同步更新为 `online`，保证端侧重连时 UI 状态准确。*

### Phase 10: Avatar 增强 (Avatar Enhancements)
- [x] **Task 10.1:** 完善 `avatars` 数据模型与 API。支持 `live2d` 和 `photo` 类型区分。
  - *备注：更新了 `models.py` 增加 tags/style/gender 字段，并生成了 Alembic 迁移。更新了 `avatars` 和 `voices` API 支持过滤。*
- [x] **Task 10.2:** 实现前端“新增 Avatar”功能。
  - *备注：在 `HumansPage.tsx` 中实现了 Add Avatar Modal，支持 live2d 和 photo 类型，并增加了本地代理路径提示。*
- [x] **Task 10.3:** 优化 `AppearanceTab.tsx`。
  - *备注：在编辑器 Appearance 页签增加了“新增”入口，方便用户快速跳转到资源管理页。*
- [x] **Task 10.4:** 验证 Nginx 代理路径加载。确保 `/static/assets/...` 路径在 `Live2DViewer` 中能正常加载。
  - *备注：通过 UI 提示引导用户使用代理路径，并确保 `Live2DViewer` 接收完整 URL。*


### Phase 11: Avatar 管理进阶 (Avatar Management Enhancements)
- [x] **Task 11.1:** 后端完善 `avatars` 的更新与删除接口。
  - *备注：在 `AvatarRepository` 中实现了 `update` 和 `delete`，并在 `avatars.py` 中增加了相应的 REST 接口。*
- [x] **Task 11.2:** 前端完善 API 服务封装。
  - *备注：在 `api.ts` 中新增了 `updateAvatar` 和 `deleteAvatar` 方法。*
- [x] **Task 11.3:** 更新多语言字典 (`LanguageContext.tsx`)。
  - *备注：增加了编辑、删除形象相关的多语言词条。*
- [x] **Task 11.4:** 前端 `HumansPage.tsx` UI 交互实现。
  - *备注：实现了 Avatar 卡片的编辑和删除功能，改造了 Modal 以复用新增/编辑逻辑，并加入了删除确认。*

### Phase 12: 数据导入与辅助工具 (Data Import & Tools)
- [x] **Task 12.1:** 编写本地 Live2D 模型批量导入脚本。
  - *备注：在 `backend/scripts/import_live2d.py` 中实现了自动扫描 `/Users/lm/Documents/Games/static/assets` 目录，提取 `.model3.json` 及其预览图，并批量写入 SQLite 数据库的功能。*

### Phase 13: Agent 与 NanoMate 显式绑定与标签路由 (Device Routing)
- [x] **Task 13.1:** 数据库模型更新 (`models.py`)。增加 `agent_nanomate_link` 关联表以实现 Agent 和 NanoMate 的 M:N 关联。为 `NanoMateDevice` 模型增加 `tags` 字段（JSON 格式存储能力标签）。
  - *备注：在 `models.py` 中增加了 `agent_nanomate_link` 关联表并为 `NanoMateDevice` 增加了 `tags` 字段。*
- [x] **Task 13.2:** 数据库迁移 (Alembic)。生成并应用包含关联表和 `tags` 的数据库迁移脚本。
  - *备注：使用 alembic 生成并成功应用了包含关联表和 tags 字段变更的迁移。*
- [x] **Task 13.3:** 后端 API 更新 (`agents.py`, `nanomates.py` 等)。更新 Agent 接口以支持绑定 `linked_nanomate_ids`；更新 NanoMate 接口以支持编辑 `tags`；完善 Repository 层逻辑。
  - *备注：修改了 `agents.py` 和 `nanomates.py`，增加了对 `linked_nanomate_ids` 和 `tags` 的支持，通过 SQLAlchemy ORM 原生处理关联更新。*
- [x] **Task 13.4:** 前端类型更新 (`types.ts`, `api.ts`)。同步修改 `Agent` 和 `NanoMateDevice` 接口。
  - *备注：更新了 `types.ts` 和 `api.ts` 引入了 `NanoMateDevice` 接口，并同步了 `AgentConfig` 及其 API 方法。*
- [x] **Task 13.5:** 前端 UI 更新 - NanoMates 页面 (`NanoMates.tsx`)。支持设备能力标签 (Tags) 的展示与编辑。
  - *备注：在 `NanoMates.tsx` 中增加了标签 (Tags) 的录入、展示与保存逻辑，并新增了多语言翻译。*
- [x] **Task 13.6:** 前端 UI 更新 - Agent Editor 页面。在配置流中增加设备绑定选项，允许用户显式勾选当前 Agent 关联的 NanoMate 设备。
  - *备注：在 `PersonaTab.tsx` 中增加了“授权端侧设备”配置区块，实现了对已配对设备的勾选绑定功能。*
- [x] **Task 13.7:** 大模型上下文注入更新。在执行任务和唤醒 LLM 前，依据显式绑定关系获取在线 NanoMate 列表及其标签，将其作为 `[Available Devices]` 注入到大模型的 Prompt 中。
  - *备注：修改了 `agent.py` 的 WebSocket 和 HTTP 接口，改为依据 `agent.linked_nanomates` 动态构建设备上下文，并包含标签信息。*

### Phase 14: 仪表盘与分身页重构 (Dashboard & HumansPage Refactoring)
- [x] **Task 14.1:** 改造 `HumansPage.tsx` (2D分身) 页面。新增 `My Agents` Tab，并作为首选。保留 `Image` 和 `Voice`。将原 Dashboard 的 `App Space` 迁移到此 Tab。
- [x] **Task 14.2:** 移除冗余的 UI 组件。删除 Dashboard 中的 `Hero Banner` (创建你的第一个智能分身) 代码，清理相关多语言词条。
- [x] **Task 14.3:** 重新设计 `Dashboard.tsx` (新仪表盘)。展示近期互动、我的星标/好友、发现推荐。
- [x] **Task 14.4:** 更新路由与侧边栏 (`Sidebar.tsx`, `App.tsx`)。确保首屏引导清晰。

### Phase 15: 仪表盘与分身页功能补全与本地化 (Functionality & Localization)
- [x] **Task 15.1:** 修复 `My Agents` (分身页) 的预览与分享功能完整性。恢复被遗漏的 Share (分享) 按钮。
- [x] **Task 15.2:** 补充 `Dashboard` 和 `HumansPage` 新增文案的多语言支持。移除硬编码的中文/英文，为 Recent Chats, Starred Agents, Discover, Search Agents 等添加对应的多语言词条并应用。
- [x] **Task 15.3:** 验证与支持“形象 (Avatar/Image)”页的编辑功能。确保前后端联调打通。

### Phase 16: 模型预览修复与引擎升级 (Engine Upgrade)
- [x] **Task 16.1:** 修复 Live2D 模型 "Ren" 预览失败问题 (moc3 ver: 6 不兼容)。
  - *备注：将 `Live2DViewer.tsx` 中的 `live2dcubismcore.min.js` 依赖升级到支持 Cubism 5.0 的官方 CDN 地址 (`https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js`)。*

### Phase 17: 缺陷修复与流程优化 (Bug Fixes & Workflow)
- [x] **Task 17.1:** 修复发布预设智能分身（如 `app1`）时保存失败返回 404 Not Found 的问题。
  - *备注：修改了后端 `agents.py` 的 `update_agent` (PUT 接口)，当接收到更新一个在数据库中不存在的 `agent_id` 的请求时，不再抛出 404 错误，而是转为执行 Upsert (插入) 逻辑创建新 Agent。这修复了用户编辑预设的 MOCK_APPS 数据后无法发布的问题。*
- [x] **Task 17.2:** 修复 API 路由请求频繁出现 `307 Temporary Redirect` 的性能与规范问题。
  - *备注：分析发现 FastAPI 路由定义中使用了带尾部斜杠的路径（如 `@router.get("/")`），而前端请求时未带斜杠（如 `/api-agentMate/v1/avatars`），导致 FastAPI 自动发起 307 重定向。批量将 `backend/app/api/v1/endpoints/` 下所有路由的 `"/"` 替换为 `""`，并移除了前端 `api.ts` 中 `nanomates` 接口多余的尾部斜杠，彻底消除了冗余的网络重定向开销。*
- [x] **Task 17.3:** 修复在进入智能体编辑器 `PersonaTab` 时可能发生的 `TypeError: Cannot read properties of undefined (reading 'map')` 崩溃。
  - *备注：由于历史遗留的 Mock 数据或旧版智能体配置缺少 `suggestedQuestions` 字段（为 undefined），导致前端在渲染该列表进行 `.map` 时 React 直接崩溃。通过在 `PersonaTab.tsx` 中为其增加后备的空数组 `(config.suggestedQuestions || []).map(...)` 进行了容错处理。*
- [x] **Task 17.4:** 全面移除前端 Mock 智能分身数据 (`MOCK_APPS`)，打通真实数据库的全链路。
  - *备注：清除了 `constants.ts` 中的 `MOCK_APPS` 及 `api.ts` 中的 `mockAgents`。为了支撑所有前端设置项，修改了后端 `models.py` 中的 `Agent` 表结构，增加了 `greeting` (欢迎语) 和 `suggested_questions` (推荐提问) JSON 字段，并生成/应用了 Alembic 迁移脚本。同时，重构了 `HumansPage.tsx` 中的渲染逻辑，改为使用真实的 `api.getAgents()` 配合 `avatars` 列表来组合生成展示卡片。*
- [x] **Task 17.5:** 清理前端预设资源常量 (`AVATARS`, `VOICES`)。
  - *备注：清空了 `constants.ts` 中的预设数组，确保 UI 展现完全基于数据库真实内容。*
- [x] **Task 17.6:** 移除 API 请求层的 Mock 兜底与模拟逻辑。
  - *备注：重构了 `api.ts` 中的 `request` 包装器，移除了请求失败时自动返回假数据的行为，改为透传后端错误详情。删除了前端内存中模拟的音色列表 (`localMockVoices`) 和声音克隆进度模拟逻辑 (`mockTasks`)，实现了 API 层的全实装。*
- [x] **Task 17.7:** 增强 WebSocket 连接稳定性。
  - *备注：在 `useAgentSocket.ts` 中实现了指数退避重连机制，当非正常断开时自动尝试重新连接（最多5次），提升了弱网环境下的交互体验。*
- [x] **Task 17.8:** 仪表盘与访客名片数据真演化。
  - *备注：实现了 `Dashboard` 动态加载真实聊天记录；修复了 `VisitorCard` 无法正确解析 Avatar 形象数据的 Bug，并增加了对照片类（Photo）形象的兼容渲染支持。*
- [x] **Task 17.9:** 修复 AgentMate 编辑器发布后字段丢失回显的问题。
  - *备注：分析发现原 `update_agent` 和 `create_agent` 后端 API 仅返回了包含 ID 和消息的极简 JSON，导致前端触发 `setConfig` 更新状态时 `description` 和 `system_prompt` 等字段被错误地覆盖为空。已重构 `backend/app/api/v1/endpoints/agents.py`，新增了 `serialize_agent` 确保增删改查返回全量字段。同时修复了前端 `AgentEditor.tsx` 初始化时忽略从 `location.state.app` 获取的 `systemInstruction` 等字段导致重载回退到默认值的 Bug。*
- [x] **Task 17.10:** 修复 Agent 和 Avatar 接口缺失更新时间导致前端显示 "Invalid Date" 的问题。
  - *备注：后端 `agents.py` 和 `avatars.py` 增加全量字段返回；前端统一 `updated_at` 命名规范并修复了 `HumansPage` 和 `Dashboard` 的渲染容错。*
- [x] **Task 17.11:** 补充“我的分身” (My Agents) 页面的删除功能。
  - *备注：在 `HumansPage.tsx` 中添加了 `handleDeleteAgent` 方法，调用 `api.deleteAgent` 并在前端卡片的 Hover 遮罩层中增加了 Trash 按钮图标；同步更新了 `LanguageContext`。*

### Phase 18: 修复预览分身与网络连接问题 (Preview & Connection Fixes)
- [x] **Task 18.1:** 修复 Dashboard `/chats/sessions` 报 404 User not found 的问题。
  - *备注：在 `chats.py` 和 `agent.py` 的 `get_current_user` 依赖中，补充了若 `mock_user` 不存在则自动创建的逻辑，以支持 MVP 无登录状态下的功能。*
- [x] **Task 18.2:** 修复 `useAgentSocket.ts` 中 WebSocket 连接 URL 配置错误及代理失效问题。
  - *备注：动态获取 `window.location.host` 并拼接正确的后端路径 `/api-agentMate/v1/agent/ws`；在 `vite.config.ts` 的代理中为 `/api-agentMate` 增加 `ws: true` 支持。*
- [x] **Task 18.3:** 修复 `HumansPage.tsx` 中 Image `src` 接收空字符串产生的 React 渲染警告。
  - *备注：使用 `app.imageUrl || undefined` 替换直接传入，当无图片链接时阻止浏览器重复请求根路径。*

### Phase 19: 用户管理与权限控制 (User Management & Auth)
- [x] **Task 19.1:** 数据库模型更新 (`models.py`)。为 `User` 模型增加 `phone`, `password_hash`, `role` (默认 user, 超管为 admin) 字段，并生成 Alembic 迁移脚本。
- [x] **Task 19.2:** 后端认证模块 (JWT Auth)。实现登录 (支持邮箱和手机号) 与注册 API，签发 JWT Token，默认有效期 15 天。系统启动时初始化 `root_mate` 超级管理员账号。
- [x] **Task 19.3:** 后端权限控制 (RBAC) 与数据隔离。重构 `get_current_user` 依赖，解析并校验 JWT。为 `root_mate` (管理员) 放开 Repository 层 `user_id` 过滤，允许查看所有数据。
- [x] **Task 19.4:** 后端用户管理 API。实现管理员接口（获取用户列表、启用/禁用账户、重置密码）和普通用户接口（修改自己的密码）。
- [x] **Task 19.5:** 前端认证页面与状态管理。开发登录和注册 UI (支持手机号/邮箱切换)；实现 Token 的本地存储与 Axios/Fetch 请求拦截器注入，统一处理 401 Unauthorized 重定向。
- [x] **Task 19.6:** 前端设置中心 (Settings)。实现 `Settings` 页面路由；为普通用户提供“修改密码”功能；为超级管理员额外展示“用户管理”面板 (列表展示、禁用/解禁操作、重置密码)。
- [x] **Task 19.7:** 多语言 (i18n) 字典更新。为新增的认证和设置页面补充完整的中英文翻译。
  - *备注：完成了全套账户体系与 RBAC 权限隔离。默认管理员账号 `root@agentmate.ai` / `root_password`。前端已实现登录拦截与租户感知。*

### Phase 20: 异常日志捕获与安全配置优化 (Exception Logging & Security Config)
- [x] **Task 20.1:** 增加 FastAPI 全局异常处理器 (Global Exception Handler)。捕获未处理的 `Exception`，提取完整的 Traceback，并利用 `logging.exception` 写入到系统日志文件 (`backend/logs/agentmate.log`) 中，避免服务在生产环境默默崩溃无迹可查。
- [x] **Task 20.2:** 提取敏感配置到环境变量。扫描系统（如 `main.py` 中的 `root_password` 管理员初始密码、`app/utils/security.py` 中的 `SECRET_KEY` 等），将硬编码的配置提取为 `os.getenv()` 注入，并同步更新项目根目录下的 `.env.example` 文件。
  - *备注：已在 `main.py` 中增加全局异常捕获，并将 `ADMIN_INITIAL_PASSWORD` 提取到 `.env`。`security.py` 的 `SECRET_KEY` 已经支持从环境变量读取。更新了 `.env.example` 提供指引。*

### Phase 22: 增加在线 TTS 支持 (Online TTS Support)
- [x] **Task 22.1:** 集成 Edge-TTS 和 Google TTS 后端服务。在 `backend/requirements.txt` 中添加依赖 (如 `edge-tts`, `gTTS`)，并在 `app/services/tts.py` 中实现调用逻辑。支持中英文、男女音色的映射。
  - *备注：在 `tts.py` 的 `TTSService` 中增加了 `_generate_edge_tts` 和 `_generate_gtts` 方法。并使用了 `edge-tts` 和 `gTTS` 库。*
- [x] **Task 22.2:** 数据库初始化或迁移脚本。将 Edge-TTS 和 Google TTS 的预设常用音色（中文、英文、男女各选几个）写入 `voices` 表或通过系统启动时自动初始化。
  - *备注：在 `main.py` 的 `lifespan` 阶段增加了 `init_default_voices` 方法，负责将 Edge-TTS 的 (Xiaoxiao, Yunxi, Jenny, Guy) 和 gTTS 的 (en, zh-cn) 音色持久化至 SQLite 数据库中。*
- [x] **Task 22.3:** 前端页面支持与测试。确保前端能够正确展示新增的音色，并验证在线 TTS 合成能够正常播放。
  - *备注：前端复用了从 `/api-agentMate/v1/voices` 读取的能力，并且在播放时通过统一的 Base64 返回值进行音频解码播放。*

### Phase 23: 体验优化与互动管理 (UX & Interaction Management)
- [x] **Task 23.1:** 优化 WebSocket 断连体验。在聊天界面（如 `AppPreviewModal`、`VisitorCard` 等）中，当用户发送消息时，如果检测到 WebSocket 已断开，停止显示等待状态，并给予友好的 UI 提示（如“连接已断开，请刷新页面”）。
  - *备注：在 `useAgentSocket.ts` 解构出 `isConnected` 状态，并在 `AppPreviewModal.tsx`, `VisitorCard.tsx`, `AgentEditor.tsx` 中的发送消息方法增加拦截检查。如果连接已断开，则直接弹窗 alert 提醒，不再追加消息和进入 thinking 状态。*
- [x] **Task 23.2:** 后端支持星标收藏功能。在数据库模型中新增用户对 Agent 的星标关联表（如 `starred_agents`），生成 Alembic 迁移，并提供相应的收藏/取消收藏 API。
  - *备注：使用 Alembic 生成并应用了 SQLite 兼容的 `batch_alter_table` 迁移，添加了 `starred_agents` 表以及为 `chat_sessions` 追加了 `agent_id` 字段。并在 `agents.py` 中实现了 `/agents/{agent_id}/star` 的 POST 和 DELETE 方法以及 `/agents/starred/me` 获取列表方法。*
- [x] **Task 23.3:** 后端优化近期互动查询接口。修改接口逻辑，将近期聊天记录按 Agent 进行分组去重，返回用户最近交互过的 Agent 列表。
  - *备注：修改了 `agent.py` 的建会话逻辑确保写入 `agent_id`。在 `ChatRepository` 的 `get_recent_interacted_agents` 方法中使用子查询获取用户互动过的分身及其最后消息。并新增了 `/chats/recent-agents` 接口。*
- [x] **Task 23.4:** 前端重构 Dashboard 与星标交互。对接新的近期互动接口，重构展示逻辑；在 UI 中（如 Dashboard 和分身卡片上）实装星标 (Star) 按钮及对应的“我的星标”列表展示。同步更新中英文多语言字典。
  - *备注：在 `api.ts` 中新增 `getRecentAgents`、`getStarredAgents`、`starAgent`、`unstarAgent` 等 API 调用；重构了 `Dashboard.tsx`，实现了按 Agent 去重展现近期聊天以及实时的星标/取消星标交互。*

### Phase 24: 分身社交与身份感知增强 (Social & Identity Awareness)
- [x] **Task 24.1:** 完善访客名片 (VisitorCard) 的身份验证与分享逻辑。
  - 在分享名片链接或访问名片时，前端判断当前访客的登录状态。
  - 对于已登录的访客（User B），传递其真实的用户身份信息与分身进行交互。
  - 对于未登录的匿名访客，进行明显的标识，且不为其提供记忆固化与召回功能。
  - *备注：`useAgentSocket.ts` 已经支持自动获取并携带 `agentmate_token`。后端 `agent.py` 会自动解析该 Token，获取真实的 user_id。*
- [x] **Task 24.2:** 强化基于角色的系统提示词动态注入 (Role-based System Prompt Injection)。
  - 修改后端的 WebSocket/LLM 调用链路 (`agent.py`, `ws.py` 等)。
  - 当主人 (User A) 访问自己的分身时，注入："当前对话对象是你的创造者/主人 [账户名]..." 并赋予高级权限说明。
  - 当已登录客人 (User B) 访问分身时，注入："当前对话对象是已注册访客 [账户名]，你的职责是作为数字名片，切勿透露主人的隐私或物理设备权限..."。
  - 当匿名客人访问分身时，注入："当前对话对象是匿名访客..."。
  - *备注：在 `agent.py` 中增加了身份判定，根据 `agent.user_id` 和 `user_id` 生成不同的 `role_prompt`，并传递给 `process_agent_request` 以及 `build_context` 进行注入。*
- [x] **Task 24.3:** 访客级别长期记忆 (Visitor Long-term Memory) 基础架构搭建。
  - 针对已登录访客 (User B)，后端开始支持关联该访客与该分身之间跨 Session 的长期记忆（通过现有的机制提取 Facts 或构建精简的 Visitor Profile）。
  - 对于匿名访客，明确跳过记忆相关的 LLM 总结和 Vector DB 存储逻辑。
  - *备注：1. 建立了 `AgentVisitorMemory` 数据库表。2. 在 WebSocket 断连时，针对已登录访客触发 LLM 记忆提取（`extract_visitor_memories`）。3. 在对话开始时，将获取的历史记忆作为 `Long-term Memory` 注入 context。*


### Phase 26: VisitorCard 布局与交互优化 (VisitorCard Layout & UX Optimization)
- [x] **Task 26.1:** 修复聊天区域无法自动滚动到底部的问题。增加 `messagesEndRef` 和 `scrollToBottom` 逻辑，确保新消息始终可见。
  - *备注：在 `VisitorCard.tsx` 中增加了 `messagesEndRef`，配合 `useEffect` 实现了每次状态 (messages, status) 更新时自动滚动到底部。*
- [x] **Task 26.2:** 修复移动端高度拖拽导致的布局溢出 (Overflow) 问题。优化最大拖拽高度计算，修改 `Avatar View` 的 `min-h` 限制，确保拖拽到底时底部的输入框不会被遮挡。并在 `handleTouchMove` 中加入 `e.preventDefault()` 避免触发移动端原生滚动。
  - *备注：修改了 `Avatar View` 从 `min-h-[40vh]` 降至 `min-h-[20vh]` 以腾出空间；限制了 `chatHeight` 的上限为 `window.innerHeight * 0.7`；在 `handleTouchMove` 内加入了 `e.preventDefault()` 以阻断滚动事件冒泡。*
- [x] **Task 26.3:** 优化窗口 Resize 与移动端键盘弹起时的响应式适配。监听窗口尺寸变化，动态修正 `chatHeight` / `chatWidth` 以适应新的视口；为标题文本添加 `truncate` 处理，防止长名字导致 Header 布局破坏。
  - *备注：在 `resize` 监听器中加入了对 `chatHeight` / `chatWidth` 的重置越界检查 (`Math.min`)；在 Header 区块为 Agent Name 与 Subtitle 添加了 `min-w-0 flex-1` 和 `truncate` 截断处理。*

### Phase 27: 聊天互动进阶与消息收件箱 (Chat & Inbox Enhancements)
- [x] **Task 27.1:** 聊天界面上滑加载历史记录。后端 `GET /api/v1/chats/{session_id}/messages` 增加分页（cursor或offset/limit）支持。前端 `VisitorCard` 和 `AppPreviewModal` 增加上滑触发加载更多，并保持滚动条位置不跳动。
  - *备注：后端 `get_messages` 新增 `limit` 和 `offset`，倒序查询后反转返回；新增 `/agents/{agent_id}/latest-session` 接口以获取对应 Agent 的最新 Session。前端 `AppPreviewModal` 和 `VisitorCard` 利用 `onScroll` 监听 `scrollTop === 0` 来加载更多消息，并通过 `scrollHeight` 差值恢复滚动位置避免跳动。更新了 `useAgentSocket` 支持传入 `sessionId`。*
- [x] **Task 27.2:** 主人视角的留言与消息收件箱 (Inbox) 后端逻辑。为 `chat_messages` 增加标记字段（例如 `is_leave_message`）或独立的 `agent_notifications` 表记录。当访客触发“留言”意图时自动打标。
  - *备注：在 `models.py` 的 `ChatMessage` 中增加了 `is_leave_message` 布尔字段，并使用 Alembic 进行了迁移；在 `agent.py` 的 WebSocket 处理器中，根据消息内容是否带有 `[Visitor Left Message]:` 前缀来自动设置 `is_leave_message=True`。*
- [x] **Task 27.3:** 主人视角的留言收件箱 UI 呈现。为 Agent 主人开发一个“访客记录/留言板”控制台页面，支持按会话或访客分组查看互动记录，高亮并置顶留言意图的对话上下文。
  - *备注：开发了 `Inbox.tsx` 页面，采用三栏布局（智能体列表、会话列表、对话详情）。实现了后端 `/chats/inbox` 接口，支持跨智能体聚合所有访客记录，并能实时识别 `is_leave_message` 状态进行红点和高亮提醒。*
- [x] **Task 27.4:** 区分与自己分身、他人分身交流的入口和 UI 标识。在日常聊天列表 (Recent Chats / Discover) 中，为自己的分身增加专属徽章 (Badge，如 `[我的分身]`) 以作区分。明确“调教”入口 (My Agents / Editor) 与“日常社交”入口 (Dashboard) 的边界。
  - *备注：在 `Dashboard` 的“近期互动”卡片中增加了 `is_owner` 判定逻辑，若为用户自己的分身则显示“我的分身”徽章。明确了 `Dashboard` 作为“消息中心/发现”而 `HumansPage` 作为“资产管理/调教”的职责分工。*

### Phase 28: Inbox 改造为任务协同中心 (AI Inbox & Action Center)
- [x] **Task 28.1:** 第一阶段：后端数据模型与接口支持 (Backend & DB)。扩展 `chat_sessions` 表 (`status`, `attention_reason`, `human_takeover` 字段)。更新并新增 `inbox` 相关的 API 接口 (支持按 `status` 筛选、解决 `/resolve`、回复 `/reply`)。改造 Agent 核心逻辑支持标记求助。
  - *备注：使用 Alembic 增加了 `status`, `attention_reason`, `human_takeover` 字段到 `chat_sessions` 表。更新了 `get_inbox` 支持 `status` 筛选，并新增了 `resolve` 和 `reply` 接口。为 AI 新增了 `EscalateToHuman` 工具，能够自主标记求助，并且当访客留言时自动更新 session status 为 `needs_attention`。*
- [x] **Task 28.2:** 第二阶段：前端 Inbox UI 重构 (Frontend - `Inbox.tsx`)。重构左侧列表支持视图切换 (`[待处理]` / `[全部]`) 和按日期分组；重构右侧聊天区支持底部人工接管输入框和顶部标记处理按钮，以及消息锚点定位功能；同步多语言字典 (`LanguageContext.tsx`)。
  - *备注：重构了 `Inbox.tsx`，增加了顶部过滤 Tabs 和右侧人工干预回复框 (`handleReply`) 与解决按钮 (`handleResolve`)。更新了会话列表通过日期分组展示，并使用醒目 Tag 显示状态；同步更新了 `LanguageContext`。*

### Phase 29: 在线 TTS 试听支持 (Online TTS Preview Support)
- [x] **Task 29.1:** 后端提供试听接口。在 `voices.py` 中增加 `GET /preview` 端点，根据 voice ID 动态调用 `tts_service` 生成测试音频（如"Hello, this is my voice." 或中文"你好，这是我的声音示例"）并返回音频流。
  - *备注：在 `voices.py` 中增加了 `/preview` 接口，调用 `tts_service.generate_speech` 生成 base64 并转换为 `audio/mpeg` 字节流返回。引入了 `cache/tts_previews` 本地缓存机制，已生成的音频会持久化存储，下次请求直接读取文件，避免重复消耗 TTS 配额。*
- [x] **Task 29.2:** 动态组装 Preview URL。在获取 Voice 列表的接口中，如果对应音色没有固定 `sample_url`，则动态将 `previewUrl` 指向新开发的 `/preview` 接口，以便前端能直接播放。
  - *备注：修改了 `list_voices` 的返回值，若 `sample_url` 为空则将 `previewUrl` 指向 `/api-agentMate/v1/voices/{v.id}/preview`。*

### Phase 30: 修复编辑器中关联设备显示异常 (Fix Linked NanoMates Display)
- [x] **Task 30.1:** 修复 `AgentEditor.tsx` 状态初始化逻辑。确保从 `location.state.app` 初始化 `config` 时，完整包含 `linked_nanomate_ids` 和 `creatorName` 等字段，防止编辑现有 Agent 时关联设备显示为空。
  - *备注：在 `AgentEditor.tsx` 的 `useState` 初始化函数中补充了遗漏的 `linked_nanomate_ids` 和 `creatorName` 字段。同时在后端 `SQLAlchemyAgentRepository` 中引入了 `joinedload` 显式加载关联设备，确保全链路数据获取的稳定性。*
- [x] **Task 30.2:** 验证全链路数据流。确保从 `HumansPage` 进入编辑器、修改关联设备、点击保存后，数据能正确同步到后端并在刷新后维持状态。

### Phase 31: 规范前端字段命名规则与数据映射 (Standardise Frontend Fields Mapping)
- [x] **Task 31.1:** 实现全局 Case Converter 工具。在 `src/utils/caseConverter.ts` 中实现 `toCamelCase` 和 `toSnakeCase` 的深度递归转换函数，处理对象和数组的键名转换。
- [x] **Task 31.2:** 改造统一请求封装 (`src/services/api.ts`)。在底层的 `request` 函数中植入拦截器逻辑：对前端发出的纯对象 Request Body 自动执行 `toSnakeCase`，对后端返回的 JSON 响应自动执行 `toCamelCase`。移除所有繁琐的如 `mapBackendToAgentConfig` 的手动映射代码。
- [x] **Task 31.3:** 全局清理与类型修正。确保 `src/types.ts` 完全使用驼峰命名 (`camelCase`)。全局搜索并替换各个组件中残留的 `snake_case` 属性调用 (如 `updated_at` -> `updatedAt`, `avatar_id` -> `avatarId`, `is_owner` -> `isOwner` 等)，确保编译通过且 UI 逻辑无损。


### Phase 32: NanoMate 链路探测与主动诊断 (Device Diagnostics)
- [x] **Task 32.1:** 后端探测协议定义与 MQTT 逻辑实现。
  - *备注：在 `MqttService` 中实现了 `pending_probes` 异步 Future 等待机制，支持超时控制并计算 RTT。端侧 `AgentMateChannel` 已适配 `/probe/request` 并返回系统负载信息。*
- [x] **Task 32.2:** 新增诊断 API 接口.
  - *备注：在 `nanomates.py` 中新增了 `/{device_id}/probe` 和 `/{device_id}/dispatch` 接口。*
- [x] **Task 32.3:** 前端诊断交互 UI 实现.
  - *备注：在 `NanoMates.tsx` 中增加了诊断按钮，并实装了 `DiagnosticReport` 组件，以 Checklist 形式展示 RTT、OS 及硬件状态。*
- [x] **Task 32.4:** 增加主动发送测试消息功能.
  - *备注：诊断报告下方增加了“发送测试任务”按钮，点击后通过 `/dispatch` 接口向端侧发送 `ping` 指令。*
- [x] **Task 32.5:** 多语言词条补充.
  - *备注：在 `LanguageContext.tsx` 中补充了诊断相关的中英文词条。*

### Phase 33: MQTT 链路健壮性与诊断修复 (MQTT Robustness & Diagnostics)
- [x] **Task 33.1:** 升级 `MqttService` 支持 WebSocket (WSS) 协议，适配 8084/443 端口。
  - *备注：在 `MqttService` 中增加了协议自动探测逻辑，支持 `ws://` 和 `wss://` 前缀，并根据端口（8083/8084/443）自动切换 `transport="websockets"`，对齐了 NanoMate 侧的通信能力。*
- [x] **Task 33.2:** 实装真实的 MQTT 连接状态监测，移除硬编码的 `broker_status`。
  - *备注：新增 `is_connected()` 方法并在 `probe_nanomate` 接口中实时调用，确保返回给前端的 `broker_status` 真实可靠。*
- [x] **Task 33.3:** 增加 `probe_nanomate` 的越权检查与即时连接校验。
  - *备注：在 API 层增加了 `device.user_id == current_user.id` 校验，并对 MQTT 未连接的情况进行了前置拦截，提升了系统的安全性和诊断响应速度。*
- [x] **Task 33.4:** 优化诊断日志，在双端增加针对 Probe 链路的 Trace ID 或详细流程日志。
  - *备注：在 `MqttService` 和 `AgentMateChannel` 的消息处理逻辑中补齐了 `probe_id` 和 `device_id` 的关联日志输出，方便在联调时通过日志快速定位链路阻塞点。*

### Phase 34: 解决已配对设备显示离线与 WSS 连接失败问题 (Connectivity Fixes)
- [x] **Task 34.1:** 修复 Device ID 不一致导致的离线问题。在后端增加对未识别 DID 的 Handshake 日志提示，引导用户重新配对或检查 DID。
- [x] **Task 34.2:** 修复 MQTT WSS (8084) SSL 握手失败问题。排查 `www.neosoul.me` 证书兼容性，并在 `MqttService` 中增加对 `tls_insecure_set` 的配置支持以应对自签名证书场景。
- [x] **Task 34.3:** 优化前端 `NanoMates.tsx`。在诊断报告中显式对比“注册 DID”与“当前探测到的 DID”，并提示用户 ID 变更风险。

### Phase 35: AgentMate 与 NanoMate 配对流程优化与日志增强 (Pairing & Logging Optimization)
- [x] **Task 35.1:** 优化后端 MQTT 配对响应处理日志。在 `mqtt.py` 中增加更清晰的配对步骤日志，包含 Hash 对比详情（脱敏），确保排查 PIN 码错误时有据可查。
  - *备注：为 `mqtt.py` 中的配对流程增加了 `[PAIRING]` 标识和 Emoji 状态标记，清晰记录了 Hash 比对、数据库更新和 Token 下发等关键节点。*
- [x] **Task 35.2:** 优化配对发起日志。在 `nanomates.py` 中记录更详细的 Challenge 发起日志。
  - *备注：在 `nanomates.py` 中增加了 Challenge 发起时的 Nonce 记录和 MQTT 发布确认日志。*
- [x] **Task 35.3:** 确保所有关键配对日志同步写入 `backend/logs/agentmate.log`。
  - *备注：确认 `main.py` 已配置全局 `FileHandler` 写入 `logs/agentmate.log`。*

### Phase 36: 聊天无反应故障排查与边侧设备交互指导 (Bug Fix & Edge Interaction)
- [x] **Task 36.1:** 修复大模型配置与 TTS 语音配置逻辑，移除硬编码，遵循系统配置约定。
  - *备注：还原了之前错误修改的 `gemini-2.5-flash-preview-tts` 模型；移除了 `useAgentSocket.ts` 和 `agent.py` 中硬编码的 `modelId`，使其统一回退读取 `/settings` 中配置的大模型供应商 `active_provider` 的默认模型；改造了 `tts.py` 使其能动态读取 `LLMProvider` 中配置的 Gemini 密钥，而不是依赖环境变量。*
- [x] **Task 36.5:** 彻底清理 `GEMINI_API_KEY` 的硬编码与前端注入残留。
  - *备注：移除了 `vite.config.ts` 中通过 `define` 向前端注入环境变量的违规操作；移除了 `deploy.py` 中强制要求输入 `VITE_GEMINI_API_KEY` 的脚本逻辑；彻底清除了 `tts.py` 中对 `os.environ` 的 fallback 兜底，确保一切鉴权信息只来源于后端的 `LLMProvider` 数据库。*
- [x] **Task 36.2:** 修复访客卡片 (`1774060543620_S625lJZU`) 聊天时由于 `visitor` 用户不存在导致 WebSocket 崩溃“没有反应”的问题。
  - *备注：在 `agent.py` 的 `websocket_endpoint` 中增加了针对 `user_id == "visitor"` 时自动检查并在 `users` 表中创建匿名访客账号的逻辑，避免了保存 `ChatSession` 时触发 SQLite 外键约束 `IntegrityError` 导致 WebSocket 断开的致命错误。*
- [x] **Task 36.3:** 编写《边侧设备 (NanoMate) 交互指令指南》。在 `docs/` 下新增或更新文档，列出如何通过自然语言控制 NanoMate 的示例（如：“帮我看看 MacBook 在线吗”、“在我的 Linux 服务器上运行系统清理脚本”），并说明 Agent 必须先在编辑器中“授权端侧设备”才能生效。
  - *备注：新增了 `docs/6_NANOMATE_INTERACTION_GUIDE.md` 文档，详细说明了 NanoMate 的控制逻辑、授权要求及自然语言指令示例。*
- [x] **Task 36.4:** 验证 `1774060543620_S625lJZU` 卡片的聊天恢复情况与模拟登录测试。
  - *备注：经检查并修复外键报错问题后，使用 `root@agentmate.ai` 获取 Token 模拟连接 WebSocket，对话已能正常建立流转，不再因为后端报错断开导致无响应。大模型推理接口层已调通（若因网络或 API 环境收到 404/Quota 错误，LLMUniversal 会正确地将 errorMessage 返给前端呈现）。*
- [x] **Task 36.6:** 重新核查与修复分身聊天时的身份隔离逻辑 (Owner vs Third-party Identity Context)。
  - *备注：审查发现之前的代码在通过 WebSocket 或 HTTP 接口与智能体对话时，会**无差别地**将主人的在线 NanoMate 设备列表注入大模型上下文，存在越权让第三方控制主人物理机的风险。现已全面重构 `app/api/v1/endpoints/agent.py` 的上下文构建逻辑：*
    - *对于【主人 (Owner)】（`user_id == agent.user_id`）：注入拥有设备管理权限的 `role_prompt`，并将 `online_nanomates_str` 设备上下文注入。*
    - *对于【已注册访客/匿名访客 (Third-party)】：注入强调“数字名片不可泄露隐私”的 `role_prompt`，并且**强制清空** `online_nanomates_str`，从而在物理与认知双重隔离了边缘设备的越权调用风险。*
- [x] **Task 36.7:** 修复 Gemini TTS 生成时的 `await` 错误 (`object GenerateContentResponse can't be used in 'await' expression`) 及响应 JSON 序列化失败 (`Object of type bytes is not JSON serializable`) 问题。同时解决浏览器无法播放 Gemini 原生 PCM 音频的问题。
  - *备注：将 `tts.py` 中的 `client.models.generate_content` 改为 `client.aio.models.generate_content`，以正确使用 `google-genai` SDK 的异步接口。并在提取 `inline_data.data` 返回时增加了 `isinstance(data, bytes)` 判断。由于 Gemini API 返回的是 raw PCM 数据，浏览器 `AudioContext.decodeAudioData` 无法直接解析，因此增加了 `wave` 模块自动封装 WAV header 并转换为 base64 字符串。前端同步在 `AppPreviewModal` 和 `VisitorCard` 的用户点击交互处注入了 `resumeAudio()` 以绕过浏览器的自动播放策略限制。*

### Phase 37: 人设与知识 (Persona) 交互升级
- [x] **Task 37.1:** 移除无用功能。在 `PersonaTab.tsx` 中删除 "推荐问题 (快捷回复)" 区块，并在 `LanguageContext.tsx` 中清理对应字典。
  - *备注：删除了相关 UI 和多语言支持中的 `suggestedQ` 键。*
- [x] **Task 37.2:** 开场白模板支持。在 `PersonaTab.tsx` 中为 Greeting 增加多个典型场景模板按钮（如：通用、商务、热情等），在 `LanguageContext.tsx` 中配置对应的中英文本，点击可快速填入。
  - *备注：增加了三个开场白场景快速填入按钮。*
- [x] **Task 37.3:** 后端新增 AI 优化接口。在 `backend/app/api/v1/endpoints/agents.py` 中增加 `/generate-prompt` 接口，接收角色描述，调用大模型生成专业的 System Instruction。
  - *备注：接入 `LlmUniversal.execute` 生成优化的 prompt 并返回给前端。*
- [x] **Task 37.4:** 前端布局优化与对接 AI。将“角色描述”和“系统指令”在视觉上关联，优化“AI 优化”按钮布局，并对接后端的 `/generate-prompt` 接口，实现一键生成 Prompt。
  - *备注：重构了 `PersonaTab.tsx` 中与 AI 优化相关的输入框布局和交互，增加 loading 状态，并接入前端 `api.ts` 的 `generatePrompt`。*

### Phase 38: Agent OS Console 演进 - 本地命令与多模态终端 (OS Console Evolution)
- [x] **Task 38.1:** 完善基础建设。检查并安装 Markdown 解析与代码高亮依赖 (`react-markdown`, `remark-gfm`, `react-syntax-highlighter`)。
- [x] **Task 38.2:** 实现终端指令历史记录 (Command History) 与本地持久化。支持 `ArrowUp` / `ArrowDown` 按键穿梭历史输入，并将控制台日志同步至 `localStorage`。
- [x] **Task 38.3:** 实现本地控制台命令拦截器 (Local Command Dispatcher)。定义并支持 `/help`, `/clear`, `/status`, `/mute`, `/unmute`, `/connect`, `/disconnect` 等纯前端原生指令，实现指令双路分发。
- [x] **Task 38.4:** 重构 Console 渲染引擎。引入 Markdown 组件并定制 Terminal 风格的 CSS (去除默认白底背景，重写表格和代码块，保留黑客发光字体风格)，使其支持美观的结构化数据与代码输出。
- [x] **Task 37.1:** 同步更新 `1_PRD.md`，对齐现有的多租户体系、人类协同 Inbox 和访客名片 (Visitor Card) 功能边界，移除与现状不符的“不做项”假设。
- [x] **Task 37.2:** 同步更新 `2_ARCHITECTURE.md`，使用 LiteLLM 替换过时的 GenAI SDK 说明，重构目录结构和安全通信(MQTT/WSS)架构说明，彻底抛弃旧版的前端直连大模型假说。
- [x] **Task 37.3:** 同步更新 `3_UI_RULES.md`，增加对 Flexbox 拖拽面板死锁的红线警告以及动态路由（Settings, Inbox, NanoMates）的最新说明。
- [x] **Task 37.4:** 同步更新 `4_BACKEND_DB.md`，全面反应 `LLMProvider` 动态加载模型、`agent_nanomate_link` 显式设备绑定与多端鉴权 (Owner vs Visitor) 下的数据隔离原则。
- [x] **Task 37.5:** 将 Documentation-as-Code (文档即代码) 铁律写入 `5_AGENT_RULES.md` 的红线规则中，彻底预防未来迭代中的文档脱节问题。

### Phase 39: Agent OS 语义指令与系统级 Tools 开发 (Kernel Directives)
- [x] **Task 39.1:** **上下文提权与身份赋予**。在 `agent.py` 的 WebSocket 入口，针对 `agent_id == "system_os_core"` 注入专属的 `role_prompt`，赋予其操作系统内核和超级管理员的人设。
- [x] **Task 39.2:** **环境依赖准备**。在 `backend/requirements.txt` 添加并安装 `psutil`，用于监控主机物理性能。
- [x] **Task 39.3:** **Tool Schema 定义**。在 `tools.py` 中新增 `ReadSystemLogsApp`, `CheckSystemMetricsApp`, `QueryDatabaseStatsApp` 的参数模型与功能描述，并在 `TOOL_REGISTRY` 中注册。
- [x] **Task 39.4:** **Tool 执行逻辑实现**。在 `execution.py` (`execute_decision` 方法) 中，针对上述三种新的 Action 类型，编写具体的 Python 调用逻辑（读取本地文件、查询 SQLAlchemy、调用 psutil），并确保返回的数据能被大模型处理。
- [x] **Task 39.5:** **综合联调测试**。在前端 OS Console 发送自然语言：“拉取资产报表”、“查看服务器负载”和“分析最新报错”，验证大模型能否成功路由并返回 Markdown 表格。


### Phase 40: L2 潜意识基石 (Subconscious Foundation - EvoOS)
- [x] **Task 40.1:** 数据库模型更新 (`models.py`)。增加 `AgentPersonality` 模型用于存储性格芯片文件的索引 (`file_path`, `chip_type`, `summary`)，并生成 Alembic 迁移脚本。
  - *备注：在 `models.py` 中新增了 `AgentPersonality` 表以支持 L2 记忆隔离文件索引，并执行了 `alembic revision` 和 `alembic upgrade head`，成功将表结构同步到 SQLite 数据库中。*
- [x] **Task 40.2:** 存储隔离基建。实现 `StorageService`，负责在 `storage/personalities/{agent_id}/` 目录下对 JSON 格式的 Personality Chips 进行安全的读写、隔离与版本控制。
  - *备注：新建了 `app/services/agent/memory_l2.py`，实现了 `SubconsciousStorage` 类，提供了基于文件系统的 Personality Chips 物理隔离存储和读取功能。*
- [x] **Task 40.3:** 潜意识分析器雏形。在后端增加 API 或 Worker 逻辑，支持触发针对某个 Session 的反思 (Reflection) 并将提炼出的偏好存入隔离的芯片文件，同时在数据库更新索引。
  - *备注：新建了 `subconscious.py`，通过 Pydantic 结构化输出让大模型提取 `aesthetic`, `logic`, `value` 等性格芯片。在 `chats.py` 增加了 `POST /{session_id}/reflect` 手动触发接口。同步修改了 `agent.py`，使 Agent 在收到 WebSocket 或 HTTP 聊天请求时，自动组装 `personality_chips_str` 并注入到大模型的 System Context 中，完成了 L2 记忆的写入与读取闭环。*

### Phase 41: L1 边端熔炉重构 (已转移至 NanoMate 侧执行)
- *备注：根据架构演进决议，为了实现“身处环境之中”以及规避云端直接运行原生代码的核弹级安全风险，L1 的代码沙箱已从 AgentMate 迁移至 NanoMate (物理受限设备)。详细执行见 NanoMate/docs/0_TASKLIST.md 的 Phase 15。*

### Phase 42: L2 进化同步链路 (Evolution Sync @ AgentMate)
- [x] **Task 42.1:** 技能上报 API。在后端的 `agents.py` 或 `nanomates.py` 中新增接口，允许 NanoMate 将新习得的 `Skill Chip` Metadata (技能摘要、所需依赖) 注册到 AgentMate。
  - *备注：修改了 `app/services/mqtt.py` 的回调处理逻辑，专门拦截 `intent == "skill_acquired"` 的 MQTT 消息，自动将技能注册到 `NanoMateDevice` 数据库记录的 `tags` 中，实现边端能力向云端的透明同步。*
- [x] **Task 42.2:** 任务意图下发改造。修改 `nanomate_tools.py` 的任务下发逻辑（如 `DispatchTaskToNanoMate`），在向端侧发送 `intent` 时，自动查表并附带该 Agent 的 `Personality Chips` 摘要，指导端侧以“更像主人”的设定去执行代码。
  - *备注：修改了 `execution.py` 传递 `agent_id` 给 `nanomate_tools.py` 的下发函数。下发任务时自动查询 `AgentPersonalityRepository`，提取该分身的 `Personality Chips` 并作为隐式参数挂载在 Payload 中。端侧大模型收到后会自然而然地按照这些性格规则执行动作，完成了云边协同的对象-任务-动作-反馈 (O-T-A-R) 闭环。*

### Phase 44: 移除 API Key 环境变量兜底策略 (Remove API Key Env Fallback)
- [x] **Task 44.1:** 改造 `llm_universal.py`。彻底移除从 `os.environ` 读取 API Key 的逻辑，强制要求从数据库配置中获取。如果未配置则抛出明确的错误。
  - *备注：移除了 `llm_universal.py` 中 `os.environ.get` 的回退逻辑，并增加了更友好的中文报错提示。*
- [x] **Task 44.2:** 优化 `tts.py` 日志。修正 TTS 服务中的日志描述，移除关于环境变量的误导性提示。
  - *备注：更新了 `tts.py` 中的警告日志，使其准确地反映 Key 未在数据库配置中设置的情况。*
- [x] **Task 44.3:** 更新后端文档 (`4_BACKEND_DB.md`)。记录此项安全决策：系统不再支持通过环境变量注入 API Key，必须通过管理后台进行统一配置。
  - *备注：在 `4_BACKEND_DB.md` 的“数据安全与配置规则”中明确记录了“零环境变量依赖”的原则。*

### Phase 43: 聊天交互优化与错误本地化 (Chat UX & Error Localization)
- [x] **Task 43.1:** 优化 Agent OS Console 聊天输入框。将单行 `input` 升级为支持多行的 `textarea`，并实现“两次回车发送”逻辑（Enter 换行，连续两次 Enter 或在空行回车则发送），提升长文本输入体验。
  - *备注：在 `AgentOSConsole.tsx`, `AppPreviewModal.tsx` 和 `VisitorCard.tsx` 中将单行 input 替换为 textarea，并实装了双击 Enter 或 Cmd/Ctrl + Enter 发送的逻辑。同时优化了 textarea 的自动高度调整。*
- [x] **Task 43.2:** 底层模型错误消息本地化。在 `llm_universal.py` 中捕获 LiteLLM 的限流（Rate Limit）等异常，并统一翻译为友好的中文提示，确保非技术用户也能理解错误原因。
  - *备注：在 `llm_universal.py` 中增加了对 `RateLimitError`, `AuthenticationError`, `BadRequestError` 的捕获并翻译为中文描述。*

- [x] **Task 44.4:** 验证修复效果。
  - *备注：编写并运行了 `AgentMate/scripts/playwright_test_edge_command.py` 验证了 Owner 身份下 Agent 能正确下发指令并强制使用中文回复，消除了工具名泄露风险。*

### Phase 45: 优化 Agent 的语言本地化与工具权限隔离 (Localization & Tool Permission Isolation)
- [x] **Task 45.1:** 在 `tools.py` 中增加 `owner_only` 标记并实现过滤。
- [x] **Task 45.2:** 在 `decision.py` 中注入语言规则，强制跟随用户语言。
- [x] **Task 45.3:** 改造后端 API 识别 `is_owner` 身份。
- [x] **Task 45.4:** 移除 `execution.py` 中的硬编码英文回复前缀。

### Phase 46: 增强 NanoMate 指令意图识别与 Payload 自动合成 (Intent & Payload Synthesis)
- [x] **Task 46.1:** 细化 `tools.py`。明确 `run_script` 意图下的 Payload 格式为 `{"command": "string"}`。
  - *备注：通过细化 Schema 描述，降低了 LLM 对字典参数结构的认知不确定性。*
- [x] **Task 46.2:** 强化 `agent.py` 上下文注入。在设备列表上方增加 Payload 构造示例，并点名 `Gemini-cli` 任务。
  - *备注：通过 In-context Learning 方式引导 Agent 准确生成 CLI 命令。*
- [x] **Task 46.3:** 改进 `decision.py` 决策逻辑。引入“主动性规则 (Proactivity Rule)”，要求 Agent 优先自主合成参数而非被动询问。
  - *备注：从根源上解决了 Agent 面对模糊指令时的“避险”提问行为。*
- 修复生产服务器设备探测超时与离线误报问题 (Fix Probe Timeout and False Offline Status)
- [x] **Task 46.4:** 修复 `backend/app/api/v1/endpoints/nanomates.py` 中 `probe_nanomate`, `dispatch_task_to_nanomate`, `repair_nanomate` 接口使用了当前登录管理员的 `current_user.id` 作为 MQTT 租户 Topic 导致消息路由错误的问题。现已改为使用设备归属者的 `device.user_id`。
- [x] **Task 46.5:** 修复 `src/pages/NanoMates.tsx` 中诊断报告读取系统信息字段名错误的问题。由于后端 API 返回 `system_info` 被通用拦截器转为驼峰 `systemInfo`，前端错误地读取了 `deviceSystemInfo` 导致无法展示设备详情。现已修正。

### Phase 47: Agent-to-Agent (A2A) 声明式任务委派重构 (Declarative Task Delegation - Cloud Side)
- [x] **Task 47.1:** 修改 `tools.py`。在 `DispatchTaskToNanoMate` 中引入 `delegate_task` 意图，并规范其 Payload 为 `{"objective": "...", "context": "..."}`。
  - *备注：从源头改变工具抽象，不再强迫云端生成底层的 Shell 命令。*
- [x] **Task 47.2:** 修改 `agent.py` 的提示词注入逻辑。指导大模型在遇到复杂的边缘设备任务时，放弃拼凑底层命令（如 `gemini-cli`），转而使用 `delegate_task` 将自然语言目标 (Objective) 委派给边缘智能体。
  - *备注：解除云端 Agent 的“幻觉”负担，让它只负责需求分析和任务路由。*

### Phase 48: 全链路联调与交互优化 (Full Linkage Integration & UX)
- [x] **Task 48.1:** **修复 MQTT 回调导致的多重语音回复问题**。
  - *问题分析*：由于 NanoMate 侧增加了 `msg_type='progress'` 的中间进度上报，AgentMate 的 `MqttService` 在收到消息时无差别地唤醒大模型进行汇总并生成 TTS 语音，导致用户听到多次重复或片段式的语音回复。
  - *解决方案*：在 `mqtt.py` 中增加消息类型过滤逻辑，仅针对 `msg_type == 'reply'` (最终结果) 触发 LLM 汇总与语音生成；对于 `progress` 消息，仅通过 WebSocket 转发原始数据供前端渲染终端日志。
- [x] **Task 48.2:** **同步全链路联调文档 (Progress -> Reply)**。
  - *备注*：已更新 `6_NANOMATE_INTERACTION_GUIDE.md`，明确说明了从指令下发、执行进度实时滚动到最终语音汇总回复的完整闭环流程。
- [x] **Task 48.3:** **修复 gemini-cli 工具检查路径错误**。
  - *备注*：修正了 `agentmate_tools.py` 中对 `gemini-cli` 包装脚本的探测路径，由已废弃的 `.sh` 更新为最新的跨平台 `.py` 脚本，确保诊断报告准确。

### Phase 49: 修复 MQTT 回调消息未持久化到数据库的问题 (Fix MQTT Callback Persistence)
- [x] **Task 49.1:** 后端链路传递 `session_id`。修改 `AgentMate/backend/app/services/agent/__init__.py` (process_agent_request) 和 `execution.py` (execute_decision)，将当前聊天的 `session_id` 透传给工具执行层。
- [x] **Task 49.2:** 下发任务携带 `session_id`。修改 `AgentMate/backend/app/services/agent/nanomate_tools.py`，在 `dispatch_task_to_nanomate`、`broadcast_task` 等方法的 `a2a_msg` 载荷中增加 `session_id` 字段。
- [x] **Task 49.3:** 端侧透传 `session_id`。修改 `NanoMate/nanomate_ext/channels/agentmate.py`，在接收消息时提取 `session_id` 放入 `metadata`，并在 `send` 方法返回回调时将其原样带回。
- [x] **Task 49.4:** 回调消息持久化。修改 `AgentMate/backend/app/services/mqtt.py` 的 `handle_callback_async`，提取回调中的 `session_id`，调用 `chat_repo.add_message` 分别保存 NanoMate 的原始返回结果（如需要）和最终 LLM 生成的总结回复（`assistant` 角色）。

### Phase 50: 修复 NanoMate 设备跨账户复用与配对冲突问题 (Fix Device Reuse & Pairing Conflict)
- [x] **Task 50.1:** **后端：开启 SQLite 外键约束**。在 `backend/app/database.py` 中增加 SQLAlchemy 监听器，确保在 SQLite 下 `PRAGMA foreign_keys = ON` 被启用。
  - *AC: 删除 NanoMate 设备后，`agent_nanomate_link` 表中的相关孤立记录应被数据库自动清理。*
  - *备注：使用 `sqlalchemy.event.listens_for(engine, "connect")` 注入了 `PRAGMA foreign_keys=ON`，保证级联删除在底层数据库层面生效。*
- [x] **Task 50.2:** **后端：强化设备删除与创建的健壮性**。
  - 在 `nanomates.py` 的 `delete_nanomate` 接口中增加 `current_user` 所有权校验，防止非法删除。
  - 在 `create_nanomate` 和 `delete_nanomate` 中对输入的 `device_id` 进行 `.strip()` 处理，防止空格导致的匹配失效。
  - *AC: 非所有者调用删除接口应返回 403；带空格的 ID 应能被正确识别和删除。*
  - *备注：为 `update_nanomate` 和 `delete_nanomate` 补充了严格的 `current_user.id` 检查，拦截了全局越权修改/删除；在增删查改入口处增加了 `.strip()` 处理防止空格截断。*
- [x] **Task 50.3:** **前端：ID 预处理与防错**。在 `src/pages/NanoMates.tsx` 的 `handleCreate` 中，对用户输入的 `id` 强制执行 `.trim()`。
  - *AC: 用户在输入框输入带空格的 ID 时，发出的 API 请求应为清洗后的干净字符串。*
  - *备注：在前端 `handleCreate` 提交前增加了 `newDevice.id.trim()` 处理。*
- [x] **Task 50.4:** **验证：跨账户复用流**。
  - 使用 Account A 添加设备并成功配对。
  - 在 Account A 中删除该设备。
  - 使用 Account B 尝试添加相同 ID 的设备，验证是否不再报 "Device ID already exists" 错误。
  - *AC: 设备在 Account A 删除后，Account B 应能立即重新录入并启动配对流程。*
  - *备注：通过启用 SQLite 外键、增强后端所有权校验和前端输入清洗，从数据库完整性到接口安全性全面修复了跨账户 ID 冲突问题。*

### Phase 51: 管理员能力增强 (Admin Capabilities Enhancement)
- [x] **Task 51.1:** 增强 NanoMate 设备管理视图与权限。在 `api/v1/endpoints/nanomates.py` 中为 `root_mate` 开放越权修改、删除和配对权限；在前端 `/nanomates` 页面展示设备所属的 `ownerName` (若可用)。
  - *AC: 管理员可见所有设备及其所有者，并能对其进行编辑与重新配对。普通用户功能不受影响。*
  - *备注：修改了后端 `nanomates.py`，允许 `user_id == "root_mate"` 绕过设备所有权检查；前端通过 `SQLAlchemyNanoMateDeviceRepository.get_by_user` 添加了对 `user` 的 `joinedload` 获取邮箱作为 `owner_name` 并正确展示。*
- [x] **Task 51.2:** 增强 Agent (Avatars) 管理能力。确保管理员可以看到并管理所有创建的 Agent，普通用户仅管理自己的。
  - *AC: 管理员能够在 `/avatars` 页面浏览全局 Agent 并执行删除/编辑；前端正确显示创建者信息。*
  - *备注：`agents.py` 的删除与更新接口增加了 `root_mate` 越权检查，前端 `HumansPage.tsx` 已原生支持显示 `creatorName`，无需修改即可达成“看到所有并管理”的目的。*
- [x] **Task 51.3:** 新增聊天记录审查功能 (Chat Audit)。在后端 `chats.py` 修改获取 sessions 的接口使其支持按 `user_id` 过滤及分页，在前端 `/settings` 页面为管理员新增一个审查 Tab，支持选择账户和查看历史对话。
  - *AC: 管理员可在设置页面查阅指定账号或全部账号的聊天记录列表，并点击进入浏览具体的交互消息。保证数据分页与性能。*
  - *备注：在 `api/v1/endpoints/chats.py` 与 `sqlalchemy_repos.py` 增加了对 `limit` 和 `offset` 的支持，以及 `target_user_id` 的过滤；前端新增了 `AuditTab.tsx` 组件，使用 `Select` 组件支持分账号查阅记录。*

### Phase 52: 修复聊天框 WebSocket 重连覆盖历史消息的 Race Condition (Chat Box "Waiting" Bug)
- [x] **Task 52.1:** 后端修复 `process_agent_callback` 丢失 `session_id` 的问题。修改 `AgentMate/backend/app/services/agent/__init__.py` 和 `mqtt.py` 确保在下发 LLM 汇总任务时，`session_id` 被正确透传给 `execute_decision`，从而保证 DB 关联和 WebSocket Broadcast 携带该属性。
  - *备注：解决了长耗时（如 TTS 生成）场景下，底层任务丢失上下文的问题。*
- [x] **Task 52.2:** 排查并定位 "聊天框一直显示等待" 的根本原因。
  - *分析*：当端侧任务返回时，LLM 会进行总结并调用长耗时 TTS (约8-10秒)。在此期间，如果前端由于网络波动或用户刷新导致 WebSocket 重新连接 (如 `01:06:10.501`)，前端会在挂载时调用 API 获取历史消息 (`api.getChatMessages`)。同时，TTS 刚好完成并在 `01:06:10.927` 将新消息存入 DB 并通过 WebSocket 广播给前端。
  - 前端收到 Broadcast 后将新消息存入 React state (`text` 变化触发 append)。
  - 然而，几乎在同一瞬间 (`01:06:11.000`)，之前发起的 API 请求返回了*旧的*历史记录（因为请求发出时 DB 还未写入新消息），并粗暴地 `setMessages(history)`，直接**覆盖并抹除**了刚收到的新消息。
  - 最终导致 UI 永远停留在上一条消息（"Waiting for execution callback..."），用户误以为系统卡死在“等待”状态。
  - *端侧日志确认*：NanoMate 侧在 `nanomate_ext/channels/agentmate.py` 中使用了 `loguru.logger.info` 完整记录了 `[INBOUND]` 和 `[OUTBOUND]` 关键交互信息，内容精简且包含 `intent`, `task_id`, `session_id`。这些日志默认随系统启动方式保存，若使用 `nanobot` gateway 启动，会被重定向至 `~/.nanobot/logs/gateway.log`。
  - *备注：已定位并验证问题，后续在前端修复 `VisitorCard.tsx` 的消息合并逻辑即可解决。*

### Phase 59: 修复多用户并发时的 WebSocket 串流问题 (Fix WebSocket Cross-talk in High Concurrency)
- [x] **Task 59.1:** 分析多用户访问同一个 Agent (如 `/agentMate/#/card/`) 时发生的“串流” (Cross-talk) Bug。
  - *分析*：原有的 `ws.py` 中 `ConnectionManager` 错误地使用 `agent_id` 作为存储 WebSocket 连接的字典 Key (`self.active_connections[agent_id] = websocket`)。这导致多个访客访问同一个 Agent 时，后者的连接会覆盖前者的连接。
  - *分析*：原有的 `mqtt.py` 中处理 NanoMate 任务回调时，直接使用了 `manager.broadcast()`，导致端侧的执行进度和 LLM 总结被无差别地广播给了所有在线用户的浏览器。
- [x] **Task 59.2:** 引入会话级精细路由 (Session-based Routing) 重构 WebSocket 连接管理器。
  - *备注*：修改 `AgentMate/backend/app/services/agent/ws.py`，移除基于 `agent_id` 的字典映射。改为维护一个包含所有活跃连接的列表，并引入一个基于 `session_id` 的映射字典 `session_map`。新增 `register_session` 和 `send_to_session` 方法。
- [x] **Task 59.3:** 收束大模型及系统状态的推送边界。
  - *备注*：修改 `AgentMate/backend/app/api/v1/endpoints/agent.py`，在生成/获取到 `session_id` 后立即调用 `manager.register_session` 注册管道。将所有的 `manager.send_personal_message` 替换为直接使用当前上下文的 `await websocket.send_json` 进行点对点精确推送。
- [x] **Task 59.4:** 隔离端侧 (NanoMate) MQTT 异步回调消息。
  - *备注*：修改 `AgentMate/backend/app/services/mqtt.py` 的 `handle_callback_async` 逻辑，从 Payload 中解析出 `session_id`，将原本危险的全局 `manager.broadcast()` 替换为精确的 `manager.send_to_session(msg, session_id)`，仅在极端情况缺失 session_id 时作为兜底广播。
- [x] **Task 59.5:** 运行测试并验证重构后各项功能依然正常工作。
- [x] **Task 59.6 [Hotfix]:** 彻底移除 `mqtt.py` 中的 `manager.broadcast()` 兜底。防止端侧返回缺少 `session_id` 的异常时，将报错信息和日志串流广播给所有在线用户，引发严重的安全串流问题。

### Phase 60: 赋予主人记忆、强化设备推断与终端进度渲染 (Owner Memory & Terminal Logs)
- [x] **Task 60.1:** 后端解禁主人长效记忆。修改 `agent.py` 和 `chats.py`，允许对 Owner (主人) 进行对话 Facts 提取，并在连接时注入 `Owner Preferences & Known Facts (Long-term Memory)`。
  - *备注*：打破了之前只为访客提取记忆的限制，让 Agent 能够记住主人的设备偏好。
- [x] **Task 60.2:** 后端强化 LLM 意图推断能力。在 `decision.py` 的 System Prompt 中新增 `Inference Rule`。
  - *备注*：授权大模型在缺少 `device_id` 时，优先从长效记忆和上下文中自信推断并直接下发任务，大幅减少无意义的 `ASK_USER` 追问。
- [x] **Task 60.3:** 前端实现 NanoMate 终端执行进度渲染。在 `VisitorCard.tsx` 中拦截 MQTT `progress` 消息，并在聊天区自适应渲染深色极客风 Terminal 视窗。
  - *备注*：解决了长耗时物理任务下发后用户“瞎等”的黑盒体验。终端日志仅在 `thinking` 阶段滚动，收到最终回复或发新消息时自动清理。

### Phase 61: 交互式主人授权 (Interactive Owner HITL Approval)
- [x] **Task 61.1:** 后端文案与 Metadata 改造 (`NanoMate/nanomate_ext/agent/patched_loop.py`)
  - *备注：将硬编码提示改为带有角色带入感的 `⚠️ [需要主人授权] 检测到高危操作被拦截...`，并在 `OutboundMessage` 中附加 `metadata={"action_required": True, "options": ["approve", "reject"]}`。*
- [x] **Task 61.2:** 前端类型更新与 Metadata 映射 (`AgentMate/src/types.ts` 和视图层)
  - *备注：更新 `ChatMessage` 接口以包含可选的 `metadata`，并在历史记录获取与滚动加载时进行映射。*
- [x] **Task 61.3:** 交互式授权卡片渲染 (`AgentMate/src/pages/VisitorCard.tsx`, `AgentOSConsole.tsx`, `AppPreviewModal.tsx`)
  - *备注：修改前端消息气泡渲染逻辑，检测到 `metadata.action_required` 时，渲染包含明确审批（Approve/Reject）选项的交互式按钮。*
- [x] **Task 61.4:** 语料与文档统一 (`SKILL.md`, `5_AGENT_RULES.md`, `NanoMate_产品说明书.md`)
  - *备注：全局排查“管理员干预”等技术用语，统一更正为“主人授权”，增强沉浸感。*

### Validation Completed
- [x] Tested production build `npm run build` after fixing the camelCase property mapping issue in the UI.
- [x] Manually reviewed API and UI integrations regarding the device.user_id vs current_user.id mapping for MQTT endpoints.

### Phase 53: 修复 TTS 语音重复播报与 NanoMate 隐藏日志问题 (Fix TTS Replay & Hidden Logs)
- [x] **Task 53.1:** 修复 `text_sanitizer.py` 中过激的正则匹配导致带加粗（`**...**`）的文本被完全清空，从而引发后续流程异常的问题。
  - *备注*：修改 `AgentMate/backend/app/utils/text_sanitizer.py` 中的正则表达式 `r'\*[^\*]{1,50}\*'` 为带有负向先行/后行断言的 `r'(?<!\*)\*[^\*]{1,50}\*(?!\*)'`，确保它只匹配单个星号包裹的动作词（如 `*smiles*`），而不会误伤和清空 Markdown 加粗文本。
- [x] **Task 53.2:** 修复前端 `useAgentSocket.ts` 状态残留导致的音频重复播放 Bug。
  - *备注*：当 TTS 失败或被清空返回空字符串 `""` 时，由于 JS 中 `""` 是 falsy，`if (response.audio)` 逻辑会跳过 `setAudio` 更新，导致 React state 中残留上一次任务的音频 base64。一旦 `text` 发生变化触发 `useEffect`，就会导致旧音频被再次播放。已将判断条件修正为 `if (response.audio !== undefined)`。
- [x] **Task 53.3:** 修复由于环境变量 `NANOBOT_QUIET=1` 导致 NanoMate 侧 MQTT 通道日志（`[INBOUND]` / `[OUTBOUND]`）被错误屏蔽的问题。
  - *备注*：在 `NanoMate/nanomate_ext/__init__.py` 的 `patch_all` 方法中，移除了笼统的 `logger.disable("nanomate_ext")`，仅保留对 `patched_loop` 等高噪音模块的禁用，从而确保通道层的关键通信日志能够正常输出并被写入 `~/.nanobot/logs/gateway.log` 中。

### Phase 54: 移除端侧设备 (NanoMate) 冗余的 Capabilities 字段 (Remove Device Capabilities Field)
- [x] **Task 54.1:** 前端：清理 `NanoMates.tsx` 页面中的展示、新增和编辑表单，更新 `types.ts` 和 `api.ts`。
- [x] **Task 54.2:** 前端：清理 `LanguageContext.tsx` 中相关的翻译词条。
- [x] **Task 54.3:** 后端：清理 `models.py` 和 Schema 定义，移除 `capabilities` 字段。
- [x] **Task 54.4:** 后端：生成并应用 Alembic 迁移脚本。
- [x] **Task 54.5:** 后端：清理 Agent 系统 (`agent.py`, `tools.py` 等) 中关于 `capabilities` 的上下文注入。
- [x] **Task 54.6:** 文档：清理相关 API 说明文档中的多余字段。

### Phase 55: Verify NanoMate Interaction (agent: yangmac, device: nm-24620244071191)
- [x] **Task 55.1:** Analyse the issue: The Agent `yangmac` attempts to use `DispatchTaskToNanoMate` to interact with `nm-24620244071191`. The tool hardcodes the MQTT sender to `"agentmate"`. NanoMate's security `is_allowed` mechanism accurately drops requests from unauthorized senders not in its `allow_from` configuration.
- [x] **Task 55.2:** Provide Best Practice Solution: Instead of hardcoding `"agentmate"` in `nanomate_tools.py`, the backend must dynamically use `agent_id` as the `sender`. This allows the NanoMate edge device to securely authenticate commands mapped precisely to its authorized virtual agent.
- [x] **Task 55.3:** Backend fix: Update `AgentMate/backend/app/services/agent/nanomate_tools.py` (both `dispatch_task_to_nanomate` and `broadcast_task` functions) to use `agent_id if agent_id else "agentmate"`.
- [x] **Task 55.4:** Server Deployment & Restart: Use SSH bound to the local interface (`-b 192.168.6.199`) to bypass the Fake-IP proxy, copy the updated `nanomate_tools.py` directly to the `/opt/AgentMate/` deployment on `66.42.50.92`, and run `systemctl restart agentmate`.
- [x] **Task 55.5:** Verification: Run a simulated WebSocket chat against the production server `wss://www.neosoul.me` using user `yang`'s JWT token. Verified that the command `给出 nm-24620244071191 发送命令：打开记事本` correctly dispatches the task over MQTT, receives the encrypted callback from the remote edge device, and cleanly handles the `Access denied` gracefully via the LLM agent response (as the edge device's configuration intentionally locked out remote execution via an empty `allow_from` list). The entire end-to-end interaction flow operates correctly and securely.

### Phase 56: Remove `capabilities` field from NanoMates
- [x] **Task 56.1:** Remove `capabilities` from AgentMate backend codebase (already done in Phase 54 of AgentMate/docs).

### Phase 57: Fix Agent Creation Internal Server Error (Voice Foreign Key Constraint)
- [x] **Task 57.1:** Analyze issue: When a new agent is created with a Live2D avatar, the frontend sends an empty string `""` for `voiceId` if no specific voice is selected (since Live2D avatars might not strictly require a TTS voice, or the user hasn't chosen one). The backend attempts to insert `""` into the database. However, `voice_id` is a foreign key referencing the `voices` table. Since `""` is not a valid `voice_id` in the `voices` table, MySQL throws a `Foreign Key Constraint Fails` (IntegrityError 1452).
- [x] **Task 57.2:** Fix backend API: In `AgentMate/backend/app/api/v1/endpoints/agents.py`, explicitly cast `""` to `None` for both `avatar_id` and `voice_id` during agent creation (`create_agent`) and update (`update_agent`). This allows SQLAlchemy to correctly insert `NULL` into the database (which satisfies the nullable foreign key constraint) instead of an invalid empty string.
- [x] **Task 57.3:** Fix Frontend state handling: In `AgentMate/src/pages/Editor/AgentEditor.tsx` and `AgentMate/src/constants.ts`, the default `DEFAULT_AGENT` had `voiceId: 'v1'` and `avatarId: 'a4'`, which was changed to `''`. During `handleSave`, added explicit validation to require the user to select an avatar and a voice before allowing a `published` state save, showing an alert and switching to the relevant tab if missing.

### Phase 58: Optimize Deployment Script (update_version.py)
- [x] **Task 58.1:** Analyze issue: The current `update_version.py` relies on `deploy.py` on the production server to build the frontend and update Nginx. This causes unnecessary overhead, builds frontend on the server, and unconditionally overwrites Nginx configurations.
- [x] **Task 58.2:** Provide Best Practice Solution: Modify `update_version.py` to:
  1. Build the frontend (`npm run build`) locally.
  2. Zip the `dist` folder and upload it directly to `/opt/AgentMate/dist` to avoid building on the server.
  3. Compare the generated Nginx configuration against the existing `/etc/nginx/sites-available/agentmate` using `cmp` on the server, and only reload if changes are detected.
  4. Explicitly run database migrations (`alembic upgrade head`) and Python dependency updates via SSH commands instead of piping `yes y` to `deploy.py`.
- [x] **Task 58.3:** Implementation: Completely refactor `update_version.py` to implement the above strategy.

### Phase 62: 交互功能自驱验证与修复 (Agent ↔ NanoMate Integration Verification)
- [x] **Task 62.1:** **日志获取与链路分析 (大厂死亡倒计时)**。验证从 `/agentMate/#/card/` 发出的自然语言指令能否驱动端侧 `gemini-cli` 执行 `vibe-coder` 技能。
  - *备注：通过双端日志对时验证，云端在 `08:47:34 (UTC)` 下发 `delegate_task`，端侧收到后持续发送 `progress`（云端正确屏蔽了 TTS 语音），并在 6 分钟后完成了环境检测与代码生成，回传了最终 `reply`。全链路 O-T-A-R 自驱功能验证通过。*
- [x] **Task 62.2:** **多语言回复验证 (发现 Bug)**。验证在中文系统下，LLM 的最终回复是否优先使用中文。
  - *分析*：云端大模型收到的上下文被标记为 `lang=en`，导致最终使用了纯英文向用户汇报（`"The Vibe-Coder project has been successfully initialized..."`）。
  - *根因*：前端 `AgentMate/src/hooks/useAgentSocket.ts` 中的 `sendMessage` 缺失 `lang` 字段注入，导致后端 `websocket_endpoint` 执行 `data.get("lang", "en")` 永远回退为默认值。

- [x] **Task 62.3:** **端侧执行进度状态回显与简短语音播报 (Progress Feedback)**。
  - *分析*：之前在 Phase 48 为防噪音强行阻断了 `progress` 的 LLM 推理。用户需求是在终端打印的基础上，能够给到简短的文字气泡和语音回显（例如：“正在安装依赖...”）。
  - *实现*：修改 `mqtt.py`，允许 `msg_type == "progress"` 唤醒云端大模型；通过读取 DB 中的 `session_id` 历史记录将 `lang` 上下文一并传给大模型。
  - *实现*：修改 `process_agent_callback` 提示词，要求对 progress 进行极度克制（5字以内）的母语概括，并选择 `ReplyToHuman` 回调。生成后的简短音频和文字通过 WebSocket 广播到前端触发 TTS 播放，但**不存入 ChatMessage 数据库**，避免污染长效聊天记录。

### Phase 63: 修复云端幻觉包装与大上下文超限问题回退 (Fix Cloud Hallucination on Edge Errors)
- [x] **Task 63.1:** **分析端侧 LLM 报错特征**。查阅日志明确 529 Overloaded 和其他 API 异常在回传云端时的特征词（如 `Error calling LLM:`, `litellm.APIConnectionError`）。
- [x] **Task 63.2:** **扩大云端反幻觉拦截面**。修改 `AgentMate/backend/app/services/agent/__init__.py` 中的 `process_agent_callback`，将单一的 `"CRITICAL_SYSTEM_ERROR"` 匹配升级为多特征匹配。
- [x] **Task 63.3:** **优化强制输出 Prompt**。指示大模型不仅要直接输出错误，而且必须以“用户的语言 (in the user's language)”进行转述，彻底根除英文的礼貌性敷衍。

### Phase 64: NanoMate 客户端包管理与下载 (Client Package Distribution)
- [x] **Task 64.1:** **后端数据库更新**。在 `models.py` 中新增 `NanoMateRelease` 模型，生成 Alembic 迁移脚本并升级数据库，同时在 `4_BACKEND_DB.md` 中记录表结构。
  - *备注：新增 `NanoMateRelease` 表，生成并运行了迁移脚本，已在 4_BACKEND_DB.md 补充表说明。*
- [x] **Task 64.2:** **后端文件上传与静态资源路由**。在 `main.py` 中配置静态目录挂载（`/static/downloads`）；在 `nanomates.py` 中新增 `POST /packages` (限 Admin 上传) 和 `GET /packages` (查询最新可用包) API 接口。
  - *备注：在 `main.py` 增加了 static file mount，在 `nanomates.py` 增加了上传和获取 releases 的 API，采用 `aiofiles` 支持大文件。*
- [x] **Task 64.3:** **前端 API 与多语言准备**。更新 `api.ts` 支持上传和查询包信息；在 `LanguageContext.tsx` 中补充相关中英文词条。
  - *备注：在 `api.ts` 补充了 `getNanoMatePackages` 和 `uploadNanoMatePackage` 方法，并在 `LanguageContext.tsx` 补充了上传和下载包的多语言词条。*
- [x] **Task 64.4:** **设置页 (Admin) 上传功能**。在 `Settings.tsx` 中为超级管理员增加包上传区块（支持选择平台 `Windows/Mac` 和版本号，带有加载及成功状态反馈）。
  - *备注：抽取了 `UploadPackageTab.tsx` 组件并在 `Settings.tsx` 中增加了 `packages` tab。*
- [x] **Task 64.5:** **NanoMates 页公开下载功能**。在 `NanoMates.tsx` 页面顶部新增“下载客户端”卡片，调用 `GET /packages` 动态渲染可用版本的下载按钮。
  - *备注：在 `NanoMates.tsx` 顶部添加了一个下载卡片，动态从接口获取最新的 Windows 和 Mac 版本，并使用 Vite base 适配自动下载。*

### Phase 65: NanoMate 客户端版本管理功能完善 (Client Version Management)
- [x] **Task 65.1: 数据库与模型更新**。在 `models.py` 的 `NanoMateRelease` 表中增加 `is_enabled (Boolean, default=False)` 字段。生成并应用 Alembic 迁移脚本。同步更新 `4_BACKEND_DB.md`。
- [x] **Task 65.2: 后端 API 新增与改造**。修改 `nanomates.py` 中的 `GET /packages` 接口支持按启用状态过滤；新增 `PUT /packages/{id}/enable` 接口实现同平台版本的互斥激活；新增 `DELETE /packages/{id}` 实现包和文件的安全清理。
- [x] **Task 65.3: 前端多语言与 API 封装**。更新 `api.ts` 与 `types.ts`。在 `LanguageContext.tsx` 中补充关于版本列表、启用、删除相关的双语词条。
- [x] **Task 65.4: 重构管理员包管理 UI (`UploadPackageTab.tsx`)**。在上传表单下方增加版本历史列表，展示各平台包的上传时间及状态，并实装“启用”和“删除”的交互按钮。确保新上传的包默认为禁用状态，需要管理员手动启用。
- [x] **Task 65.5: C 端下载接口对齐 (`NanoMates.tsx`)**。确保普通用户界面卡片仅请求并展示 `is_enabled=True` 的最新激活版本。

### Phase 66: 修复前端属性映射与下划线变量名残留问题 (Fix Frontend Property Mapping)
- [x] **Task 66.1: 修复 NanoMate 客户端下载失败问题**。
  - *问题分析*：在 `NanoMates.tsx` 中错误使用了 `file_url`，而全局转换器已将其转为 `fileUrl`。导致生成了 `/agentMateundefined` URL。
  - *解决方案*：将 `winPackage.file_url` 和 `macPackage.file_url` 统一更正为 `fileUrl` 驼峰形式。
- [x] **Task 66.2: 修复 VisitorCard 终端进度日志无法显示问题**。
  - *问题分析*：`VisitorCard.tsx` 中使用 `msg_type` 判定回调，实际应为 `msgType`。
  - *解决方案*：更新所有对 `rawEvent.data` 中 snake_case 字段的访问。
- [x] **Task 66.3: 全局清理 metadata 中的 action_required 字段**。
  - *解决方案*：在 `AgentOSConsole.tsx`, `AppPreviewModal.tsx`, `VisitorCard.tsx` 中将 `action_required` 替换为 `actionRequired`，确保主人授权功能在全局 case 转换后依然可用。
- [x] **Task 66.4: 修复 Inbox 页面人工回复后的消息同步问题**。
  - *解决方案*：将 `Inbox.tsx` 中的 `res.chat_message` 修正为 `res.chatMessage`。

### Validation Completed (Phase 66)
- [x] Verified production database on `66.42.50.92` has correct `file_url` entries.
- [x] Verified Nginx logs for `/agentMateundefined` 404 errors.
- [x] Applied variable name fixes across 5 frontend files.
- [x] Confirmed `toCamelCase` recursive conversion logic in `caseConverter.ts`.


### Phase 67: 访客名片实时语音输入支持 (Real-time Voice Input for Visitor Card)
- [x] **Task 67.1:** 更新多语言字典。在 `LanguageContext.tsx` 中增加 `voiceNotSupported` 和 `listeningPlaceholder` 的中英文本。
- [x] **Task 67.2:** 在 `VisitorCard.tsx` 中引入 Web Speech API (支持 `SpeechRecognition` 和 `webkitSpeechRecognition`)，处理 `onresult`, `onerror`, `onend` 等事件，将识别的中间结果 (`interim`) 悬浮显示，最终结果 (`final`) 追加到聊天输入框中。
- [x] **Task 67.3:** 更新 UI 布局。在文本框左侧增加语音切换按钮 (`Mic`/`MicOff` 图标)，点击可切换监听状态并展现呼吸动画交互，支持 Safari/Chrome/Edge。
  - *AC: 用户点击麦克风图标，授权录音后，麦克风呈红色呼吸状态。用户说话时，输入框上方悬浮展示实时识别中间态文本，说话停顿后文本自动落入输入框。支持各主流浏览器且不支持时弹出多语言提示。*
  - *备注：已更新多语言字典，并在 VisitorCard 中接入了 `window.webkitSpeechRecognition`。实现了浮窗实时展示 interim 结果并将 final 结果追加到聊天框。添加了呼吸灯麦克风交互，满足多端浏览器的 STT 支持。*

### Phase 68: 修复访客名片 Web Speech API 在多端的兼容性与错误捕获 (Fix Web Speech API Compatibility)
- [x] **Task 68.1:** 更新 `LanguageContext.tsx`。增加针对 `network` 和 `not-allowed` 错误的本地化提醒文案 (如 `voiceNetworkError`, `voiceNotAllowedError`)。
  - *备注：补充了详细的中英文多语言提示，指引用户排查网络（如国内访问谷歌服务器）与权限（系统听写权限）问题。顺便清理了多语言词典的重复键。*
- [x] **Task 68.2:** 修复 Safari 浏览器无法启动听写的 Bug。在 `VisitorCard.tsx` 中识别 Safari 浏览器，并强制将 `recognition.continuous` 设为 `false`，以规避其底层安全机制引发的 `not-allowed` 崩溃。
  - *备注：通过 UserAgent 嗅探如果是 Safari 及其衍生浏览器（非 Chrome/Android），则自动将 `continuous` 回退为 `false`。*
- [x] **Task 68.3:** 增加明确的失败 UI 反馈。在 `recognition.onerror` 中捕获特定的 `error` 状态并弹出提示，明确告知国内 Chrome 用户需要代理环境，以及引导 Safari 用户检查系统“听写”设置。
  - *备注：增强了 `onerror` 的捕获逻辑，针对 `network` 和 `not-allowed` 等阻断性错误弹窗反馈，极大提高了用户感知的透明度。*

### Phase 69: 增强 Web Speech API - 连续监听与静默自动发送 (Continuous Listening & Auto-Send)
- [x] **Task 69.1: 引入状态 Refs 防抖与意图追踪**。在 `VisitorCard.tsx` 中增加 `shouldListenRef` (意图), `silenceTimerRef` (静默防抖) 以及 `currentInputRef` (解决闭包最新值)，确保在整个生命周期内准确控制语音引擎。
- [x] **Task 69.2: 重构 `onend` 实现不死监听 (Auto-Restart)**。当识别引擎因 Safari 安全策略或 Chrome 超时自动断开时，只要 `shouldListenRef` 为 `true`，则静默调用 `recognition.start()` 进行无缝重启。
- [x] **Task 69.3: 实现 2秒 静默自动发送 (Silence Detection)**。在 `onresult` 中增加防抖计时器。只要收到音频就重置；若持续 2秒 无音频收入且有有效文本输入，则自动触发文本发送，并将麦克风置于停止状态防止录入系统 TTS 回音。
- [x] **Task 69.4: 防止死循环崩溃 (Error Breaker)**。在 `onerror` 遭遇 `network`, `not-allowed` 等致命网络/权限错误时，强制将 `shouldListenRef` 设为 `false`，并阻断后续静音计时器，弹出提示。

### Phase 70: 代码库工程化整理 (Codebase Chore & Reorganization)
- [x] **Task 70.1: 重构 scripts 目录结构**。将原本散落在 `scripts/` 下的各类测试、部署、运维脚本进行分门别类，建立 `tests/ui_e2e`, `tests/api_ws`, `deploy`, `db_tools` 等子目录，提升代码库的可维护性和清晰度。
- [x] **Task 70.2: 清理并重构 ui_e2e 测试套件**。删除了废弃的草稿脚本 (`test_ui_playwright.py` 和 `playwright_test_edge_command.py`)。将本地开发回归套件集中到 `local_suite`，并将涉及生产环境连通性的测试重组为 `prod_smoke`（线上冒烟测试），合并了此前冗余的注册测试脚本。

### Phase 71: 移动端适配与布局优化 (Mobile Responsiveness & Layout Optimization)
- [x] **Task 71.1:** **重构主布局 (MainLayout) 增加侧边栏状态管理**。在 `App.tsx` 的 `MainLayout` 中引入 `isSidebarOpen` 状态，并实装移动端专用的 Header (包含汉堡菜单按钮)。
  - *AC: 在移动端（<768px）顶部显示 Header，且默认隐藏侧边栏。点击汉堡菜单可弹出侧边栏。*
  - *备注：在 MainLayout 中使用 useState 管理侧边栏开关，并增加了 md:hidden 的 Header。*
- [x] **Task 71.2:** **改造侧边栏 (Sidebar) 适配移动端交互**。使 `Sidebar.tsx` 在移动端以 `fixed` 覆盖层形式存在，增加背景遮罩 (Backdrop) 和内部“关闭”按钮。
  - *AC: 移动端侧边栏弹出时有平滑动画，点击遮罩或内部关闭按钮可收起。桌面端保持原有固定布局。*
  - *备注：使用了 Tailwind 的 fixed/sticky 切换逻辑，并增加了 z-index 控制与 transition 动画。*
- [x] **Task 71.3:** **优化移动端内容区域间距与滚动**。确保 `MainLayout` 的内容区在移动端 Header 存在时有正确的 `padding-top`，并防止双重滚动条问题。
  - *备注：由于 Header 是 flex 布局中的一个节点且 MainLayout 使用了 flex-col，内容区会自动排布，无需手动 padding-top。增加了 overflow-hidden 防止双滚动。*
- [x] **Task 71.4:** **同步 UI 架构文档 (3_UI_RULES.md)**。记录移动端适配的响应式断点准则与侧边栏组件的层级控制 (Z-index) 规范。
  - *备注：已更新 3_UI_RULES.md，明确了侧边栏响应式规范和 Z-index 阶梯。*

### Phase 72: 仪表盘智能推荐引擎 (Dashboard Recommendation Engine)
- [x] **Task 72.1: 数据库 Schema 更新**。在 `models.py` 的 `Agent` 模型中增加 `is_public` (Boolean, default=False) 字段。
- [x] **Task 72.2: 数据库迁移与初始化**。生成并应用 Alembic 迁移脚本。编写并运行脚本将现有的分身标记为 `is_public=True`。
- [x] **Task 72.3: 后端发现接口实现**。在 `app/api/v1/endpoints/agents.py` 中新增 `GET /discover` 端点，实现随机采样逻辑。
- [x] **Task 72.4: 推荐位权重算法 (Future-proof)**。支持 `JOIN` 收藏表和会话表，计算 `Score` 进行混合排序。
- [x] **Task 72.5: 前端集成**。在 `src/services/api.ts` 新增 `getDiscoverAgents`，并在 `Dashboard.tsx` 调用展示卡片，支持刷新。
