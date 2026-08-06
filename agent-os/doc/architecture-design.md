# Agent-OS 架构设计

文档版本：2026-06-21

## 1. 设计目标

Agent-OS 是一个本地化的多 Agent 执行操作层，用来把用户的高层目标拆解成可调度的任务 DAG，并交给本地 Worker 在受控工作区内执行。系统核心目标如下：

- 将自然语言目标转化为结构化任务图，支持依赖、并发调度和失败恢复。
- 复用 NanoMate / nanobot runtime 作为实际 Agent 执行引擎。
- 在本地 SQLite 中保留项目、DAG、消息队列、心跳、取消与 HITL 状态。
- 通过 Sandbox、Policy、HITL、Artifact Registry 把本地执行变成可控、可审计、可恢复的流程。
- 通过 Web 控制台展示项目、DAG 拓扑、Worker 状态、审批请求和执行资产。

## 2. 当前实现概览

当前 Agent-OS 由三个主要运行面组成：

- `agent-os/backend`：FastAPI 后端，提供项目管理、DAG 提交与查询、HITL、Worker 心跳、Artifact 查询和 SPA 静态托管。
- `agent-os/packages/shared`：共享内核模块，包括数据模型、编排器、SQLite 队列、上下文、策略、安全沙箱、资产注册、记忆巩固。
- `agent-os/workers/nanobot_worker`：Worker 守护进程，消费任务、准备沙箱、调用 NanoMate AgentLoop、注册资产并回写结果。

前端位于兄弟目录 `agent-os-web`。后端会在存在构建产物时挂载 `agent-os-web/dist`，提供同源 Web 控制台。

注意：`pyproject.toml` 和部分类参数仍保留 Redis Streams 命名，但当前 `EventBusManager` 的真实实现已经切换为 SQLite 本地队列表。文档按当前代码事实描述。

## 3. 总体架构

```mermaid
flowchart LR
    User["用户 / Web 控制台"] --> Web["agent-os-web React SPA"]
    Web --> API["FastAPI Backend"]

    API --> DB["SQLite agent_os_local.db"]
    API --> Orchestrator["Orchestrator"]
    API --> ArtifactsAPI["Artifact / HITL / Worker APIs"]

    Orchestrator --> DB
    Orchestrator --> Queue["SQLite message_queue\nstream_name: agent-os:tasks / agent-os:results"]
    Orchestrator --> LLM["NanoMate LLM Provider"]

    Queue --> Worker["WorkerDaemon"]
    Worker --> Sandbox["SandboxManager\n~/.nanobot/workspaces/task-*"]
    Worker --> Context["ContextBroker\nrules + memory + files"]
    Worker --> Policy["PolicyEngine\nHITL risk gate"]
    Worker --> AgentLoop["NanoMate AgentLoop"]

    AgentLoop --> Workspace["Project Workspace"]
    AgentLoop --> ArtifactDir[".agentos/tasks/<task>"]
    Worker --> Registry["ArtifactRegistry\n~/.nanobot/cron/artifacts.json"]
    Worker --> Dream["DreamEngine\n~/.nanobot/memory"]
    Worker --> Queue

    ArtifactsAPI --> Registry
    Web --> ArtifactsAPI
```

## 4. 核心模块职责

### 4.1 Web 控制台

实现目录：`agent-os-web/src`

职责：

- 提交用户目标到 `/api/dag/submit`。
- 读取 `/api/capabilities` 展示可用 Subagent Profile、NanoMate skills、工具白名单、模型策略和配置诊断摘要。
- 管理项目空间，调用 `/api/projects`。
- 定时刷新 DAG 列表、选中 DAG、Worker 心跳和待审批 HITL 请求。
- 使用 ReactFlow 渲染 DAG 拓扑。
- 在 DAG 节点和侧栏中展示 Subagent Profile、active skills、工具白名单、模型策略、生命周期 hook 策略、交付合同、自动补交节点和 repaired blockers，便于审计能力编排结果。
- 在当前 DAG 顶部展示 `capability_audit` 摘要，快速确认已解析 profile 数、能力 lane 数、contract warning、运行遥测、快照漂移、上下文预算 warning、Hook gate 和 handoff gate 数。
- 查看节点日志、执行详情、Artifact 内容与 Diff。
- 通过 `/api/hitl/respond` 对安全拦截或失败恢复进行批准、重试、拒绝。

### 4.2 Backend API

实现文件：`agent-os/backend/main.py`

职责：

- 启动 SQLite 数据库并初始化默认项目。
- 管理项目列表、新建项目、删除项目。
- 接收目标提交，创建 placeholder DAG，并以后台任务启动编排执行。
- 提供 DAG 摘要和完整状态查询。
- 提供 Worker 心跳、HITL pending、HITL respond 接口。
- 查询 Artifact Registry，并读取 Artifact 文本内容。
- 挂载 `agent-os-web/dist` 静态资源。

主要接口：

