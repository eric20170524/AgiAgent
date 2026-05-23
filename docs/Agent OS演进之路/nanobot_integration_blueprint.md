# Antigravity + nanobot: 融合演进与最佳实践方案蓝图
> **深度分析与可行性评估报告**
> 本报告基于对 NanoMate 产品意图、架构约束、开发者痛点以及 `Antig-nanobot.md` 设计蓝图的全面研读，结合用户作出的技术决策（选用 Redis Streams，坚持极简进程隔离、不引入 Docker），提炼出可落地的“AI-Native 软件基础设施”最佳实践方案。

---

## 目录
1. [NanoMate 核心心智模型与行为准则](#1-nanomate-核心心智模型与行为准则)
2. [《Antig-nanobot.md》可行性与架构决策](#2-antig-nanobotmd-可行性与架构决策)
3. [前端界面演进与交互设计（含高保真 Mockup）](#3-前端界面演进与交互设计含高保真-mockup)
4. [工程暗坑与规避建议（结合 6_DEV_LESSONS 痛点）](#4-工程暗坑与规避建议结合-6_dev_lessons-痛点)
5. [优化后的 6 周落地最佳实践方案（无 Docker/Redis 极简版）](#5-优化后的-6-周落地最佳实践方案无-dockerredis-极简版)
6. [总结与终局抉择](#6-总结与终局抉择)

---

## 1. NanoMate 核心心智模型与行为准则

在将 `nanobot` 引入 `Antigravity` 系统前，必须深刻理解 `NanoMate` 底层 `nanobot_core` 的产品设计意图与架构约束。

### 1.1 产品意图：微型、高连通、原生体验
- **定位**：NanoMate 是基于端侧（Edge）的 Agent 控制中心。其核心原则是“所有请求最终都传递给 nanobot 去真正执行”。
- **去中心化身份（DID）**：通过端侧首次启动生成的 6 位 `Pairing PIN` 码与云端 `AgentMate` 建立配对握手。云端验证通过后下发 `Device Access Token` 和 `user_id`（租户隔离凭证）。
- **多通信渠道（Channels）**：支持 Telegram、Discord、以及专有的 `AgentMateChannel` (基于 TCP/WS/WSS 传输层的 MQTT 3.1.1/5.0 协议，支持公私钥双向签名与加密)。
- **原生终端控制（Native Terminal）**：弃用 SSE/Chat-UI 伪流，基于 `xterm.js` + 后端 `PTY` 字节流实现真正的 ANSI 着色终端级别交互。
- **自定义技能（Custom Skills）**：内置 `vibe-coder` 和 `closed-loop-execution`（沙盒闭环验证技能），无缝挂载 `openclaw-master-skills` 的数百个原子技能。

### 1.2 架构约束与行为准则（AI 开发绝不可逾越的红线）
- **轻量无 SQL 化 (Database-Free)**：不使用传统的重量级 SQL 数据库，所有的配置（`config.json`）、定时任务（`jobs.json`）、密钥（`pairing_info.json`）均存在本地文件系统中。
- **单一主分支与跨平台适配**：共享相同的核心代码，由 `pyproject.toml` 中的 Environment Markers 处理平台（Mac/Windows）差异，利用 `uv` 虚拟机保证零运行时冲突。
- **统一抽象复用原则（The Unity Abstraction Principle - 极度重要）**：
  > [!CAUTION]
  > **历史教训 (2026-05)**：在实现 LLM Proxy 代理接口转发 Vertex AI 请求时，曾因绕过 NanoMate 原生的 `_build_chat_kwargs` 与提供商内部路由清洗逻辑，手动拼接参数并调用 `litellm.acompletion`，导致参数遗漏、鉴权失效并引发 400 和 404 异常。
  > **红线准则**：在开发新功能时，**严禁绕过已有的核心抽象层重新造轮子**。必须复用 `provider.chat()` 和 `provider.chat_stream()` 原生接口，利用内置的清洗与鉴权环境注入。
- **痛觉自愈循环 (O-T-A-R Loop)**：Agent 运行代码或命令产生 `stderr` 时决不能直接放弃，必须通过 `crucible_executor` 沙盒反馈将错误（Pain Feedback）重新灌入 LLM，自动重写并重试直至成功。
- **深度推理透传**：系统必须支持流式输出中的 `reasoning_content`，将 `<think>` 标签在 Web UI 中渲染为优雅的折叠面板，不可静默吞噬。
- **国际化（i18n）强规范**：严禁在前端页面硬编码任何用户可见的字符，必须统一使用 `t('key.path')`。

---

## 2. 《Antig-nanobot.md》可行性与架构决策

`Antig-nanobot.md` 提出了一个极具颠覆性的架构：**“重编排（Antigravity） + 轻运行时（nanobot）”**。经过与用户的对齐，我们作出了最符合“轻量化与极致性能”的底层架构决策：

1. **消息队列选择：Redis Streams** (方案 A)
   - 彻底摒弃需要复杂 JVM 或笨重部署的 NATS/Kafka，直接利用极轻量且本地已常驻的 Redis Streams 承载任务分发。通过简单的 Python `redis-py` 即可完成高并发的生产者-消费者拓扑，保证系统内存占用极低。
2. **沙盒隔离选择：纯 Python 虚拟环境与 OS 进程级隔离（不引入 Docker）** (方案 B)
   - **完全去除对 Docker 守护进程的硬性依赖**。
   - 运行环境自愈：利用 `uv` 在 `~/.nanobot/workspaces/task-{task_id}/` 下秒级拉起一个隔离的虚拟环境（Venv）。
   - 权限约束：在 `crucible` 启动子进程时，通过 Python `subprocess` 中的 `preexec_fn`（类 Unix 系统下限制 uid/gid、设置 `rlimit` 控制 CPU 和内存上限、并利用 `chroot` 或指定非敏感目录）或 Windows 权限令牌进行 OS 级的安全隔离。这保留了 nanobot 最宝贵的“零外部依赖、一键极速运行”优势。

---

## 3. 前端界面演进与交互设计（含高保真 Mockup）

为了让用户直观地感受到引入 `Antigravity` “重编排大脑”后，NanoMate 的前端将发生哪些令人惊叹的视觉改变，我们在下方呈现了高保真暗色模式 UI 设计图，并对新增的四大核心交互模块进行详细拆解。

### 3.1 高保真 UI 设计效果图

![NanoMate Agent OS UI Mockup](/Users/lm/.gemini/antigravity/brain/eacb2cdf-4bd1-48ec-8c75-c6f1356570d0/nanomate_agent_os_ui_1779416587028.png)

---

### 3.2 交互变化一：全局任务拓扑图（Visual DAG Graph Panel）
- **原 UI 状态**：原 Dashboard 只是静态的提供商（Providers）管理和通道开关（Channels）列表，主界面几乎完全由 Native Terminal 独占。
- **演进变化**：在主界面上方或左侧，引入了**半透明毛玻璃质感的 DAG 任务节点流**（如上图所示）：
  - 当 Orchestrator（大脑）把用户的一句模糊诉求（"Analyze code & Fix main tests"）拆解后，前端会动态生成节点树：`Code Analysis` ──> `Test Execution` & `Security Scan` ──> `Deployment`。
  - **动态微动画**：当前正在执行的任务节点会呈现 **环形霓虹呼吸灯效果**，并有极细的光点流在连线上游动。
  - **节点点击透传**：鼠标悬停任意节点可悬浮展示当前的 Token 消耗与执行时间；点击节点可以直接将下方 Terminal 切换至该 Worker 的专属输出流。

### 3.3 交互变化二：折叠式深度思考流（Collapsible `<think>` Panels）
- **原 UI 状态**：原终端由 `xterm.js` 承载，所有的思考过程（Reasoning Content）和工具执行日志混杂在同一个终端窗口，长文本滚动极快，导致重要的代码修改提示被淹没。
- **演进变化**：
  - 终端流在接收到 `reasoning_content` 时，前端会利用 `nanobot_core` 的原生分流过滤器，自动将其抽离，并在 Terminal 顶部呈现一个 **“Deep Thinking...”** 的磨砂折叠层。
  - 用户可以随时点击展开查看大模型的思维链（Chain of Thought），而下方的 Terminal 始终专注于输出干净的命令执行、编译进度和测试跑通结果。

### 3.4 交互变化三：悬浮式 HITL 安全确认卡片（Floating Approval Gate Card）
- **原 UI 状态**：拦截危险命令（如越权删除、写敏感 `.env`）时，终端只能卡在命令行等待用户手动输入 `Approve / Reject` 文本，十分简陋且极易误操作。
- **演进变化**：
  - 一旦底层的 Policy Engine 触发拦截，主界面会变暗（Backdrop Blur），并在 Terminal 正下方弹出一个 **Glowing Soft-Red（微红发光）的卡片**（如设计图所示）。
  - 卡片清晰列出：`高危行为：尝试运行命令 "rm -rf src/old_module" 且该命令不在豁免名单中`。
  - 提供两个发光按钮：**[Approve (继续执行 - 绿色光晕)]** 和 **[Reject (中断终止 - 红色光晕)]**。用户一键即可确认安全放行，彻底实现图形化 Human-in-the-loop。

### 3.5 交互变化四：资产管理边栏与 Diff 对比抽屉（Artifacts Drawer）
- **原 UI 状态**：右侧的 `WorkspaceExplorer` 仅仅是单纯的本地文件树，无法直观看出 Agent 刚刚在后台到底修改、生成了哪些具体资产。
- **演进变化**：
  - 侧边栏新增 `Artifacts` 标签页，以不可变的 `artifact://` 统一格式列出当前 Task 产生的代码补丁、运行日志或性能基准（Benchmark）。
  - 点击列表中的 `.diff` 资产，会从右侧优雅地滑出一个 **Monaco-based Diff Viewer（代码差异对比抽屉）**，以红绿双色清晰对比修改前后的代码差异，完全对标 GitHub PR 的 Code Review 体验。

---

## 4. 工程暗坑与规避建议（结合 6_DEV_LESSONS 痛点）

在具体落地 Milestone 计划时，我们必须将 NanoMate 团队踩过的血泪教训（`6_DEV_LESSONS.md`）作为前置防御规范：

### 4.1 规避 nanobot 框架级复胖（Framework Creep）
- **挑战**：原方案提到在 Milestone 1 中要给 `nanobot` 注入心跳（heartbeat）、取消机制（cancellation）、快照（checkpoint）和超时（timeout）。如果把这些工程级机制全部写进 `nanobot_core` 的 core loop，会彻底毁掉它的极简性，退化成另一个 LangChain。
- **最佳实践**：**采用 Sidecar (边车/守护进程) 模式**。
  - `nanobot` 核心代码只保留最干净的 `Next Turn` 决策。
  - 超时控制、信号捕获、心跳上报以及向系统总线（Redis Streams）汇报状态，均由包裹着 `nanobot` 的外围 `Worker Daemon`（轻量级 Python 进程）接管。

### 4.2 解决双层循环下的“异步中断”难题
- **挑战**：当 Orchestrator 发出 `Cancel` 指令时，`nanobot` 此时可能正深处第 5 轮 Tool Call 执行。直接 `kill -9` 进程可能会导致未保存的 `Artifact` 损坏；而放任不管则会浪费巨额 Token。
- **最佳实践**：在 `nanobot` 执行工具前或进行 `Next Turn` 决策前，留出轻量级的**本地状态自检点**（例如检查一个本地临时共享文件 `.cancel_flag` 或线程安全事件），一旦判定为已取消，优雅地保存当前工作现场并主动抛出中断异常。

### 4.3 终端 PTY 的 silent 挂起与异常安全（Lessons 4）
- **挑战**：当 `nanobot` 启动交互式终端并在后台派发 `_consume_outbound()` 消费消息总线时，极易因格式化渲染错误（如 CJK 字符在部分终端中产生控制序列报错）导致后台消费线程崩溃。
- **最佳实践**：
  1. 保证消费消息总线的 background 任务绝对安全，必须具备万能异常捕获，并在 Exception 触发时强制将 `turn_done` 事件置为 `set()`，彻底释放终端输入锁，避免死锁挂起。
  2. 实现 **Active Monitor 机制**。Orchestrator 主线程不要用 `await turn_done.wait()` 无限期死等。必须采用 100ms 级别的高频主循环探测，检查 background 消费任务和 agent 执行任务是否有一个已经 `done()`，一旦发现非正常结束，立即打印 traceback 并安全退出，防止僵尸进程。

### 4.4 严格防止 UI 缓存与键盘事件吞噬陷阱（Lessons 2 & 3）
- **挑战**：
  1. 在 React Web 控制台进行调试时，WKWebView (Mac) 或 WebView2 (Windows) 会强力缓存 `index.html` 导致新前端不生效（Stale UI）。
  2. 中文输入法下打 `《` (Shift + `,`) 或 `》` (Shift + `.`) 可能会在 Web 终端被莫名吞噬。
- **最佳实践**：
  1. FastAPI 在托管前端单页应用（SPA）入口时，必须在 Response Headers 中注入强力防缓存头：
     ```python
     response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
     response.headers["Pragma"] = "no-cache"
     ```
  2. 在 Web 端 `NativeTerminal` 的 input 事件中，使用 **Dual-Order Active Bridge**（双序主动桥）对 keydown 和 input 进行并行动态标记，保证不管谁先触发，都能正确识别 Shift 标点组合键并完美转发。

---

## 5. 优化后的 6 周落地最佳实践方案（无 Docker/Redis 极简版）

根据用户的反馈意见（1. 采用 Redis Streams 队列；2. 采用纯 Python/OS 级虚拟环境隔离，不引入 Docker），我们重新剪裁和对齐了 6 周的极致敏捷路线图：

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
- **Day 4-5**: **Dream Engine (梦境加工)**。在 Redis 中建立消息数计数器。当一个 Task 完成且系统进入空闲时，触发异步的 Dream 任务：唤醒一个专门的“整理 Agent”，回顾刚才所有的交互日志，总结经验，持久化到长期向量记忆 `vectors.json`，并清理短期 `HISTORY.md`，彻底防止上下文爆炸。

### 📅 Week 6: UI 控制台、安全网关与联调
- **Day 1-2**: **Policy Engine 落地**。在 Sidecar 中拦截 `nanobot` 执行的 Shell 命令。凡是带有 `rm`, `kill` 等高危行为直接抛出 `HITLRequiredException`，暂停循环，向前端 UI 派发 Approval 卡片。
- **Day 3**: 开发前端 React 控制面板：包含 Task DAG 可视化展示、PTY 终端流展现（集成 `xterm.js`）、`Diff Viewer` 补丁对比工具、以及审批弹窗。
- **Day 4-5**: **端到端集成测试**。用户输入一个带有 Bug 的 Repo 链接 -> Orchestrator 拆解任务 -> Docker 沙盒中的 nanobot 分析并利用 `vibe-coder` 编写修复代码 -> 跑测试 -> 输出 Artifact 补丁 -> Web UI 展示 Diff 并等待用户审批 -> 确认后合并入主干。

---

## 6. 总结与终局抉择

我们极力推荐将 `nanobot` 整合至 `Antigravity`。在定位上，不要把它当成一个全能的平台，而要当成一个**绝对服从、绝对干净、极低延迟且高度自愈的“边缘运行时 / Worker Runtime”**。

在终局抉择上，建议将我们的发展终点锁定在：
### **AI-Native Software Infrastructure (AI 原生软件基础设施)**
因为大模型厂商（如 OpenAI、Anthropic）会不断把模型的大脑（Brain）变得更聪明，但他们很难在企业私有云和边缘终端，针对复杂的虚拟化环境、网络控制（WSS/MQTT）、安全合规（HITL）以及不可变资产管理（Artifact Registry）去做精细化的操作系统级工程建设。

**重编排（Antigravity 风格的 AI OS 控制脑） + 轻运行时（nanobot 执行手）**，就是我们在这个时代最坚固的技术护城河。
