# Agent-OS 核心功能设计

文档版本：2026-06-18

## 1. 功能范围

Agent-OS 的核心功能围绕“目标提交、任务拆解、受控执行、可视化追踪、失败恢复、资产沉淀”展开。

核心功能清单：

- 项目空间管理。
- 目标提交与 DAG 规划。
- DAG 调度与依赖执行。
- Worker 本地执行。
- 多层上下文构建。
- HITL 人工审批。
- O-T-A-R 失败自愈。
- Artifact 注册与浏览。
- Worker 心跳与任务取消。
- DreamEngine 记忆巩固。
- Web 控制台可视化。
- Design Judge：并行提案 + LLM 评判（LangGraph + OpenRouter）。

## 1.1 Design Judge（并行方案评审）

### 目标

对同一需求并行生成多套设计方案，再由 Judge 按统一标准打分并选出最优（Map-Reduce / Parallel Proposals + LLM-as-Judge）。

### 实现要点

- 编排：`packages/shared/design_judge_graph.py`（LangGraph `Send` fan-out → designer 节点 → judge fan-in）。
- LLM：**不自建 HTTP 客户端**；经 `packages/shared/openrouter_llm.py` 复用 NanoMate `LiteLLMProvider.chat_with_retry`，强制 `provider_name=openrouter`。
- 模型目录：`config/openrouter_models.json`（OpenRouter 风格 id，如 `anthropic/claude-sonnet-4.6`；勿预置 `openrouter/` 前缀）。
- API：
  - `GET /api/design-judge/models` — 推荐模型 + OpenRouter 就绪状态
  - `GET /api/design-judge/health` — LangGraph / OpenRouter 健康
  - `POST /api/design-judge/run` — 执行并行评审
- Web：顶栏「方案评审」抽屉（`DesignJudgePanel`）。

### 配置

在 `~/.nanobot/config.json` 配置：

```json
"providers": {
  "openrouter": {
    "apiKey": "sk-or-...",
    "apiBase": "https://openrouter.ai/api/v1"
  }
}
```

或设置环境变量 `OPENROUTER_API_KEY`。

## 2. 项目空间管理

### 2.1 目标

将用户本地目录登记为 Agent-OS 可执行项目空间。每次目标提交都绑定到一个项目，使 Worker 能在正确工作区中执行并收集产物。

### 2.2 数据结构

表：`projects`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | TEXT | 项目唯一 ID |
| `name` | TEXT | 项目名称 |
| `path` | TEXT | 本地绝对路径 |
| `created_at` | REAL | 创建时间 |

### 2.3 行为设计

- 后端启动时检查 `projects` 表。
- 若为空，优先 seed `/Users/lm` 与 `/Users/lm/pyProj` 下的子目录。
- 用户可通过 API 或 Web 控制台创建项目。
- 创建项目时如果目录不存在，后端会尝试创建目录。
- 删除项目只删除 Agent-OS 记录，不删除本地项目目录。

### 2.4 API

- `GET /api/projects`
- `POST /api/projects`
- `DELETE /api/projects/{project_id}`

## 3. 目标提交与 DAG 规划

### 3.1 目标

把用户的一句目标转换为可执行、可追踪、可恢复的能力编排 DAG。每个节点都是一个 Subagent 执行单元，包含任务目标、依赖、agent profile、必备工具、激活的 NanoMate skills、执行路由、模型策略、生命周期 hook 策略和下游交接契约。

### 3.2 输入输出

输入：

- `goal`：用户目标。
- `project_id`：可选，指定执行项目空间。

输出：

- `dag_id`
- 初始状态 `planning`
- 后续可查询的 `TaskDAG`

### 3.3 规划流程

1. API 接收 `POST /api/dag/submit`。
2. 生成 `dag_{timestamp}_{random}` 格式的 DAG ID。
3. 保存一个 planning placeholder 节点，状态为 `RUNNING`。
4. 启动后台 `run_dag_background`。
5. 后台根据 `project_id` 解析项目路径。
6. Orchestrator 调用 NanoMate LLM Provider，将目标拆为带能力契约的任务列表。
7. 解析后先执行 planner payload schema gate：`tasks` 必须非空，`task_id` / `goal` 必须存在，list 字段会规范化，重复 task、未知依赖、自依赖和环依赖会被拒绝。
8. 如果 schema gate 失败，Orchestrator 把验证错误和原始输出回传给 planner，要求只返回修复后的 JSON；修复回路只尝试一次。
9. 每次 planner 尝试都会写入 `TaskDAG.planning_trace`：记录 schema gate 版本、attempt 数、schema 修复是否发生、pattern quality 修复是否发生、capability label 修复是否发生、验证错误、任务/profile 统计、能力目录摘要、能力合同快照、紧凑 capability bindings 和输出 fingerprint；不保存完整 LLM 原文。
10. `CapabilityRegistry` 将 planner 输出解析到本地真实能力：agent profile、可用工具、`NanoMate/nanobot_core/nanobot/skills` 下存在的目录型 `*/SKILL.md` 或打包型 `*.skill`、profile 派生的 execution route / model policy / hook policy，以及节点级 `capability_contract` / `capability_binding` 说明。
11. 每个任务转为 `WorkerTask` 和 `DAGNode`。
12. task id 被扩展为 `{dag_id}:{task_id}`，避免跨 DAG 冲突。
13. 依赖也被映射为完整 execution task id。
14. 校验依赖存在性和无环性。
15. 若 canonical pattern quality 存在缺口，先请求 Planner 做一次 pattern quality repair；修复结果必须重新通过 schema gate，且只有 warning 减少或 gate action 降级时才采用。
16. 若 planner 仍声明不可用 profile、未知 skill 或被禁止的编排层 tool，执行一次 capability label repair；修复结果必须重新通过 schema gate，且只有 unresolved label 数下降时才采用。
17. 应用 `capability_label_gate`：`warn` 只记录审计，`hitl` 插入能力标签审查节点，`block` 让规划失败并保留 trace。
18. 应用 `planning_quality_gate`：`warn` 只记录审计，`hitl` 插入规划质量审查节点，`block` 让规划失败并保留 trace。
19. 生成 `TaskDAG.capability_audit`，汇总解析后的 profile、skill、tool、worker lane、model policy、hook policy、capability contract、capability binding 来源、pattern quality gate、上下文预算、hook gate 和 handoff gate 事实。
20. 保存完整 DAG 快照。

