# NanoMate System Prompt & Skills-to-Tools Integration Analysis

We have analyzed all the documentation under [NanoMate/docs](file:///Users/lm/pyProj/AgiAgent/NanoMate/docs/) and [docs/Agent OS演进之路/claude code.md](file:///Users/lm/pyProj/AgiAgent/docs/Agent%20OS%E6%BC%94%E8%BF%9B%E4%B9%8B%E8%B7%AF/claude%20code.md). Below is the comprehensive analysis and architectural proposal.

---

## 1. 吸收借鉴 Claude Code 内置系统指令

Claude Code 的系统提示词设计具有极强的**工程约束性**、**防灾防错性**和对 **Prompt Caching** 的高亲和度。结合 NanoMate 原生的 [ContextBuilder](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/agent/context.py) 与 [5_AGENT_RULES.md](file:///Users/lm/pyProj/AgiAgent/NanoMate/docs/5_AGENT_RULES.md), 我们推荐吸收以下几个核心指令模块：

### 1.1 精准的“防过度工程 (Anti-Overengineering)”与“防蔓延”规则
*   **Claude 做法**：提示词明文约定 *"Only make changes that are directly requested or obviously necessary. Avoid unrelated styling, reformatting, or restructuring."*
*   **借鉴价值**：AI 在长对话中极易顺手格式化代码或修改不相干逻辑。
*   **已实现落地**：在 [ContextBuilder._get_identity](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/agent/context.py#L56) 的 `nanobot Guidelines` 部分加入：
    ```text
    - Anti-Overengineering: Only make changes that are directly requested or obviously necessary. Avoid unrelated styling, formatting, or restructuring unless specifically asked.
    ```

### 1.2 高频触发的“防御性确认 (Caution-First)”规则
*   **Claude 做法**：强调 *"The cost of stopping to ask the user is extremely low, while the cost of a destructive action (deleting branches, losing code, writing wrong configs) is high."*
*   **借鉴价值**：配合 NanoMate 的 HITL 安全拦截，让 Agent 产生“向人类提问是高效且被鼓励的”心智认知，而非遇到歧义时盲目猜测或强行执行。
*   **已实现落地**：在 `nanobot Guidelines` 中补充：
    ```text
    - Caution-First: Stopping to clarify ambiguity or ask for confirmation has very low cost, whereas a destructive or incorrect file modification has high cost. When in doubt or when high-risk operations are involved, ask for confirmation.
    ```

### 1.3 工具偏好顺序约束 (Tool Preference Priority)
*   **Claude 做法**：强力引导 LLM 优先调用专属的、高语义细粒度工具，而不是一上来就调 Bash Shell 命令。例如：*“使用内置 of Read 替代 cat，使用 Edit/Write 替代 sed/echo 管道写入，仅在运行测试/构建时使用 Bash”*。
*   **借鉴价值**：直接运行 Shell 命令容易由于环境差异（如 Windows vs macOS 换行符、编码）造成执行阻碍，或者由于敏感字符被劫持。
*   **已实现落地**：在 `nanobot Guidelines` 中明确工具使用的优先级：
    ```text
    - Tool Preference: Always prefer calling dedicated tools (e.g., 'read_file', 'write_file', 'edit_file', 'list_dir') over generic shell commands (like 'cat', 'sed', 'grep', or 'echo' redirection). Use 'exec' only for compilation, building, running tests, or Git operations.
    ```

### 1.4 Prompt Caching 优化与 Git 快照注入
*   **Claude 做法**：系统提示词完全静态，而把高变动的变量（如 Git Status, Date, CWD 等）放置在最底部的 `user` 消息前，最大化利用 KV Cache。
*   **借鉴价值**：NanoMate 在 [ContextBuilder.build_messages](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/agent/context.py#L125) 中已经实现了将 `current_time`、`channel` 等高变动元数据放置在 user message 首部的结构，但在 [ContextBuilder._get_identity](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/agent/context.py#L56) 中依然包含 `workspace_path` 等信息（这对于单用户是稳定的，所以影响不大）。
*   **增进建议**：我们可以扩展 [ContextBuilder._build_runtime_context](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/agent/context.py#L103)，在 user 消息中动态附带轻量级的 Git 快照：
    ```python
    # 动态执行 git status --short 并注入 runtime_context，让 Agent 实时感知文件变更状态，而无需反复调用 shell 工具查看
    ```

---

## 2. 技能 (Skills) vs 内置工具 (Built-in Tools) 智能演进

NanoMate 当前将 `vibe-coder`、`maci`、`playwright-ui-automation`、`new-app-builder`、`web-app-development` 定义为 **Markdown 技能 (Skills)**。

我们应当根据它们的属性，采取**“软规约指导 (Skills)”**与**“硬动作执行 (Tools)”**相结合的混合（Hybrid）设计。

### 2.1 区分哪些适合保留为 Skill，哪些应当升级为 Built-in Tool

| 技能名称 | 技能属性 | 适合定义为 Tool 吗？ | 智能改造设计方案 |
| :--- | :--- | :--- | :--- |
| [vibe-coder](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/skills/vibe-coder/SKILL.md) | **心智/规则规约**<br>(SOP 规则、红线防御) | ❌ **不适合直接作为工具**<br>(它是元指令，控制如何规划与遵循文档契约) | **保持为 Skill**。<br>但可以新增辅助工具：<br>1. `update_tasklist`：结构化更新 `0_TASKLIST.md`，防止 LLM 手工修改时格式错乱。<br>2. `vibe_check_project`：检查项目 docs 结构与 git 状态是否合规。 |
| [maci](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/skills/maci/SKILL.md) | **工程规范与方法论**<br>(目标理解模型、自检、Git 纪律) | ❌ **不适合直接作为工具**<br>(它是工程哲学，指导 LLM 如何拆分 Block 和人工自审) | **保持为 Skill (always: true)**。<br>但可以新增辅助工具：<br>1. `self_review_diff`：自动进行 `git diff --check` 并利用快速 LLM 或正则执行排除敏感 key、残缺代码的硬性过滤。 |
| [playwright-ui-automation](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/skills/playwright-ui-automation/SKILL.md) | **重执行操作**<br>(E2E 测试编写与环境验证) | 🟢 **极其适合升级为 Built-in Tool** | **已新增 `run_playwright_test` 工具**：<br>LLM 直接传入测试代码或脚本路径。由 Python 后端处理 PTY 渲染、lsof 端口占用检测、自动附加 console.log 侦听、并拦截 locale 脆弱选择器。 |
| [new-app-builder](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/skills/new-app-builder/SKILL.md) | **高复杂度系统搭建**<br>(全栈选型、脚手架构建、非交互处理) | 🟢 **极其适合升级为 Built-in Tool** | **已新增 `bootstrap_web_app` 工具**：<br>规范化封装 `npx -y create-vite-app` / `create-next-app`。工具在底层自动带 `--help` 探测、使用非交互参数运行，防止 CLI 在后台死锁挂起，并自动注入 premium 级别的 CSS 预设与 TS 配置。 |
| [web-app-development](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/skills/web-app-development/SKILL.md) | **编译、验证与重构循环**<br>(TypeScript 验证、自检自愈) | 🟢 **极其适合升级为 Built-in Tool** | **已新增 `verify_web_project` 工具**：<br>同步/异步运行当前项目下的 tsc 检查、lint 校验和 npm build 构建。将原始 stdout/stderr 错误直接提取为标准 "Pain Feedback" 给 Agent，实现高效的 O-T-A-R 自愈循环。 |

### 2.2 核心内置工具链对比与缺失分析 (Missing Critical Tools)

对比 Claude Code 与 NanoMate 的内置工具清单后发现，NanoMate 在代码探索方面有非常明显的必备工具缺失：

| 核心功能 | Claude Code 工具 | NanoMate 现状 | 影响分析与已实现改造方向 |
| :--- | :--- | :--- | :--- |
| **按模式检索文件** | `Glob` | **缺失** | ⚠️ 极其低效。Agent 目前为寻找某个后缀的文件，必须拉起 `find` 命令或全量读取目录树，浪费大量上下文 Token。<br>✅ **已新增 `glob_files` 内置工具进行补齐**。 |
| **跨文件内容检索** | `Grep` | **缺失** | ⚠️ 极其致命。Agent 寻找某个类、方法或错误定义时，必须用 `exec` 运行系统 `grep`。在 Windows 和 POSIX 存在语法差异，易导致终端挂起。<br>✅ **已新增 `grep_search` 内置工具进行补齐**。 |

---

## 3. 具体智能化工具设计提案与落地状态 (Implemented Tools & Schemas)

以下为我们已经实现并注册到 NanoMate 系统中的全部高阶内置工具的 Schema 及其执行逻辑：

### Tool 1: `bootstrap_web_app` (全新应用脚手架构建器)
*   **用途**：替代 Agent 手动运行 `npx`、创建目录、反复配置 Tailwind 和 TS 的繁琐流程。
*   **Schema (OpenAI Format)**:
    ```json
    {
      "name": "bootstrap_web_app",
      "description": "Bootstraps a new React/Next.js/Vite project with proper folder structures, tailwind styles, and TS configs, avoiding terminal prompt locks.",
      "parameters": {
        "type": "object",
        "properties": {
          "project_name": { "type": "string", "description": "Target folder name of the project" },
          "path": { "type": "string", "description": "Absolute parent directory path" },
          "framework": { "type": "string", "enum": ["vite-react", "nextjs"], "description": "The frontend/full-stack framework template to bootstrap" }
        },
        "required": ["project_name", "path", "framework"]
      }
    }
    ```

### Tool 2: `run_playwright_test` (自动化 UI 验证执行器)
*   **用途**：解决 Webview 异步事件（如 CJK 输入、 aggressive caching）带来的自测与验证不确定性。
*   **Schema**:
    ```json
    {
      "name": "run_playwright_test",
      "description": "Executes UI E2E test scripts safely. Automatically scans local ports, runs the tests in a clean environment, and captures detailed console messages.",
      "parameters": {
        "type": "object",
        "properties": {
          "script_path": { "type": "string", "description": "The path to the playwright script" },
          "target_url": { "type": "string", "description": "The dev server URL (e.g., http://localhost:5173)" },
          "headless": { "type": "boolean", "default": true }
        },
        "required": ["script_path"]
      }
    }
    ```

### Tool 3: `verify_web_project` (工程状态一键诊断器)
*   **用途**：将 MACI 协议中的 "Verification Hub"（类型检查、编译、语法）由软性要求固化为强约束工具。
*   **Schema**:
    ```json
    {
      "name": "verify_web_project",
      "description": "Runs comprehensive compilation and linting checks on the web workspace (e.g. tsc --noEmit, npm run build, lint). Returns formatted error feedback.",
      "parameters": {
        "type": "object",
        "properties": {
          "cwd": { "type": "string", "description": "The absolute path of the web application root" },
          "run_build": { "type": "boolean", "default": true, "description": "Whether to perform npm run build" }
        },
        "required": ["cwd"]
      }
    }
    ```

### Tool 4: `glob_files` (模式文件搜索器)
*   **用途**：按模式查找文件路径，极速收窄上下文查找范围。
*   **Schema**:
    ```json
    {
      "name": "glob_files",
      "description": "Finds files matching a glob pattern (e.g. '**/*.tsx') recursively under a directory. Excludes build/git/node_modules directories.",
      "parameters": {
        "type": "object",
        "properties": {
          "pattern": { "type": "string", "description": "The glob pattern to search for (e.g. 'src/**/*.ts')" },
          "path": { "type": "string", "description": "The absolute root directory path to start glob search (defaults to workspace)" }
        },
        "required": ["pattern"]
      }
    }
    ```

### Tool 5: `grep_search` (跨文件内容正则表达式搜索器)
*   **用途**：跨文本安全搜索代码段或符号，替代不安全的 Bash `grep` / `rg` 命令行。
*   **Schema**:
    ```json
    {
      "name": "grep_search",
      "description": "Searches for a text pattern or regular expression recursively across files under a directory. Fast and noise-filtered.",
      "parameters": {
        "type": "object",
        "properties": {
          "query": { "type": "string", "description": "The text string or regular expression to search for" },
          "path": { "type": "string", "description": "The absolute directory path to search (defaults to workspace)" },
          "is_regex": { "type": "boolean", "default": true, "description": "Whether to treat the query as a regular expression" },
          "case_sensitive": { "type": "boolean", "default": false }
        },
        "required": ["query"]
      }
    }
    ```

---

## 4. 后续演进探索与完善方向

经过审阅，为了让 NanoMate 在面对大规模工程（Monorepo 或多组件复杂项目）时，具有更强的上下文控制能力，我们提出了以下两个极具价值的**补充演进方向**：

### 4.1 引入 `/compact` 主动上下文压缩命令
*   **现状**：目前系统的 `MemoryConsolidator` 是基于 Token 窗口比例自动触发的，并且在做梦（Dream）空闲期自动压缩。然而，用户无法干预此过程。
*   **建议方案**：在 [nanobot_core/nanobot/command/builtin.py](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/command/builtin.py) 中增加 `/compact` 命令。当用户感到当前对话历史过长、大模型响应开始迟钝或容易犯错时，输入该命令可以**主动触发内存提炼与压缩**，将当前的多轮历史合并归档到 `HISTORY.md` 和 `vectors.json` 中，并清空当前会话的冗余消息，腾出大量 Token 空间。

### 4.2 实现“目录级局部规约加载 (CLAUDE.md 启发)”
*   **现状**：目前 `ContextBuilder` 启动时只加载全局级的 `SOUL.md`、`USER.md` 和 `TOOLS.md`。如果我们在项目多个子模块中定义了详细的前后端、数据库开发规约，它们全部作为全局 Prompt 加载会导致上下文迅速膨胀。
*   **建议方案**：升级 [ContextBuilder](file:///Users/lm/pyProj/AgiAgent/NanoMate/nanobot_core/nanobot/agent/context.py) 的上下文组装机制。支持在工作区目录下动态遍历：如果当前操作的文件在某个子目录（如 `web/` 或 `backend/`）下，会自动识别并在当前的 System Prompt / User Reminder 中动态载入该子目录下的局部开发规约（如 `web/CLAUDE.md` 或 `backend/CLAUDE.md`）。这体现了 Claude Code 的“分层近因加载哲学”，在保障高精度的同时实现了极致的 Token 节省。


---

Listed directory AgiAgent
Listed directory docs
Listed directory SystemInstructions
Viewed SystemInstructions1.txt:1-53

这三个关键环节（**Implementation Plan**、**Test/Verification**、**Walkthrough**）体现了**现代软件工程（SDLC）与智能体工作流（Agentic Workflow）深度结合**的核心思想。

它们共同构建了一个**“高标准、守纪律、可预测且完全透明”**的协同开发生命周期，其背后的核心思想可以拆解为以下三点：

---

### 1. 对应「1. Implementation Plan（实现方案）」：**设计先行与共识对齐 (Design First & Alignment)**
* **核心思想**：**在写下第一行代码前，必须先明确“做什么”和“怎么做”，并与人（用户）达成共识。**
* **工程价值**：
  * **降低返工风险**：避免盲目编码导致的方向性偏差，确保智能体（Agent）理解的需求与用户的真实意图完全一致。
  * **边界与影响分析**：迫使 Agent 在设计阶段梳理依赖关系、潜在的破坏性变更及受影响的模块。
  * **安全审计（Safety Gate）**：给用户提供一个“确认按键”，防止 Agent 擅自执行高风险或非预期的代码修改。

### 2. 对应「2. Test/Verification（测试与验证）」：**测试驱动与数据说话 (Test-Driven & Empirical Verification)**
* **核心思想**：**没有经过验证的代码是不安全的。代码的正确性必须由可重复运行的测试（如测试脚本、API 探测）来客观证明，而非主观臆断。**
* **工程价值**：
  * **质量闭环**：通过编写类似 `Test Artifact Lookup` 的独立验证脚本，确保问题被真正解决，且符合边界条件。
  * **防退化（Regression Prevention）**：沉淀测试资产，防止未来引入新功能时破坏现有逻辑。
  * **建立信任**：用真实的运行结果和日志（例如截图中的“成功读取并展示 66 个相关资产”）作为交付凭证，增强协同开发的信任感。

### 3. 对应「3. Walkthrough（变更总结）」：**透明交付与可追溯性 (Transparency & Traceability)**
* **核心思想**：**交付不仅是合并代码，更是清晰的信息同步。必须让团队（或未来的自己）能以最小的心智负担理解这次变更的影响。**
* **工程价值**：
  * **降低 Code Review 成本**：将复杂的 Git Diff 提炼为清晰易读的修改原理（如修改了哪个 registry 类的查询逻辑）、验证结果和效果展示。
  * **文档化沉淀**：自动生成清晰的变更历史，方便后续维护者进行问题追溯和上下文还原。

---

### 💡 总结
这三个环节组合起来，就是软件工程里经典的 **PDCA（计划 Plan -> 执行 Do -> 检查 Check -> 处理 Act）** 循环在 AI 编程时代的具象化体现。

它改变了以往“人给一句提示词，AI 乱写一通代码”的黑盒模式，让 Agent 像一个受过专业训练的**高级研发工程师**一样规范作业。