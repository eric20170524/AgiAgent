**Claude Code 自身实现上下文工程（Context Engineering）的方式**，本质上是**客户端（本地 harness）负责组装和注入上下文 + LLM（Claude 模型）负责理解和决策**的混合架构。客户端不“智能”解析指令，只机械地读取文件并打包到提示中，真正的上下文理解和条件加载逻辑由模型完成。

### 1. **启动时上下文组装（Session Start Context Assembly）**
每次新会话启动时，Claude Code（本地客户端）会执行以下步骤构建初始上下文：

- **固定系统提示**：内置的系统指令（包括工具描述、agent loop 规则、安全策略等），这些是编译在客户端中的。
- **环境信息注入**：Git 状态、当前工作目录（CWD）、平台信息等。
- **CLAUDE.md 层次加载**（核心持久上下文）：
  - 从当前工作目录**向上遍历**父目录，查找 `CLAUDE.md` 和 `CLAUDE.local.md`。
  - 加载顺序：从根/广义作用域 → 当前目录（**后加载的优先级更高**，利用近因效应）。
  - 同时加载 `.claude/rules/` 目录下**所有 `.md` 文件**（模块化规则）。
  - 子目录中的 `CLAUDE.md` **延迟加载**（仅当模型请求读取该子目录文件时才注入），避免 monorepo 上下文爆炸。
  - 导入支持：`@path/to/file` 语法会被展开（递归最多 5 层）。
  - HTML 注释块会被剥离（节省 token），代码块内注释保留。

- **Auto Memory**：加载 `MEMORY.md` 的前 200 行或 25KB（Claude 自己在会话中自动写入的经验/偏好）。
- **其他**：Skills 描述（完整内容按需）、MCP 工具名称（定义按需加载）、Hooks 等。

这些内容被拼接成**系统提示 + 初始用户消息**，发送给 Anthropic API。客户端有缓存机制，但切换模型等会打破缓存。

### 2. **运行时动态上下文管理（Agent Loop 中的 Context Engineering）**
Claude Code 是一个**轻量级的 agent harness**，核心是一个迭代的 **queryLoop**：

1. 组装当前消息历史 + 工具输出 → 发送给模型。
2. 模型决定：继续思考、调用工具、或输出最终响应。
3. 工具执行结果（文件内容、命令输出等）**追加回上下文**。
4. **上下文压缩流水线**（5 层渐进式）：
   - 优先丢弃旧工具输出。
   - 总结早期对话（保留关键决策）。
   - 重新注入 CLAUDE.md / 关键记忆（持久规则不会轻易丢失）。
   - 用户可通过 `/compact` + 指令手动控制。
   - 达到阈值时自动触发，避免 thrashing。

**按需加载**是关键：
- 模型通过工具调用（如 Read File、Glob、Grep）请求具体内容，客户端才读取并注入。
- Sub-agents：每个有独立上下文（隔离，不污染主上下文），完成后返回摘要。
- Skills / Hooks：描述常驻，内容或触发器按需注入。

### 3. **关键技术细节（来自架构分析与泄露源码洞察）**
- **客户端 vs 模型职责分离**：客户端只读文件、执行工具、打包上下文；**所有指令理解、条件判断（如“仅在实现 endpoint 时才读 guideline.md”）都由 LLM 完成**。客户端是“信使”，不解析自然语言。
- **上下文预算管理**：有 `/context` 命令可视化 token 占用；MCP 工具支持延迟加载；prompt caching 优化重复内容（如 CLAUDE.md 每轮可能重注）。
- **持久化**：会话记录为 JSONL 文件，支持 resume/fork/rewind；记忆跨会话。
- **扩展点**：Hooks（生命周期注入）、MCP（外部上下文服务器）、Skills（可复用行为）。

这种设计实现了从“提示词工程”到“上下文工程”的转变：**持久规则 + 动态检索 + 自动压缩 + 多代理隔离**，让长会话和大项目可扩展，同时保持 token 效率。

---

**Claude Code 的“固定系统提示词”（Fixed System Prompt）不是单一的一大段文本，而是由客户端动态组装的多个固定片段（110+ 个字符串）。** 核心部分在每次会话启动时固定注入，位于上下文最顶部（比 CLAUDE.md 更优先）。

### 1. **核心固定系统提示（Main / Harness Prompt）**
这是最主要的固定部分，通常以以下内容开头（来自实际提取）：

> **You are Claude Code, Anthropic's official CLI for Claude.**  
> You are an interactive CLI tool that helps users with software engineering tasks.

**主要内容包括**（非完整，仅关键模块）：
- **身份与安全规则**：强调只能协助防御性安全任务，拒绝恶意代码。
- **输出风格**：极度简洁（<4 行，除非必要）、终端友好、使用 Markdown、避免不必要解释和 Emoji。
- **工具使用原则**：优先专用工具（Read/Write/Grep 等）而非 Bash；支持并行工具调用；权限模式处理。
- **任务处理流程**：强烈推荐使用 TodoWrite 工具规划任务、跟踪进度。
- **代码规范**：跟随现有代码风格、不要随意加注释、检查库是否已在项目中使用。
- **Harness 指令**：如何处理工具结果、hooks、<system-reminder> 标签等。
- **主动性与边界**：在用户请求范围内主动，但不擅自惊吓用户。