### 3.4 Planner 输出约束

LLM 必须返回 JSON：

```json
{
  "tasks": [
    {
      "task_id": "repo_scan",
      "agent_profile": "repo_explorer",
      "goal": "Scan repository and summarize structure.",
      "recommended_skills": ["codebase-onboarding", "code"],
      "required_tools": ["read_file", "list_dir", "glob_files", "grep_search"],
      "constraints": ["Only inspect files."],
      "handoff_contract": {
        "artifacts": ["repo_summary", "relevant_files"],
        "evidence": {
          "repo_summary": ["response_excerpt", "artifact_name"],
          "relevant_files": ["response_excerpt", "artifact_name"]
        }
      },
      "target_paths": ["."],
      "dependencies": []
    }
  ]
}
```

Planner 可以建议 `recommended_skills` 和 `required_tools`，并声明 `target_paths` 作为该节点预计操作的工作区相对路径。`handoff_contract` 使用 `artifacts` 声明交付物名称，并可用 `evidence` 为每个交付物声明验收证据类型，例如 `screenshot_artifact`、`file_artifact`、`report_artifact`、`run_log`、`response_excerpt` 或 `artifact_name`。最终写入 `WorkerTask.skills` / `WorkerTask.required_tools` / `WorkerTask.execution_route` / `context_refs.model_policy` / `context_refs.hook_policy` 的是 `CapabilityRegistry` 校验后的真实 NanoMate skill 名称、允许工具名、profile 派生路由、profile 级模型策略和内置生命周期 hook 合同。Planner 不直接输出 `model_policy` 或 `hook_policy`；它只能选择 profile，具体 provider / model / `reasoning_effort` 与生命周期 hook 由能力目录控制。Orchestrator 还会把这些最终能力归一化为 `WorkerTask.capability_contract` 与 `context_refs.capability_contract`：它是节点的执行边界，包含合同类型、profile、worker lane、model policy、hook policy、active skills、required tools、tool policy 摘要、handoff contract、snapshot ref、binding 来源和 unresolved 能力 warning。注册器还会基于工具白名单生成 `context_refs.tool_policy`：声明 preferred tool order、`exec` 的使用边界、被禁止的编排层工具和与 handoff 相关的工具策略。未知 skill label 会保存在 `context_refs.unresolved_skills`，不安全或未知 tool label 会保存在 `context_refs.unresolved_tools`，不会进入 AgentLoop 的 active skills 或 ToolRegistry 白名单。

注册器还会生成 `context_refs.capability_binding`，作为节点级“能力绑定说明”。它保留 planner 输入、profile 默认能力、最终 resolved profile / skills / tools、profile 选择来源、skill/tool 来源、route / model policy / handoff / tool policy 的派生说明，以及被过滤的 skill/tool 原因。例如前端设计节点会显示 `frontend_designer` 来自 planner 显式选择，`frontend-design` 可能同时来自 profile default 与 planner recommendation，`run_playwright_test` 来自 profile required tools 或 planner request，而 `spawn` / `agentos_task` 被标记为 `blocked_tool`。Orchestrator 会把紧凑 binding 写入 `planning_trace.capability_bindings`，并在 `capability_audit.capability_bindings` 汇总来源分布；执行合同的 ready / warning / contract_type 会聚合到 `capability_audit.capability_contracts`。

Profile 与 skill / tool / route / model policy / hook policy / contract evidence / planning template 的默认绑定由 `agent-os/config/capability_profiles.json` 管理。新增“前端设计 Subagent 关联页面设计 skill”这类编排能力时，优先新增或调整该配置中的 profile，而不是修改 planner prompt 或 Worker 代码。`model_policy` 是可选字段，未声明时使用 Worker 的 NanoMate 默认 provider/model；声明时 Worker 会在创建 provider 前覆盖 `config.agents.defaults.provider/model/reasoning_effort`，并把 requested/effective 值写入 telemetry。`hook_policy` 是内置生命周期 hook 合同，声明 Agent-OS 已知 Worker 生命周期点，例如模型策略应用、工具可用性检查、上下文 manifest 刷新和 artifact 注册；它不执行任意外部 hook 命令。`hook_policy.mode` 支持 `off`、`audit`、`warn`、`hitl`、`block`：`audit/warn` 只进入审计，`hitl` 会在成功结果缺少必需 hook 时挂起人工确认，`block` 会把该成功结果转为失败并取消下游。配置中的 `infer_keywords` 只作为 planner 输出缺失或非法时的本地兜底；正常路径仍由 planner 显式选择 `agent_profile`，再由 `CapabilityRegistry` 做确定性校验。本地兜底推断按更具体的关键词优先，例如 `landing page` 会优先于泛化的 `page`。

