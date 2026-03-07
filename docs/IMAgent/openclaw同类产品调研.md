# openclaw同类产品调研

### 项目对比：ByteDance/Deer-Flow vs Nanobot vs OpenClaw

以下是对三个开源AI代理框架的对比分析。这些项目均聚焦于AI助手或代理的构建，但侧重点不同：Deer-Flow强调复杂任务的自动化和研究，Nanobot是轻量级个人助手（受OpenClaw启发），OpenClaw则专注于跨平台的多渠道集成和实用性。数据基于GitHub仓库信息。

| 方面          | ByteDance/Deer-Flow | Nanobot (HKUDS/nanobot) | OpenClaw |
|---------------|---------------------|-------------------------|----------|
| **项目描述** | 开源超级代理框架，用于研究、编码和创建。协调子代理、内存和沙箱处理从分钟到小时级的复杂任务。基于LangChain和LangGraph演进而成。 | 超轻量级个人AI助手，受OpenClaw启发，仅约4000行核心代码（比Clawdbot小99%）。设计用于研究，启动快、资源占用低。 | 个人AI助手，可在任何OS/平台本地运行。通过现有聊天应用（如WhatsApp、Telegram）响应，支持语音唤醒和工具集成。 |
| **主要功能** | - 模块化技能和工具（Markdown定义，如研究、报告生成）。<br>- 子代理动态分解任务，支持并行处理。<br>- 沙箱隔离执行（Docker/Kubernetes）。<br>- 长期内存和上下文工程。<br>- 支持多种LLM提供商。 | - 支持多聊天平台（Telegram、Discord、WhatsApp等）。<br>- 集成多种LLM（如OpenAI、Anthropic）。<br>- 内置工具、定时任务（cron）和心跳。<br>- MCP协议支持外部工具。<br>- OAuth登录和代理社交网络集成。 | - 多渠道收件箱（WhatsApp、Slack等）。<br>- 语音唤醒+对话模式（ElevenLabs）。<br>- 实时画布视觉工作区（A2UI）。<br>- 一流工具（浏览器控制、节点如摄像头、cron）。<br>- 技能平台和安全默认（如DM配对、沙箱）。 |
| **架构和技术** | - 后端：Python处理代理协调、内存和沙箱。<br>- 前端：TypeScript/Node.js。<br>- Docker服务编排、Nginx和MCP服务器。<br>- 语言占比：TypeScript 40.8%、Python 34.8%。<br>- 支持OpenAI兼容API。 | - 模块化组件：代理逻辑、渠道、提供商、工具、内存。<br>- 消息总线路由。<br>- 支持stdio/HTTP传输的MCP工具。<br>- 语言占比：Python 96.7%、TypeScript 1.6%。<br>- vLLM用于本地LLM。 | - 网关（WebSocket控制平面）。<br>- Pi代理运行时RPC模式。<br>- 会话模型：主会话/组隔离。<br>- 媒体管道和伴侣应用（macOS/iOS/Android）。<br>- 语言占比：TypeScript 85.5%、Swift 9.9%、Kotlin 2.2%。<br>- Node.js ≥22、pnpm。 |
| **用例** | - 深度研究和多角度探索。<br>- 自动化报告/幻灯片生成。<br>- 数据管道和仪表盘部署。<br>- 内容工作流自动化（如网页/图像/视频生成）。<br>- 长运行状态任务。 | - 实时市场分析。<br>- 全栈软件工程。<br>- 日常智能管理。<br>- 个人知识协助（内存+推理）。 | - 跨应用始终在线助手。<br>- 语音交互。<br>- 代理驱动视觉任务。<br>- 自动化（如浏览器、cron、Gmail Pub/Sub）。<br>- 群组路由和远程控制。 |
| **安装步骤** | 1. git clone & cd。<br>2. make config。<br>3. 编辑config.yaml和.env设置API密钥。<br>4. make docker-start（推荐Docker）。<br>或make dev（本地）。 | 1. git clone & pip install -e .（源代码）。<br>或uv tool install / pip install nanobot-ai。<br>2. nanobot onboard初始化。<br>3. 编辑~/.nanobot/config.json。<br>4. nanobot agent/gateway启动。 | 1. 安装Node ≥22。<br>2. npm/pnpm add -g openclaw@latest。<br>3. openclaw onboard --install-daemon（向导）。<br>4. openclaw gateway启动。<br>开发：git clone、pnpm install/build。<br>更新：openclaw update。 |
| **社区指标** | Stars: 22k<br>Forks: 2.7k<br>Watchers: 113<br>Contributors: 107<br>License: MIT | Stars: 26.6k<br>Forks: 4.2k<br>Watchers: 147<br>Contributors: 85<br>License: 未指定（默认开源） | Stars: 238k<br>Forks: 45.9k<br>Watchers: 1.3k<br>Contributors: 910<br>License: 未指定（默认开源） |
| **相似点与差异** | 与其他框架类似支持LLM和工具，但强调沙箱和子代理，适合长任务。体积较大，功能全面。 | 作为OpenClaw的轻量版，更小巧、Python导向，专注研究和效率。代码简洁，便于修改，但功能不如OpenClaw全面。 | 最流行，强调实用集成和跨渠道。体积最大，社区活跃，但资源占用较高。相比Nanobot更重型，相比Deer-Flow更侧重个人使用而非研究自动化。 |