| Method | Path | 作用 |
| --- | --- | --- |
| GET | `/api/health` | 后端和 SQLite 健康检查 |
| GET | `/api/capabilities` | 获取能力目录：Subagent Profile、Skill、允许工具、拒绝工具和配置诊断 |
| GET | `/api/projects` | 列出项目空间 |
| POST | `/api/projects` | 创建或登记项目空间 |
| DELETE | `/api/projects/{project_id}` | 删除项目记录 |
| POST | `/api/dag/submit` | 提交目标，创建 DAG 执行 |
| GET | `/api/dags` | 获取 DAG 摘要列表 |
| GET | `/api/dag/status/{dag_id}` | 获取完整 DAG 状态 |
| GET | `/api/workers/heartbeats` | 获取 Worker 心跳 |
| GET | `/api/workers/lanes` | 获取能力 lane 健康状态：预期 profiles、在线 worker、兼容覆盖和离线状态 |
| GET | `/api/hitl/pending` | 获取待处理 HITL 请求 |
| POST | `/api/hitl/respond` | 提交 HITL 决策 |
| GET | `/api/artifacts` | 列出 Artifact |
| GET | `/api/artifacts/content` | 读取 Artifact 文本内容 |
| GET | `/api/design-judge/health` | Design Judge：OpenRouter + LangGraph 就绪 |
| GET | `/api/design-judge/models` | Design Judge：推荐 OpenRouter 模型目录 |
| POST | `/api/design-judge/run` | Design Judge：并行提案 + 评判（复用 LiteLLMProvider） |

### 4.3 Orchestrator

实现文件：`agent-os/packages/shared/orchestrator.py`

职责：

- 使用 NanoMate LLM Provider 将高层目标规划为“能力编排 DAG”形态的 `TaskDAG`。
- 将 LLM 输出解析为任务节点、依赖、Subagent Profile、必备工具、NanoMate Skill、执行路由、模型策略、生命周期 hook 策略、目标路径、约束与交接契约。
- 在构造 DAG 前执行 planner schema gate：校验 `tasks`、`task_id`、`goal`、list 字段、重复 task、未知依赖、自依赖和环依赖；失败时携带错误请求 planner 做一次 JSON 修复。
- 将 planner schema gate 的尝试次数、schema 修复状态、pattern quality 修复状态、capability label 修复状态、验证错误、任务/profile 统计、能力目录摘要、能力合同快照和紧凑 `capability_bindings` 记录到 `TaskDAG.planning_trace`，供 API 与 Web 审计。
- 将已解析节点的 profile、skills、tools、worker lane、模型策略、capability binding 来源、能力快照漂移、上下文预算 warning、运行遥测、调度等待、Hook gate 和 handoff gate 汇总到 `TaskDAG.capability_audit`；该字段会在规划、派发、结果回收和 HITL 状态变化后刷新，后端读旧 DAG 时也会补充当前目录相对冻结快照的漂移摘要。
- 通过 `CapabilityRegistry` 将 planner 输出校验到本地真实能力：agent profiles、可用工具名、`NanoMate/nanobot_core/nanobot/skills` 下的目录型 `*/SKILL.md` 和打包型 `*.skill`。
- 校验依赖存在性和 DAG 无环性。
- 根据依赖状态找到可运行节点并发布到任务队列。
- 在任务发布前注入上游 Artifact 上下文，并把上游 `handoff_manifest.json` 压缩为 `dependency_handoff_summaries` 供下游默认消费；summary 会保留 expected / satisfied / missing artifacts、compact artifact evidence 和响应摘要，完整 `dependency_handoffs` 仍保留给合同校验和 UI 审计。调度器会用上游 `handoff_validation` 自动插入 `handoff_completer` 补交节点；补交节点必须写出自身 `handoff_manifest.json` 且 `handoff_validation.ok=true` 才会覆盖原缺口，若补交仍不满足，再将下游节点挂起到 HITL。
- 将 planner 声明的 `target_paths`、registry 生成的 `capability_contract` / `capability_binding` 和 DAG 级 `capability_snapshot_ref` 写入 `context_refs`，并生成 `context_manifest`，供 Worker 延迟加载目录级规则、审计 Subagent 注入的 skills/tools/profile context，并供前端展示。
- 消费 WorkerResult，更新节点状态；若 profile 的 `hook_policy.mode` 要求强约束，成功结果也会先经过生命周期 hook gate。
- 执行 O-T-A-R 失败恢复：retry、compensate、abort / HITL。
- 在无法继续推进时取消未完成下游节点，避免调度器无限等待。

能力编排 DAG 的核心区别是：DAG 节点不再只是“自然语言子任务”，而是一个带执行角色、执行路由、模型策略、生命周期 hook 策略和能力契约的 Subagent 单元。例如前端页面设计节点会解析到 `frontend_designer` profile，并激活 `frontend-design`、`web-component-design`、`webapp-testing` 等真实 NanoMate skills，同时派生 `worker_pool=frontend`、`isolation=visual_task_session` 的 `execution_route`。Planner 负责拆分任务和建议能力，`CapabilityRegistry` 负责校验、补全并派生路由、`model_policy` 和 `hook_policy`，Orchestrator 会把最终 profile / skills / tools / route / model policy / hook policy / handoff / snapshot ref 归一化为 `WorkerTask.capability_contract`，Worker 再把选中的 skills 显式注入 AgentLoop，把 profile briefing 注入 NanoMate system prompt，把 `required_tools` 作为 ToolRegistry 硬白名单传入执行循环，并在创建 NanoMate provider 前应用 profile 声明的模型策略。

默认能力目录位于 `agent-os/config/capability_profiles.json`。它声明：

