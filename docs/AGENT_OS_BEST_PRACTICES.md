
# Agent OS 架构最佳实践 (Best Practices)

> **案例代号**: DreamWeaver AI  
> **架构类型**: Agentic OS (智能体操作系统)  
> **核心理念**: 从 "Chatbot (一问一答)" 进化为 "OS (感知-决策-执行)"。

---

## 1. 架构哲学 (Core Philosophy)

传统的 AI 应用通常是线性的：`用户输入 -> Prompt -> LLM -> 文本输出`。
而 **Agent OS** 引入了**循环（Loop）**和**工具（Tools）**，使 AI 能够像操作系统内核一样管理资源、调度任务并维护状态。

### 模型即内核 (Model as Kernel)
*   **Prompt Registry (`services/ai/promptRegistry.ts`)**: 系统的“注册表”。所有的 System Prompt 被集中管理，支持动态变量注入。
*   **Admin Console**: 允许在运行时动态修改“内核参数”（Prompt），无需重新编译代码，实现热更新 AI 行为。

## 2. 核心架构分层 (Layered Architecture)

一个健壮的 Agent 应用应包含以下四层：

### 2.1 感知层 (Perception Layer)
**职责**: 将非结构化的用户输入（自然语言）转化为结构化的上下文。
*   **实现**: `services/ai/contextService.ts`
*   **最佳实践**: **分层记忆 (Layered Memory)**
    *   **L1 (即时)**: 完整保留最近 3 章正文（用于模仿文风）。
    *   **L2 (短期)**: 压缩最近 10 章为梗概（用于保持剧情连贯）。
    *   **L3 (长期)**: 仅保留关键事件摘要（用于长线伏笔）。
    *   **L4 (宏观)**: 卷级历史记录（用于把握整体节奏）。
    *   *价值*: 在有限的 Token 窗口内，模拟无限的记忆深度。

#### 📝 代码示例 (Context Builder)
```typescript
// services/ai/contextService.ts
export const buildLayeredContext = (novel: Novel, activeVolId: string, activeChapId: string) => {
    // 1. L1: 风格模仿与即时连贯 (Full Text)
    const recentFullChapters = allChapters.slice(currentIndex - 3, currentIndex)
      .map(c => `[${c.title}]: ${c.content}`); 

    // 2. L2: 剧情逻辑链 (Condensed)
    const recentCondensedChapters = allChapters.slice(currentIndex - 10, currentIndex - 3)
      .map(c => `[${c.title} 梗概]: ${c.condensedContent || c.summary}`);

    return {
      recentFullText: recentFullChapters.join('\n\n'),
      recentCondensed: recentCondensedChapters.join('\n'),
      // ... L3, L4
    };
};
```

### 2.2 决策层 (Decision Layer)
**职责**: 理解意图，选择工具，生成参数。
*   **实现**: `services/ai/agentService.ts` & `agent/schema.ts`
*   **最佳实践**:
    1.  **Zod 协议驱动**: 使用 `zod` 定义严格的 Action Schema（如 `DRAFT_CONTENT`, `DELETE_CHAPTER`, `MOVE_CHAPTER`）。
    2.  **Discriminated Unions**: 利用 TypeScript 的可辨识联合类型，让 LLM 明确知道有哪些操作可用。
    3.  **思维链 (CoT)**: 强制 Agent 在执行 Action 前输出 `thought` 字段，显式暴露推理过程，提高准确率。

#### 📝 代码示例 (Zod Schema)
```typescript
// agent/schema.ts
export const StructureOps = z.discriminatedUnion('op', [
    z.object({
        op: z.literal('DELETE_CHAPTER'),
        chapterId: z.string(),
        reason: z.string().describe('Why this chapter is being deleted (for confirmation).')
    }),
    z.object({
        op: z.literal('MOVE_CHAPTER'),
        chapterId: z.string(),
        targetVolumeId: z.string(),
        positionIndex: z.number()
    })
]);

export const AgentResponseSchema = z.object({
    thought: z.string().describe("Internal reasoning process..."),
    action: z.union([CreativeOps, StructureOps])
});
```

### 2.3 执行层 (Execution Layer)
**职责**: 执行具体的业务逻辑，修改应用状态。
*   **实现**: `agent/scripts/structure.ts`
*   **最佳实践**: **原子化操作脚本**。
    *   将 `deleteChapter`, `moveChapter` 等逻辑封装为纯函数。
    *   Agent 仅输出指令，不直接操作 DOM 或数据库，确保安全边界。

#### 📝 代码示例 (Atomic Script)
```typescript
// agent/scripts/structure.ts
// 纯函数：接收旧状态 -> 返回新状态 (Immutable Data Flow)
export const deleteChapter = (novel: Novel, chapterId: string): Novel => {
    const newNovel = { ...novel, volumes: [...novel.volumes] };
    
    for (let vIdx = 0; vIdx < newNovel.volumes.length; vIdx++) {
        const vol = newNovel.volumes[vIdx];
        if (vol.chapters.some(c => c.id === chapterId)) {
            // 执行删除逻辑
            newNovel.volumes[vIdx].chapters = vol.chapters.filter(c => c.id !== chapterId);
            newNovel.lastModified = Date.now();
            return newNovel;
        }
    }
    return novel;
};
```