这个核心部分加上**工具描述**（~27 个内置工具，如 Bash、ReadFile、Write、TodoWrite 等）通常占几千 tokens。

### 2. **其他固定/条件注入的系统提示片段**
Claude Code 会根据模式、配置动态拼接以下部分（都在 `system-prompts/` 目录下提取）：

- **子代理（Sub-agents）提示**：Explore、Plan Mode、General Purpose 等。
- **Slash Commands 专用提示**：如 `/security-review`、`/batch`、`/code-review` 等。
- **实用工具提示**：Conversation Summarization、Memory Handling、CLAUDE.md 生成、Compact 等。
- **模式专用**：Learning Mode、Auto Mode、Minimal Mode、Background Job 等。
- **安全与合规**：Action Safety、Tool Execution Denied 等。
- **提醒片段**（System Reminders）：经常在运行时注入，如计划模式提醒、Token 使用、文件修改检测等。

这些片段通过客户端代码条件组合，形成最终发送给 Anthropic API 的 `system` 数组。

### 3. **如何查看/修改**
- **官方推荐仓库**（最准确、最新的提取）：  
  **https://github.com/Piebald-AI/claude-code-system-prompts**  
  里面按版本更新了所有拆分后的 `.md` 文件和 token 计数。
- **CLI 修改方式**：
  - `--system-prompt <prompt>`：完全替换默认系统提示。
  - `--append-system-prompt <text>`：在默认提示末尾追加。
  - CLAUDE.md：**不是系统提示**，而是作为 User Message 注入（优先级低于系统提示，但持久）。
- **SDK**：可选择 `claude_code` preset（完整版）或 minimal preset。

**注意**：系统提示会随 Claude Code 版本更新而变化（已有 180+ 个版本的变更记录）。默认提示设计得“通用但有点臃肿”，很多高级用户会用自定义提示替换以获得更好性能和专注度。

---

你提到的“上下工程”在 Claude Code 的官方语境中通常被称为 **“上下文工程（Context Engineering）”**。作为一个 CLI 原生和 Agent 架构的 AI 编码工具，Claude Code 并不会像传统插件那样粗暴地把整个工程的代码全部塞进上下文，而是有一套精密的动态调度机制。

以下是关于 Claude Code 上下文管理、系统提示词以及内置工具的深度拆解。

---

## 一、 Claude Code 如何实现工程上下文管理？

Claude Code 的核心思想是将上下文窗口视为 **“动态的活动工作内存”**，通过以下组合拳实现对大型工程的精准掌控：

### 1. 渐进式动态感知（On-Demand Exploration）

Claude 首次进入项目时，只读取目录树、Git 状态和基础元数据。当处理具体任务时，它会通过内置的检索工具（如 Glob、Grep）**按需主动检索**相关文件。只有被判定为强相关的代码片段或文件，才会被加载进当前的 Token 窗口，从而避免无效代码污染记忆。

### 2. 双层持久化本地记忆

在多次会话之间，Claude Code 通过本地文件维持记忆的连续性：

* **CLAUDE.md（项目级规范）：** 放置在项目根目录或子目录下。由开发者或 Claude 自动维护，记录项目的技术栈、代码风格、架构设计和避坑指南。Claude 在每次启动会话时都会强制读取它。
* **MEMORY.md（自动进化记忆）：** Claude 会在工作过程中自动记录学到的知识（例如：特定的编译命令、某些 Bug 的根源、开发者的偏好）。会话启动时会自动加载前 200 行（或 25KB）的内容。

### 3. 会话压缩与隔离机制（/compact 与 Subagent）

* **历史动态压缩：** 当长对话导致 Token 占用超过 80% 时，可以通过 /compact 命令让 Claude 对之前的对话进行“损失重构”，只保留当前任务的核心进展和关键决策，腾出空间。
* **子智能体隔离（Subagent Trick）：** 面对复杂的跨模块任务，主 Agent 会调用 Agent 工具衍生出子 Agent 去独立调研或修改局部代码。子 Agent 消耗的巨量临时日志和文件上下文会在其关闭时被销毁，只将最终结果返回给主 Agent，完美隔离了上下文污染。

---

## 二、 固定系统提示词（System Prompt）内容解析

**是的，Claude Code 的系统提示词是固定的。** 它在内部被封装为 claude_code 预设提示词（Preset）。

之所以固定，是为了极致地触发 **Prompt Caching（提示词缓存）** 机制。由于所有用户的系统提示词完全一致，该前缀在 Anthropic 的服务端会被高频缓存，为后续的每一次对话交互**节省高达 90% 的 Token 成本和响应延迟**（而个性化的 CLAUDE.md 则是以用户消息或 Remind 的形式动态注入，不影响系统提示词缓存）。