- `profiles`：可被 Planner 选择的 Subagent Profile。
- `default_skills`：该 profile 默认激活的 NanoMate skills。
- `required_tools`：该 profile 运行时允许暴露给 AgentLoop 的工具白名单。
- `tool_policy`：由 `CapabilityRegistry` 基于 `required_tools`、handoff contract 和 execution route 派生的工具使用策略，包含 preferred tool order、`exec` 使用边界和被禁止的编排层工具。
- `execution_route`：该 profile 对应的逻辑子 agent 路由，包含 `runtime`、`worker_pool`、`isolation` 和 `handoff_mode`。
- `model_policy`：该 profile 的可选 provider / model / `reasoning_effort` 路由。未声明时保持 Worker 的 NanoMate 默认配置；声明后由 Worker 在创建 provider 前覆盖 `config.agents.defaults`，并写入 telemetry。
- `hook_policy`：该 profile 的内置生命周期 hook 合同，声明必须审计的 Worker 生命周期点，例如 `model_policy_apply`、`tool_availability_check`、`context_manifest_refresh`、`artifact_registration`。`mode` 支持 `off`、`audit`、`warn`、`hitl`、`block`；Worker 不执行任意外部 hook 命令，只记录内置 hook 是否发生，Orchestrator 在结果回收时按策略审计、挂起人工确认或阻断下游。
- `handoff_contract`：该节点应交付给下游节点或人工审计的资产类型；其中 `artifacts` 声明交付物名称，`evidence` 声明每个交付物可接受的证据类型，例如 `screenshot_artifact`、`file_artifact`、`report_artifact`、`run_log`、`response_excerpt` 或 `artifact_name`。
- `planning_template`：该 profile 的规划模板，包含 `use_when`、`decomposition_hints`、`preferred_dependencies`、`preferred_successors` 和 `avoid`，用于约束 Planner 如何组合 DAG 节点。
- `infer_keywords`：当 Planner 未给出合法 profile 时的本地兜底推断规则。
- `context_files`：该 profile 专属的轻量规则文件，路径必须是仓库内相对路径。
- `dag_patterns`：顶层 canonical DAG patterns，描述常见目标类型的 profile 组合、依赖流和 handoff focus，例如 `frontend_feature` 会建议 `repo_explorer -> frontend_designer -> frontend_reviewer / qa_verifier`；每个 pattern 可声明中英文 `match_keywords`，Orchestrator 会按用户目标推荐匹配 pattern。
- `planning_quality_gate`：canonical DAG pattern 覆盖度的默认质量门策略，包含 `mode` 与 `min_coverage`；`mode` 支持 `off`、`warn`、`hitl`、`block`，单个 pattern 可用 `quality_gate` 覆盖默认策略。
- `capability_label_gate`：capability repair 后仍残留不可用 profile / skill / tool 时的默认策略，`mode` 支持 `off`、`warn`、`hitl`、`block`。
- `context_budget_gate`：节点上下文预算超限时的默认策略，`mode` 支持 `off`、`warn`、`hitl`、`block`；默认 `warn` 只审计，`hitl` 会在 Worker 派发前挂起节点，`block` 会阻止该节点执行并取消下游。
- `allowed_tools`：Planner 可以声明的工具集合；`spawn`、`agentos_task`、`message` 等编排层工具会被注册器拒绝，避免子任务再创建失控的多 agent 树。

`CapabilityRegistry.validate_catalog()` 会对能力目录做确定性诊断：缺失 skill、未知工具、被硬拒绝工具、缺失或越界的 context file、无效 execution route、无效 model policy、无效 hook policy、以及默认 skill 全部失效的 profile 都会进入 diagnostics，并通过 `/api/capabilities` 暴露给 Web 控制台。Model policy 诊断会检查未知字段、明显占位值、含空白的 provider/model、非法 `reasoning_effort`、缺少必要 model 或 provider 的配置；hook policy 诊断会检查未知字段、非法 mode、未知内置 hook 和字段类型错误。Skill catalog 会扫描 `NanoMate/nanobot_core/nanobot/skills` 下的目录型 `*/SKILL.md` 和打包型 `*.skill`；后者会从包内 `SKILL.md` 读取名称、描述和上下文估算，并把 `.skill` 包文件本身作为 snapshot 指纹来源。NanoMate `SkillsLoader` 也支持同样两种来源，因此 registry 解析出的 active skill 能在 Worker 执行时被 ContextBuilder 注入，而不是只停留在 planner catalog。

Orchestrator 在每次规划开始时还会调用 `CapabilityRegistry.build_capability_contract_snapshot()`，把当时的能力合同冻结到 `planning_trace.capability_contract_snapshot`。该快照包含配置文件 version / sha、planner catalog hash、全局 planning quality gate、capability label gate、生效的 profile 合同、canonical patterns、allowed / blocked tools 和每个 skill 源文件或 `.skill` 包的短 hash；每个节点只携带 `context_refs.capability_snapshot_ref`，指向同一个 snapshot。这样旧 DAG 的审计不依赖当前文件系统里的能力目录状态，后续 profile 或 skill 改动也不会让历史 DAG “换解释”。当旧 DAG 被重新读取或继续执行时，`CapabilityRegistry.compare_capability_snapshot()` 会把冻结快照与当前能力目录比较，并把 config、planner catalog、quality gate、capability label gate、tool set、profile、skill、pattern 的漂移摘要写入 `capability_audit.capability_snapshot`；Web 顶部用 `Snapshot Drift` 提示当前 DAG 是否已经偏离当时的能力合同。

