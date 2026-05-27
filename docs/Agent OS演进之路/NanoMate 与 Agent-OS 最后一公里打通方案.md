# NanoMate 与 Agent-OS 最后一公里打通方案

> 日期：2026-05-27  
> 目标：让用户在 NanoMate 本地对话或远端消息入口中提出复杂工程需求时，能够自动升级为 Agent-OS 工程任务，由 Orchestrator 规划、Worker 执行，并以 Artifact 与报告形式回到同一会话。

---

## 1. 核心结论

最佳实践不是把 NanoMate 和 Agent-OS 混成一个大循环，而是建立清晰的三层关系：

- **NanoMate = 会话入口与用户代理**
- **Agent-OS = 工程任务操作系统 / Orchestrator**
- **nanobot_worker = 隔离执行器 / Artifact 生产者**

一句话原则：

> NanoMate 不做复杂工程编排，Agent-OS 不直接面对用户。

NanoMate 负责理解用户意图、确认风险、承接本地/远端消息与最终反馈；Agent-OS 负责规划、调度、执行、验证与 Artifact 交付。

---

## 2. 目标场景

### 2.1 本地 NanoMate 对话

用户在 NanoMate 中说：

> 帮我创建一个项目，实现一个 xxx 功能，并跑通测试。

期望流程：

1. NanoMate 判断这是复杂工程任务。
2. 如果没有项目目录，询问用户创建目录或打开已有目录。
3. NanoMate 调用 Agent-OS 创建/绑定 Project。
4. NanoMate 将用户目标提交给 Agent-OS Orchestrator。
5. Agent-OS 规划 DAG，Worker 执行。
6. HITL 风险审批回到 NanoMate。
7. 完成后 NanoMate 返回 Artifact 报告。

### 2.2 远端消息发给 NanoMate

远端 AgentMate / MQTT / IM 消息到达 NanoMate：

> 帮我修复本地某项目的构建问题。

期望流程：

1. NanoMate 收到远端消息。
2. 进行身份、权限、任务类型判断。
3. 工程任务转交 Agent-OS。
4. 执行进度通过远端 `progress` callback 回传。
5. 最终通过 `reply` callback 返回报告。

远端链路不应该绕过 NanoMate 直接操作项目目录。

---

## 3. 推荐架构

```mermaid
flowchart LR
  U["用户 / 远端消息"] --> NM["NanoMate 会话层"]
  NM --> C{"任务分类"}
  C -->|"普通问答/轻操作"| Chat["NanoMate ReAct / 知识库 / 工具"]
  C -->|"复杂工程任务"| Bridge["AgentOSBridge"]
  Bridge --> PR["Project Resolver"]
  PR --> AOS["Agent-OS Orchestrator"]
  AOS --> DAG["Task DAG"]
  DAG --> W["nanobot_worker"]
  W --> ART["Artifacts: diff / log / report"]
  ART --> R["Final Report"]
  R --> NM
  NM --> U
```

### 3.1 NanoMate 职责

- 接收本地聊天、桌面操作、远端消息。
- 做任务分类和用户意图澄清。
- 管理 `thread_id -> project_id -> dag_id` 的映射。
- 展示任务状态、HITL 审批、Artifact 摘要。
- 最终把 Agent-OS 的结果转成用户可读报告。

### 3.2 Agent-OS 职责

- 管理项目空间。
- 将复杂目标规划为 DAG。
- 调度 WorkerDaemon。
- 执行 O-T-A-R 自愈、失败重试、补偿任务。
- 管理 HITL 请求。
- 注册不可变 Artifacts。

### 3.3 nanobot_worker 职责

- 创建隔离执行环境。
- 加载任务上下文。
- 调用 nanobot AgentLoop 执行具体工程动作。
- 产出日志、Diff、报告、生成文件等 Artifacts。
- 将结果发布回 Agent-OS。

---

## 4. 现有代码底座

当前系统已经具备大部分基础能力：

- Agent-OS 项目接口：`agent-os/backend/main.py` 中已有 `/api/projects`。
- DAG 提交接口：`POST /api/dag/submit`。
- DAG 状态接口：`GET /api/dag/status/{dag_id}`。
- Worker 心跳接口：`GET /api/workers/heartbeats`。
- HITL 接口：`/api/hitl/pending` 与 `/api/hitl/respond`。
- Artifact 接口：`/api/artifacts` 与 `/api/artifacts/content`。
- Worker 模型：`WorkerTask`、`WorkerResult`、`Artifact`。
- WorkerDaemon：已具备 sandbox、心跳、取消、HITL、Artifact 注册等执行管道。

