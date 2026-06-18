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

把用户的一句目标转换为可执行、可追踪、可恢复的任务 DAG。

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
6. Orchestrator 调用 NanoMate LLM Provider，将目标拆为任务列表。
7. 每个任务转为 `WorkerTask` 和 `DAGNode`。
8. task id 被扩展为 `{dag_id}:{task_id}`，避免跨 DAG 冲突。
9. 依赖也被映射为完整 execution task id。
10. 校验依赖存在性和无环性。
11. 保存完整 DAG 快照。

### 3.4 Planner 输出约束

LLM 必须返回 JSON：

```json
{
  "tasks": [
    {
      "task_id": "repo_scan",
      "goal": "Scan repository and summarize structure.",
      "skills": ["shell-executor"],
      "constraints": ["Only inspect files."],
      "dependencies": []
    }
  ]
}
```

### 3.5 失败策略

如果规划失败：

- 创建一个 failed planning 节点。
- 将错误写入 `WorkerResult.error` 和 `logs`。
- 保存 DAG，供前端展示。

## 4. DAG 调度与依赖执行

### 4.1 目标

根据 DAG 依赖关系调度任务，确保上游任务成功后才执行下游任务，同时支持并发可运行节点。

### 4.2 调度规则

- `PENDING` 节点只有在所有依赖节点为 `SUCCESS` 时才可运行。
- 可运行节点被标记为 `RUNNING` 后发布到 `agent-os:tasks`。
- 调度循环持续执行：dispatch runnable tasks、poll results、poll HITL responses、save DAG。
- 所有节点进入 terminal 状态后 DAG 完成。
- 如果没有 running/suspended/runnable 节点，说明被失败依赖卡住，未完成节点会被标记为 `CANCELLED`。

### 4.3 上游 Artifact 注入

调度节点前，Orchestrator 会读取依赖节点的 `result.artifacts`：

- 生成 `dependency_artifacts`。
- 将 Artifact path 注入 `context_refs.files`。
- 将 `workspace_root` 和 `artifacts_out` 写入 `context_refs`。

这让下游 Worker 能直接看到上游任务产物路径。

## 5. Worker 本地执行

### 5.1 目标

Worker 是任务实际执行单元，负责受控调用 NanoMate AgentLoop，并把结果回写给 Orchestrator。

### 5.2 执行流程

1. Worker 通过 SQLite queue 消费 `agent-os:tasks`。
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
7. 构建 enriched goal。
8. 执行 AgentLoop。
9. 执行期间更新 heartbeat，轮询 cancellation。
10. 若触发 HITL，则发布审批请求并等待响应。
11. 任务结束后写 `execution.log`。
12. 注册 execution log、任务输出目录、变更的项目文件。
13. 触发 DreamEngine 记忆巩固。
14. 发布 `WorkerResult` 到 `agent-os:results`。
15. ACK 并删除原任务消息。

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

在本地执行高风险操作时暂停任务，等待用户明确批准，降低破坏性命令、进程终止和网络访问风险。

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

Worker 执行期间每 0.5 秒左右调用 `set_heartbeat`：

- `worker_id`
- `task_id`
- `timestamp`
- `status`

API 读取 heartbeats 时会清理过期记录，默认过期时间 30 秒。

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

### 12.2 目标提交

- 用户输入目标。
- 绑定当前项目。
- 提交后自动选择新 DAG。

### 12.3 DAG 拓扑

- 使用 ReactFlow 展示节点和依赖边。
- 节点状态映射为不同视觉状态。
- 点击节点查看日志、Artifact、详情。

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
- 为 DAG planner 增加 schema validation 和 planner 输出修复回路。
- 为 Web 端增加取消任务、重跑节点、查看恢复历史等操作。
