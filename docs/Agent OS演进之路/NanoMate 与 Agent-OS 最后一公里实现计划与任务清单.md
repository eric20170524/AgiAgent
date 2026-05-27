# NanoMate 与 Agent-OS 最后一公里实现计划与任务清单

> 状态：待确认  
> 日期：2026-05-27  
> 关联方案：[NanoMate 与 Agent-OS 最后一公里打通方案.md](./NanoMate%20与%20Agent-OS%20最后一公里打通方案.md)

---

## 1. 实施目标

本阶段目标是打通 NanoMate 与 Agent-OS 的“最后一公里”：

用户在 NanoMate 本地对话或远端消息中提出复杂工程任务时，NanoMate 能自动识别并委托给 Agent-OS，由 Orchestrator 规划 DAG、Worker 执行任务，最终以 Artifact 和简明报告回到同一会话。

本阶段优先保证单机闭环和持续迭代体验，不提前实现生产级权限收紧。

---

## 2. 当前阶段原则

### 2.1 优先做

- NanoMate 到 Agent-OS 的任务委托协议。
- 项目目录创建 / 打开 / 绑定。
- Agent-OS DAG 状态回传到 NanoMate。
- HITL 审批回到 NanoMate。
- Artifact 汇总与最终报告生成。
- `thread_id -> project_id -> dag_id` 持续迭代上下文。
- 远端消息复用同一工程任务链路。

### 2.2 暂不做

- 暂不收紧 Worker 沙箱权限。
- 暂不收紧 `/api/artifacts/content` 读取路径为 artifact_id 白名单。
- 暂不做多用户 / 团队共享 / 云端生产权限隔离。
- 暂不做完整 SSE / WebSocket DAG 事件流，第一版先轮询。

原因：当前优先单机高权限开发模式，先保证复杂工程任务能跑通、能交付、能持续迭代。权限收紧放到后置生产化阶段。

---

## 3. 目标用户流程

### 3.1 本地对话创建项目

1. 用户在 NanoMate 输入：“创建一个项目，实现 xxx。”
2. NanoMate 判断为复杂工程任务。
3. NanoMate 询问或弹窗选择项目目录。
4. NanoMate 调用 Agent-OS 创建 Project。
5. NanoMate 调用 Agent-OS 提交 DAG。
6. NanoMate 展示任务状态卡。
7. Agent-OS 执行完成后，NanoMate 返回最终报告和 Artifact 列表。

### 3.2 本地对话打开已有项目

1. 用户输入：“打开 /Users/lm/pyProj/demo，帮我修复构建问题。”
2. NanoMate 注册或复用 Project。
3. 提交 Agent-OS DAG。
4. 任务执行期间，状态持续回传。
5. 完成后返回报告。

### 3.3 持续迭代

1. 用户输入：“继续优化刚才那个项目。”
2. NanoMate 读取当前 thread 的项目和上一轮 DAG。
3. NanoMate 将上一轮摘要、失败日志、Artifact 引用拼入新 goal。
4. 提交新的 Agent-OS DAG。
5. 完成后更新 thread 状态。

### 3.4 远端消息触发

1. 远端消息进入 NanoMate inbox。
2. NanoMate 解析为 `EngineeringTaskEnvelope`。
3. 权限与上下文检查通过后提交 Agent-OS。
4. 关键进度通过远端 progress 回调。
5. 最终报告通过 reply 回调。

---

## 4. 总体架构改造

```mermaid
flowchart LR
  MSG["本地对话 / 远端消息"] --> Router["NanoMate Engineering Router"]
  Router --> Classifier["任务分类"]
  Classifier -->|"轻任务"| Nano["NanoMate 原生处理"]
  Classifier -->|"工程任务"| Bridge["AgentOSBridge"]
  Bridge --> Project["Project Resolver"]
  Bridge --> Submit["DAG Submitter"]
  Bridge --> Monitor["AgentOSTaskMonitor"]
  Submit --> AOS["Agent-OS API"]
  Monitor --> AOS
  AOS --> Worker["nanobot_worker"]
  Worker --> Artifacts["Artifacts"]
  Monitor --> Report["Final Report Builder"]
  Report --> MSG
```

---

## 5. 模块设计

### 5.1 AgentOSBridge

位置建议：

```text
NanoMate/backend/app/services/agentos_bridge.py
```

职责：