**different-ai/openwork** 和 **OpenClaw** 是2026年非常热门的两个开源AI Agent项目，但它们的设计目标、使用场景和实现方式有明显区别。下面是详细的功能对比（基于当前公开信息和社区反馈，2026年2月数据）：

| 维度               | different-ai/openwork                                      | OpenClaw (前Clawdbot/Moltbot)                              |
|----------------------|-------------------------------------------------------------|-------------------------------------------------------------|
| **核心定位**        | 本地优先的桌面AI Agent，Claude Cowork 的开源平替，专注“电脑使用”与文件/工作流自动化 | 自主型个人AI助理（像Jarvis），主打“随时随地通过聊天App指挥AI做事” |
| **主要运行环境**    | Mac桌面应用（native app），也可以云部署；基于OpenCode引擎 | 任意设备（Mac、Linux、服务器、VPS、甚至树莓派），无头运行 |
| **交互方式**        | 图形界面（类似Claude Cowork的桌面体验），有会话、侧边栏、技能管理器 | 纯聊天界面（WhatsApp、Telegram、Discord、Slack、Signal、iMessage等几乎所有IM） |
| **是否主动/定时任务**| 较弱，主要响应用户指令，也支持部分MCP（Multi-Command Plan）循环 | 非常强，支持“心跳”机制（每30分钟主动检查一次）、持久记忆、定时任务、主动提醒 |
| **电脑控制能力**    | 很强：读写文件、改文档、组织文件夹、自动化工作流、屏幕/鼠标/键盘控制（computer-use） | 强，但更侧重工具调用而非直接屏幕控制；文件操作依赖Skills |
| **支持的模型**      | 非常灵活：OpenAI、Anthropic、Google、Ollama本地模型、Gemini等，可自由切换 | 同样灵活：支持几乎所有主流API + 本地模型（Ollama/LM Studio等） |
| **典型使用场景**    | 写报告、整理文件夹、批量改Excel/Word、自动化重复办公流程、开发者调试多步任务 | 清空收件箱、发邮件、日历管理、订机票酒店、群内回复、家庭/团队助理、24h待命 |
| **隐私与数据控制**  | 极高：完全本地运行，不上传文件；精细权限（只给特定文件夹） | 高，但因连接各种IM和API，需小心OAuth授权范围；社区Skills可能有风险 |
| **安全性争议**      | 相对低（桌面封闭环境）                                      | 较高（曾出现过“越权删邮件”“被prompt injection控制”等新闻，需谨慎配置） |
| **上手难度**        | 中等：下载安装后图形化配置Skill和MCP                        | 较高：需部署服务器/电脑、配置IM bot、设置工具调用、写/装Skills |
| **社区活跃度**      | 快速上升（尤其针对Claude Cowork用户迁移）                   | 极高（GitHub star暴涨，曾因“Moltbook”事件出圈，但也带来争议） |
| **代表性比喻**      | “给你的Mac装了个超级生产力Copilot”                          | “给你配了个永不睡觉的私人助理，能用微信/Telegram指挥他干活” |
| **GitHub**          | github.com/different-ai/openwork                            | github.com/openclaw/openclaw                                |
| **当前成熟度**      | 界面更友好，但功能深度还在追赶Claude Cowork                 | 功能最全面，但稳定性/安全性需用户自己加固                  |

### 总结一句话选择指南（2026年2月视角）