真正缺失的是：

> NanoMate 到 Agent-OS 的任务委托协议，以及 Agent-OS 结果回流到 NanoMate 会话的协议。

### 4.1 当前阶段优先级

为了优先打通单机闭环，当前阶段采用 **单机高权限开发模式**：

- **暂不优先实现 Worker 沙箱权限收紧**：本机工程任务需要较高文件访问能力，避免过早限制导致复杂项目修复、跨目录构建、依赖安装等场景被卡住。
- **暂不优先实现 Artifact 读取白名单收紧**：当前以本机可信用户、自用桌面端为前提，先保证 Artifact 可查看、可回传、可复盘。
- **优先完善任务状态回传**：让 NanoMate 能稳定看到 Agent-OS 的规划、执行、HITL、失败、完成状态。
- **优先完善持续迭代上下文**：让“继续刚才任务”“修复上次失败”“基于上个结果再优化”不丢项目与 DAG 上下文。

上述两个安全收紧点仍保留为后续生产化事项，但不应在当前阶段提前实现。

---

## 5. 关键协议：AgentOSBridge

建议在 NanoMate 后端新增 `AgentOSBridge`，统一封装 Agent-OS API，避免前端或远端通道直接拼 Agent-OS 调用。

### 5.1 任务分类

```python
classify_task(message, context) -> "direct" | "engineering_task"
```

直接由 NanoMate 处理：

- 普通问答
- 医疗知识库查询
- 简单配置查询
- 轻量本地状态查看

升级为 Agent-OS：

- 创建项目
- 打开已有项目并分析
- 修改代码
- 定位复杂 bug
- 跑测试 / 构建 / E2E
- 多文件重构
- 需要 Artifact 交付的工程任务

### 5.2 项目解析

```python
resolve_project(intent, thread_context) -> project_id
```

规则：

- 用户明确提供目录：注册或复用该目录对应 Project。
- 用户要求创建项目：调用 Agent-OS `/api/projects` 创建目录。
- 用户说“继续刚才那个项目”：读取 `thread_id -> project_id` 映射。
- 用户未明确目录：必须询问，不要默认写入随机目录。

### 5.3 任务提交

```python
submit_engineering_task(goal, project_id, source_thread_id) -> dag_id
```

调用：

```http
POST /api/dag/submit
{
  "goal": "...",
  "project_id": "..."
}
```

提交后保存映射：

```json
{
  "thread_id": "...",
  "project_id": "...",
  "active_dag_id": "...",
  "source": "local_chat | remote_message",
  "created_at": 1779800000
}
```

### 5.4 任务状态回传（当前优先）

```python
watch_dag(dag_id)
```

轮询：

- `/api/dag/status/{dag_id}`
- `/api/hitl/pending`
- `/api/workers/heartbeats`
- `/api/artifacts?task_id={dag_id}`

将状态转为 NanoMate 消息：

- `planning`
- `running`
- `needs_approval`
- `failed`
- `completed`

#### 5.4.1 NanoMate 内部状态模型

NanoMate 不应该直接把 Agent-OS 的完整 DAG 原样塞进聊天流，而应先归一化为轻量状态：

```json
{
  "dag_id": "dag_...",
  "thread_id": "local-chat:default",
  "project_id": "proj_xxx",
  "phase": "planning | running | needs_approval | failed | completed",
  "progress": {
    "total": 5,
    "success": 2,
    "running": 1,
    "failed": 0,
    "pending": 2,
    "suspended": 0
  },
  "current_nodes": [
    {
      "task_id": "dag_xxx:test_run",
      "title": "运行测试",
      "status": "RUNNING",
      "worker_id": "worker-abcd",
      "last_log": "Running npm test..."
    }
  ],
  "hitl": {
    "pending": false,
    "task_id": null,
    "reason": null,
    "command": null
  },
  "artifacts_count": 3,
  "updated_at": 1779800000
}
```

#### 5.4.2 状态回传策略

- **本地聊天**：以状态卡更新为主，不刷屏；关键状态变化时追加一条简短消息。
- **远端消息**：只发送重要 `progress`，例如“已开始执行”“等待审批”“已完成”“失败需处理”；避免把每条日志都推给远端。
- **Agent-OS 详情页**：保留完整 DAG、节点日志、Artifact Drawer，作为深水区。

#### 5.4.3 状态变化触发点