- 探测 Agent-OS 后端端口。
- 封装 Agent-OS API。
- 创建 / 查询 / 解析 Project。
- 提交 DAG。
- 查询 DAG 状态。
- 查询 HITL pending。
- 响应 HITL。
- 查询 Artifact。

建议接口：

```python
class AgentOSBridge:
    async def health(self) -> dict: ...
    async def list_projects(self) -> list[dict]: ...
    async def create_project(self, path: str) -> dict: ...
    async def resolve_project(self, path_or_name: str | None, thread_id: str) -> dict: ...
    async def submit_goal(self, goal: str, project_id: str | None) -> dict: ...
    async def get_dag_status(self, dag_id: str) -> dict: ...
    async def list_artifacts(self, task_id: str | None = None) -> list[dict]: ...
    async def get_pending_hitl(self) -> list[dict]: ...
    async def respond_hitl(self, task_id: str, decision: str) -> dict: ...
```

### 5.2 Engineering Router

位置建议：

```text
NanoMate/backend/app/services/engineering_router.py
```

职责：

- 对用户消息做任务分类。
- 对“创建项目 / 打开项目 / 继续项目”做意图解析。
- 构建 `EngineeringTaskEnvelope`。
- 调用 `AgentOSBridge`。
- 保存 thread 状态。

第一版分类可以用规则 + 轻量 LLM：

工程任务关键词：

- 创建项目
- 打开项目
- 修复 bug
- 跑测试
- 构建失败
- 修改代码
- 重构
- 生成网页 / app / 工具
- 实现功能
- 交付 diff / 报告

分类置信度低时必须询问用户确认。

### 5.3 AgentOSTaskMonitor

位置建议：

```text
NanoMate/backend/app/services/agentos_monitor.py
```

职责：

- 轮询 Agent-OS DAG 状态。
- 合并 DAG / HITL / Worker heartbeat / Artifact 信息。
- 归一化为 NanoMate 状态卡模型。
- 在状态变化时更新 thread 状态。
- DAG 完成或失败后触发最终报告生成。

第一版轮询周期：

- 本地 UI：2 秒。
- 远端消息：关键状态变化才回调，不做高频刷屏。

### 5.4 Engineering Thread Store

位置建议：

```text
NanoMate/backend/app/services/engineering_thread_store.py
```

存储目录：

```text
~/.nanobot/agentos/threads/{thread_id}.json
```

数据结构：

```json
{
  "thread_id": "local-chat:default",
  "project_id": "proj_xxx",
  "project_path": "/Users/lm/pyProj/demo",
  "project_name": "demo",
  "active_dag_id": "dag_xxx",
  "last_completed_dag_id": "dag_yyy",
  "last_failed_dag_id": "dag_zzz",
  "last_status": "completed | failed | running | needs_approval",
  "last_artifacts": [
    "artifact://task/..."
  ],
  "summary": "上一轮做了什么、验证结果、未完成事项",
  "open_questions": [],
  "next_suggestions": [],
  "updated_at": 1779800000
}
```

### 5.5 Final Report Builder

位置建议：

```text
NanoMate/backend/app/services/engineering_report.py
```

职责：

- 汇总 DAG 节点状态。
- 汇总 Artifact。
- 摘要执行日志。
- 输出本地对话 / 远端消息可读报告。

报告模板：

```text
任务已完成 / 任务失败

项目：
{project_name}
{project_path}

目标：
{user_goal}

执行摘要：
- ...

验证结果：
- ...

产物：
- final_report.md
- execution.log
- code.patch

后续建议：
- ...
```

---

## 6. API 设计

### 6.1 NanoMate 后端新增接口

```http
POST /api/v1/nanomate/engineering/submit
GET  /api/v1/nanomate/engineering/status/{dag_id}
GET  /api/v1/nanomate/engineering/thread/{thread_id}
POST /api/v1/nanomate/engineering/hitl/respond
POST /api/v1/nanomate/engineering/cancel/{dag_id}
```

### 6.2 submit 请求

```json
{
  "message": "帮我修复这个项目的构建问题",
  "thread_id": "local-chat:default",
  "source": "local_chat",
  "project_path": "/Users/lm/pyProj/demo",
  "project_id": null,
  "mode": "auto"
}
```

### 6.3 submit 响应

```json
{
  "status": "submitted",
  "dag_id": "dag_...",
  "project_id": "proj_...",
  "phase": "planning",
  "message": "已提交给 Agent-OS，正在规划任务。"
}
```

