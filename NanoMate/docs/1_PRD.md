# 1_PRD.md: 产品需求文档 (NanoMate)

## 1. 一句话愿景 (Elevator Pitch)
NanoMate 是一个为底层 AI Agent (基于 nanobot) 提供全功能桌面端 GUI、API 网关及安全扩展的控制中心。**其核心设计原则是：在保持架构清晰的前提下，允许直接优化与修改核心库 (`nanobot_core`) 以实现更原生、高效的链路，同时通过外挂扩展 (`nanomate_ext`) 隔离特定业务逻辑，贯彻“所有请求最终都传递给 nanobot 去真正执行”的准则。**

## 2. 核心目标用户 (Target Audience)
- **AI 应用开发者/运营者**：他们的核心痛点是底层 Agent 缺乏可视化管理界面，多模型（Providers）和多通信渠道（Channels）的配置和状态管理繁琐。
- **企业系统管理员**：他们的核心诉求是确保 AI Agent 的运行安全，需要 Human-in-the-loop (HITL) 机制来拦截高危命令、敏感数据流出及潜在的破坏性操作。

## 3. 核心用户体验路径 (Core User Flow)
1. **可视化配置与启停**：用户进入 Dashboard，通过 UI 可视化配置大模型 Provider（如 OpenAI、Anthropic、Gemini、本地 vLLM）并开启网关与 Agent 服务。
2. **多渠道接入管理**：用户在 Channels 面板一键配置并接入多种通信平台（如 AgentMate 云端协同、Telegram、Discord、钉钉等）。
3. **原生终端与安全交互**：用户通过内置的 Native Terminal (基于 xterm.js 与 PTY) 界面与 Agent 进行真实的终端级交互，侧边栏提供 Workspace 文件树视图与系统级日志唤起。交互期间任何高危操作均会被扩展层的 HITL 机制安全拦截。
4. **系统托盘常驻**：关闭主界面后，应用以系统托盘 (System Tray) 形式常驻后台运行守护进程，保证本地 Agent 持续可用。

## 4. 核心概念：设备标识与云端授权 (DID & Access Token)
- **`AGENTMATE_USER_ID`**：代表用户在 AgentMate 云端的专属大账号标识（租户 ID）。系统采用多租户隔离架构。
- **`Device ID (DID)`**：代表当前这台 NanoMate 边缘设备的唯一身份凭证。严格贯彻“首次生成、文件持久化、全局唯一读取”原则，存储在独立的密钥文件中。
- **动态设备授权 (Device Flow)**：不再使用硬编码的 `.env`。NanoMate 首次启动时生成 6 位 `Pairing PIN`。用户在云端输入该 PIN 完成认领，云端验证通过后下发一个绑定了特定 `AGENTMATE_USER_ID` 的 `Device Access Token` 给端侧，NanoMate 持久化保存此 Token 并以此作为后续通信的租户凭证。
- **关系映射**：云端的 `AGENTMATE_USER_ID` 与物理设备是一对多 (1:N) 的绑定关系。通信时通过 DID、私钥签名及专属 Token，实现无感双向身份验证与租户数据隔离。

## 5. MVP 功能范围 (In Scope for MVP)
- **P0（必须有）:** 
  - 基于 FastAPI 的后端 REST API，用于封装和控制底层 nanobot CLI 服务（启停、状态、配置同步）。
  - 基于 pywebview 的跨平台跨桌面 GUI 客户端，支持系统托盘常驻守护。
  - 现代化的 Web UI 控制台：包含提供商（Providers）管理、通信通道（Channels）可视化配置与云端连通性诊断、定时任务（Cron）配置。
  - 原生终端与监控界面：支持 xterm.js PTY 终端交互，右侧面板支持 Workspace 文件树浏览，并支持调用 OS 原生应用打开日志/文件。
  - 安全与核心机制（nanobot_core）：Human-in-the-loop (HITL) 拦截器，防范破坏性系统命令、财务操作及隐私凭证泄露；原生提供沙盒环境（Crucible）与记忆系统。
  - 特定业务扩展层（nanomate_ext）：仅保留如 AgentMate 专属 MQTT 通信协议等轻量化业务插件，通过标准 Registry 挂载。
  - **自定义技能引擎 (Custom Skills Engine)**：内置了专为 Atmosphere 氛围编程范式量身定制的 `vibe-coder` 和 `closed-loop-execution` 沙盒闭环验证技能。
  - **统一内置精选技能库**：将精选 OpenClaw 技能合并进 `nanobot_core/nanobot/skills`，为 Agent 提供预设技能（Skills），避免运行时动态挂载和外部子模块路径问题。
- **P1（最好有）:** 
  - 运行时技能固化（Skill Chip）与端云特征字典自动同步。

## 6. 🚫 明确不做的事 (Out of Scope) - 极度重要，防 AI 蔓延
> **AI 必读：** 除非用户明确要求，否则严禁自行添加以下功能，防止代码蔓延：
- [ ] 复杂的 C 端多租户账户管理和角色权限划分（主要面向管理员的单实例控制）。
- [ ] 大模型自身的微调 (Fine-tuning) 或 RAG 语料库的复杂清洗面板。
