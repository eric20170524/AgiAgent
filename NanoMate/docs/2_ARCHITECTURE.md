# 2_ARCHITECTURE.md: 架构与技术栈 (NanoMate)

## 1. 技术栈 (Tech Stack)
- **前端框架**：React 18 + Vite
- **前端语言**：TypeScript
- **前端样式**：Tailwind CSS + Lucide React (图标)
- **GUI 宿主**：pywebview (提供原生桌面窗口与 OS 交互) + pystray (系统托盘)
- **终端交互**：xterm.js + PTY (通过 WebSocket 桥接底层进程的真实终端流)
- **后端框架**：Python FastAPI (封装底层 CLI 工具，提供本地 REST API)
- **核心依赖**：依赖底层 `nanobot_core`，坚决贯彻“所有请求最终都传递给 nanobot 去真正执行”的核心理念。由于版本已固定，目前允许直接修改核心代码 (`nanobot_core`) 以实现更原生、高效的链路。

## 2. 目录结构规范 (Folder Structure)

基于最新重构的 NanoMate 代码，核心目录结构如下：

```text
.
├── backend/                  # 后端项目目录 (Python FastAPI)
│   ├── app/                  # FastAPI 应用核心目录
│   │   ├── api/v1/endpoints/ # 路由控制器 (如 nanobot.py 暴露网关、终端 PTY、模型配置等接口)
│   │   ├── services/         # 业务服务层 (封装对底层 nanobot CLI 的 subprocess 调用)
│   │   └── utils/            # 通用工具类 (如 logger.py)
│   └── main.py               # FastAPI 服务定义
├── run_gui.py                # 主应用入口，整合 pywebview, pystray 与后台 FastAPI 守护线程
├── run_nanomate.py           # CLI 工具链网关与守护进程入口
├── web/                      # 前端项目目录 (React + Vite)
│   ├── src/
│   │   ├── i18n/             # 国际化配置 (多语言支持)
│   │   ├── pages/            # 页面级组件
│   │   │   └── Nanobot/      # 核心页面模块 (Dashboard 控制台, NativeTerminal 原生终端)
│   │   ├── services/         # API 客户端实例
│   │   ├── App.tsx           # 前端应用根组件
│   │   └── main.tsx          # 前端应用入口
├── nanomate_ext/             # 遗留及特定业务集成层 (Python)
│   └── channels/             # 自定义通信通道扩展 (如 agentmate.py)
│   # 注：原有的 agent/, external/, skills/, tools/ 等通用组件已全部原生整合迁移至底层 nanobot_core 中。
└── .keys/                    # (运行时生成) 去中心化身份 (DID) 私钥与配对状态文件存储目录

**模块职责说明**:

- **`run_gui.py` (主入口)**: 桌面客户端的主入口，在主线程运行 `pywebview` 窗口与 `pystray` 系统托盘，同时在后台线程分配动态端口启动 FastAPI 服务器。
- **`backend/` (FastAPI 包装层)**: 核心职责是将底层的终端 CLI (nanobot) 包装为 HTTP/REST API 与 WebSocket 服务。提供了通道配置热更、大模型管理以及将真实的 PTY 字节流透传给前端终端的能力。
- **`web/` (React GUI 面板)**: 提供可视化的 Web 控制中心，运行于 pywebview 容器中。核心由配置台 `NanobotDashboard`、原生终端交互 `NativeTerminal` 和右侧的文件树资源管理器 `WorkspaceExplorer` 组成。
- **`nanomate_ext/` (特定业务集成层)**: 曾作为安全风控与猴子补丁的外挂层，由于架构升级，核心机制已全部迁移至底层 `nanobot_core` 并原生实现。当前该目录仅保留极少部分特定于业务的扩展逻辑（如特定 MQTT 通道），通过标准的 Registry 进行挂载，实现“零 Patch”。

## 3. 核心路由与页面 (Pages & Components)
- **`NanobotDashboard`**: 工作台与配置面板。包含 Channels（多渠道云端状态与连通性诊断）、Cron（定时任务管理）、Providers（大模型密钥管理与 OAuth 动态反射挂载）。
- **`NativeTerminal`**: AI 交互终端。抛弃了低效的 SSE 伪流式对话，采用真实的 PTY 挂载，前端基于 xterm.js 渲染，支持所有 ANSI 转义和快捷键交互，带来原汁原味的开发者体验。
- **`WorkspaceExplorer`**: 工作空间资源管理器。动态读取 `~/.nanobot/workspace/` 下的文件结构，借助 JS Bridge (`pywebview.api`) 支持一键调用系统默认编辑器打开文件或日志。

## 4. 数据流与状态管理 (Data Flow & State Management)
- **状态统一收口 (State Consolidation)**：NanoMate 作为系统的“大脑”，统一掌控所有多轮对话历史、短期记忆与大模型交互。底层的专业工具服务（如 `bencao-graph`）严禁处理 Context 或 History。NanoMate 必须在将指令下发给工具前，自行完成基于上下文的**实体指代消解 (Query Rewriting)**，并利用其自身挂载的 LLM 对工具返回的原始数据 (Raw JSON) 进行最终渲染和润色。
- **客户端交互与 JS Bridge**: 前端与后端的交互不仅依赖于 FastAPI 的 RESTful API，还深度集成了 PyWebView 的原生对象注入。前端可以通过 JS 桥调用 OS 原生能力（如打开日志、打开文件、窗口最小化、显示气泡通知）。
- **终端数据流 (Terminal Flow)**: 用户在 `xterm.js` 输入字符 -> 通过 WebSocket 传至后端的 `ptyprocess` -> 输入到底层的 `run_nanomate.py chat` 进程 -> 进程输出的 stdout/stderr（包含着色 ANSI 码与进度标识） -> 原路通过 WebSocket 广播回终端界面，极低延迟。
- **沙盒诊断自愈流 (O-T-A-R)**: 端侧耗时沙盒任务 (`Crucible`) 执行失败后，不会抛弃错误，而是将 `stderr` 附加给大模型下一轮，自动重写代码并重试。执行成功后触发技能固化 (`SaveSkillTool`) 并通过 MQTT 异步上报至 AgentMate 云端。
- **潜意识加工与记忆固化流 (Dream Engine)**: 系统内置了一个名为 `dream` 的后台定时任务（默认每 2 小时触发一次）。当任务触发时，后台 Worker 会静默唤醒 Agent 进入“做梦”状态，提取并回顾近期的交互日志。Agent 会自主分析用户的纠正习惯、技术偏好和深层意图，通过调用记忆整理工具将上下文压缩、提取出独立事实 (Facts) 与规则，并持久化至本地向量数据库。这种机制有效控制了上下文长度，并实现了用户印记的隐式注入。

## 5. 🛠️ 自测与验证命令 (Verification Hub)
> **AI 必读：** 在 `0_TASKLIST.md` 中打勾任务前，必须根据任务类型运行以下命令进行自测。

**前端 (Front-end - `cd web`):**
- 类型检查：`npx tsc --noEmit` 或 `npm run build`
- 语法与规范：确保前端控制台无 React Warnings 或 Errors。

**后端/桌面端 (Back-end/Desktop):**
- 本地 GUI 启动测试：`uv run python run_gui.py`
- 后台 CLI 联调测试：`uv run python run_nanomate.py gateway`
- 验证方式：确保托盘图标成功挂载，应用面板能正常与后台交互且终端回显正常。

## 6. 构建与分发哲学 (Build Philosophy)
项目采用 **“单一主分支 (Single Mainline) + 混淆代码 + 动态虚拟环境”** 的开发与分发模式，核心特点如下：
1. **单一主分支 (main)**：Mac/Linux 与 Windows 共享相同的核心代码库。通过 `pyproject.toml` 中的 Environment Markers（如 `sys_platform`）动态解析多平台依赖（如 `ptyprocess` vs `pywinpty`），并通过 `sys.platform` 在运行时处理底层系统差异（如 PTY 封装）。
2. **构建脚本物理隔离**：为了降低维护复杂度，保留平台特有的构建入口（`build_release.py` 和 `build_release_win.py`）以及启动脚本（`start_backend.sh` / `start_backend.bat`）。
3. **源码保护**：利用 PyArmor 对 `nanomate_ext` 和 `backend/app` 进行高强度混淆。
4. **零运行时冲突**：不依赖单个庞大的二进制 EXE（摒弃 PyInstaller）。在目标机利用 `uv` 极速建立隔离的虚拟环境，保证了依赖解析的 100% 准确性与平台原生兼容性。
5. **环境自愈**：一键启动脚本（`.sh` / `.bat`）内置了对 `uv` 的探测安装、Python 版本的自动对齐以及针对系统编码的修复（如 Windows `set PYTHONUTF8=1`）。
6. **子进程解耦**：移除旧版中导致内存泄漏的 `sys.frozen` 强耦合，所有的长期守护服务与 Agent 均通过严格的跨平台 Subprocess 隔离调起。