`CapabilityRegistry.build_capability_contract_snapshot()` 会在规划开始时冻结当前能力合同，并写入 `planning_trace.capability_contract_snapshot`。快照包含配置文件 version / sha、planner catalog sha、全局 planning quality gate、capability label gate、profile 合同、canonical pattern、allowed / blocked tools 和每个 skill 源文件或 `.skill` 包的短 hash。节点只携带 `context_refs.capability_snapshot_ref`，其中包含 snapshot sha、catalog sha、config sha 和计数摘要；Worker 执行上下文也会输出该短引用。历史 DAG 因此可以解释“当时”绑定了哪些能力，而不是被当前能力目录的后续改动重写。读取或继续执行旧 DAG 时，`CapabilityRegistry.compare_capability_snapshot()` 会把旧快照与当前目录比较，生成 `capability_audit.capability_snapshot`，标出 config、planner catalog、quality gates、allowed / blocked tools、profiles、skills 和 dag patterns 是否漂移。

`planning_template` 用来给 Planner 提供 profile-specific 拆分策略：`use_when` 描述何时使用该 profile，`decomposition_hints` 描述如何切分，`preferred_dependencies` / `preferred_successors` 描述常见上下游组合，`avoid` 描述不应交给该 profile 的任务。它不授予执行权限；最终工具、skill、route 和 handoff contract 仍由 `CapabilityRegistry` 校验和补全。

`dag_patterns` 是顶层 canonical DAG patterns，用来描述常见目标类型的 profile 组合、依赖流和 handoff focus。例如 `frontend_feature` 会提示 Planner 优先考虑 `repo_explorer -> frontend_designer -> frontend_reviewer / qa_verifier`；`api_feature` 会提示先做 API contract，再实现、验证和补文档。Pattern 可声明中英文 `match_keywords`，Orchestrator 会按用户目标推荐匹配 pattern，并在 prompt 中给出 `Recommended dag_patterns`。Pattern 只影响规划上下文，不绕过 schema gate、tool whitelist 或 handoff contract 校验。

当命中的 pattern 没有被最终 DAG 充分覆盖时，Orchestrator 会从 `planning_trace.pattern_alignment` 派生 `planning_trace.pattern_quality`。该字段记录缺失的 profile、缺失的 dependency flow、coverage、`min_coverage`、reason 和 action。应用质量门前，Orchestrator 会执行一次 pattern quality repair：把具体 warnings 回传给 Planner，要求保留有用任务但补齐缺失 profile 或 dependency flow；修复响应仍必须通过 planner schema gate。若修复后的质量 rank 改善，Orchestrator 接受新 DAG，并在 `planning_trace.quality_repair_*` 记录前后 warning 摘要；若未改善或修复失败，则保留原 DAG 并继续按 gate policy 处理。

Pattern repair 之后，Orchestrator 会运行 `planning_trace.capability_label_quality`：它用 `CapabilityRegistry.resolve_task_capabilities()` 预解析每个任务，统计不可用 profile、未知 skill 和被禁止或未知 tool。如果存在问题，会把具体 `task_id`、requested / resolved profile、unresolved skills 和 blocked tools 回传给 Planner 做一次 capability repair。该修复只允许改 `agent_profile`、`recommended_skills` / `skills` 和 `required_tools`，不能改写任务结构；只有 issue count 下降时才采用。这样 `spawn`、`agentos_task` 这类编排层工具会在规划阶段被纠偏，而不是只到执行合同里被动过滤。若 repair 后仍有 issue，则按 `capability_label_gate.mode` 处理：`warn` 只审计，`hitl` 插入 `capability_label_gate` 节点，所有根节点依赖该 gate，人工 approve 后继续执行；`block` 直接让规划失败并保留 trace。

`planning_quality_gate.mode` 支持：

- `off`：不生成 pattern quality warning。
- `warn`：只记录 warning，不影响调度。
- `hitl`：插入 `planning_quality_gate` 节点，节点状态为 `SUSPENDED`；所有根节点依赖该 gate，人工 approve 后 gate 变为 `SUCCESS`，reject/abort 会取消下游。
- `block`：规划阶段直接失败，调用方会保留 `last_planning_trace` 供失败 DAG 或 API 审计。

`planning_quality_gate.min_coverage` 控制触发阈值，单个 `dag_patterns[*].quality_gate` 可以覆盖全局默认。

`execution_route` 是从 profile 派生的逻辑子 agent 路由，而不是 Planner 自由生成的 worker 指令。当前字段包含 `runtime`、`worker_pool`、`isolation` 和 `handoff_mode`：例如 `frontend_designer` 会路由到 `worker_pool=frontend`，采用 `visual_task_session` 隔离语境，并要求以截图与资产形式交付。这对应 Claude Code 中“主 agent 创建隔离子 agent，子 agent 只回传摘要 / 产物”的架构思想；Agent-OS 先把它模型化为可审计的 DAG 契约，后续再将不同 `worker_pool` 映射到独立 worker group。`model_policy` 与 `execution_route` 同级：前者决定可选模型/provider 路由，后者决定执行 lane 和隔离/交付模式。

`CapabilityRegistry` 同时提供能力目录诊断：检查 profile 默认 skills 是否存在、required tools 是否在允许集合内、是否误用了 `agentos_task` / `spawn` 等编排层工具、execution route 是否完整，以及 model policy / hook policy 是否包含未知字段、占位值、非法 `reasoning_effort`、未知 hook 或缺失必要的 provider/model。诊断结果由 `/api/capabilities` 返回，Web 控制台用 OK / Warnings 摘要呈现。

