# AgiAgent 工作区说明

这个仓库是 NanoMate / Agent-OS 等项目的聚合工作区。各子项目有自己的 README，根目录主要放统一启动、发布构建和跨项目集成脚本。

## 产品形态介绍 (Product Showcase)

AgiAgent 是一个由 **云端大脑 (AgentMate)** 和 **边缘手臂 (NanoMate)** 组成的分布式多模态智能体协同系统：

1. **AgentMate (云端大脑 / 智能分身平台)**：
   - **定位**：一站式 AI 智能体创作与多租户管理后台。它既是自动应答访客的 AI 分身，也是主人亲自上线时的“数字肉身”。
   - **核心功能**：
     - **智能体管理 (Dashboard)**：展示、星标及监控所有数字分身的运行状态与近期互动。
     - **可视化创作工作流 (Agent Editor)**：自定义 AI 的 Persona（人设/打招呼/指令）、Appearance（支持静态图片与 2D Live2D 动态模型渲染）以及 Voice（Edge-TTS/ElevenLabs 音频流配置）。
     - **双向协同收件箱 (Inbox)**：实现 Human-in-the-loop 机制，支持 AI 向主人发起安全确认/通知，或由主人直接接管会话与访客匿名沟通。
     - **物理端侧管理 (NanoMates Registry)**：采用去中心化身份（DID Ed25519 密钥）、Pairing PIN 配对认证，支持给特定设备下发任务和收集回调。

   #### 🖥️ AgentMate 效果展示 (Screenshots)

   | 仪表盘 (Dashboard) | 智能体配置编辑器 (Agent Editor) |
   | :---: | :---: |
   | ![Dashboard](AgentMate/docs/AppScreenshots/dashboard.png) | ![Agent Editor](AgentMate/docs/AppScreenshots/editor.png) |

   | 设备管理与安全配对 (NanoMates) | 消息中心与协同控制 (Inbox) |
   | :---: | :---: |
   | ![NanoMates](AgentMate/docs/AppScreenshots/nanomates.png) | ![Inbox](AgentMate/docs/AppScreenshots/inbox.png) |

   | 访客数字名片 (Visitor Card) | 智能分身名片详情 (Card ID) |
   | :---: | :---: |
   | ![Visitor Card](AgentMate/docs/AppScreenshots/visitor_card.png) | ![Card ID](AgentMate/docs/AppScreenshots/card_id.png) |

2. **NanoMate (边缘手臂 / 端侧客户端)**：
   - **定位**：运行在本地或边缘设备上的“无头”执行层，负责端侧物理指令的落地。
   - **核心功能**：主动建立与 MQTT Broker 的加密长连接以穿透 NAT 防火墙，接收并执行云端下发的命令（如系统诊断、脚本运行等），配备本地 RBAC 前置风控拦截器。

3. **Agent-OS (智能体操作系统)**：
   - **定位**：底层的多智能体调度与执行引擎，包含后端、Worker 管理以及 Web 控制台，其前端构建产物会作为子模块打进 NanoMate 发布包。

## 主要目录

- `NanoMate/`：NanoMate 主应用代码、后端、前端和 nanobot 核心。
- `agent-os/`：Agent-OS 后端、worker、配置和包定义。
- `agent-os-web/`：Agent-OS 前端工程，构建产物会被打进 NanoMate 发布包。
- `release_build/`：macOS/Linux 发布构建产物目录。
- `dist/`、`logs/`：运行或构建过程中产生的本地输出。

## 根目录发布脚本

- `build_nanomate.py`：NanoMate macOS/Linux 发布包入口；传 `--platform win` 时会转交给 Windows 构建脚本。
- `build_nanomate_win.py`：NanoMate Windows 发布包入口。
- `build_release_common.py`：发布构建公共辅助模块，不是直接运行的入口脚本。

### build_release_common.py 是干什么用的？

`build_release_common.py` 把 macOS/Linux 和 Windows 发布构建里重复的 Agent-OS 集成逻辑抽出来，供 `build_nanomate.py` 和 `build_nanomate_win.py` 共同调用。

它主要做两件事：

1. `copy_agent_os_bundle(...)`
   - 将根目录 `agent-os/` 中的 `backend`、`config`、`packages`、`workers` 等目录复制到 NanoMate 发布包的 `agent-os/` 目录。
   - 复制 `agent-os/uv.lock`、`agent-os/README.md`。
   - 修补 `agent-os/pyproject.toml` 里的本地路径依赖，使发布包内的 Agent-OS 能指向包内的 NanoMate 根目录。
   - 如果 `agent-os-web/dist` 不存在，会尝试构建 Agent-OS 前端，然后把前端 dist 一起打包进去。

2. `append_agent_os_requirements(...)`
   - 使用 `uv export` 导出 Agent-OS 的依赖。
   - 将这些依赖追加到 NanoMate 发布构建生成的 `requirements.txt` 中。
   - 这样发布包的离线 wheel 缓存会同时包含 NanoMate 和 Agent-OS 需要的 Python 依赖。

简而言之：`build_release_common.py` 是“把 Agent-OS 正确塞进 NanoMate 发布包”的共享工具层，避免 Mac 和 Windows 构建脚本各写一份重复逻辑。

## 常用构建命令

macOS/Linux：

```bash
python3 build_nanomate.py
```

Windows：

```bash
python build_nanomate_win.py
```

或从统一入口指定平台：

```bash
python3 build_nanomate.py --platform mac
python3 build_nanomate.py --platform win
```

构建过程中会安装/检查 `uv`、导出依赖、构建前端、生成 `.ai` 发布包，并生成对应平台的一键启动脚本。
