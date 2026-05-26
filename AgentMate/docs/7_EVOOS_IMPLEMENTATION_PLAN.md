# EvoOS Implementation Plan for AgentMate & NanoMate (L1 & L2)

## 🎯 核心愿景 (Vision)
将系统从“工具集”升级为具备“自我演化”与“痛觉反馈”的数字生命体。
*   **NanoMate 作为“肉身” (L1)**: 在物理设备上建立实时执行熔炉，具备真实的“痛觉”（报错反馈）与自愈能力。
*   **AgentMate 作为“灵魂” (L2)**: 在云端进行跨设备的性格建模、技能索引与潜意识提炼。

---

## 🏗️ 架构演进方案 (Evolution Strategy)

### L1: 物理执行熔炉与痛觉反馈 (The Crucible @ NanoMate)
**目标：** 利用 NanoMate 天然的物理隔离属性，赋予 Agent 在真实环境中的“代码自愈”能力。

#### 1. 物理熔炉 (Physical Crucible)
废弃在 AgentMate 云端部署 Docker 的计划。NanoMate 本身即是 Agent 进入物理世界的受限沙箱。
*   **有状态执行 (Stateful Execution)**: NanoMate 维护一个持久化的 Python 交互式环境（如 REPL 或驻留的子进程），确保连续的 Tool Call 能够复用上下文变量。
*   **本地自愈 (Local O-T-A-R)**: 当执行报错（产生 `stderr`）时，NanoMate 优先调用本地 LLM（方案 A）或请求云端指令进行反思。

#### 2. 痛觉反馈循环 (Error Feedback Loop)
1.  **感知 (Sense)**: 捕获代码运行的错误流、权限拒绝或依赖缺失。
2.  **痛苦 (Reflect)**: 将错误反馈给大脑。Agent 意识到“失败”而非死机。
3.  **修复 (Act)**: 自主重写代码、安装库或修改路径，直到任务在本地熔炼成功。

### L2: 云边协同记忆引擎 (Subconscious & Semantic Memory)
**目标：** 区分“生存技能”与“性格灵魂”，实现技能在边端沉淀，性格在云端进化。

#### 1. 技能芯片 (L2-Semantic @ NanoMate)
NanoMate 记录在熔炉中成功跑通的“高光时刻”。
*   **技能固化**: 成功的代码片段被打包为 `Skill Chip` (MANIFEST.json + Source)。
*   **本地召回**: 相同场景再次触发时，NanoMate 优先使用已习得的技能，无需重新推理。

#### 2. 性格芯片与潜意识 (L2-Subconscious @ AgentMate)
AgentMate 作为中央服务器，负责更高维度的性格建模。
*   **跨端同步**: NanoMate 将“感知到的偏好”和“新习得的技能索引”异步上报给 AgentMate。
*   **Dream Engine (潜意识引擎)**: AgentMate 的后台 Worker 汇总全端交互，分析用户的价值观、审美倾向，提炼并加密存储为 `Personality Chips` (文件形式物理隔离)。

---

## 🗺️ 落地实施路线图 (Implementation Roadmap)

### Phase 40: L2 潜意识基石 (Subconscious Foundation @ AgentMate)
1.  **[x] 数据库升级**: 建立 `AgentPersonality` 索引表。
2.  **[x] 存储基建**: 实现 `SubconsciousStorage` 系统，支持 `storage/personalities/` 下的文件级物理隔离。
3.  **[x] 反思器接口**: 实现 `POST /{session_id}/reflect` 触发云端性格提炼。

### Phase 41: L1 边端熔炉重构 (Crucible Sandbox @ NanoMate)
1.  **[x] 动态执行引擎**: 在 NanoMate 中引入有状态的代码执行器，支持持续捕捉 `stdout/stderr`。
2.  **[x] 痛觉自愈循环**: 在工具层捕获异常，并使用 `[EvoOS Pain Feedback]` 标签和详细的 `stderr` 将报错信息包装后喂给大模型触发重试。
3.  **[x] 技能固化服务**: 在 NanoMate 本地实现技能芯片的保存与索引逻辑 (`SaveSkillTool`)，持久化写入本地文件。

### Phase 42: 进化同步链路 (Evolution Sync)
1.  **[x] 技能上报**: NanoMate 成功习得技能后，通过 `SaveSkillTool` 主动下发 MQTT 意图通知 AgentMate，AgentMate 自动更新设备 tags。
2.  **[x] 性格下发**: AgentMate 在下发任务意图时，自动携带最新的 `Personality Chips` 摘要隐式挂载至 Payload 中，指导 NanoMate 以“更像主人”的方式执行代码。