### 2.4 容错与自愈 (Resilience & Self-Healing)
**职责**: 处理 LLM 的不确定性和幻觉。
*   **实现**: `agentService.ts` 中的 Retry Loop。
*   **最佳实践**: **JSON 纠错回路**。
    *   当 `JSON.parse` 或 `Zod.parse` 失败时，不直接报错。
    *   将错误信息（Error Message）和错误的 JSON 重新喂给 LLM（使用 `agent_repair` 模板），要求其修复格式。通常 1 次重试即可修复 90% 的格式错误。

#### 📝 代码示例 (Retry Loop)
```typescript
// services/ai/agentService.ts
while (attempts <= MAX_RETRIES) {
    try {
        const result = AgentResponseSchema.safeParse(rawData);
        if (result.success) return result.data;
        
        // 自愈：构造修复 Prompt，包含具体错误信息
        const repairInstructions = formatPrompt(REPAIR_TEMPLATE, {
            errorMessage: result.error.toString(),
            invalidOutput: cleanJson
        });
        
        // 将修复指令追加到本次对话上下文，进行重试
        currentPrompt += `\n\n${repairInstructions}`;
    } catch (e) { 
        // ... 
    }
    attempts++;
}
```

## 3. 状态管理 (State Management)

### 3.1 时光机模式 (Time Travel)
*   **实现**: `hooks/useUndo.ts`
*   **痛点**: AI 的生成具有不可预测性，用户需要极低的试错成本。
*   **方案**: 维护全局状态的历史栈（Past/Present/Future）。无论是大纲的修改还是正文的生成，均可一键撤销。

### 3.2 乐观更新 (Optimistic UI)
*   在 Agent 决定执行耗时操作（如“生成大纲”）之前，先给予用户 UI 反馈（如“Agent 思考中...”或预先展示占位符），提升体感速度。

## 4. 提示词工程模式 (Prompt Engineering Patterns)

### 4.1 负向约束 (Negative Constraints)
*   **场景**: 防止 AI 在写第一章时就把大结局写出来了。
*   **实现**: `constraint_next_chapter`
*   **技巧**: 显式告诉 AI “下一章才发生的事”，并标记为 **[FORBIDDEN]**，强制其在本章仅做铺垫。

#### 📝 Template 示例
```text
(下一章预告 - 这里的剧情是下一章要写的，本章禁止触碰！): 
{{nextSummary}}

**⛔ 严重警告 (NEGATIVE CONSTRAINTS)**:
1. **剧情抢跑禁止**: 上述“下一章预告”的内容是未来事件，绝对**不能**出现在本章正文中。
2. **铺垫要求**: 本章的任务是为上述事件做铺垫。请把剧情推到爆发的前一秒，然后戛然而止。
```

### 4.2 角色扮演协议 (Role Protocol)
*   在 System Prompt 中不仅仅定义“你是谁”，还要定义“你的输出格式”。
*   **Template Injection**: 使用 `{{variable}}` 占位符，在运行时注入动态数据（如当前章节内容、人物列表）。

## 5. UI/UX 设计规范

*   **沉浸式美学**: 采用 "Deep Space" (深空) 或 "Acid Tech" (酸性科技) 风格，营造高智力密度的氛围。
*   **可观测性**:
    *   在聊天框中展示 Agent 的 `thought` (思考过程)。
    *   对高风险操作（如删除）进行二次确认和红色高亮。
*   **响应式布局**:
    *   桌面端：三栏布局（目录-编辑器-上下文）。
    *   移动端：抽屉式侧边栏，核心聚焦于写作区。

## 6. 代码组织结构 (Directory Structure)

```text
/
├── agent/               # [大脑] Agent 协议定义与原子脚本
│   ├── schema.ts        # Zod Definitions
│   └── scripts/         # Atomic Operations
├── services/            # [神经网络] 业务逻辑与 AI 调用
│   ├── ai/
│   │   ├── agentService.ts   # 决策循环 (Decision Loop)
│   │   ├── contextService.ts # 记忆构建 (Memory)
│   │   └── promptRegistry.ts # 提示词仓库 (Kernel)
├── components/          # [躯干] UI 组件
│   ├── ContextSidebar.tsx    # Agent 交互入口
│   └── AdminPanel.tsx        # 内核控制台
└── hooks/               # [神经反射] React Hooks (Undo/Redo)
```

---

**总结**: 
DreamWeaver 的核心价值在于证明了 **"通过严谨的代码工程约束 LLM 的不确定性"** 是可行的。通过结构化协议、自愈机制和分层上下文，我们可以构建出既灵活又可靠的 Agent OS。
