# Antigravity + nanobot: 融合演进与最佳实践方案蓝图
> **深度分析、可行性评估与实施蓝图**
> 本文档基于对 NanoMate 产品意图、架构约束、开发者痛点以及原始设计思路的全面研读，结合核心决策（选用 Redis Streams 作为事件总线，坚持轻量化 OS 进程级隔离、不引入 Docker），提炼出可落地的“AI-Native 软件基础设施”最佳实践方案。

---

## 目录
1. [一、NanoMate 核心心智模型与行为准则](#一nanomate-核心心智模型与行为准则)
2. [二、重编排（Antigravity）与轻运行时（nanobot）可行性深度评估](#二重编排antigravity与轻运行时nanobot可行性深度评估)
3. [三、前端界面演进与交互设计](#三前端界面演进与交互设计)
4. [四、工程暗坑与规避建议（结合 6_DEV_LESSONS 痛点）](#四工程暗坑与规避建议结合-6_dev_lessons-痛点)
5. [五、6 周落地实施路线图（Redis Streams + UV 进程级极简版）](#五6-周落地实施路线图redis-streams--uv-进程级极简版)
6. [六、总结与终局抉择](#六总结与终局抉择)

---

## 一、NanoMate 核心心智模型与行为准则

在将 `nanobot` 引入 `Antigravity` 大系统之前，必须深刻理解 `NanoMate` 底层 `nanobot_core` 的产品设计意图与架构约束。

### 1.1 产品意图：微型、高连通、原生体验
- **定位**：NanoMate 是为底层 AI Agent（基于 nanobot）提供全功能桌面端 GUI、API 网关及安全扩展的控制中心。其核心设计原则是：“在保持架构清晰的前提下，允许直接优化与修改核心库 (`nanobot_core`) 以实现更原生、高效的链路，同时通过外挂扩展 (`nanomate_ext`) 隔离特定业务逻辑，贯彻‘所有请求最终都传递给 nanobot 去真正执行’的准则”。
- **去中心化身份（DID）与动态配对**：系统摒弃了在 `.env` 中硬编码凭证的传统做法。NanoMate 在首次启动时本地随机生成 6 位 `Pairing PIN` 码。用户在云端输入该 PIN 完成认领，云端验证通过后下发一个绑定了特定 `AGENTMATE_USER_ID` 的 `Device Access Token` 给端侧，NanoMate 持久化保存此 Token 并以此作为后续通信的租户凭证（Tenant-based ACL）。
- **多通信渠道（Channels）**：支持 Telegram、Discord、以及专有的 `AgentMateChannel` (基于 TCP/WS/WSS 传输层的 MQTT 3.1.1/5.0 协议，支持公私钥双向签名与加密)。
- **原生终端控制（Native Terminal）**：弃用低效的 SSE/Chat-UI 伪流，基于 `xterm.js` + 后端 `PTY` 字节流实现真正的 ANSI 着色终端级别交互。
- **自定义技能（Custom Skills）**：内置专为 Atmosphere 氛围编程范式量身定制的 `vibe-coder` 和 `closed-loop-execution`（沙盒闭环验证技能），无缝挂载 `openclaw-master-skills` 的数百个原子技能。

### 1.2 架构约束与行为准则（AI 开发绝不可逾越的红线）
- **轻量无 SQL 化 (Database-Free)**：遵循“轻量化与无状态化”原则，不使用传统的 SQL 数据库。所有的配置（`config.json`）、定时任务（`jobs.json`）、密钥（`pairing_info.json`）均存在本地文件系统中。
- **单一主分支与跨平台适配**：共享相同的核心代码，由 `pyproject.toml` 中的 Environment Markers 处理平台（Mac/Windows）差异，利用 `uv` 虚拟机保证零运行时冲突与环境自愈。
- **统一抽象复用原则（The Unity Abstraction Principle - 极度重要）**：
  > [!CAUTION]
  > **历史教训 (2026-05)**：在实现 LLM Proxy 代理接口转发 Vertex AI 请求时，曾因绕过 NanoMate 原生的 `_build_chat_kwargs` 与提供商内部路由清洗逻辑，手动拼接参数并直接调用底层第三方库 `litellm.acompletion`，导致参数遗漏、鉴权失效并引发 400（API Key Invalid）和 404（NOT FOUND）异常。
  > **红线准则**：在开发新功能时，**绝对禁止绕过已有的核心抽象层重新造轮子**。必须复用 `provider.chat()` 和 `provider.chat_stream()` 原生接口，利用内置的清洗与鉴权环境注入。
- **痛觉自愈循环 (O-T-A-R Loop)**：端侧耗时沙盒任务执行失败后，不会抛弃错误，而是将 `stderr` 作为“痛觉反馈”附加给大模型下一轮，自动重写代码并重试，直至成功。
- **深度推理透传**：系统必须支持流式输出中的 `reasoning_content`，将 `<think>` 标签在 Web UI 中渲染为优雅的折叠面板，不可静默吞噬。
- **国际化（i18n）强规范**：严禁在前端页面硬编码任何用户可见的字符，必须统一使用 `t('key.path')`。

---

## 二、重编排（Antigravity）与轻运行时（nanobot）可行性深度评估

`Antig-nanobot.md` 提出了一个极具颠覆性的架构：**“重编排（Antigravity） + 轻运行时（nanobot）”**。

```mermaid
graph TD
    subgraph Layer 1: Control OS (Antigravity)
        Orchestrator[Orchestrator Brain] -->|Task Graph / DAG| Scheduler[Agent Scheduler]
        Scheduler -->|Context / Goal / Policy| TaskQueue[Task Queue / Redis Streams]
    end

    subgraph Layer 2 & 3: Execution Runtime & Sandbox (nanobot)
        TaskQueue -->|Consume| WorkerDaemon[Worker Daemon / Sidecar]
        WorkerDaemon -->|Start/Monitor| NanobotCore[nanobot Core Loop]
        NanobotCore -->|Execute Tools| Sandbox[UV Virtual Env / Process Sandbox]
    end

    subgraph Layer 4: Shared Cognitive & Memory
        VectorDB[(SimpleVectorDB / vectors.json)] <-->|Semantic Search| ContextBroker[Context Broker]
        DreamEngine[Dream Engine] -->|Sleep-Mode Consolidation| VectorDB
        ContextBroker <-->|Task Context| WorkerDaemon
        ArtifactRegistry[Artifact Registry] <-->|Immutable Assets| Sandbox
    end
```

### 2.1 方案优势与合理性
- **“大脑（控制）与小脑（执行）”解耦**：
  - `Antigravity` 极其适合用作“控制层（Layer 1）”，专注于复杂的顶层 DAG 调度、全局状态树、Artifact 治理以及人机协同。
  - `nanobot` 极其简单，其 loop（Message -> Context -> LLM -> Tool -> Result -> Next Turn）在单线程中执行，可读、可审计、不失控。作为执行层的 `Worker` 堪称完美。
- **以“资产（Artifact-first）”为核心代替“消息（Message-first）”**：
  - 在生产环境中，用户最终需要的是具体的成果（Diff 补丁、验证报告、日志归档），而非大模型话痨式的文本输出。把输出定义为不可变的 `Artifact`，能提供类 Git 的确定性状态。
- **分布式系统控制不确定性**：
  - 用消息队列加沙盒隔离的形式来控制智能体的并发和资源边界，这是大规模落地的唯一正确路线。

### 2.2 核心底座架构决策
为了追求极致的轻量化与一键运行能力，系统底层作出了如下关键决策：
1. **事件总线选用 Redis Streams**：彻底避免引入笨重的 NATS/Kafka，利用极轻量且本地常驻的 Redis Streams 承载任务分发，保证极低的内存占用与卓越的响应吞吐。
2. **沙盒隔离采用进程级极简环境自愈（不引入 Docker）**：
   - 彻底去除对 Docker 守护进程的依赖。
   - 利用 `uv venv` 秒级在 `~/.nanobot/workspaces/task-{task_id}/` 下构建干净的虚拟隔离环境。
   - 通过 Python `subprocess` 中的 `preexec_fn`（在类 Unix 系统下限制 uid/gid、设置 `rlimit` 控制 CPU 和内存上限、并利用 `chroot` 或指定非敏感目录）或 Windows 权限令牌进行 OS 级的安全约束。

---

## 三、前端界面演进与交互设计

为了直观展现引入 `Antigravity` “重编排大脑”后 NanoMate 界面发生的变化，我们设计了以下四大核心前端交互模块。

### 3.1 全局任务拓扑图（Visual DAG Graph Panel）
- **原 UI 状态**：原 Dashboard 只是静态的提供商管理和通道开关列表，主界面几乎完全由 Native Terminal 独占。
- **演进变化**：在主界面上方，引入了半透明毛玻璃质感的 **DAG 任务节点流**：
  - 当 Orchestrator（大脑）把用户的一句模糊诉求拆解后，前端会动态生成节点树（如：`Code Analysis` ──> `Test Execution` & `Security Scan` ──> `Deployment`）。
  - 当前正在执行的任务节点会呈现 **环形霓虹呼吸灯微动画**。
  - 悬浮点击节点，可以直接将下方的 Terminal 切换至该 Worker 的专属输出流。

### 3.2 折叠式深度思考流（Collapsible `<think>` Panels）
- **原 UI 状态**：原终端由 `xterm.js` 承载，思考过程与工具执行日志混杂，高频滚动导致信息淹没。
- **演进变化**：
  - 终端流在接收到 `reasoning_content` 时，前端会利用 `nanobot_core` 的原生分流过滤器自动将其抽离，并在 Terminal 顶部呈现一个 **“Deep Thinking...” 折叠层**。
  - 用户可以随时点击展开查看大模型的思维链，而下方的 Terminal 始终专注于输出干净的命令执行和编译结果。

### 3.3 悬浮式 HITL 安全确认卡片（Floating Approval Gate Card）
- **原 UI 状态**：拦截高危命令时，终端只能等待用户手动输入 `Approve / Reject` 文本，十分简陋且易误操作。
- **演进变化**：
  - 一旦底层的 Policy Engine 触发拦截，主界面背景会高斯模糊，并在终端正下方弹出一个 **Glowing Soft-Red（微红发光）的卡片**。
  - 卡片清晰列出安全风险（如越权删除），并提供 **[Approve (继续执行 - 绿色光晕)]** 和 **[Reject (中断终止 - 红色光晕)]** 两个玻璃态发光按钮，一键快速确认。

### 3.4 资产管理边栏与 Diff 对比抽屉（Artifacts Drawer）
- **原 UI 状态**：右侧的 `WorkspaceExplorer` 仅仅是单纯的本地文件树，无法直观看出 Agent 刚刚在后台修改了什么。
- **演进变化**：
  - 侧边栏新增 `Artifacts` 标签页，以不可变的 `artifact://` 统一格式列出当前 Task 产生的代码补丁或运行日志。
  - 点击列表中的 `.diff` 资产，会从右侧滑出一个 **Monaco-based Diff 对比抽屉**，以红绿双色清晰展示修改前后的代码差异，提供 GitHub PR 级别的 Review 体验。

---

## 四、工程暗坑与规避建议（结合 6_DEV_LESSONS 痛点）

在具体落地 Milestone 计划时，我们必须将 NanoMate 团队踩过的血泪教训（`6_DEV_LESSONS.md`）作为前置防御规范：

### 4.1 规避 nanobot 框架级复胖（Framework Creep）
- **挑战**：原方案提到给 `nanobot` 注入心跳、取消、快照和超时。如果把这些工程级机制全部写进 `nanobot_core` 的 core loop，会毁掉它的极简性。
- **最佳实践**：**采用 Sidecar (边车/守护进程) 模式**。
  - `nanobot` 核心代码只保留最干净的 `Next Turn` 决策。
  - 超时控制、信号捕获、心跳上报以及向系统总线（Redis Streams）汇报状态，均由包裹着 `nanobot` 的外围 `Worker Daemon`（轻量级 Python 进程）接管。

### 4.2 解决双层循环下的“异步中断”难题
- **挑战**：当 Orchestrator 发出 `Cancel` 指令时，`nanobot` 此时可能正深处第 5 轮 Tool Call 执行。直接 `kill -9` 进程可能会导致未保存的 `Artifact` 损坏。
- **最佳实践**：在 `nanobot` 执行工具前或进行 `Next Turn` 决策前，留出轻量级的**本地状态自检点**（例如检查一个本地临时共享文件 `.cancel_flag`），一旦判定为已取消，优雅地保存当前工作现场并主动抛出中断异常。

### 4.3 终端 PTY 的 silent 挂起与异常安全（Lessons 4）
- **挑战**：当 `nanobot` 启动交互式终端并在后台派发 `_consume_outbound()` 消费消息总线时，极易因格式化渲染错误导致后台消费线程崩溃，进而死锁。
- **最佳实践**：
  1. 保证消费消息总线的 background 任务绝对安全，必须具备万能异常捕获，并在 Exception 触发时强制将 `turn_done` 事件置为 `set()`，彻底释放终端输入锁。
  2. 实现 **Active Monitor 机制**。Orchestrator 主线程不要用 `await turn_done.wait()` 无限期死等。必须采用 100ms 级别的高频主循环探测，检查 background 消费任务和 agent 执行任务是否有一个已经 `done()`，一旦发现非正常结束，立即安全退出。

### 4.4 严格防止 UI 缓存与键盘事件吞噬（Lessons 2 & 3）
- **挑战**：
  1. WKWebView (Mac) 或 WebView2 (Windows) 会强力缓存 `index.html` 导致新前端不生效（Stale UI）。
  2. 中文输入法下打 `《` (Shift + `,`) 或 `》` (Shift + `.`) 可能会在 Web 终端被莫名吞噬。
- **最佳实践**：
  1. FastAPI 在托管前端单页应用（SPA）入口时，必须在 Response Headers 中注入强力防缓存头：
     ```python
     response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
     response.headers["Pragma"] = "no-cache"
     ```
  2. 在 Web 端 `NativeTerminal` 的 input 事件中，使用 **Dual-Order Active Bridge**（双序主动桥）对 keydown 和 input 进行并行动态标记，确保无论何种触发顺序都能正确识别 Shift 标点组合键并完美转发。

---

## 五、6 周落地实施路线图（Redis Streams + UV 进程级极简版）

根据用户的反馈意见（1. 采用 Redis Streams 队列；2. 采用纯 Python/OS 级虚拟环境隔离，不引入 Docker），我们剪裁和对齐了 6 周的极致敏捷路线图：

### 📅 Week 1: 基础设施与统一协议
- **Day 1-2**: 建立 Monorepo，引入 Redis 并在本地配置极简的 **Redis Streams** 通道。
- **Day 3**: 制定统一的任务格式 Schema：
  - 输入：`WorkerTask` 包含 `task_id`、`goal`（目标）、`context_refs`（只读上下文引用）、`constraints`（Policy 约束）。
  - 输出：`WorkerResult` 必须以 **`Artifact` 格式**为主（不允许纯文本口头复命，必须输出 diff, logs 路径）。
- **Day 4-5**: 开发 **Worker Daemon 边车进程**。实现子进程生命周期的基本拉起和控制。

### 📅 Week 2: nanobot 侧车化与生命周期控制
- **Day 1-2**: 将 `nanobot_core` 的 core loop 抽离。**Sidecar Daemon** 负责利用 Python 动态加载 core loop。
- **Day 3**: **心跳与取消机制**。Sidecar 启动 1s 间隔的 Background Heartbeat，并监听 Redis Streams 中的 `cancel` 信号。在 Tool 执行钩子中插入 `cancel` 标志自检，实现进程级的优雅中止。
- **Day 4-5**: **结构化日志与 Active Monitor**。对 `nanobot` 的 output bus 进行 JSON 格式序列化。在 Daemon 消费逻辑中增加万能捕获，防止因为 ANSI 乱码引起终端或日志线程死锁。

### 📅 Week 3: OS 进程级隔离与资产注册中心 (Artifact Registry)
- **Day 1-2**: **极简环境自愈（无 Docker）**。编写隔离环境生成器。当新 Task 启动时，Sidecar 瞬间在本地 `~/.nanobot/workspaces/task-{task_id}/` 下利用系统 `uv venv` 建立一个干净的局部虚拟环境，通过限制写入目录，实现进程级别的沙盒。
- **Day 3**: **文件系统即唯一真理源**。限制 nanobot 的工具（Tools）只能在此局部虚拟空间进行写入。
- **Day 4-5**: **Artifact 注册中心**。开发轻量文件扫描器，在任务 `completed/failed` 时，自动扫描工作区 `output/`。根据文件哈希值计算 checksum，生成不可变 URI 记录至 `~/.nanobot/cron/artifacts.json`：
  `artifact://task/{task_id}/worker/{worker_id}/{checksum}`。

### 📅 Week 4: 顶层编排脑 (Orchestrator Brain)
- **Day 1-2**: 在 Antigravity 层设计 **Task DAG Graph** 规划。LLM 负责将大 Goal 拆解成具有依赖关系的子任务图。
- **Day 3**: **并发调度器**。Orchestrator 根据依赖图从 Redis Streams 队列中按需分发任务，指派局部 Sidecar Worker 执行。
- **Day 4-5**: **错误恢复与自愈 (O-T-A-R)**。当 Worker Daemon 汇报任务失败并返回 `stderr` 时，Orchestrator 捕获此“痛觉反馈”，自动将报错信息组装成新的修正提示词（Pain Feedback），触发重试或指派新的诊断 Agent。

### 📅 Week 5: 智能上下文 Broker 与梦境整理机制
- **Day 1-2**: **Context Layering (上下文分层)**。
  - 禁止给底层 Worker 注入全量上下文。
  - Context Broker 动态解析：Global（系统规则） + Task（任务目标） + Partial Project（使用向量数据库召回的局部代码片段）。
- **Day 3**: 强制复用 NanoMate 的 **`SimpleVectorDB`** (纯 Python 实现，余弦相似度)，确保轻量级与多端适配。
- **Day 4-5**: **Dream Engine (梦境加工)**。在 Redis 中建立消息数计数器。当一个 Task 完成且系统进入空闲时，触发梦境反思压缩机制（Dream / Consolidation）：唤醒整理 Agent，回顾交互日志，提炼 facts 写入向量库 `vectors.json` 并清理短期 `HISTORY.md`。

### 📅 Week 6: UI 控制台、安全网关与联调
- **Day 1-2**: **Policy Engine 落地**。在 Sidecar 中拦截 `nanobot` 执行的 Shell 命令。凡是带有 `rm`, `kill` 等高危行为直接抛出 `HITLRequiredException`，暂停循环，向前端 UI 派发 Approval 卡片。
- **Day 3**: 开发前端 React 控制面板：包含 Task DAG 可视化展示、PTY 终端流展现（集成 `xterm.js`）、`Diff Viewer` 补丁对比工具、以及审批弹窗。
- **Day 4-5**: **端到端集成测试**。用户输入一个带有 Bug 的 Repo 链接 -> Orchestrator 拆解任务 -> Docker 沙盒中的 nanobot 分析并利用 `vibe-coder` 编写修复代码 -> 跑测试 -> 输出 Artifact 补丁 -> Web UI 展示 Diff 并等待用户审批 -> 确认后合并入主干。

---

## 六、总结与终局抉择

我们极力推荐将 `nanobot` 整合至 `Antigravity`。在定位上，不要把它当成一个全能的平台，而要当成一个**绝对服从、绝对干净、极低延迟且高度自愈的“边缘运行时 / Worker Runtime”**。

在终局抉择上，建议将我们的发展终点锁定在：
### **AI-Native Software Infrastructure (AI 原生软件基础设施)**
因为大模型厂商会不断把模型的大脑变得更聪明，但他们很难在企业私有云和边缘终端，针对复杂的虚拟化环境、网络控制、安全合规（HITL）以及不可变资产管理（Artifact Registry）去做精细化的操作系统级工程建设。

**重编排（Antigravity 风格的 AI OS 控制脑） + 轻运行时（nanobot 执行手）**，就是我们在这个时代最坚固的技术护城河。