| Agent-OS 状态 | NanoMate phase | 用户可见反馈 |
| --- | --- | --- |
| planning node running | `planning` | 正在规划任务 |
| 任意节点 RUNNING | `running` | 正在执行，展示当前节点 |
| HITL pending | `needs_approval` | 显示审批卡片 |
| 任意节点 FAILED 且无可恢复动作 | `failed` | 展示失败原因与日志 Artifact |
| 所有节点 SUCCESS | `completed` | 展示最终报告与 Artifact |
| 部分成功部分取消 | `failed` | 展示已完成内容与未完成原因 |
| Worker heartbeat 消失 | `running` 或 `failed` | 先标记疑似中断，等待下一轮 DAG 状态确认 |

#### 5.4.4 实现建议

新增 `AgentOSTaskMonitor`：

```python
class AgentOSTaskMonitor:
    async def poll_once(self, dag_id: str) -> EngineeringTaskStatus: ...
    async def watch(self, dag_id: str, on_change) -> None: ...
    def normalize_dag(self, dag, hitl, heartbeats, artifacts) -> EngineeringTaskStatus: ...
```

最小实现先用 2-3 秒轮询即可，不需要第一版就做 SSE/WebSocket。等状态卡稳定后，再升级为 `/api/dag/events/{dag_id}`。

### 5.5 最终报告

```python
finalize_report(dag_id) -> FinalTaskReport
```

报告必须包含：

- 用户原始目标
- 所属项目目录
- DAG 执行摘要
- 修改/生成的 Artifact 列表
- 验证结果
- 失败项或剩余风险
- 下一步建议

---

## 6. 会话持续迭代

复杂工程任务不是一次性命令，而是持续会话。

当前阶段必须优先保存：

```json
{
  "thread_id": "local-chat:default",
  "project_id": "proj_xxx",
  "active_dag_id": "dag_xxx",
  "last_completed_dag_id": "dag_yyy",
  "last_failed_dag_id": "dag_zzz",
  "last_artifacts": [
    "artifact://task/..."
  ],
  "project_path": "/Users/lm/pyProj/demo",
  "project_name": "demo",
  "summary": "上一轮做了什么、验证结果、未完成事项",
  "open_questions": [
    "是否允许安装依赖？"
  ],
  "next_suggestions": [
    "继续修复剩余 lint 错误",
    "补充 Playwright 验证"
  ],
  "updated_at": 1779800000
}
```

这样用户后续说：

- “继续优化”
- “修复刚才失败的测试”
- “把刚才的结果发给我”
- “基于上一次版本继续”

NanoMate 都能定位到同一个项目和最近 DAG，而不是重新开始。

### 6.1 迭代意图解析

NanoMate 收到用户消息后，先判断是否引用上一轮工程上下文：

| 用户表达 | 解析结果 |
| --- | --- |
| “继续” / “继续优化” | 使用当前 thread 的 `active_dag_id` 或 `last_completed_dag_id` |
| “修复刚才失败的测试” | 使用 `last_failed_dag_id`，追加失败日志和 Artifact |
| “基于上次结果再做一版” | 使用 `last_completed_dag_id` 和 `last_artifacts` |
| “换个项目” | 清空当前 thread 的 active project，进入项目选择 |
| “把刚才结果发我” | 不新建 DAG，只读取 final report 和 artifacts |

### 6.2 续跑任务的 Goal 组装

当用户继续迭代时，提交给 Agent-OS 的 goal 不应只包含用户的新一句话，而应包含上一轮摘要：

```text
用户新目标：
继续修复刚才失败的测试。

上一轮工程上下文：
- project_id: proj_xxx
- project_path: /Users/lm/pyProj/demo
- last_dag_id: dag_yyy
- last_status: FAILED
- summary: 已完成依赖安装和主要代码修改，但 npm test 仍有 2 个失败用例。
- relevant_artifacts:
  - artifact://task/dag_yyy:test_run/...
  - artifact://task/dag_yyy:code_patch/...

要求：
1. 先读取上轮失败日志和相关文件。
2. 不要重复已完成的脚手架初始化。
3. 修改后重新运行测试，并产出新的 final_report.md。
```

### 6.3 会话状态存储位置

建议第一版沿用 NanoMate 的轻量文件系统风格，不引入新数据库：

```text
~/.nanobot/agentos/threads/{thread_id}.json
```

每次状态变化时写入：

- `active_dag_id`
- `project_id`
- `last_status`
- `last_artifacts`
- `summary`
- `updated_at`

### 6.4 Summary 更新时机

- DAG 完成时：写入最终 summary。
- DAG 失败时：写入失败 summary、失败节点、错误摘要。
- HITL 挂起时：写入 pending approval，保证重启后仍能恢复提示。
- 用户切换项目时：归档旧 thread 状态，开启新 project binding。

---

## 7. HITL 与安全边界

### 7.1 HITL 统一入口