每个已解析节点还会生成 `profile_briefing`：包含 profile 名称、使命描述、execution route、model policy、hook policy、active skills、allowed tools、tool policy、handoff contract，以及 `context_files` 中声明的 profile 专属规则。Worker 将该 briefing 传入 NanoMate AgentLoop，`ContextBuilder` 会把它注入 system prompt 的 `# Active Subagent Profile` 段落，并通过 NanoMate `SkillsLoader` 加载目录型 skill 或 `.skill` 包内的 `SKILL.md`，形成类似 Claude Code 子代理专用提示片段的隔离执行语境。`context_files` 必须是仓库内相对路径；缺失或越界会进入能力目录 diagnostics。

Worker 执行时，`ContextBroker` 会根据 `context_refs.target_paths` 和 `context_refs.files` 延迟加载目标路径目录链上的 `CLAUDE.md`、`CLAUDE.local.md`、`AGENTS.md` 和 `.nanobot/rules/*.md`。这使目录级规则只在相关 Subagent 节点中出现，避免把大型项目的所有规则预先塞入上下文。

`ContextBroker` 还会生成 `context_refs.context_manifest`，记录 planner 声明的 `target_paths`、实际加载的 `local_rule_files`、以及被忽略的越界目标路径。Manifest 也包含 `context_injections` 与 `context_budget`：前者记录当前 Subagent 注入的 profile、active skills、allowed tools、execution route、model policy、tool policy、capability contract、capability binding、capability snapshot ref、profile context files、handoff artifacts 和 profile 派生的 `context_budget_policy`，后者记录这些上下文源的计数、active skill / local rule / briefing 字符量估算和 policy warnings。该 manifest 会在 Web 能力合同页签中展示，用于审计“这个节点为什么拿到了这些局部规则和能力上下文”。当 warning 指向 active skill 上下文过大时，Worker 会把 AgentLoop 切到 active skill progressive loading：system prompt 只注入 skill 名称与目录型 `SKILL.md` 或打包型 `.skill` 位置，模型按需加载具体 skill。当前其他 budget policy 仍是 warning 级审计信号，后续可演进为自动压缩或 HITL gate。

`TaskDAG.planning_trace` 是 DAG 级规划审计面。Web 会在当前 DAG 顶部展示 planner attempts、recommended pattern 数、schema repair 状态和 quality repair 状态；API 返回完整 trace，便于定位“模型第一次输出哪里不合规、修复是否成功、最终用了哪些 profile”。`planning_trace.recommended_dag_patterns` 记录目标命中的 pattern 和关键词，`planning_trace.pattern_alignment` 记录最终输出覆盖了哪些 pattern profiles / dependency flow、缺了哪些；`planning_trace.pattern_quality` 将缺口整理成可配置 quality gate。如果规划最终失败，失败 DAG 也会保留 Orchestrator 最近一次 `planning_trace`。

`TaskDAG.capability_audit` 是 DAG 级能力编排事实面。它不记录 planner 原文，而是从已校验节点 payload、调度上下文和 WorkerResult 运行遥测派生：统计 profile / worker_pool / skill / tool / tool policy / model policy / hook policy / capability contract / capability binding 来源分布、pattern quality gate、能力快照漂移、被 `CapabilityRegistry` 过滤的 unresolved skill / tool、节点状态、`context_budget` warning、运行时模型 provider/model、运行时模型策略 requested/effective 一致性、运行时生命周期 hook 完成/缺失情况、hook policy gate action/decision、运行时工具合规性和必备工具可用性、`dependency_handoff_summaries`、handoff blocker / repaired blocker / override，以及当前 scheduler waits。Worker 会在执行前把 `required_tools` 与当前 AgentLoop ToolRegistry 对比；缺少必备工具时任务失败并写入 `execution_telemetry.tool_availability`，Orchestrator 聚合为 `capability_audit.tool_policy.runtime_availability`。Orchestrator 在规划、派发、结果回收和 HITL 决策后刷新它，后端状态读取会为历史 DAG 补充快照漂移审计；Web 顶部会展示 profile 数、能力 lane 数、pattern warning、snapshot drift、contract warning、预算 warning、工具告警、模型告警、Hook 告警、被过滤能力数和 handoff gate 摘要。

### 3.5 失败策略

如果规划失败：

- 创建一个 failed planning 节点。
- 将错误写入 `WorkerResult.error` 和 `logs`。
- 保存 DAG，供前端展示。

如果 planner 第一次返回的是可修复的结构错误，例如缺失 `goal`、依赖未知 task、或依赖成环，Orchestrator 会先请求一次 JSON 修复；修复后仍不满足 schema gate 时才进入规划失败路径。

## 4. DAG 调度与依赖执行

### 4.1 目标

根据 DAG 依赖关系调度任务，确保上游任务成功后才执行下游任务，同时支持并发可运行节点。

### 4.2 调度规则