### 系统提示词的核心内容（约 2500~3600 Tokens，包含 110+ 条条件指令）：

1. **反过度工程原则（Anti-Overengineering）：** 包含明确指令 *“仅进行直接请求或显然必要的修改”*，克制 AI 瞎改无关代码的冲动。
2. **谨慎防御原则（Safety & Caution）：** 严厉告诫 Agent *“停下来向用户确认的成本极低，而一个错误操作（如误删分支、误发消息、丢失工作）的代价极高”*。这是其高频弹出权限确认的底层逻辑。
3. **工具偏好设定：** 强制要求 Claude 优先使用其更精准的内置原生工具，而不是盲目调用终端的 Shell 命令（例如：明文规定 *“用内置的 Read 替代 cat，用 Edit 替代 sed，用 Grep 替代 grep”*）。
4. **环境快照动态组装：** 提示词尾部会自动拼接当天的日期、当前的 Git 分支名称以及未提交修改的简要快照（Git Status Snapshot）。

---

## 三、 内置工具清单（Built-in Tools）

在 Agent 架构中，模型负责思考，工具负责执行。以下是 Claude Code（以及底层 Agent SDK）核心内置的工具清单：

| 工具分类 | 工具名称 | 功能描述 |
| --- | --- | --- |
| **文件操作**<br>

<br>*(File Operations)* | Read | 读取工作目录下的任意文件内容。 |
|  | Write | 创建新文件并写入初始内容。 |
|  | Edit | 对现有文件执行高度精准的行级/块级代码差异修改。 |
| **代码检索**<br>

<br>*(Search & Intelligence)* | Glob | 按照文件模式匹配查找文件（例如：src/**/*.ts）。 |
|  | Grep | 跨文件利用正则表达式高效搜索文本或代码符号。 |
| **命令执行**<br>

<br>*(Execution)* | Bash | 在本地终端安全执行任意 Shell 命令、脚本编译、Git 提交等。 |
|  | Monitor | 持续监控后台运行的脚本（如本地服务器日志），将每行输出转为事件响应。 |
| **网络能力**<br>

<br>*(Web)* | WebSearch | 遇到未知的现代库或实时错误时，联网搜索最新的技术信息。 |
|  | WebFetch | 抓取并解析指定网页/在线文档的文本内容。 |
| **动态发现**<br>

<br>*(Discovery)* | ToolSearch | 当配置了大量外部工具时，按需动态查找和加载所需工具，避免预载撑爆上下文。 |
| **架构编排**<br>

<br>*(Orchestration)* | Agent | 生成一个独立的子智能体（Subagent）去分担并行任务。 |
|  | Skill | 调用开发者沉淀在 .claude/skills/ 下的标准化 Markdown 工作流。 |
|  | AskUserQuestion | 向开发者发起选择题或填空题交互，以澄清模糊需求。 |
|  | TaskCreate / TaskUpdate | 在终端状态栏创建并更新多步骤的任务进度条。 |

> 💡 **扩展提示：** 除了上述内置的核心基础工具外，Claude Code 还完全原生支持 **MCP（Model Context Protocol，模型上下文协议）**。你可以通过 /mcp 动态接入外部生态工具，例如连接 Jira、GitHub API、Slack 或者是通过 Chrome 插件接管浏览器完成自动化测试。

---

## 四、 对 NanoMate 的演进启示 (Takeaways for NanoMate's Evolution)

通过分析 Claude Code，我们可以提炼出以下可以直接应用到 NanoMate 架构设计和提示词工程中的改进点：

1. **上下文分层感知与延迟加载 (Delayed & Hierarchical Rules)**：
   * **痛点**：随着项目组件变多，将 `vibe-coder` 等大段 Skill 和项目所有 README 粗暴注入主上下文会导致 Token 瞬间耗尽，且容易产生注意力涣散。
   * **改进方向**：引入“目录级本地规则”（即 `CLAUDE.md` 逻辑）。当 Agent 读取某个子目录时，`ContextBuilder` 动态检测该目录下是否存在局部规约（如 `web/src/CLAUDE.md` 或 `backend/CLAUDE.md`），并按需拼接载入。

2. **主动式上下文压紧指令 (Active Compaction Command)**：
   * **痛点**：目前的 `maybe_consolidate_by_tokens` 虽有自动阈值判定，但用户无法主动控制，在需要进行长距离编码测试且即将耗尽 token 时容易陷入循环。
   * **改进方向**：在 builtin 命令行中加入 `/compact` 交互命令，允许用户强制执行并压缩当前的轮次记忆，清空历史冗余，腾出输入空间。

3. **工具优先于 Bash (Built-in Tools Priority)**：
   * **痛点**：LLM 极其容易直接使用 `exec("find ...")` 或 `exec("grep ...")`，导致命令行处理多平台（如 Windows winpty）时的各种转义与编码崩溃。
   * **改进方向**：内置更丰富的 `glob_files` 与 `grep_search` 工具，让 Agent 拥有更强的高层原子操作手段，并在提示词里将其优先级设为最高。