Agent-OS 内部产生的 HITL 请求最终必须回到 NanoMate：

- 本地对话中显示审批卡片。
- 远端消息中以确认消息询问用户。
- 用户回复 approve/reject 后，由 NanoMate 调用 `/api/hitl/respond`。

### 7.2 不允许远端绕过 NanoMate

远端 AgentMate / IM 消息只能进入 NanoMate inbox，由 NanoMate 决定是否提交 Agent-OS。

禁止远端直接调用：

- 本地 shell
- Agent-OS Worker
- 本地项目目录写操作

### 7.3 后置事项：Worker 沙箱收紧（当前暂不实现）

当前阶段优先单机高权限模式，不提前实现严格沙箱收紧。原因：

- 目标是尽快打通复杂工程任务闭环。
- 本机项目常需要跨目录读取配置、调用系统工具、安装依赖、运行构建。
- 过早限制会导致 Worker 在真实工程场景下频繁误拦截，拖慢最后一公里验证。

生产化阶段再进一步区分：

- `project_path`：目标项目，可读写但受 Policy 管控。
- `sandbox_path`：临时环境、日志、缓存。
- `artifact_path`：不可变交付资产。

在进入多用户、远端高权限、团队共享部署之前，再收紧 Worker 默认访问面。

---

## 8. Artifact 交付规范

复杂工程任务必须 Artifact-first，而不是只给文本回答。

推荐 Artifact 类型：

- `CODE_PATCH`：`.diff` / `.patch`
- `RUN_LOG`：执行日志
- `VERIFY_REPORT`：测试/构建/E2E 验证报告
- `FILE`：生成文件
- `SCREENSHOT`：UI 验证截图

最终报告只引用 Artifact，不把大量日志直接塞进聊天。

### 8.1 后置事项：Artifact 读取收紧（当前暂不实现）

当前阶段暂不优先实现 Artifact 读取白名单收紧。单机自用模式下，先保留较高权限，优先保证：

- NanoMate 能读取并汇总 Artifact。
- 用户能快速打开日志、Diff、报告。
- Agent-OS 控制台能方便调试。

生产化阶段再收紧：

- 只允许读取 ArtifactRegistry 注册过的文件。
- 不允许 `/api/artifacts/content?path=任意路径` 读取本地文件。
- Artifact URI 应成为主要访问入口。

---

## 9. 本地与远端统一消息格式

建议 NanoMate 内部统一使用 `EngineeringTaskEnvelope`：

```json
{
  "envelope_id": "eng_...",
  "source": "local_chat | remote_mqtt | remote_im",
  "source_thread_id": "...",
  "user_id": "...",
  "device_id": "...",
  "goal": "...",
  "project": {
    "mode": "create | open | existing | unknown",
    "path": "/path/to/project",
    "project_id": "proj_xxx"
  },
  "policy": {
    "requires_confirmation": true,
    "allow_network": false,
    "allow_destructive": false
  },
  "callback": {
    "type": "local_chat | mqtt",
    "topic": "tenant/{user_id}/agentmate/callback"
  }
}
```

本地和远端都进入同一条桥接链路，避免重复实现。

---

## 10. 用户体验建议

### 10.1 NanoMate 聊天中的任务状态卡

每个工程任务在聊天里呈现一个状态卡：

- 项目名称 / 路径
- DAG ID
- 当前阶段：规划中 / 执行中 / 等待审批 / 已完成 / 失败
- Worker 心跳
- 最近日志摘要
- Artifact 数量
- 打开 Agent-OS 详情按钮

### 10.2 Agent-OS 详情页

保留 Agent-OS 独立控制台作为深水区：

- DAG 拓扑图
- 节点日志
- Artifact Drawer
- Diff Viewer
- HITL 队列

NanoMate 只展示高层状态和最终交付，不承载所有调试细节。

---

## 11. 落地路线

### Phase 1：最短闭环

目标：本地 NanoMate 对话能提交 Agent-OS DAG，并回传可读状态与最终报告。

工作项：

1. NanoMate 后端新增 `AgentOSBridge`。
2. 新增 `POST /api/v1/nanomate/engineering/submit`。
3. 新增 `GET /api/v1/nanomate/engineering/status/{dag_id}`。
4. 保存 `thread_id -> project_id -> dag_id` 映射。
5. NanoMate UI 增加工程任务状态卡。
6. 新增 `AgentOSTaskMonitor`，先以轮询方式归一化 DAG / HITL / Artifact 状态。
7. DAG 完成或失败后自动生成 NanoMate 可读的最终报告。

### Phase 2：项目目录体验

