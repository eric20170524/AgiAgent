# AI 辅助氛围编程 (Atmosphere Programming) 项目启动指南

这份指南将告诉你，如何利用现有的 6 个核心规范模板（`0_TASKLIST.md` 到 `5_AGENT_RULES.md`），从零开始启动并完美驾驭一个新的 AI 辅助开发项目。

在这套范式中，**文档不仅仅是给人看的，它们是 AI Agent 的“系统级提示词 (System Prompts)”、“长期记忆 (Long-term Memory)”和“行为红线 (Guardrails)”。**

---

## 第一步：初始化项目的“大脑” (Initialize the Brain)

在你创建了新的项目文件夹（如 `my-new-app/`）后，第一件事**不是**让 AI 开始写代码，而是配置它的“大脑”。

1. 在项目根目录创建一个 `docs/` 文件夹。
2. 将现有的 6 个模板文件复制到 `docs/` 目录下。
   - `0_TASKLIST.md`
   - `1_PRD.md`
   - `2_ARCHITECTURE.md`
   - `3_UI_RULES.md`
   - `4_BACKEND_DB.md`
   - `5_AGENT_RULES.md`

---

## 第二步：人类定调与填空 (Human's Job: Define the Boundaries)

在唤醒 AI 之前，人类开发者（你）需要花 10 分钟时间，填齐模板中的关键留白。这决定了项目会不会失控跑偏。

### 1. 撰写 `1_PRD.md` (防蔓延紧箍咒)
- **填补愿景**：一句话说明这个 App 是干什么的。
- **划定红线 (🚫 Out of Scope)**：这是最重要的！明确告诉 AI **“不要做什么”**（比如：不要做登录面板、不要接支付、不要搞复杂的后台）。这能防止 AI 过度设计。

### 2. 梳理 `2_ARCHITECTURE.md` & `3_UI_RULES.md`
- **确认技术栈**：指明你是用 React+Vite 还是 Next.js？后端是 FastAPI 还是 Node？
- **确认验证命令**：在 `4. 🛠️ 自测与验证命令` 中，写下你这个项目专用的跑测命令（如 `npm run dev`, `pytest`）。这会让 AI 知道写完代码该怎么去自测。
- **UI 基调**：如果你不想用默认的 Tailwind + Lucide，在这里改成你想要的组件库（如 shadcn/ui, Ant Design）。

### 3. 规划 `0_TASKLIST.md` (设定第一步)
- **设定 Sprint Goal**：写下本次对话的目标（例如：“搭建前端骨架并跑通 Hello World”）。
- **分配任务池 (Task Backlog)**：写下 Phase 1 的具体任务勾选项 `[ ]`。不用写得太细，AI 知道怎么拆解，但你要给出明确的阶段性终点。

---

## 第三步：唤醒 AI 开始工作 (The AI Kick-off)

当上述文档准备就绪后，打开你的 AI 编程助手（如 Gemini CLI, Cursor, Cline 等），抛出你的第一个 Prompt。

**推荐的起手式 Prompt：**
> "这是一个新项目。请首先仔细阅读 `docs/` 目录下的所有文件，理解这个项目的 PRD、架构红线和 UI 规范。理解完毕后，请直接前往 `docs/0_TASKLIST.md`，找到第一个未完成的任务开始执行。记住，你必须严格遵守文档中的工作流和自测闭环要求。"

---

## 第四步：驾驭与监督 (Steering & Validation)

在 AI 开始狂奔写代码时，你需要监督它的行为是否符合我们在模板中设定的规矩：

1. **监督状态更新**：AI 写完一个功能后，有没有乖乖去 `0_TASKLIST.md` 里把 `[ ]` 改成 `[x]`？有没有写下它用了什么库的**技术备注**？如果没有，严厉要求它去补上。
2. **拒绝“假成功”**：当 AI 告诉你任务完成了，但你发现代码根本跑不起来时，提醒它阅读 `5_AGENT_RULES.md` 中的 **“自测闭环 (Validation)”** 规则。强制它自己去看 Console 报错并自我修复。
3. **阻塞即停 (Blocked)**：如果 AI 遇到环境配置不通或依赖冲突，它应该在任务列表打上 `[Blocked]` 并停下来问你，而不是盲目重试导致项目瘫痪。

---

## 第五步：触发自我进化循环 (The Learning Loop)

随着项目的深入，你和 AI 一定会踩到一些特定框架或环境的坑（比如 React 19 的某个新特性报错，或者后端数据库连接池的特殊配置）。

**这是氛围编程最精华的一步：**  
当你和 AI 共同 Debug 解决了一个难题后，**不要就这么算了**。

对 AI 说：
> "把我们刚才解决这个 Bug 的经验，固化到 `docs/` 目录的对应文档中，遵循以下规范："

**沉淀规范（必须遵守）：**

1. **选择正确的文档类型**：
   - `pitfall_xxxx.md`：避坑类——记录报错场景、核心堆栈、根因分析与解决方案。
   - `best_practice_xxxx.md`：实践类——记录通用实现规范、配置基线。
   - `case_xxxx.md`：案例类——记录复杂业务攻坚与演进链路。

2. **每篇文档顶部必须嵌入 YAML Front Matter**：
   ```yaml
   ---
   type: pitfall | best_practice | case
   tech: [相关技术栈]
   project: [所属项目]
   status: active | archived | resolved
   ---
   ```

3. **使用 `[[双链]]` 引用**：在文档内部通过 `[[文件名]]` 形式引用相关文档，形成知识网络。

通过这种方式，这 6 个文档会随着项目一起生长，AI 的"长期记忆"会越来越贴合你的个人习惯和这个项目的专属物理法则。同时，所有沉淀文档也将被纳入 `[[开发者 AI-Ready 知识库]]` 的 RAG 索引，让知识真正跨项目复用。
