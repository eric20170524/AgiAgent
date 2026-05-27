---
type: case
tech: [FastAPI, React, TailwindCSS, PyWebView, Agent-OS]
project: [NanoMate]
status: archived
---

# 【案例】NanoMate 与 Agent-OS 最后一公里打通与工程面板集成

## 1. 背景与业务痛点 (Context)
在多智能体与边缘端开发场景中，用户通过 NanoMate 的本地交互对话向 AI Agent 下达复杂的工程指令（如：编译一个大型项目、跑完全部单元测试、执行重构修改代码等）。
原有的 NanoMate 虽然拥有对话交互能力，但对于这类超长执行链路、包含几十个子步骤的任务，如果只用单纯的文本在对话框中“假装运行”或以长串的 log 刷屏，会造成以下严重痛点：
* **信息黑盒**：用户无法直观看到任务的执行步骤、当前正在执行的 DAG 节点及进度比例。
* **人工介入（HITL）阻塞**：当 Agent 遇到高危动作（如高危终端指令）需要授权确认时，没有良好的交互卡片让用户一键点击，而是只能在终端盲打。
* **产物难以交付**：执行完产生的一堆 patch 和 artifacts 堆积在后台，用户无法快捷访问。

## 2. 攻坚/演进过程 (Evolution Process)
为了解决这些痛点，我们实施了“最后一公里打通方案”，技术路线经历了两个版本的探索：
1. **第一版尝试（CLI + 纯对话集成）**：直接让 NanoMate 的 Agent 调用 `agentos_task` 工具，在终端内以 JSON 和文本更新的形式返回执行日志。这不仅打乱了聊天记录，而且对于轮询状态的处理不够友好，容易导致 websocket 超载或刷屏。
2. **最终版本（侧边栏双标签页 + 实时看板）**：决定在前端采用分离渲染的设计。左侧保留低时延的 xterm.js 对话终端；右侧侧边栏引入 Tab 标签，支持一键切换 **Workspace Explorer (资源管理器)** 与 **Engineering Tasks (工程任务面板)**。

## 3. 最终架构与成效 (Results)
* **技术改造**：
  * **后端桥接**：构建 `AgentOSBridge` 和 `EngineeringThreadStore`，打通了 `thread_id -> project_id -> dag_id` 的绑定。
  * **状态归一化**：实现了 `GET /api/v1/nanomate/engineering/status/{dag_id}` 接口，将底层的 DAG 节点、Worker 心跳、HITL 挂起和 artifacts 文件列表统一归一化为规划中 (planning)、执行中 (running)、待审批 (needs_approval)、已完成 (completed) 和失败 (failed) 5 种直观状态。
  * **前端持久化看板**：开发了 `<EngineeringTaskPanel />` 配合 CSS `block/hidden` 渲染，使得在切 Tab 时用户的 goal 文本输入和轮询状态不会有任何丢失。
* **成效与收益**：
  * 对复杂任务的掌控感显著提升，执行进度与当前子节点完全可视化。
  * 危险命令自动弹出带 Approve/Reject 的 HITL 审批小卡片，缩短了人工确认周期。
  * 完成任务后自动拉取 `FinalReportBuilder` 构建的 Markdown 摘要总结和 Artifact 产物文件，点击即可在原生系统编辑器直接打开。

## 4. 沉淀出的资产 (Derived Assets)
- 本次攻坚沉淀并推广的通用组件与实践：
  - `[[best_practice_pywebview_tab_persistence]]` （常驻 Tab 的状态防丢失实践）
  - `[[pitfall_unused_variable_build_failure]]` （TypeScript 严格编译规避规范）