Planner 调用前，Orchestrator 会用 `CapabilityRegistry.recommend_dag_patterns(goal)` 从 `dag_patterns` 中选出与目标关键词匹配的 canonical patterns，并把它们作为“Recommended dag_patterns”注入 planner prompt。Planner 输出通过 schema gate 后，`planning_trace.pattern_alignment` 会记录实际任务 profile 是否覆盖了推荐 pattern 的 profiles 和 dependency flow；`planning_trace.pattern_quality` 会按 `planning_quality_gate` 把缺失 profile 或缺失依赖流整理成质量门结果。若存在质量告警，Orchestrator 会先请求 Planner 做一次 pattern quality repair，要求只基于具体 gap 补齐 profile 或 dependency flow；修复结果必须再次通过 schema gate，且只有当 warning 减少或 action 降级时才会被接受。随后 Orchestrator 会运行 capability label quality 检查：如果 planner 仍声明了不存在的 profile、未知 skill 或 `spawn` / `agentos_task` 这类编排层工具，就把具体问题反馈给 Planner 做一次 capability repair，只允许修正 `agent_profile`、`recommended_skills` / `skills` 和 `required_tools`。修复后若 unresolved label 数下降才采用，并重新计算 pattern alignment / quality；若仍有残留 issue，则按 `capability_label_gate` 执行 `warn`、`block` 或插入 `capability_label_gate` 的 `SUSPENDED` HITL 节点。最终质量门结果会同步到 `capability_audit.planning_quality` 和 `capability_audit.capability_label_quality`。`planning_quality_gate.mode=warn` 只审计，`block` 会让规划失败并保留 trace，`hitl` 会插入 `planning_quality_gate` 的 `SUSPENDED` 节点并让根节点依赖它，人工 approve 后该 gate 变为 `SUCCESS` 才继续调度。

`CapabilityRegistry.build_profile_briefing()` 会把 profile、使命描述、execution route、model policy、hook policy、active skills、allowed tools、tool policy、handoff contract 和 profile 专属 context files 编译成运行时 briefing。Orchestrator 将其写入 `context_refs.profile_briefing`，Worker 传给 NanoMate，最终作为 `# Active Subagent Profile` 注入 system prompt。这让 Subagent Profile 不只是调度标签，而是实际影响执行行为的上下文工程片段。若 Planner 只声明 `handoff_contract.artifacts`，注册器会为常见交付物补齐默认 evidence 要求，例如 `screenshot` 默认需要 `screenshot_artifact`。

每个已解析节点还会生成 `context_refs.capability_binding`，用于回答“为什么这个 TaskDAG 节点绑定到这个 Subagent / skill / tool”。它记录 planner 原始建议、profile 默认能力、最终解析结果、profile 来源（planner 显式选择、关键词推断或 fallback）、skill/tool 来源（profile default、planner requested 或二者叠加）、route / model policy / handoff / tool policy 的派生原因，以及被过滤的未知或编排层能力。Orchestrator 会再生成 `capability_contract`，用于回答“这个节点最终被允许/期望怎样执行”：包含合同类型、profile、worker lane、model policy、active skills、required tools、tool policy 摘要、handoff contract、snapshot ref、binding 来源和 unresolved 能力 warning。紧凑 binding 会写入 `planning_trace.capability_bindings`，合同聚合会写入 `capability_audit.capability_contracts`；Worker 执行上下文和 Web 能力合同页签也会展示这些说明。

当前 `execution_route.worker_pool` 已参与调度认领：任务仍发布到同一个 `agent-os:tasks` 队列，但 `EventBus.consume_tasks()` 会读取 payload 中的 `execution_route.worker_pool`，只让匹配的 WorkerDaemon 认领该任务。默认 Worker 使用 `worker_pool=*` 兼容认领所有任务；通过 `AGENT_OS_WORKER_POOL=frontend` 启动的 Worker 只会消费 `frontend` lane。后续将不同 lane 映射为独立任务流时，不需要重写 Planner schema，只需要扩展调度层对 `execution_route` 的消费。

Orchestrator 派发前会用 Worker heartbeat 做轻量 lane 可用性检查：当系统已有在线 Worker，但没有目标 `worker_pool` 或 `*` Worker 时，节点保持 `PENDING`，并在 `context_refs.scheduler_wait_reason` 中记录等待原因，Web DAG 节点卡片会直接展示该提示。若没有任何 heartbeat，则按旧部署兼容路径继续派发。

GUI launcher 支持用 `AGENT_OS_WORKER_POOLS` 一次启动多个能力 lane，例如 `AGENT_OS_WORKER_POOLS=implementation,frontend,verification,handoff` 会为每个 pool 启动一个 WorkerDaemon。也可以设置 `AGENT_OS_WORKER_POOLS=auto`，由 launcher 从 `agent-os/config/capability_profiles.json` 自动展开所有 profile lane。未设置时仍启动单个 `*` 兼容 Worker，保持旧行为。

`context_refs.context_manifest` 记录 `target_paths`、实际命中的 `local_rule_files`、被忽略的越界目标路径，以及 `context_injections` / `context_budget`。其中 `context_injections` 汇总当前 Subagent 的 `agent_profile`、active skills、allowed tools、execution route、model policy、tool policy、capability contract、capability binding、capability snapshot ref、profile context files、handoff artifacts 和 profile 派生的 `context_budget_policy`；`context_budget` 记录这些上下文源的计数、active skill / local rule / briefing 字符量估算和 policy warnings。Orchestrator 在规划时生成初始 manifest，并在节点派发前基于当前 workspace 重新计算；若 `context_budget_gate.mode=hitl` 且存在 warnings，节点会以 `scheduler_wait_type=context_budget_gate` 挂起并等待人工批准；若 `mode=block`，节点会在进入 Worker 前失败并取消下游。Worker 执行前也会重新计算 manifest，保证运行时局部规则加载和能力上下文注入都可审计。当 warning 指向 active skill 上下文过大时，Worker 会把 AgentLoop 切到 active skill progressive loading：system prompt 只注入 skill 名称与目录型 `SKILL.md` 或打包型 `.skill` 位置，模型按需加载具体 skill 指令。