- `PENDING` 节点只有在所有依赖节点为 `SUCCESS` 时才可运行。
- 调度器派发前会读取上游 `dependency_handoffs[*].handoff_validation`；如果上游清单明确报告 `ok=false`，调度器优先插入 `handoff_completer` 补交节点来补齐缺失交付物，并把原缺口的 `evidence_requirements` 传给补交节点，要求补交节点自身 `handoff_manifest.json` 校验通过后才覆盖原缺口。下游执行上下文默认消费 `dependency_handoff_summaries`，其中包含 expected / satisfied / missing artifacts、compact artifact evidence 和响应摘要；完整 `dependency_handoffs` 只作为合同校验和 UI 审计数据保留。
- 如果已尝试补交但合同仍未满足，或无法构造补交节点，下游节点进入 `SUSPENDED`，发布 `HANDOFF_CONTRACT_REVIEW` HITL 请求，并在 `context_refs.scheduler_wait_reason` 中记录缺失的交付物。
- 可运行节点被标记为 `RUNNING` 后发布到 `agent-os:tasks`，任务 payload 中携带 `execution_route.worker_pool`。
- 调度器会读取 Worker heartbeats：如果已有 Worker 在线，但没有匹配目标 `worker_pool` 或 `*` 兼容 Worker，该节点保持 `PENDING`，并写入 `context_refs.scheduler_wait_reason`。
- 每次派发尝试后，`capability_audit.scheduler_waits` 会反映仍在等待的 worker lane 或 handoff contract 节点，便于从 DAG 级别判断是能力 lane 缺席还是交接合同缺口。
- 如果没有任何 heartbeat，调度器按旧部署兼容模式继续派发，避免刚启动或单 Worker 环境被误判为缺席 lane。
- Worker 认领任务时可按 `worker_pool` 过滤；默认 `*` Worker 兼容所有 lane，专属 Worker 只认领匹配 lane。
- GUI 启动层可通过 `AGENT_OS_WORKER_POOLS=implementation,frontend,verification,handoff` 拉起多个专属 WorkerDaemon；也可设置 `AGENT_OS_WORKER_POOLS=auto` 从能力目录自动展开所有 profile lane。未配置时只启动单个 `*` Worker。
- 调度循环持续执行：dispatch runnable tasks、poll results、poll HITL responses、save DAG。
- 所有节点进入 terminal 状态后 DAG 完成。
- 如果没有 running/suspended/runnable 节点，说明被失败依赖卡住，未完成节点会被标记为 `CANCELLED`。

### 4.3 上游 Artifact 注入

调度节点前，Orchestrator 会读取依赖节点的 `result.artifacts`：

- 生成 `dependency_artifacts`。
- 如果 artifact 文件名为 `handoff_manifest.json`，解析为结构化 `dependency_handoffs`。
- 汇总上游 `handoff_validation` 为 `dependency_handoff_validation`，供调度器和 Web 判断是否存在缺失交付物。
- 将 Artifact path 注入 `context_refs.files`。
- 将 `workspace_root` 和 `artifacts_out` 写入 `context_refs`。

这让下游 Worker 能直接看到上游任务产物路径，也能读取上游 Subagent 的 profile、执行状态、handoff contract 和摘要，接近 Claude Code 子 agent “隔离执行后只回传摘要/产物”的交接模型。

## 5. Worker 本地执行

### 5.1 目标

Worker 是任务实际执行单元，负责受控调用 NanoMate AgentLoop，并把结果回写给 Orchestrator。

### 5.2 执行流程

1. Worker 通过 SQLite queue 消费 `agent-os:tasks`；若设置 `AGENT_OS_WORKER_POOL`，只认领匹配 `execution_route.worker_pool` 的任务。
2. 为任务创建 sandbox：`~/.nanobot/workspaces/task-{task_id}`。
3. 解析执行工作区：
   - 若 `workspace_root` 存在，使用项目目录。
   - 否则回退到 sandbox 目录。
4. 解析 Artifact 输出目录：
   - 通常为 `<workspace>/.agentos/tasks/<task>`。
5. 如果是项目工作区任务，执行前对项目文件做快照。
6. 配置 NanoMate AgentLoop：
   - workspace 指向项目目录。
   - sandbox venv bin 加入执行 PATH。
   - `restrict_to_workspace` 由 `workspace_root` 决定。
   - `WorkerTask.skills` 显式作为 active skills 注入系统上下文。
   - `WorkerTask.required_tools` 显式作为 ToolRegistry allowed list；白名单外工具不会出现在模型可调用 schema 中，直接调用也会被拒绝。
   - `context_refs.tool_policy` 进入执行上下文和 profile briefing，提示 dedicated tools 优先、`exec` 只用于构建/测试/脚本/Git 检查，并禁止子任务自行调用编排层工具。
   - `WorkerTask.execution_route` 写入 enriched goal，声明逻辑 worker lane、隔离模式和交付模式。
   - `context_refs.model_policy` 在创建 provider 前应用到 NanoMate config，覆盖 provider / model / `reasoning_effort`；未声明时保持 Worker 默认。
   - `context_refs.hook_policy` 进入执行上下文和 telemetry，用于审计内置生命周期 hook 是否发生；`hitl/block` 动作由 Orchestrator 在结果回收后统一执行。
   - `WorkerDaemon.worker_pool` 控制队列认领范围，形成同队列上的能力 lane 调度。
7. 构建 enriched goal。
8. 执行 AgentLoop。
9. 执行期间更新 heartbeat，轮询 cancellation。
10. 若触发 HITL，则发布审批请求并等待响应。
11. 任务结束后写 `execution.log`。
12. 注册 execution log、任务输出目录、变更的项目文件。
13. 写入并注册 `handoff_manifest.json`，包含 profile、skills、execution route、model policy、hook policy、handoff contract、合同校验结果、响应摘要和生成 artifact 列表。
14. 触发 DreamEngine 记忆巩固。
15. 发布 `WorkerResult` 到 `agent-os:results`。
16. ACK 并删除原任务消息。

### 5.3 WorkerResult

WorkerResult 是 Orchestrator 判断节点状态的唯一事实来源：