### 6.4 status 响应

```json
{
  "dag_id": "dag_...",
  "thread_id": "local-chat:default",
  "project_id": "proj_xxx",
  "phase": "running",
  "progress": {
    "total": 4,
    "success": 1,
    "running": 1,
    "failed": 0,
    "pending": 2,
    "suspended": 0
  },
  "current_nodes": [],
  "hitl": {
    "pending": false,
    "task_id": null,
    "reason": null,
    "command": null
  },
  "artifacts_count": 2,
  "summary": "正在执行测试节点。"
}
```

---

## 7. 前端改造

### 7.1 NanoMate 聊天入口

需要支持：

- 检测工程任务后显示确认卡。
- 允许用户选择新建项目或打开已有项目。
- 提交 Agent-OS 后展示任务状态卡。
- 状态卡中提供“打开 Agent-OS 详情”按钮。
- HITL pending 时显示审批按钮。
- 完成后展示最终报告和 Artifact 列表。

### 7.2 项目选择

第一版可以用 pywebview 原生目录选择：

```python
select_project_directory()
```

返回：

```json
{
  "status": "success",
  "path": "/Users/lm/pyProj/demo"
}
```

### 7.3 状态卡字段

- 项目名称
- 项目路径
- DAG ID
- 当前阶段
- 进度统计
- 当前节点
- Worker 心跳
- Artifact 数量
- 最近日志摘要
- 打开 Agent-OS 详情

---

## 8. 远端消息接入

### 8.1 EngineeringTaskEnvelope

远端消息进入 NanoMate 后统一转换为：

```json
{
  "envelope_id": "eng_...",
  "source": "remote_mqtt",
  "source_thread_id": "mqtt:tenant:chat",
  "user_id": "...",
  "device_id": "...",
  "goal": "帮我修复 demo 项目的构建问题",
  "project": {
    "mode": "existing",
    "path": "/Users/lm/pyProj/demo",
    "project_id": null
  },
  "policy": {
    "requires_confirmation": true,
    "allow_network": false,
    "allow_destructive": false
  },
  "callback": {
    "type": "mqtt",
    "topic": "tenant/{user_id}/agentmate/callback"
  }
}
```

### 8.2 远端回调策略

只回调关键事件：

- `submitted`
- `planning`
- `running`
- `needs_approval`
- `failed`
- `completed`

不回调每条 Worker 日志。

---

## 9. 任务清单

### Milestone 1：AgentOSBridge 最短闭环

- [ ] 新增 `AgentOSBridge` 服务类。
- [ ] 支持读取 Agent-OS 端口。
- [ ] 封装 `/api/health`。
- [ ] 封装 `/api/projects` 列表与创建。
- [ ] 封装 `/api/dag/submit`。
- [ ] 封装 `/api/dag/status/{dag_id}`。
- [ ] 封装 `/api/artifacts`。
- [ ] 增加基础异常处理和超时。
- [ ] 编写最小单元测试或脚本验证。

验收标准：

- 能从 NanoMate 后端提交一个 goal 到 Agent-OS。
- 能拿到 `dag_id`。
- 能查询 DAG 状态。
- 不改动 Agent-OS 核心调度逻辑。

### Milestone 2：项目目录解析与绑定

- [ ] 新增 pywebview 选择目录桥接方法。
- [ ] NanoMate 后端支持 `project_path -> project_id` 注册。
- [ ] 支持打开已有项目目录。
- [ ] 支持创建新项目目录。
- [ ] 支持 thread 绑定 project。
- [ ] 用户未明确目录时返回澄清问题。

验收标准：

- 用户可以在 NanoMate 中选择目录并注册为 Agent-OS Project。
- 同一 thread 后续任务能复用 project。
- 不会在未确认目录时写入随机位置。

### Milestone 3：任务状态回传

- [ ] 新增 `AgentOSTaskMonitor`。
- [ ] 归一化 DAG 状态为 NanoMate 状态模型。
- [ ] 合并 HITL pending 状态。
- [ ] 合并 Worker heartbeat。
- [ ] 合并 Artifact 数量。
- [ ] 新增 `GET /api/v1/nanomate/engineering/status/{dag_id}`。
- [ ] NanoMate UI 增加工程任务状态卡。
- [ ] 状态卡 2-3 秒轮询刷新。

验收标准：

- 用户提交工程任务后能看到 planning/running/completed。
- HITL 请求能显示为 needs_approval。
- 失败时能看到失败摘要。
- 完成时能看到 Artifact 数量和报告入口。