`TaskDAG.capability_audit` 是 DAG 级能力编排事实表，区别于记录 planner 尝试过程的 `planning_trace`。它从已校验的节点 payload、调度上下文和 WorkerResult 运行结果派生，汇总当前 DAG 的 profile / worker_pool / skill / tool / tool policy / model policy / hook policy / capability binding 来源分布、pattern quality gate 状态、能力快照漂移、被过滤的 unresolved skill / tool、节点状态、context budget warnings/gate、runtime telemetry、tool policy runtime compliance / availability、hook policy runtime/gate、handoff summary / blocker / override 统计和 scheduler waits；因此当 planner 建议不存在的 skill、误用 `spawn` / `agentos_task` 这类编排层工具、未完整覆盖命中的 canonical DAG pattern、能力目录相对历史 DAG 发生变化、Worker 实际切到 progressive skill context、profile 模型策略覆盖默认 provider/model、运行时 effective provider/model 与 requested model policy 不一致、运行时缺少必备生命周期 hook、`hook_policy.mode=hitl/block` 触发人工确认或阻断、运行时 tool hint 偏离 allowed/preferred tool policy、Worker 当前 ToolRegistry 缺少节点声明的 required tool、调度器自动插入 `handoff_completer`、节点等待某个 worker lane、上下文预算超限进入 HITL/block gate、或 HITL 批准继续执行时，API 与 Web 都能看到更新后的编排状态。

运行完成后，每个 `WorkerResult.execution_telemetry` 会记录该 Subagent 真实执行时的 `skill_context_mode`、上下文预算 warning 数、token usage、工具调用 hint、工具名、模型策略 requested/effective provider/model、注册产物数和 handoff 缺口数。Worker 同时把同一份 telemetry 写入 `handoff_manifest.json`，因此下游、Web 和后续审计都能区分“Planner 期望这个节点使用哪些能力”和“Worker 实际运行时发生了什么”。Orchestrator 会把所有节点 telemetry 聚合到 `capability_audit.runtime_telemetry`，Web 顶部显示覆盖节点数和 token 总量，节点详情页在能力合同旁展示上下文模式、token、tool hints、模型策略、生成资产和 handoff missing 统计。

运行工具审计分两层。第一层会把 `execution_telemetry.tool_names` 与节点的 `tool_policy.allowed_tools` / `preferred_tools` / `exec_policy` 对比，生成 `capability_audit.tool_policy.runtime_compliance`；这层默认不拦截，因为 Worker 的 ToolRegistry 已经负责硬白名单，它用于发现外部 Worker、历史 DAG 或异常执行结果中出现的越权工具、`exec` 策略违规，以及在专用读取/检索/编辑工具之前过早使用 `exec` 的倾向。第二层是 `tool_availability`：Worker 在创建 AgentLoop 后会把节点 `required_tools` 与当前注册的 `agent.tools.tool_names` 对比，缺少必备工具时直接失败并写入 `execution_telemetry.tool_availability`，Orchestrator 聚合为 `capability_audit.tool_policy.runtime_availability`，Web 顶部工具告警和节点详情都会显示缺失项。

### 4.4 SQLite Event Bus

实现文件：`agent-os/packages/shared/event_bus.py`

职责：

- 用 `message_queue` 表模拟 stream 语义。
- 通过 `stream_name` 区分任务、结果、HITL 请求和 HITL 响应。
- 支持发布、消费、ACK、删除消息。
- 管理取消标记和 Worker 心跳。

虽然接口中仍有 `redis_url`、`stream_name`、`consumer_group` 等参数，但当前实现不依赖 Redis。这样可以保留未来替换为 Redis Streams 或其他消息系统的边界。

### 4.5 WorkerDaemon

实现文件：`agent-os/workers/nanobot_worker/daemon.py`

职责：

- 循环消费 `agent-os:tasks` 任务，并按自身 `worker_pool` 过滤认领匹配的能力 lane。
- 为每个任务创建隔离 Sandbox，并解析真实项目工作区和 Artifact 输出目录。
- 构建多层上下文：执行工作区、上游 Artifact、全局规则、向量记忆、指定文件片段、任务目标。
- 配置 NanoMate AgentLoop，在受限工作区中执行任务。
- 将 DAG 节点解析出的 active skills 显式注入 AgentLoop 系统上下文。
- 将 DAG 节点解析出的 required tools 作为 ToolRegistry 允许列表；白名单外工具不会暴露给模型，越权调用也会被拒绝。
- 将 DAG 节点解析出的 execution route 注入执行上下文和日志，标识该任务所属的逻辑 worker lane、隔离模式和交付模式。
- 将 DAG 节点解析出的 model policy 应用到 NanoMate `config.agents.defaults.provider/model/reasoning_effort`，未声明时保持 Worker 默认配置。
- 将 DAG 节点解析出的 hook policy 作为内置生命周期审计合同，记录 `model_policy_apply`、`tool_availability_check`、`context_manifest_refresh`、`artifact_registration` 等 hook 是否发生；强约束动作由 Orchestrator 在 WorkerResult 回收后执行。
- 采集运行遥测：AgentLoop token usage、tool hint、active skill progressive-loading 模式、context budget warning、模型策略 requested/effective 值、生命周期 hook 完成/缺失情况、注册产物数和 handoff contract 缺口。
- 接入 PolicyEngine，在高风险工具调用时触发 HITL。
- 更新 Worker 心跳，主动检测取消标记。
- 扫描任务输出目录和变更的项目文件，注册不可变 Artifact。
- 自动生成并注册 `handoff_manifest.json`，把隔离 Subagent 的 profile、route、contract、合同校验结果、compact evidence、`handoff_summary` 和产物列表压缩成结构化交接面；调度器优先复用该 summary 为下游节点生成 `dependency_handoff_summaries`，避免把完整 manifest 当作普通文件片段注入执行上下文。
- 执行 DreamEngine 记忆巩固。
- 将 `WorkerResult` 发布到 `agent-os:results`。