```json
{
  "task_id": "dag_x:repo_scan",
  "worker_id": "worker-abcd1234",
  "status": "SUCCESS",
  "artifacts": [],
  "logs": "execution log",
  "error": null,
  "duration_ms": 1234.5
}
```

## 6. 多层上下文构建

### 6.1 目标

控制上下文大小，同时让 Worker 拥有足够完成任务的信息。

### 6.2 上下文来源

- Agent-OS 执行工作区说明。
- 上游依赖 Artifact 列表。
- 上游 `dependency_handoff_summaries` 摘要，包括已满足交付物和 compact evidence 类型。
- 全局行为与风控规则。
- 向量记忆召回结果。
- 当前任务目标。
- 指定文件路径与小文件内容片段。

### 6.3 全局规则加载顺序

1. 显式传入的 `global_rules_path`。
2. `agent-os/config/5_AGENT_RULES.md`。
3. `NanoMate/docs/5_AGENT_RULES.md`。
4. 内置 fallback 规则。

### 6.4 向量召回

当前使用确定性哈希词向量：

- 维度：128。
- 无外部 embedding 依赖。
- 存储：`~/.nanobot/memory/vectors.json`。
- 用于召回 facts、rules、项目片段等轻量记忆。

## 7. HITL 人工审批

### 7.1 目标

在本地执行高风险操作、自动恢复失败、下游任务依赖的上游 handoff contract 未满足，或成功结果缺少必需生命周期 hook 时暂停任务，等待用户明确批准，降低破坏性命令、错误恢复、缺失交付物和运行时能力缺口继续扩散的风险。

### 7.2 触发条件

PolicyEngine 当前会拦截：

- 文件破坏 / 权限操作：`rm`、`del`、`erase`、`rmdir`、`format`、`dd`、`chmod`、`chown` 等。
- 进程终止：`kill`、`pkill`、`killall`、`taskkill` 等。
- 网络工具：`curl`、`wget`、`nc`、`nmap`、`ngrok` 等。

同时继承 NanoMate HITLManager 的默认隐私和安全检查。

### 7.3 Worker 侧审批流程

1. AgentLoop 返回 `metadata.action_required=true`。
2. Worker 从 pending tool calls 中提取命令详情。
3. Worker 发布 `hitl_requests`。
4. Worker 暂停任务并等待 `hitl_responses`。
5. 用户批准：
   - decision 为 `approve` 时继续执行。
6. 用户拒绝或超时：
   - 标记任务 `CANCELLED`。
   - 写入 error。

### 7.4 Orchestrator 侧失败恢复审批

当 O-T-A-R 判断无法自动恢复，或超过最大重试次数：

- 节点进入 `SUSPENDED`。
- 发布 HITL 请求。
- 用户 `reject` / `abort`：节点 `FAILED`，并取消下游。
- 用户 `approve` / `retry` / 自定义反馈：重置 retry count，把反馈注入 goal，节点回到 `PENDING`。

### 7.5 Orchestrator 侧交付合同确认

当下游节点的上游 `handoff_manifest.json` 中 `handoff_validation.ok=false`：

- 调度器优先插入 `handoff_completer` 补交节点，依赖原上游节点，交付合同只包含缺失 artifact 及其 evidence 要求。
- 下游节点新增对补交节点的依赖，并在补交节点成功且自身 `handoff_validation.ok=true`、对应缺失项有 satisfied check 或 expected artifact 证据后，用 `repaired_blockers` 标记原缺口已由补交节点覆盖。
- 如果补交后仍缺失，或补交节点无法构造，下游节点进入 `SUSPENDED`。
- 发布 `HANDOFF_CONTRACT_REVIEW` HITL 请求，原因中包含缺失交付物摘要。
- 用户 `reject` / `abort`：下游节点 `FAILED`，并取消其下游。
- 用户 `approve` 或自定义反馈：写入 `context_refs.dependency_handoff_override`，移除调度等待原因，把人工确认注入 goal，节点回到 `PENDING` 并允许继续派发。

### 7.6 Orchestrator 侧 Hook Policy Gate

当 WorkerResult 为 `SUCCESS`，但 `execution_telemetry.hooks` 显示缺少 profile 必需的生命周期 hook：

- `hook_policy.mode=off/audit/warn`：不改变节点状态，只写入运行时 hook 审计。
- `hook_policy.mode=hitl`：节点进入 `SUSPENDED`，保留原成功 WorkerResult，发布 `HOOK_POLICY_GATE_REVIEW` HITL 请求。
- 用户 `approve`：写入 `context_refs.hook_policy_gate_decision`，节点恢复 `SUCCESS`。
- 用户 `reject` / `abort`：节点 `FAILED`，并取消下游。
- `hook_policy.mode=block`：成功结果被转为节点 `FAILED`，错误原因写入 `WorkerResult.error`，下游立即取消。

## 8. O-T-A-R 失败自愈

### 8.1 目标

将失败日志转化为下一次执行的修复反馈，减少一次性失败导致的人工介入。

### 8.2 策略

当 WorkerResult 为 `FAILED`：

1. Orchestrator 保存失败结果。
2. 如果未超过 `max_retries`，调用恢复 Planner。
3. 恢复 Planner 读取：
   - task id
   - 原始 goal
   - constraints
   - error
   - logs 尾部
4. Planner 返回三类 action：
   - `retry`
   - `compensate`
   - `abort`

### 8.3 retry

- 将恢复反馈追加到任务 goal：

```text
[OTAR SELF-HEALING PAIN FEEDBACK]:
Your previous run failed with: ...
Fix/correction guideline:
...
```

