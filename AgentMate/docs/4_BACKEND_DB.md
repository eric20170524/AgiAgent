# 数据与后端服务

## 1. 认证与授权 (Authentication)
- 系统拥有完整的自带账户体系，基于 **JWT Token** 进行鉴权。
- 支持角色划分 (`role`: `admin` 或 `user`)。系统启动时会初始化一个超级管理员账号 `root_mate`。
- **访客兜底机制**：对于未登录访问分享名片的用户，后端 WebSocket 会自动静默创建并分配 `visitor` (Anonymous Visitor) 账号，保障数据库外键约束与交互不中断。

## 2. 数据库核心结构 (Database Schema)
使用 SQLite (本地开发默认) / MySQL 搭配 SQLAlchemy ORM，核心实体包括：

**权限与全局配置表：**
- **`users`**: `id`, `email`, `phone`, `password_hash`, `role`, `is_active`。
- **`llm_providers`**: 全局大模型服务商配置表 (`provider_name`, `api_key`, `api_base`, `default_model`, `is_active`)。取代了系统对环境变量硬编码 API Key 的依赖。

**智能体与多模态资产表：**
- **`agents`**: 智能体配置表 (`id`, `name`, `system_prompt`, `avatar_id`, `voice_id` 等)。
- **`avatars`**: 外观资产表 (`image_url`, `model_url`, `type`)，支持图片与 Live2D。
- **`voices`**: 语音资产表 (`name`, `voice_id_external`, `is_cloned`, `language`)。

**边缘设备与关联表：**
- **`nanomate_devices`**: 本地离线设备注册表。包含 `public_key` (用于 DID 验签), `pairing_status`, `access_token`, `tags` (能力标签)。
- **`agent_nanomate_link`**: Agent 与 NanoMate 设备的 M:N 显式关联关系表。
- **`nanomate_releases`**: NanoMate 客户端安装包分发表 (`platform`, `version`, `file_url`, `is_enabled`, `uploader_id`)。

**交互流与长期记忆表：**
- **`chat_sessions`**: 记录会话流 (`status` 处理状态, `attention_reason` 升级原因, `human_takeover` 人工接管标志)。
- **`chat_messages`**: 历史消息表 (`is_leave_message` 留言标记)。
- **`agent_visitor_memories`**: 访客长期记忆表。通过后台大模型自动提取访客的关键事实（Facts）并固化。

## 3. 数据库迁移 (Database Migrations)
我们使用 **Alembic** 管理数据库版本。当 `models.py` 发生变更时，必须通过迁移脚本同步数据库。

### 常用操作流程
1. **生成迁移脚本**: `alembic revision --autogenerate -m "描述"`
2. **应用迁移**: `alembic upgrade head`

- **严禁手动改表**：禁止直接使用 SQL 客户端修改表结构。生成的 Python 脚本必须随代码提交到 Git。

## 4. 数据安全与配置规则 (Data Security & Config Rules)
- **API Key 零环境变量依赖 (No Env Fallback)**：系统已彻底移除针对 `GEMINI_API_KEY` 等敏感信息的环境变量兜底策略。所有 LLM 供应商的 API Key 必须通过管理后台 (`llm_providers` 表) 进行持久化配置。若数据库中未配置，系统将直接报错，严禁从 `os.environ` 隐式读取，以防止本地开发环境与生产环境配置混乱，并增强安全性。
- 全面实现了 **Row Level Security (RLS)**：在 FastAPI 的 Repository 数据访问层中，通过 SQL `WHERE user_id = :current_user_id` 来强隔离租户数据。超级管理员 (`admin`) 拥有绕过行级隔离查看全局用户与设备的权限。
- **防越权认知隔离**：在 WebSocket 对话引擎中，系统严格区分会话者身份。如果是访客（非 Owner），后端会在组装 Prompt 时**强制剔除**该 Agent 关联的所有物理设备上下文，从根本上防止访客利用大模型进行 Prompt Injection 来操控主人的边缘设备。

## 5. 第三方集成 (Third-Party APIs)
- **大语言模型 (LLM) 路由**：全面引入 `LiteLLM` (`LlmUniversal.py`)。支持动态读取数据库中激活的供应商 (Gemini, OpenAI, Anthropic, DeepSeek, Ollama 等) 及其模型和 Base URL，统一处理调用流与异常 (如配额不足、Key 错误)。
- **语音集成 (TTS)**：支持 Edge-TTS (微软)、gTTS (谷歌翻译)、ElevenLabs 及 Gemini 原生 TTS。具备本地音频文件缓存机制 (`cache/tts_previews`) 降低 API 调用成本。

## 6. 日志规范 (Logging Standards)
- **存储位置**：所有日志必须持久化到文件，默认路径为 `backend/logs/agentmate.log`。
- **输出终端**：日志应同时输出至 Console 与文件系统，带有明确的时间戳、模块名和级别。
- **诊断友好 (Observability)**：
  - MQTT 交互（如端侧设备握手、Challenge-Response PIN 码防篡改配对）需具备显眼的标记（如 `[PAIRING]`, `[PROBE]`），方便云端联调。
  - FastAPI 全局异常拦截器会自动捕获未处理的 Traceback 并写入日志。

## 7. 测试数据与环境隔离 (Testing & Seeding)
- **环境隔离**：在 `NODE_ENV=test` 或启动 E2E 模式时，优先使用独立的测试数据库 (如 `test.sqlite`)，严禁污染开发/生产环境。
- **数据种子 (Seeding)**：提供自动化初始化测试账号和预设业务数据的脚本。
- **状态清理 (Teardown)**：建议在测试环境下开放特定接口或 CLI 命令，以便在测试用例结束后一键清除产生的脏数据，确保测试的幂等性。