目标：支持创建项目目录、打开已有项目目录、持续绑定项目，并能识别“继续刚才项目”。

工作项：

1. pywebview 增加选择目录能力。
2. NanoMate 前端增加“打开项目 / 新建项目”入口。
3. AgentOSBridge 接入 `/api/projects`。
4. 对“继续刚才项目”做会话解析。
5. 将 `~/.nanobot/agentos/threads/{thread_id}.json` 作为第一版持续迭代状态文件。
6. 在状态文件中维护 `project_id`、`active_dag_id`、`last_completed_dag_id`、`last_failed_dag_id`、`summary`。

### Phase 3：远端消息接入

目标：远端 AgentMate / IM 消息能触发同一工程任务流。

工作项：

1. MQTT inbox payload 解析为 `EngineeringTaskEnvelope`。
2. progress/reply callback 绑定 DAG 状态。
3. 远端 HITL 审批消息接入 `/api/hitl/respond`。
4. 增加远端权限策略：默认不能执行破坏性操作。
5. 远端 progress 只发送关键状态变化，避免日志刷屏。
6. 远端 reply 使用 `finalize_report(dag_id)` 的摘要版本。

### Phase 4：Artifact-first 交付

目标：所有复杂工程任务以 Artifact 交付。

工作项：

1. Worker 生成标准 `final_report.md`。
2. NanoMate 汇总 Artifact 并生成用户报告。
3. UI 增加 Artifact 列表、Diff 入口。
4. 将 `last_artifacts` 写入 thread 状态，支持后续“基于上次结果继续”。

说明：ArtifactRegistry 只读访问收紧属于后续生产化安全事项，当前单机高权限阶段暂不实现。

### Phase 5：生产级可靠性

目标：支持长任务、取消、重试、恢复与多轮迭代。

工作项：

1. DAG 取消接口。
2. DAG resume / continue 接口。
3. 任务超时策略。
4. Worker 日志流式回传。
5. Dream/summary 写入长期记忆，防止上下文膨胀。

### Phase 6：后置安全收紧

目标：在进入多用户、团队共享或远端高权限部署前，补齐生产级安全边界。

工作项：

1. Worker project/sandbox/artifact 三路径隔离。
2. Artifact 内容读取改为 artifact_id 白名单读取。
3. 远端任务权限分级。
4. 高危文件操作 Policy 强化。
5. 审计日志不可变归档。

---

## 12. 推荐接口补充

### NanoMate 后端

```http
POST /api/v1/nanomate/engineering/submit
GET  /api/v1/nanomate/engineering/status/{dag_id}
POST /api/v1/nanomate/engineering/cancel/{dag_id}
GET  /api/v1/nanomate/engineering/thread/{thread_id}
```

### Agent-OS 后端

```http
POST /api/dag/cancel/{dag_id}
POST /api/dag/continue/{dag_id}
GET  /api/dag/events/{dag_id}
POST /api/projects/resolve
```

后置生产化接口：

```http
GET  /api/artifacts/by-id/{artifact_id}
```

---

## 13. 风险与规避

| 风险 | 表现 | 规避 |
| --- | --- | --- |
| 任务误分类 | 普通问答被交给 Agent-OS，响应慢 | 分类置信度低时询问用户 |
| 项目目录误写 | 用户没确认目录就创建/修改文件 | Project Resolver 必须确认 |
| 远端越权 | IM 消息直接触发本地危险操作 | 远端任务默认低权限 + HITL |
| Artifact 任意读取 | 通过 path 读取本地敏感文件 | 当前单机阶段接受较高权限；生产化阶段改为 artifact_id 白名单 |
| 上下文断裂 | 用户说“继续”但系统找不到上一轮 | 持久化 thread/project/dag 映射 |
| Worker 访问面过大 | sandbox 失效，可改任意路径 | 当前单机阶段暂不收紧；生产化阶段做 project/sandbox/artifact 三路径隔离 |

---

## 14. 最终推荐

NanoMate 和 Agent-OS 的最佳边界是：

- NanoMate 是“入口、身份、安全与反馈层”。
- Agent-OS 是“规划、调度、执行与 Artifact 层”。
- nanobot_worker 是“可审计、可取消、可注册产物的执行手”。

这条边界能同时满足：

- 本地对话体验自然。
- 远端消息可安全接入。
- 复杂工程任务可持续迭代。
- 交付结果可追踪、可验证、可复盘。

最终形成的产品体验应该是：

> 用户只需要在 NanoMate 里说目标；系统自动判断是否升级为 Agent-OS 工程任务；Orchestrator 规划执行；最后以 Artifact 和简明报告交卷。