- 节点回到 `PENDING`。

### 8.4 compensate

- 动态插入补偿任务 `{node_id}:compensate-{retry_count}`。
- 补偿任务继承原节点依赖。
- 原节点追加依赖补偿任务。
- 原节点回到 `PENDING`。

### 8.5 abort 或超过重试次数

- 节点进入 `SUSPENDED`。
- 发布 HITL 请求，等待人工处理。

## 9. Artifact 注册与浏览

### 9.1 目标

把任务执行结果沉淀为可校验、可追踪、可浏览的文件资产。

### 9.2 注册时机

Worker 在任务结束后注册：

- `execution.log`
- 任务 Artifact 输出目录中的文件
- 项目工作区中本次执行变更的文件
- legacy 模式下 sandbox 中生成的文件
- `handoff_manifest.json`：标准化 Subagent 交付清单，包含一等字段 `handoff_summary` 和 `tool_policy`，供下游节点解析为完整 `dependency_handoffs` 和精简 `dependency_handoff_summaries`；summary 会携带 `satisfied_artifacts` 与 compact `artifact_evidence`，清单中的 `handoff_validation` 会按 `handoff_contract.artifacts` 与 `handoff_contract.evidence` 记录已满足项、缺失项、证据要求和实际证据。

### 9.3 Artifact URI

格式：

```text
artifact://task/{task_id}/worker/{worker_id}/{checksum_prefix}
```

### 9.4 类型判断

- `.patch` / `.diff`：`code_patch`
- 日志相关 `.log` / `.txt`：`run_log`
- 文件名包含 bench / perf：`benchmark`
- 其他：`file`

### 9.5 浏览能力

Web 控制台可以：

- 按 DAG / task 查看产物。
- 查看 Artifact path、worker、checksum。
- 打开文本内容。
- 对 patch / diff 类型进行差异展示。

## 10. Worker 心跳与取消

### 10.1 心跳

Worker 轮询队列时会以 `IDLE` 状态写入心跳；执行任务期间每 0.5 秒左右以 `RUNNING` 状态刷新心跳：

- `worker_id`
- `task_id`：执行中为当前任务；空闲时为空字符串。
- `timestamp`
- `status`：`IDLE` 或 `RUNNING`。
- `worker_pool`

API 读取 heartbeats 时会清理过期记录，默认过期时间 30 秒。`/api/workers/lanes` 会把能力目录中的 profile route 与 heartbeat 聚合成 lane health：专属 Worker 在线为 `online`，缺少专属 Worker 但存在 `*` Worker 为 `covered_by_wildcard`，两者都不存在为 `offline`。Web 控制台按 `worker_pool` 分组展示在线 Worker 和空闲/运行状态，用于确认 `frontend`、`verification`、`implementation`、`handoff` 等能力 lane 是否在线。

### 10.2 取消

取消标记存储在 `cancellations` 表：

- `task_id`
- `expire_at`

Worker 在以下时机检查取消：

- AgentLoop 启动前。
- 每轮执行前。
- AgentLoop 执行期间的 active monitor loop。
- HITL 等待期间。

若检测到取消：

- cancel AgentLoop task。
- 状态设为 `CANCELLED`。
- 发布 WorkerResult。

## 11. DreamEngine 记忆巩固

### 11.1 目标

任务执行后自动提取长期事实、规则和摘要，使后续任务可通过 ContextBroker 召回经验。

### 11.2 输入

- WorkerTask
- WorkerResult
- LLM provider
- 可选 model

### 11.3 输出

LLM 输出 JSON：

```json
{
  "facts": ["Permanent fact or lesson."],
  "rules": ["Future execution directive."],
  "summary": "Task result summary."
}
```

### 11.4 写入位置

- facts / rules：`~/.nanobot/memory/vectors.json`
- custom rules：`~/.nanobot/memory/profile.json`
- history：`~/.nanobot/memory/HISTORY.md`
- 项目知识反思：`docs/knowledge_reflection.md`

## 12. Web 控制台功能

### 12.1 项目侧栏

- 项目列表。
- 按名称 / 时间排序。
- 创建项目。
- 切换工作空间。
- 展示每个项目下的运行记录。
- 展示能力目录摘要：Profile 数量、Skill 数量、允许工具数量、配置诊断状态，以及当前可用的 Subagent Profile、worker lane、model policy 与 profile 专属 context files。

### 12.2 目标提交

- 用户输入目标。
- 绑定当前项目。
- 提交后自动选择新 DAG。

### 12.3 DAG 拓扑

- 使用 ReactFlow 展示节点和依赖边。
- 节点状态映射为不同视觉状态。
- 节点卡片展示 Subagent Profile、worker lane、skill 数量和工具白名单数量。
- 如果节点因缺少匹配 Worker lane 暂停派发，卡片展示 `scheduler_wait_reason`。
- 如果节点因上游 handoff contract 未满足而暂停派发，卡片展示“等待交付合同”或已插入的补交节点摘要；自动插入的 `handoff_completer` 节点会显示补交目标和缺失项。
- 下游节点如果已有补交节点成功覆盖缺口，卡片显示已补交缺口数量，能力合同页签显示 `repaired_blockers`、补交 task id 和仍未修复的 blockers。
- 点击节点查看日志、Artifact、能力合同和运行参数。
- 能力合同页签展示 `capability_contract`、capability binding、execution route、model policy、runtime briefing、target paths、active skills、allowed tools、handoff contract、上游 `dependency_handoffs` 及其合同校验结果 / 缺失交付物，以及被 `CapabilityRegistry` 拒绝或未解析的 skill / tool。
- Worker 心跳按 worker lane 分组，展示每个在线 Worker 当前任务和运行状态。
- 能力目录侧栏展示 Lane Health，聚合每个 profile 预期的 worker lane、在线 worker 数和 offline / covered 状态。