### 4.6 SandboxManager

实现文件：`agent-os/packages/shared/sandbox.py`

职责：

- 为任务创建 `~/.nanobot/workspaces/task-{task_id}` 目录。
- 使用 `uv venv --system-site-packages` 快速创建轻量虚拟环境。
- 为 Worker 提供任务专属 Python 解释器路径。
- 支持销毁任务沙箱。

当前 Worker 在有 `workspace_root` 时会在真实项目目录中执行，Sandbox 主要承载虚拟环境、会话和运行时状态。

### 4.7 ContextBroker

实现文件：`agent-os/packages/shared/context_broker.py`

职责：

- 加载全局规则，优先使用 `agent-os/config/5_AGENT_RULES.md`。
- 根据 `context_refs.target_paths` / `context_refs.files` 延迟加载目标目录层级的 `CLAUDE.md`、`CLAUDE.local.md`、`AGENTS.md` 和 `.nanobot/rules/*.md`。
- 将文件或文本索引到 SimpleVectorDB。
- 用哈希词向量生成轻量 embedding。
- 根据任务目标召回相关记忆或代码片段。
- 拼装 Worker 执行所需的 layered context。

上下文层级：

1. 全局规则。
2. 目标路径触发的目录级本地规则。
3. 向量库召回的项目 / 记忆上下文。
4. 任务目标。
5. 任务指定文件列表与文件片段。
6. Worker 注入的工作区、Artifact 输出目录、上游 Artifact 信息。

### 4.8 PolicyEngine 与 HITL

实现文件：`agent-os/packages/shared/policy_engine.py`

职责：

- 继承 NanoMate `HITLManager`。
- 对高风险命令进行正则拦截：破坏性文件操作、进程终止、外部网络工具等。
- 触发 `HITLRequiredException` 后由 AgentLoop 暂停 pending tool calls。
- Worker 将审批请求发布到 `hitl_requests`。
- Orchestrator 也会把失败恢复、缺失 handoff contract 的下游节点，以及 `hook_policy.mode=hitl` 且运行时缺少必备 hook 的成功节点挂起为 `SUSPENDED`，通过 HITL 决定重试、终止或人工确认继续。
- Web / API 将人工决策写入 `hitl_responses`。

### 4.9 ArtifactRegistry

实现文件：`agent-os/packages/shared/artifact_registry.py`

职责：

- 为 Worker 产物计算 SHA-256。
- 生成 `artifact://task/{task_id}/worker/{worker_id}/{checksum}` URI。
- 将 Artifact 索引写入 `~/.nanobot/cron/artifacts.json`。
- 支持按任务或 DAG 前缀查询产物。
- 扫描目录时默认排除 `.venv`、`.git`、`__pycache__`、`node_modules` 等目录。

Artifact 类型：

- `code_patch`
- `run_log`
- `benchmark`
- `file`

### 4.10 DreamEngine

实现文件：`agent-os/packages/shared/dream_engine.py`

职责：

- 在任务完成后分析任务目标、日志、Artifact 和错误。
- 用 LLM 提炼长期 facts、rules 和 summary。
- 将 facts / rules 写入 `~/.nanobot/memory/vectors.json`。
- 将规则追加到 `~/.nanobot/memory/profile.json`。
- 将任务摘要追加到 `~/.nanobot/memory/HISTORY.md`。
- 将知识反思追加到项目根目录 `docs/knowledge_reflection.md`。

## 5. 数据模型

实现文件：`agent-os/packages/shared/models.py`

```mermaid
classDiagram
    class TaskDAG {
        string dag_id
        Dict nodes
        Optional project_id
        Dict planning_trace
        Dict capability_audit
    }
    class DAGNode {
        WorkerTask task
        List dependencies
        DAGNodeStatus status
        Optional WorkerResult result
        int retry_count
    }
    class WorkerTask {
        string task_id
        string goal
        Dict context_refs
        Optional agent_profile
        List skills
        List required_tools
        Dict execution_route
        Dict capability_contract
        List constraints
        Dict handoff_contract
        int timeout_ms
        Optional workspace_root
        string artifacts_out
    }
    class WorkerResult {
        string task_id
        string worker_id
        TaskStatus status
        List artifacts
        string logs
        Optional error
        Dict execution_telemetry
        float duration_ms
    }
    class Artifact {
        string id
        string task_id
        string worker_id
        ArtifactType type
        string path
        string checksum
        float created_at
    }

    TaskDAG --> DAGNode
    DAGNode --> WorkerTask
    DAGNode --> WorkerResult
    WorkerResult --> Artifact
```

## 6. 持久化设计

SQLite 默认路径：`agent-os/config/agent_os_local.db`

表结构：

| 表 | 作用 |
| --- | --- |
| `projects` | 项目空间索引 |
| `dags` | DAG 完整 JSON 快照 |
| `message_queue` | 本地消息队列，承载任务、结果、HITL 请求、HITL 响应 |
| `heartbeats` | Worker 当前任务、状态和 worker_pool |
| `cancellations` | 任务取消标记 |

本地文件存储：

