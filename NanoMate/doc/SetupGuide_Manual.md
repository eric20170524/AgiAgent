# NanoMate 快速配置向导 (Setup Guide) 手册

欢迎使用 NanoMate Edge Engine。为了让您的 AI Agent 能够顺利连接云端协同网络 (AgentMate) 并驱动底层大模型运行，我们在启动时提供了一站式的快速配置向导。本手册将为您图文并茂地拆解这三个核心配置步骤。

## 📍 核心前提 (Prerequisites)
- 您已启动 NanoMate GUI (`run_gui.py` 或打包后的可执行文件)。
- 后台守护进程 (FastAPI Gateway) 正常运行中。

---

## 🟢 步骤一：云端绑定与身份配对 (Pairing & DID)

NanoMate 不再使用传统的硬编码密钥文件 (`.env`)，而是采用基于**设备标识 (DID)** 与**动态配提示码 (PIN)** 的去中心化绑定机制。

1. **进入向导页面**
   - 新环境首次启动时，主界面会自动弹出 Setup Guide。
   - 若您后续需要重新配置，可通过 Dashboard 顶部 Header 的“快速配置向导”入口再次呼出此页面。

2. **获取设备身份凭证**
   - **Device ID (DID)**：系统首次运行时生成的全局唯一设备标识 (如 `did:nano:xxxxx`)。
   - **Pairing PIN**：由本地生成的 6 位动态配对码 (如 `1A2B3C`)。
   
   *(图例：步骤一界面展示了醒目的 DID 与 PIN，并配有蓝色防篡改护盾图标。)*
   > 📸 **截图占位：[此处放置 Step 1: DID 与 PIN 显示的截图]**

3. **操作指南**
   - 点击面板上的 **[Copy] (复制)** 图标。
   - 前往云端协作平台 (AgentMate Web 端)，在“边缘节点认领”页面输入该 PIN 码完成认领。
   - 云端验证通过后，将自动下发绑定了租户身份的 `Access Token` 至端侧，此后 NanoMate 便可与云端进行专属的 MQTT 实时通信。
   - 确认记录无误后，点击 **[下一步 (Next Step)]**。

---

## 🟡 步骤二：提供商与模型激活 (Provider & Model Activation)

第二步的核心是为 Agent 提供“大脑”——配置底层的大语言模型 (LLM) 供应商。向导预设了当前最主流的三个厂商：`minimax`、`deepseek` 与 `openai`，并附带默认的高阶推理模型推荐。

1. **选择 Provider**
   - 点击卡片选择您拥有 API Key 的厂商：
     - 📊 **minimax** (默认推荐: `MiniMax-M2.5`)
     - 🔍 **deepseek** (默认推荐: `deepseek-v4-flash`)
     - 💬 **openai** (默认推荐: `gpt-4o`)
   
2. **输入鉴权密钥 (API Key)**
   - 在表单中输入您从对应厂商平台申请到的 `API Key` (如 `sk-...`)。
   - 默认情况下，API Base 路径会自动对齐各厂商的官方端点 (如 `https://api.deepseek.com/v1`)，您无需手动配置复杂的 URL。
   
3. **确认当前激活的模型 (Active Model)**
   - 系统会自动填充厂商对应的旗舰模型。如果您想使用该厂商的其他模型（如 `gpt-4-turbo`），可以在输入框中直接修改。

   *(图例：步骤二界面展示了 3 个 Provider 快捷卡片、API Key 密码输入框以及激活模型输入框。底部有一个明显的“应用并启动”按钮。)*
   > 📸 **截图占位：[此处放置 Step 2: 选择 Provider 及输入 Key 的截图]**

4. **一键应用与启动网关**
   - 填写完毕后，点击底部醒目的 **[▶ Apply & Start (应用并启动)]** 按钮。
   - 后台逻辑：系统将此配置自动落盘至 `~/.nanobot/config.json` 的 `providers` 与 `agents.defaults` 节点，并**自动激活底层 nanobot gateway**，确保通信端口开放。

---

## 🟢 步骤三：环境诊断与验收 (Diagnosis & Completion)

配置保存并激活网关后，向导会自动平滑过渡至第三步，向您展示当前 NanoMate 边缘引擎的健康状态。

1. **状态核验**
   - **Gateway Status (网关状态)**：检查本地 API 服务是否已成功拉起，并显示 `Running (运行中)` 的绿灯状态。
   - **Cloud Diagnosis (云端连通性)**：检查云端 AgentMate 通道的鉴权是否成功，若正常则会亮起绿色的 `Passed (已通过)` 指示。

   *(图例：步骤三界面展示了两个状态卡片：网关绿灯运行状态与云端连通性通过标志，并带有成功对钩动画。)*
   > 📸 **截图占位：[此处放置 Step 3: 网关运行中与诊断通过的截图]**

2. **完成向导**
   - 点击 **[Finish (完成)]**。
   - 向导将自动关闭，您将进入功能齐全的 Dashboard 控制台与原生终端界面，Agent 随时待命接受您的指令。

---

> **💡 故障排查提示 (Troubleshooting)**
> - 如果在 Step 2 遇到保存失败，请检查您的硬盘是否有写入权限。所有的配置都会持久化至 `~/.nanobot/config.json` 文件中。
> - 如果在 Step 3 网关未显示为 `Running`，您可以前往侧边栏的 **Logs (日志)** 面板查看 `gateway.log` 获取详细的 Python 报错栈。