- 你想要**类似Claude Cowork的桌面体验**、主要处理**本地文件和办公自动化**、希望**界面友好**、**不想折腾部署** → 选 **different-ai/openwork**（目前性价比最高、最接近官方体验的开源替代）
- 你想要**真正的24小时待命助理**、通过**手机微信/Telegram随时发指令**、需要**主动提醒/跨应用操作**（邮件+日历+智能家居等）、能接受自己维护服务器/安全配置 → 选 **OpenClaw**

两者本质上解决的都是“让大模型变成能干活的Agent”，但一个更像**桌面生产力工具**，另一个更像**永在线的私人管家**。

如果你主要在Mac上办公且追求简单，**openwork** 目前更推荐；如果你已经习惯用聊天软件指挥一切，且愿意花时间调教，**OpenClaw** 的天花板更高（但也要承担更高的安全责任）。

---

**different-ai/openwork** 本身的核心是桌面应用 + OpenCode 引擎，**原生不支持** OpenClaw 那种内置的“心跳（heartbeat，每30分钟自动醒来检查）”或真正持久的后台自主循环执行（无用户交互也能24/7运行并主动推送）。

但是，通过官方配套插件 **opencode-scheduler**（different-ai 团队出的），可以**比较轻松地实现类似定时/周期任务**的能力，难度不算大，尤其对 Mac 用户。

### 目前实现路径对比（2026年2月最新情况）

| 维度                     | OpenClaw 原生支持方式                          | OpenWork + opencode-scheduler 实现方式                          | 难度对比（对普通用户） |
|--------------------------|------------------------------------------------|------------------------------------------------------------------|--------------------------|
| **真正后台自主执行**     | 有（gateway + scheduler 进程常驻）             | 依赖系统原生调度器（Mac launchd / Linux systemd / Windows Task Scheduler） | 中等（需安装插件 + 配置） |
| **心跳机制（每X分钟醒来）** | 原生内置，支持 HEARTBEAT.md 自动检查           | **不支持**原生心跳；最接近的是短周期 cron（如每5-30分钟）     | 高（需自己 hack）       |
| **定时任务（每天8点、每周一等）** | 原生 cron 表达式 + 主动推送（Telegram/微信等） | 通过 opencode-scheduler 插件，用自然语言描述 → 自动生成并安装系统定时任务 | 低～中等                |
| **无用户交互也能运行**   | 是（服务器/VPS/常开电脑）                      | 是（系统调度器接管，即使 OpenWork 关闭也能跑）                  | 相当                    |
| **主动通知用户（IM推送）** | 原生强（多渠道 gateway）                       | **弱**；需额外写 skill 或用第三方工具（如 ntfy、邮件、IFTTT）推送结果 | 中～高                  |
| **实现一个“每天早报”**   | 几行配置 + HEARTBEAT.md                        | 安装 scheduler 插件 → 在 OpenWork 里说“每天早上9点给我发今日AI新闻早报” → 自动搞定 | 差不多                  |
| **实现“每30分钟检查邮箱并总结”** | 原生支持                                       | 可以用短周期 cron，但系统调度器最小粒度一般1分钟，频繁唤醒有开销；心跳感不如 OpenClaw 丝滑 | 中等偏高                |
| **整体上手/维护成本**    | 中高（部署 gateway + 安全加固）                | 低～中（Mac 用户最简单，几分钟装插件；Linux 需懂 systemd/cron） | OpenWork 更简单         |

### 实际难度评估（针对不同人群）

- **Mac 用户、只想要每天/每周定时跑一次任务**（如早报、文件整理、股市总结）  
  → **难度很低**。装 opencode-scheduler 插件后，用自然语言描述一次，基本就行了。比 OpenClaw 配 cron + gateway 还简单。

- **想要接近 OpenClaw 的“每15-30分钟心跳 + 主动找你”体验**  
  → **难度中等偏高**。  
  - 可以用 scheduler 设很短的周期（如 */15 * * * *），但系统调度器唤醒开销大，且没有 OpenClaw 那种优雅的“只在需要时总结推送”。  
  - 更好的方式：自己写一个 MCP（Multi-Command Plan）循环 + 外部 cron 每隔一段时间 ping OpenWork 的本地 API 触发执行，但这已经接近“自己开发”了。

- **想要真正24/7、跨设备、手机随时收到推送的 Jarvis 式体验**  
  → **用 OpenWork 比较吃力**，推荐直接用 OpenClaw 或在其基础上魔改。OpenWork 的哲学更偏向“桌面生产力工具 + 安全本地执行”，不是为“永在线私人管家”设计的。

### 总结一句话

