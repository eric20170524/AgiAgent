# 产品需求文档 (PRD)

## 1. 一句话愿景 (Elevator Pitch)
AgentMate 是一款一站式 AI 智能体创作与预览平台，致力于帮助开发者和内容创作者低门槛地构建拥有专属人设、拟真语音以及可视化外观（如 Live2D 和照片级 Avatar）的互动型 AI 智能体应用，并能安全地指挥端侧物理设备 (NanoMate)。

## 2. 核心目标用户 (Target Audience)
- **AI 开发者与创客**：他们的核心痛点是打通大语言模型（LLM）、文字转语音（TTS）、前端数字人渲染以及端侧物理设备控制的完整链路技术门槛高、开发周期长。
- **虚拟 IP 运营与互动娱乐从业者**：他们的核心诉求是能够快速、可视化地捏造出一个具备特定性格、特定声线和特定形象的虚拟助理或陪伴型 AI，生成“数字名片 (Visitor Card)”进行分享。

## 3. 核心用户体验路径 (Core User Flow)
1. **系统配置 (Admin)**：超级管理员登录系统，配置全局可用的大模型供应商 (LLM Providers) 和默认模型。
2. **发现与管理 (User)**：用户登录后进入 Dashboard / My Agents 空间，浏览、星标或管理多模态 AI 智能体。
3. **可视化创作 (Creator)**：点击“Create”，进入 Agent Editor 工作流，配置 Persona（人设/指令/显式授权的端侧设备）、Appearance（外观模型）和 Voice（声音克隆与音色配置）。
4. **实时预览与多端交互 (Interactive)**：
   - **主人视角**：实时与分身对话，管理物理设备，或在“收件箱 (Inbox)”中处理访客留言和 AI 的求助 (Human-in-the-loop)。
   - **访客视角**：通过“数字名片”链接匿名或登录访问。分身会严守隐私边界，并为登录访客提取“长期记忆 (Long-term Memory)”。
   - **主人记忆感知**：分身能够提取主人的偏好和意图沉淀为“长效记忆”，并在多次交流后，智能推断并自动委派下属 NanoMate 设备执行复杂物理任务。

## 4. MVP 功能范围 (In Scope for MVP)
- **P0（必须有）:** 
  - 完善的多租户账户体系 (Admin/User 角色，JWT 鉴权，访客自动静默建号)。
  - 智能体基础设定（Persona 配置，包括 System Instructions、Greeting 等）。
  - 外观配置与前端可视化渲染（支持静态图片和动态 Live2D）。
  - 基于 WebSocket 的实时聊天流交互。
  - 工作台大盘（Dashboard，智能体列表、近期互动与星标）。
- **P1（最好有）:** 
  - 语音模块（Edge-TTS, gTTS, ElevenLabs 集成，音频流试听与生成）。
  - 全局大模型配置后台 (支持动态切换 OpenAI, Gemini, Anthropic, DeepSeek 等)。
  - 端侧设备管理与交互 (NanoMates 配对、DID 验签、标签化能力，及大模型通过 MQTT 下发物理指令)。
  - 访客数字名片与 Inbox 消息协同中心。

## 5. 🚫 明确不做的事 (Out of Scope) - 极度重要，防 AI 蔓延
> **AI 必读：** 除非用户明确要求，否则严禁自行添加以下功能，防止代码蔓延：
- [ ] 复杂的 C 端多租户计费与 Stripe 支付集成（目前仅做基础的用户隔离）。
- [ ] 第三方社交账号登录（如 Google/GitHub/微信登录暂不实现）。
- [ ] 大模型自身的微调 (Fine-tuning) 或 RAG 知识库的高级清洗面板。