### 12.4 Artifact 面板

- 全局或按 task 查询 Artifact。
- 按 task 分组。
- 可查看内容和下载文本。

### 12.5 HITL 弹层

- 展示待审批任务、worker、原因、命令详情。
- 支持批准或拒绝。

## 13. 端到端状态机

```mermaid
stateDiagram-v2
    [*] --> Planning
    Planning --> Pending: DAG planned
    Planning --> Failed: planner error

    Pending --> Running: dependencies satisfied
    Running --> Success: WorkerResult SUCCESS
    Running --> Cancelled: WorkerResult CANCELLED
    Running --> RetryPending: WorkerResult FAILED + retry
    Running --> Compensating: WorkerResult FAILED + compensate
    Running --> Suspended: WorkerResult FAILED + abort/max retries

    RetryPending --> Pending
    Compensating --> Pending
    Suspended --> Pending: human approve/retry/feedback
    Suspended --> Failed: human reject/abort

    Success --> [*]
    Failed --> [*]
    Cancelled --> [*]
```

## 14. 验收标准

### 14.1 项目管理

- 后端启动后至少存在默认项目或可创建项目。
- 新项目路径不存在时可自动创建。
- 删除项目不删除本地目录。

### 14.2 DAG 执行

- 提交目标后立即返回 `dag_id`。
- 前端能看到 planning 状态。
- 规划成功后 DAG 节点可查询。
- DAG 状态包含 `planning_trace.capability_catalog.planning_template_count`，可审计本次规划是否使用了 profile-specific planning templates。
- DAG 状态包含 `planning_trace.capability_catalog.dag_pattern_count`，可审计本次规划是否加载了 canonical DAG patterns。
- DAG 状态包含 `planning_trace.capability_contract_snapshot`，固定当次规划使用的 profile / skill / tool / pattern / quality gate 合同与短 hash。
- 对命中的 canonical DAG patterns，DAG 状态包含 `planning_trace.recommended_dag_patterns`、`planning_trace.pattern_alignment`、`planning_trace.pattern_quality` 和 `quality_repair_*` 字段；能力标签修复会记录 `planning_trace.capability_label_quality` 与 `capability_repair_*` 字段；当 `capability_label_gate.mode=hitl` 时 DAG 包含 `capability_label_gate` 审查节点，当 `planning_quality_gate.mode=hitl` 时 DAG 包含 `planning_quality_gate` 审查节点，当任一 gate 为 `block` 且有残留问题时规划失败但保留 trace。
- DAG 状态包含 `planning_trace.capability_bindings`，可审计每个节点 profile / skill / tool 绑定来源的紧凑摘要。
- DAG 状态包含 `capability_audit`，可从 DAG 级别审计 profile / worker lane / skill / tool / tool policy / model policy / hook policy / capability contract / capability binding 来源分布、pattern quality warnings、能力快照漂移、被过滤的 unresolved skill / tool、context budget warnings、hook gate、handoff gate 和 scheduler waits。
- 每个能力节点的 `capability_contract` 声明最终执行边界，`context_refs.capability_binding` 解释 Subagent、skills、tools、route、model policy、handoff 和 tool policy 的绑定原因；`context_refs.capability_snapshot_ref` 指向 DAG 级能力合同快照；`context_refs.context_manifest` 包含 `context_injections` 和 `context_budget`，可审计 Subagent 注入的 skills/tools/profile context，并在超过 profile `context_budget_policy` 时给出 warning；active skill 上下文超预算时会降级为 progressive loading。
- 依赖未满足的节点不会提前执行。
- 所有节点 terminal 后 DAG 不再调度。

### 14.3 Worker 执行

- Worker 能消费任务并发布结果。
- 成功、失败、取消都必须生成 `execution.log`。
- 项目变更文件会被注册为 Artifact。
- Worker 心跳可被 API 查询到。

### 14.4 HITL

- 危险命令必须暂停并产生 HITL 请求。
- approve 后继续执行。
- reject 或超时后任务取消。
- Orchestrator 级 suspended 节点可通过人工反馈恢复。
- `hook_policy.mode=hitl` 的成功结果缺失必需 hook 时必须暂停并产生 `HOOK_POLICY_GATE_REVIEW`；approve 后恢复成功，reject/abort 后失败并取消下游。

### 14.5 Artifact

- Artifact 必须包含 checksum。
- `.venv`、`.git`、`node_modules` 等目录不会被注册。
- API 可读取文本 Artifact 内容。

## 15. 后续演进建议

- 将当前 Redis 遗留测试更新为 SQLite queue 语义，保证测试与运行时代码一致。
- 为 `message_queue` 增加重试超时、死信队列和处理中过期恢复。
- 将 Artifact Registry 从 JSON 文件迁移到 SQLite，并按 checksum 建索引。
- 给 `get_artifact_content` 增加 registry 白名单校验，避免任意路径读取。
- 将 Orchestrator 从 FastAPI background task 拆成独立 scheduler 进程。
- 为 Worker 启动增加依赖健康检查：`uv`、NanoMate config、LLM provider、workspace 权限。
- 为 DAG planner 增加更严格的 typed schema、profile-specific planning templates 和可观测的修复历史。
- 为 Web 端增加取消任务、重跑节点、查看恢复历史等操作。