如果你只是想让 OpenWork 偶尔定时自动干点事（每天/每周级别），用 **opencode-scheduler** 插件实现起来**非常容易**，难度远低于自己从零搭 OpenClaw 的主动机制。

但如果你追求 OpenClaw 那种“每半小时自己醒来、检查世界、主动找你聊天”的强自主性，OpenWork 当前的方案**有差距**，要么接受妥协（用短周期 cron + 外部通知），要么自己做二次开发（难度中上），要么直接切换/结合 OpenClaw。

一句话：**定时任务容易，心跳+强主动难**。大多数办公自动化场景，OpenWork + scheduler 已经够用了。

---

下面把你之前问的 **OpenClaw-CN、myclaw、Mozi、CoPaw、LobsterAI** 做一份**详细功能对比表**，按**核心定位、模型支持、IM/消息渠道、本地控制、技能/扩展、部署、安全、适用人群** 8 大维度展开，方便你直接选型。

---

## 一、核心定位与背景
| 项目 | 定位 | 背景/维护方 | 代码量级 |
|---|---|---|---|
| **OpenClaw-CN** | OpenClaw 官方中国本地化分支，同步上游 | 中国社区维护，官方认可 | 约 43 万行 TS |
| **myclaw** | 轻量 OpenClaw 核心 Gateway 平替 | 星纬智联技术（InfoQ 开源） | 约 2000 行 Go |
| **Mozi（墨子）** | 极简国产 OpenClaw 平替 | 社区开源 | 约 OpenClaw 3% 代码 |
| **CoPaw** | 阿里 AgentScope 旗下企业级 Agent 框架 | 阿里自研 | 企业级架构 |
| **LobsterAI（有道龙虾）** | 网易官方“中国版 OpenClaw”，中文办公自动化 | 网易有道（2026-02-19 开源） | 自研架构 |

---

## 二、模型支持（大模型接入能力）
| 项目 | 原生支持国产模型 | 支持国际模型 | 本地模型（Ollama） | 切换方式 |
|---|---|---|---|---|
| **OpenClaw-CN** | ✅ DeepSeek、Qwen、通义千问、混元 | ✅ GPT、Claude、Gemini | ✅ | 配置文件/控制台 |
| **myclaw** | ✅ 可接入（通过 Pi Agent） | ✅ GPT、Claude、Gemini | ✅ | 配置文件 |
| **Mozi** | ✅ Qwen、DeepSeek 等 | ✅ 有限支持 | ✅ | 配置文件 |
| **CoPaw** | ✅ 通义千问、Qwen、混元、豆包 | ✅ GPT、Claude | ✅ | 控制台/API |
| **LobsterAI** | ✅ 有道自研、Qwen、DeepSeek、混元 | ✅ 有限支持 | ✅ | 图形界面一键切换 |

---

## 三、IM/消息渠道（远程控制入口）
| 项目 | 国内 IM 原生支持 | 国际 IM 支持 | 手机端控制 | 备注 |
|---|---|---|---|---|
| **OpenClaw-CN** | ✅ 飞书、钉钉、企业微信、QQ | ✅ Telegram、Slack、Discord | ✅ | 需少量配置 |
| **myclaw** | ✅ 飞书 | ✅ Telegram | ✅ | 双通道，极简配置 |
| **Mozi** | ✅ QQ、飞书、钉钉 | ❌ | ✅ | 原生支持，开箱即用 |
| **CoPaw** | ✅ 钉钉、飞书、企业微信 | ✅ Slack | ✅ | 企业级集成 |
| **LobsterAI** | ✅ 飞书、钉钉、企业微信 | ❌ | ✅ | 官方原生，无需插件 |

---

## 四、本地设备控制能力（核心差异）
| 项目 | 文件读写/管理 | 终端命令执行 | 浏览器自动化 | 软件调用 | 屏幕/摄像头 | 子任务/多代理 |
|---|---|---|---|---|---|---|
| **OpenClaw-CN** | ✅ 完整 | ✅ 完整 | ✅ 完整 | ✅ 完整 | ✅ | ✅ 完整 |
| **myclaw** | ✅ 基础 | ✅ 基础 | ❌ | ❌ | ❌ | ❌ |
| **Mozi** | ✅ 基础 | ✅ 基础 | ✅ 基础 | ✅ 基础 | ❌ | ❌ |
| **CoPaw** | ✅ 完整 | ✅ 完整 | ✅ 完整 | ✅ 完整 | ✅ | ✅ 完整 |
| **LobsterAI** | ✅ 完整 | ✅ 完整 | ✅ 完整 | ✅ 完整 | ✅ | ✅ 基础 |