### Milestone 4：持续迭代上下文

- [ ] 新增 `EngineeringThreadStore`。
- [ ] 保存 `thread_id -> project_id -> active_dag_id`。
- [ ] 保存 `last_completed_dag_id`。
- [ ] 保存 `last_failed_dag_id`。
- [ ] 保存 `last_artifacts`。
- [ ] 保存上一轮 summary。
- [ ] 支持“继续刚才任务”解析。
- [ ] 支持“修复刚才失败”解析。
- [ ] 支持续跑 goal 自动拼接上一轮上下文。

验收标准：

- 用户说“继续优化”时不会重新问项目目录。
- 用户说“修复刚才失败的测试”时能引用上一轮失败 DAG。
- 新一轮 DAG goal 中包含上一轮摘要和 Artifact 引用。

### Milestone 5：最终报告与 Artifact 汇总

- [ ] 新增 `FinalReportBuilder`。
- [ ] 汇总 DAG 节点状态。
- [ ] 汇总 Artifact 列表。
- [ ] 摘要日志尾部。
- [ ] 生成 NanoMate 聊天报告。
- [ ] 远端 reply 使用精简报告。
- [ ] 报告中提供 Agent-OS 详情入口。

验收标准：

- DAG 完成后 NanoMate 自动给出报告。
- 报告包含项目、目标、执行摘要、验证结果、Artifact。
- 日志不会大段刷屏。

### Milestone 6：远端消息接入

- [ ] 将远端工程消息解析为 `EngineeringTaskEnvelope`。
- [ ] 远端消息复用 AgentOSBridge。
- [ ] 远端 progress 绑定 DAG phase。
- [ ] 远端 HITL 回复接入 `/api/hitl/respond`。
- [ ] 远端 completed/failed 发送最终报告。

验收标准：

- 远端消息能触发 Agent-OS 工程任务。
- 远端只收到关键进度，不收到日志刷屏。
- HITL 仍由 NanoMate 管控，不绕过本地确认。

### Milestone 7：后置生产化安全收紧

本 Milestone 当前不实施，仅保留为后续计划。

- [ ] Worker project/sandbox/artifact 三路径隔离。
- [ ] Artifact 内容读取改为 artifact_id 白名单。
- [ ] 远端任务权限分级。
- [ ] 高危文件操作 Policy 强化。
- [ ] 审计日志不可变归档。

验收标准：

- 进入多用户或团队共享场景前再执行。
- 不阻塞当前单机高权限开发闭环。

---

## 10. 建议实施顺序

推荐顺序：

1. Milestone 1：AgentOSBridge 最短闭环。
2. Milestone 3：任务状态回传。
3. Milestone 4：持续迭代上下文。
4. Milestone 2：项目目录解析与绑定。
5. Milestone 5：最终报告与 Artifact 汇总。
6. Milestone 6：远端消息接入。
7. Milestone 7：生产化安全收紧。

说明：

- 项目目录体验可以和持续迭代并行，但状态回传必须优先，否则用户无法感知任务执行。
- 远端消息必须复用本地同一套桥接协议，避免双实现。
- 安全收紧后置，避免提前牺牲单机工程能力。

---

## 11. 待确认问题

1. NanoMate 工程任务入口是直接嵌入现有聊天页，还是先做一个独立 “工程任务” 面板？
2. 第一版项目目录选择是否只支持本机 pywebview，不考虑纯浏览器模式？
3. Agent-OS 详情页是否直接打开现有 agent-os-web，还是嵌入 NanoMate tab？
4. 远端消息触发工程任务时，是否默认要求本地确认后才提交 DAG？
5. 最终报告是否必须生成一个 `final_report.md` Artifact，还是第一版只在 NanoMate 会话里生成摘要？

---

## 12. 确认后第一步

确认后建议先实现 Milestone 1 + Milestone 3 的最短闭环：

1. 新增 `AgentOSBridge`。
2. 新增 NanoMate engineering submit/status API。
3. 接入 Agent-OS `/api/dag/submit` 和 `/api/dag/status/{dag_id}`。
4. 在 NanoMate UI 展示状态卡。

完成后即可验证：

> 在 NanoMate 中输入一个复杂工程目标，系统提交 Agent-OS DAG，并能在 NanoMate 中看到任务从 planning 到 running 到 completed 的状态变化。
