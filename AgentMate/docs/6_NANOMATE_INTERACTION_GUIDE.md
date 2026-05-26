# 边侧设备 (NanoMate) 交互指令指南

本指南旨在指导用户如何通过自然语言与 AgentMate 智能体对话，从而指挥其关联的 NanoMate 边缘设备执行任务。

## 1. 前置条件 (Prerequisites)

在开始对话前，请确保：
1. **设备已配对**：NanoMate 设备已成功通过 PIN 码与 AgentMate 绑定（在 `Settings -> NanoMates` 中可见且状态为 `online`）。
2. **显式授权**：在智能体的编辑器（`Agent Editor -> Persona`）中，底部的 **“授权端侧设备”** 区域必须勾选对应的 NanoMate 设备。Agent 只被允许感知和操作已授权的设备。

## 2. 核心交互指令示例

Agent 能够识别用户的意图并自动选择合适的工具（如 `ListOnlineNanoMates`, `DispatchTaskToNanoMate`, `BroadcastTask`）。借助长期记忆能力 (Long-term Memory)，如果您在之前的对话中明确过偏好，Agent 会自动推断并直接下发任务，无需重复询问 `device_id`。

### 2.1 查询设备状态
- **用户**: “帮我看看我现在的 MacBook 在线吗？”
- **Agent 动作**: 调用 `ListOnlineNanoMates`。
- **回复**: “我检查了一下，您的 MacBook Pro 目前在线，处于就绪状态。”

### 2.2 下发具体任务
- **用户**: “在我的公司电脑上运行一下系统清理脚本。”
- **Agent 动作**: 调用 `DispatchTaskToNanoMate`。
- **意图 (Intent)**: `run_script`
- **回复**: “好的，已经通过 MQTT 向您的‘公司电脑’下发了执行系统清理脚本的任务。”

### 2.3 广播任务 (全量执行)
- **用户**: “让我的所有设备都执行一次安全扫描。”
- **Agent 动作**: 调用 `BroadcastTask`。
- **回复**: “指令已下发！我已经通知您所有关联的 NanoMate 设备开始执行安全扫描任务。”

### 2.4 获取端侧信息
- **用户**: “从我的 Linux 服务器上取一下最新的日志文件。”
- **Agent 动作**: 调用 `DispatchTaskToNanoMate`。
- **意图 (Intent)**: `fetch_file`
- **参数**: `file_path: "/var/log/syslog"`
- **回复**: “正在尝试从 Linux 服务器获取日志文件，请稍候。”

### 2.5 全链路执行进度反馈 (Progress & Final Reply)
对于耗时较长的任务（如使用 `Gemini-cli` 进行代码修复或执行复杂脚本），系统提供了全链路的可视化反馈：
1. **下发指令**: Agent 发出 `DispatchTaskToNanoMate` 指令。
2. **实时进度 (Terminal Log)**: NanoMate 在执行过程中会持续发送 `msg_type: "progress"` 消息。此时，在您的聊天窗口 (Visitor Card) 中，会实时渲染出一个极客风格的终端（Terminal）控制台，滚动展示端侧脚本的底层运行情况。此时为了避免打扰，系统**不会**触发语音播报。
3. **最终回复 (Reply)**: 任务完成后，NanoMate 发送 `msg_type: "reply"`。AgentMate 接收后会自动清理前端的终端视窗，调用大模型对执行结果进行自然语言总结，并通过数字分身的语音和表情向您汇报任务完成情况。

## 3. 指令调优建议

- **指定设备名**：如果关联了多个设备，建议在指令中包含设备名称（如“我的 MacBook”），否则 Agent 可能会询问您具体操作哪一台。
- **明确动作描述**：Agent 基于意图（Intent）进行下发，尽可能描述清楚您想让设备“运行”、“查找”还是“获取”什么。
- **支持的内置意图**：
  - `run_script`: 运行脚本
  - `fetch_file`: 获取文件
  - `schedule_event`: 安排计划任务
  - `search_file`: 搜索文件

## 4. 故障排除

- **Agent 说“没有在线设备”**：请检查 `Settings` 页面确认设备是否离线。如果是由于长时间未交互进入休眠，请手动唤醒端侧 NanoMate。
- **Agent 说“未授权”**：请进入 Agent 编辑器，确保该设备在“授权端侧设备”列表中已被勾选并保存。