| 路径 | 作用 |
| --- | --- |
| `<workspace>/.agentos/tasks/<task>` | 任务产物输出目录 |
| `~/.nanobot/workspaces/task-*` | 任务沙箱 |
| `~/.nanobot/cron/artifacts.json` | Artifact Registry |
| `~/.nanobot/memory/vectors.json` | 向量记忆 |
| `~/.nanobot/memory/profile.json` | 用户 / 系统习惯规则 |
| `~/.nanobot/memory/HISTORY.md` | 执行历史摘要 |

## 7. 关键流程

### 7.1 目标提交到 DAG 运行

```mermaid
sequenceDiagram
    participant UI as Web 控制台
    participant API as Backend API
    participant DB as SQLite
    participant O as Orchestrator
    participant Q as message_queue
    participant W as WorkerDaemon

    UI->>API: POST /api/dag/submit(goal, project_id)
    API->>DB: 保存 planning placeholder DAG
    API-->>UI: dag_id, status=planning
    API->>O: 后台执行 run_dag_background
    O->>O: LLM 规划 TaskDAG
    O->>DB: 保存 DAG
    loop 调度直到完成
        O->>Q: 发布 runnable WorkerTask
        W->>Q: 消费任务
        W->>W: 沙箱 + 上下文 + AgentLoop 执行
        W->>Q: 发布 WorkerResult
        O->>Q: 消费结果
        O->>DB: 更新 DAG 快照
    end
    UI->>API: GET /api/dag/status/{dag_id}
    API->>DB: 读取 DAG
    API-->>UI: DAG 状态
```

### 7.2 高层目标到能力编排 DAG

高层目标会被拆成一个或多个 `WorkerTask` 节点。是否涉及多个 Subagent 取决于目标复杂度和命中的 canonical DAG pattern：简单目标可以只有一个 `general_implementer` 节点；前端功能、API 变更、数据库变更、文档更新、安全审计等目标通常会形成多个 profile 分工的 DAG。例如“实现一个前端页面并验证”会优先拆成 `repo_explorer -> frontend_designer -> frontend_reviewer / qa_verifier`，其中每个节点都是独立 Subagent 执行单元。

```mermaid
flowchart TD
    Goal["用户高层目标"] --> Patterns["推荐 dag_patterns\nfrontend_feature / api_change / docs_update ..."]
    Patterns --> Planner["Planner 输出任务 JSON\nnode goal + dependencies + suggested profile/skills/tools"]
    Planner --> SchemaGate["schema gate\n字段、依赖、环检测、一次 JSON repair"]
    SchemaGate --> QualityGate["pattern quality gate\n覆盖 profile 与 dependency flow"]
    QualityGate --> CapabilityRepair["capability label repair\n修正未知 profile/skill/tool"]
    CapabilityRepair --> Registry["CapabilityRegistry 归一化\nprofile + default skills + required tools + route + handoff"]
    Registry --> Task["WorkerTask capability_contract\nSubagent + skills + tool whitelist + lane + handoff"]
    Task --> Context["context_manifest/profile_briefing\n局部规则 + profile context + budget"]
    Context --> Worker["WorkerDaemon / NanoMate AgentLoop"]
    Worker --> Result["WorkerResult + handoff_manifest\nartifacts + execution_telemetry"]
    Result --> Audit["capability_audit\n规划事实 + 运行事实"]
```

拆分与绑定遵循以下顺序：

| 阶段 | 产物 | 作用 |
| --- | --- | --- |
| Pattern 推荐 | `planning_trace.recommended_dag_patterns` | 根据目标关键词给 Planner 一个可解释的任务骨架。 |
| Planner 拆分 | `tasks[]` | 生成节点、依赖、目标、建议 profile / skills / tools / handoff。 |
| Schema gate | `planning_trace.attempts` | 阻止缺字段、重复 task、未知依赖、自依赖和环依赖进入 DAG。 |
| Pattern quality | `planning_trace.pattern_quality` | 检查是否覆盖推荐 pattern 的 profile 和依赖流。 |
| Capability repair | `planning_trace.capability_label_quality` | 修正不存在的 profile、未知 skill、未知或被禁止工具。 |
| Registry 归一化 | `WorkerTask.agent_profile` / `skills` / `required_tools` / `execution_route` | 把 Planner 建议落到本地真实 Subagent Profile、NanoMate skills 和工具白名单。 |
| 能力合同 | `WorkerTask.capability_contract` | 冻结该节点允许如何执行、应交付什么、绑定来源是什么。 |
| 运行注入 | `context_refs.profile_briefing` / `context_manifest` | 把 profile、skill、tool policy、snapshot ref 和上下文预算注入 Worker。 |
| 预算 gate | `context_budget_gate` / `scheduler_wait_type=context_budget_gate` | 在派发 Worker 前按 warn / HITL / block 策略处理超预算节点。 |
| 运行回写 | `WorkerResult.execution_telemetry` / `handoff_manifest.json` | 回写真实上下文模式、token、tool hints、产物和 handoff 状态。 |
| Hook gate | `hook_policy_gate` / `scheduler_wait_type=hook_policy_gate` | 在成功结果回收后按 audit / warn / HITL / block 策略处理缺失生命周期 hook。 |