---

## 五、技能/扩展与办公能力
| 项目 | 技能/插件体系 | 办公内置能力 | 定时任务 | 记忆持久化 | 国内场景技能 |
|---|---|---|---|---|---|
| **OpenClaw-CN** | ✅ 完整 Skills 生态 | ✅ 基础 | ✅ | ✅ | 社区插件 |
| **myclaw** | ❌ 极简，无插件 | ❌ 仅基础 | ✅ | ✅ | 无 |
| **Mozi** | ❌ 极简 | ❌ 仅基础 | ❌ | ✅ | 无 |
| **CoPaw** | ✅ 企业级插件平台 | ✅ 完整（阿里生态） | ✅ | ✅ | 丰富 |
| **LobsterAI** | ✅ 内置 16+ 技能 | ✅ Excel/PPT/海报/邮件/网页自动化 | ✅ | ✅ 跨会话 | 开箱即用 |

---

## 六、部署与运行（技术门槛）
| 项目 | 运行环境 | 部署方式 | 图形界面 | 国内镜像 | 跨平台 |
|---|---|---|---|---|---|
| **OpenClaw-CN** | Node.js + TS | 源码/Docker | ❌ | ✅ Gitee | ✅ Win/macOS/Linux |
| **myclaw** | Go 单二进制 | 直接运行 | ❌ | ✅ | ✅ Win/macOS/Linux |
| **Mozi** | Python/JS | 源码/Docker | ❌ | ✅ | ✅ Win/macOS |
| **CoPaw** | 企业级容器 | 容器/云部署 | ✅ 控制台 | ✅ 阿里云 | ✅ 全平台 |
| **LobsterAI** | 自研 runtime | 安装包/Docker | ✅ 图形界面 | ✅ Gitee | ✅ Win/macOS |

---

## 七、安全与隐私
| 项目 | 数据本地存储 | 沙箱隔离 | 权限控制 | 加密存储 | 企业合规 |
|---|---|---|---|---|---|
| **OpenClaw-CN** | ✅ | ✅ 完整 | ✅ | ✅ | 基础 |
| **myclaw** | ✅ | ❌ | ✅ 基础 | ✅ | ❌ |
| **Mozi** | ✅ | ❌ | ✅ 基础 | ✅ | ❌ |
| **CoPaw** | ✅ | ✅ 企业级 | ✅ 完整 | ✅ | ✅ |
| **LobsterAI** | ✅ | ✅ | ✅ | ✅ | ✅ 网易合规 |

---

## 八、适用人群与场景总结
### 1. OpenClaw-CN
- ✅ 适合：**想最小改动、同步上游、完整能力**的开发者
- ✅ 场景：全功能本地自动化、多模型/多 IM、二次开发
- ❌ 缺点：代码量大、依赖复杂、无图形界面

### 2. myclaw
- ✅ 适合：**追求极简、单二进制、无依赖、快速部署**的开发者
- ✅ 场景：轻量远程控制、飞书/Telegram 双通道、定时任务
- ❌ 缺点：功能裁剪、无浏览器/软件控制、无插件

### 3. Mozi（墨子）
- ✅ 适合：**纯国产、极简、原生支持国内 IM** 的个人用户
- ✅ 场景：基础本地控制、QQ/飞书/钉钉 快速接入
- ❌ 缺点：功能有限、无扩展、无定时任务

### 4. CoPaw
- ✅ 适合：**企业级、阿里生态、深度集成、高安全**需求
- ✅ 场景：企业办公自动化、多代理、云原生部署
- ❌ 缺点：重、部署复杂、个人使用成本高

### 5. LobsterAI（有道龙虾）
- ✅ 适合：**网易官方、中文办公、低门槛、跨平台**个人/小团队
- ✅ 场景：Excel/PPT/海报/邮件/网页自动化、飞书/钉钉 原生控制
- ✅ 优点：**图形界面、开箱即用、国内优化、隐私本地**
- ❌ 缺点：国际模型支持有限、企业级能力不如 CoPaw

---

## 一句话选型建议
- 要**完整能力+同步上游** → **OpenClaw-CN**
- 要**极简+单二进制+无依赖** → **myclaw**
- 要**纯国产+国内 IM 原生** → **Mozi**
- 要**企业级+阿里生态+高安全** → **CoPaw**
- 要**网易官方+中文办公+图形界面+开箱即用** → **LobsterAI**

