# Agent-OS 架构设计

文档版本：2026-06-18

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
- 管理项目空间，调用 `/api/projects`。
- 定时刷新 DAG 列表、选中 DAG、Worker 心跳和待审批 HITL 请求。
- 使用 ReactFlow 渲染 DAG 拓扑。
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
| GET | `/api/projects` | 列出项目空间 |
| POST | `/api/projects` | 创建或登记项目空间 |
| DELETE | `/api/projects/{project_id}` | 删除项目记录 |
| POST | `/api/dag/submit` | 提交目标，创建 DAG 执行 |
| GET | `/api/dags` | 获取 DAG 摘要列表 |
| GET | `/api/dag/status/{dag_id}` | 获取完整 DAG 状态 |
| GET | `/api/workers/heartbeats` | 获取 Worker 心跳 |
| GET | `/api/hitl/pending` | 获取待处理 HITL 请求 |
| POST | `/api/hitl/respond` | 提交 HITL 决策 |
| GET | `/api/artifacts` | 列出 Artifact |
| GET | `/api/artifacts/content` | 读取 Artifact 文本内容 |

### 4.3 Orchestrator

实现文件：`agent-os/packages/shared/orchestrator.py`

职责：

- 使用 NanoMate LLM Provider 将高层目标规划为 `TaskDAG`。
- 将 LLM 输出解析为任务节点、依赖、技能、约束。
- 校验依赖存在性和 DAG 无环性。
- 根据依赖状态找到可运行节点并发布到任务队列。
- 在任务发布前注入上游 Artifact 上下文。
- 消费 WorkerResult，更新节点状态。
- 执行 O-T-A-R 失败恢复：retry、compensate、abort / HITL。
- 在无法继续推进时取消未完成下游节点，避免调度器无限等待。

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

- 循环消费 `agent-os:tasks` 任务。
- 为每个任务创建隔离 Sandbox，并解析真实项目工作区和 Artifact 输出目录。
- 构建多层上下文：执行工作区、上游 Artifact、全局规则、向量记忆、指定文件片段、任务目标。
- 配置 NanoMate AgentLoop，在受限工作区中执行任务。
- 接入 PolicyEngine，在高风险工具调用时触发 HITL。
- 更新 Worker 心跳，主动检测取消标记。
- 扫描任务输出目录和变更的项目文件，注册不可变 Artifact。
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
- 将文件或文本索引到 SimpleVectorDB。
- 用哈希词向量生成轻量 embedding。
- 根据任务目标召回相关记忆或代码片段。
- 拼装 Worker 执行所需的 layered context。

上下文层级：

1. 全局规则。
2. 向量库召回的项目 / 记忆上下文。
3. 任务目标。
4. 任务指定文件列表与文件片段。
5. Worker 注入的工作区、Artifact 输出目录、上游 Artifact 信息。

### 4.8 PolicyEngine 与 HITL

实现文件：`agent-os/packages/shared/policy_engine.py`

职责：

- 继承 NanoMate `HITLManager`。
- 对高风险命令进行正则拦截：破坏性文件操作、进程终止、外部网络工具等。
- 触发 `HITLRequiredException` 后由 AgentLoop 暂停 pending tool calls。
- Worker 将审批请求发布到 `hitl_requests`。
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
        List skills
        List constraints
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
| `heartbeats` | Worker 当前任务和状态 |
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

### 7.2 失败恢复 O-T-A-R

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

### 7.3 HITL 安全审批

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
- `SUSPENDED`：等待 HITL 决策。

任务结果状态：

- `SUCCESS`
- `FAILED`
- `CANCELLED`
- `SUSPENDED`

当前 Orchestrator 主要将 `SUSPENDED` 用在 DAG 节点层；Worker 安全审批期间会在内部等待 HITL，最终回写成功、失败或取消。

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
- Planner：当前由 NanoMate LLM Provider 规划 DAG，可替换为规则 planner、模板 planner 或混合 planner。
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