因此 Agent-OS 当前没有让子任务在运行时再任意 `spawn` 新 agent；多 Subagent 是在 Orchestrator 规划期通过 `TaskDAG` 明确展开的。`spawn`、`agentos_task`、`message` 等编排层工具会被 `CapabilityRegistry` 拒绝，避免 Worker 内部再创建不可审计的二级 agent 树。真正允许暴露给 Subagent 的是 profile 合同里的工具白名单，例如前端设计 profile 会绑定 `frontend-design` / `web-component-design` / `webapp-testing` skills，并允许 `read_file`、`edit_file`、`write_file`、`grep_search`、`exec`、`browser_preview`、`take_screenshot`、`verify_web_project` 等执行工具。

### 7.3 失败恢复 O-T-A-R

```mermaid
flowchart TD
    Failed["WorkerResult FAILED"] --> RetryCheck{"retry_count < max_retries?"}
    RetryCheck -- yes --> RecoveryLLM["LLM 规划恢复动作"]
    RecoveryLLM --> Action{"action"}
    Action -- retry --> Feedback["把 pain feedback 注入 task.goal"]
    Feedback --> Pending["节点回到 PENDING"]
    Action -- compensate --> Comp["插入补偿任务"]
    Comp --> Pending
    Action -- abort/invalid --> Suspend["节点 SUSPENDED\n发布 HITL 请求"]
    RetryCheck -- no --> Suspend
    Suspend --> Human{"人工决策"}
    Human -- approve/retry/feedback --> Pending
    Human -- reject/abort --> Fail["节点 FAILED\n取消下游"]
```

### 7.4 HITL 安全审批

```mermaid
sequenceDiagram
    participant Agent as NanoMate AgentLoop
    participant Policy as PolicyEngine
    participant Worker as WorkerDaemon
    participant DB as SQLite Queue
    participant UI as Web 控制台

    Agent->>Policy: 工具调用检查
    Policy-->>Agent: HITLRequiredException
    Agent-->>Worker: outbound action_required
    Worker->>DB: publish_hitl_request
    UI->>DB: GET /api/hitl/pending
    UI->>DB: POST /api/hitl/respond
    Worker->>DB: 轮询 hitl_response
    alt approve
        Worker->>Agent: 继续执行
    else reject
        Worker-->>DB: 发布 CANCELLED result
    end
```

## 8. 状态设计

DAG 节点状态：

- `PENDING`：等待依赖完成或等待调度。
- `RUNNING`：已发布给 Worker 或正在执行。
- `SUCCESS`：Worker 成功完成。
- `FAILED`：任务最终失败。
- `CANCELLED`：任务被取消，或因依赖失败被取消。
- `SUSPENDED`：等待 HITL 决策，例如 O-T-A-R 恢复确认、handoff contract 缺失确认或 hook policy gate 确认。

任务结果状态：

- `SUCCESS`
- `FAILED`
- `CANCELLED`
- `SUSPENDED`

当前 Orchestrator 将 `SUSPENDED` 用在 DAG 节点层；Worker 安全审批期间会在内部等待 HITL，最终回写成功、失败或取消。若上游 handoff contract 缺失，调度器会先尝试插入 `handoff_completer` 节点，并只在该节点自身 handoff 校验通过时标记 `repaired_blockers`；若用户最终批准继续执行，节点会记录 `dependency_handoff_override` 后回到 `PENDING`。若成功结果缺少 profile 必需的生命周期 hook，`hook_policy.mode=hitl` 会让节点保持原 WorkerResult 并等待人工确认，approve 后恢复 `SUCCESS`；`mode=block` 会把节点转为 `FAILED` 并取消下游。

## 9. 安全边界

Agent-OS 的安全边界由多层组成：

- 项目工作区限制：Worker 在有 `workspace_root` 时设置 `restrict_to_workspace=True`。
- 任务沙箱：每个任务独立 venv 和 session/runtime 目录。
- PolicyEngine：拦截危险 shell / network / kill 等命令。
- HITL：危险动作必须等待人工 approve。
- Artifact checksum：产物注册时计算 SHA-256。
- SQLite WAL：本地队列支持多进程读写的基础并发能力。
- 取消标记：长任务可通过主动轮询及时停止。

## 10. 可扩展点

- 消息系统：`EventBusManager` 可替换为 Redis Streams、NATS、RabbitMQ 或远程队列。
- Worker 类型：当前是 NanoMate Worker，可增加 shell-only、browser、code-review、data-processing 等 Worker。
- Planner：当前由 NanoMate LLM Provider 规划能力编排 DAG，可替换为规则 planner、模板 planner 或混合 planner。
- Capability Registry：当前内置一组 agent profiles 和 NanoMate skill 解析逻辑，后续可扩展为可配置 profile、工具硬白名单、模型路由和 Worker 类型路由。
- Artifact 后端：当前是本地 JSON，可扩展为 SQLite 表、对象存储或内容寻址存储。
- HITL 通道：当前通过 Web 轮询，可扩展为桌面通知、移动端、IM 或自动策略审批。
- Memory：当前是轻量哈希向量，可替换为 embedding provider 或项目级索引。

## 11. 已知架构债务

- 依赖描述仍提到 Redis，但实际运行时使用 SQLite，需要统一 README、测试和依赖声明。
- `EventBusManager` 的 stream/group 命名兼容旧实现，概念上可以保留，但文档和测试需要明确“本地 SQLite queue”。
- Artifact Registry 使用 JSON 文件，随着产物增多可能需要迁移到 SQLite 或内容寻址索引。
- `get_artifact_content` 当前按传入路径直接读取文本文件，后续应基于 registry 进行路径白名单校验。
- Orchestrator 运行在 FastAPI background task 中，长任务可靠性依赖 API 进程生命周期，后续可拆为独立 scheduler 服务。
- Worker 创建 venv 依赖本机 `uv`，需要启动前健康检查。
