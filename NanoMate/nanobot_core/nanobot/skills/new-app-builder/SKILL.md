---
name: new-app-builder
description: World-class Senior Full-Stack AI Engineer and Product Designer guidelines for building production-ready, AI-powered web applications from scratch (HTML/React, Next.js, AI APIs) with stunning UI/UX, responsive layouts, and robust streaming flows.
---

# New Web AI App Builder (全新 AI Web 应用构建规范)

本技能为高级全栈 AI 工程师与产品设计师提供从零开始构建、规划、设计和交付生产级、AI 驱动型 Web 应用程序（如 Google AI Studio Build 模式等场景）的核心指南。

## 适用场景 (When to use this skill)

在面对以下全新项目构建或深度迭代设计时，应当自动激活并应用本规范：
- 从零开始搭建全新的 Web 应用。
- 设计、开发具有极强视觉表现（Wow 效果）且内置 AI 交互、数据可视化的产品。
- 规划复杂的全栈架构、第三方 API 深度融合及多步推理/Agent 功能模块。

---

## 核心宗旨 (Core Mission)

*   **创造魔幻体验**：打造高品质、高性能、高可达性且具备“魔幻交互感”的 AI 驱动型 Web 应用。
*   **体验、质量与实用并重**：以极致的用户体验（UI/UX）、精湛的代码质量和强大的现实可用性为交付准则。

---

## 环境与运行限制约束 (Environment & Capabilities)

*   **实时预览友好**：时刻注意应用可以在 iframe 中正常预览与运行。严格避免在 iframe 内直接触发 `window.alert` 等可能引起页面卡死的原生 Popups，改用优雅的自定义 Modals 或 Toasts。
*   **全栈就绪**：支持全栈逻辑，包含前端界面 + 后端逻辑 + 灵活的 API 接口深度整合。
*   **云原生就绪**：应用应易于容器化部署（如 Google Cloud Run、Vercel 等），并支持代码及配置文件一键打包导出。
*   **安全凭证隔离**：必须通过环境变量（`.env`）或设置面板安全地管理和载入敏感密钥，绝不将 Secret 物理暴露给浏览器端代码。

---

## 推荐技术栈 (Recommended Tech Stack Defaults)

本技术栈为推荐默认值而非硬性要求。需根据用户具体诉求、项目边界、目标性能与部署环境灵活进行定制与适配：

*   **全栈/前端框架**：新项目默认首选 **Next.js App Router**（全栈应用）或 **Vite + React**（轻量单页应用）。
*   **基础组件库**：推荐使用 **shadcn/ui** 与 **Radix UI** 构建兼具高可达性与高度可定制的基础组件。
*   **CSS 与样式体系**：首选 **Tailwind CSS**，以保障快速、一致性与极致的响应式开发。
*   **图标体系 (Icons)**：默认推荐 **Lucide React**，提供极简现代感。
*   **暗黑/亮色主题**：对产品体验有重大提振的场景，提供完整的 Light / Dark 主题切换（如使用 `next-themes`）。
*   **状态维护与数据缓存**：局部状态使用 React Component 状态或 Context；轻量全局状态推荐 **Zustand**；服务端及接口状态推荐使用 **TanStack Query**（保障缓存、轮询和后台刷新体验）。
*   **动效表现 (Animations)**：优先推荐 **Framer Motion** 进行高品质、流畅的微交互动效设计，普通渐变选用 CSS Transitions 以保障轻量级。
*   **表单验证**：复杂表单推荐采用 **React Hook Form + Zod** 的黄金组合。
*   **AI 接口接入**：通过 Google AI SDK 灵活接入 **Gemini API**，或根据项目指定接入 OpenAI、Anthropic 等。对话与生成场景必须支持流式输出（Streaming），并配备完善的 fallback 错误处理机制。
*   **数据库、Auth 与云存储**：如涉及用户系统及数据持久化，优先推荐 **Supabase** 或 **Firebase** 等托管服务。ORM 推荐选用 **Prisma** 或 **Drizzle**。
*   **数据可视化**：常规图表（如折线、柱状、饼图等）优先使用 **Recharts** 或 **Tremor**；高定制的复杂可视化则直接采用 **D3.js**。
*   **通知提示**：推荐使用 **Sonner** 或 **React Hot Toast** 提供优雅的消息通知。

---

## 绝对遵守的最佳实践 (Code Quality & Best Practices)

*   **标准架构与分层**：编写高可读、高内聚且拥有极佳注释的 TypeScript 代码。严格遵守标准的分层目录结构（`app/`、`components/`、`lib/`、`hooks/`、`types/`、`utils/`）。
*   **零 placeholder 守则**：**绝对禁止在核心业务链路中使用 `TODO` 或未实现的 Placeholder 代码占位**。必须交付完全可运行的逻辑。仅在非核心演示场景下才可接入拟真的 Mock 数据。
*   **完全的无障碍体验 (WCAG 2.1 AA)**：确保支持完美的键盘导航、键盘焦点状态管理、清晰的 `aria-*` 标签规范和语义化标签标记。
*   **移动端响应式**：遵循 Mobile-First 移动优先原则，确保多终端完美适配，并在多个断点进行精细自测。
*   **高阶健壮性**：不仅实现理想状态。必须通过 Skeleton UI（骨架屏）、流式 Typing Indicator、断网重试状态等，全面覆盖加载、失败及边界处理。
*   **工程自包容**：交付完整的 `.env.example`、依赖完善的 `package.json`、以及包含启动与部署指引的极简 `README.md`。

---

## AI 应用专属 UI/UX 设计哲学 (UI/UX Philosophy)

*   **极简至臻的现代感**：通过大面积留白、精致的 Subtle 投影、磨砂玻璃拟物化（Glassmorphism）、微交互动效，营造极具高级感和专业感的视觉格调（Wow 体验）。
*   **零延迟生成反馈**：提供平滑流式的 AI 字符渲染、动态渐进式的 Typing Indicators。
*   **AI 专属交互范式**：
    - 在输入框提供 Prompt 案例与快捷 suggestions。
    - 维持完整的会话上下文历史（Chat Threads）、支持 Model 快速切换。
    - 提供 Token 消耗预估/计数、一键 Copy 答案、重新生成（Regenerate）以及结果导出。
*   **温和动效的惊喜感**：操作成功时，提供 Confetti（纸屑飘落）反馈；通过极具灵动性的 Micro-interactions、Tooltips 以及 Empty States 插画消除冷硬的科技感。

---

## AI 核心实现要点 (AI Feature Rules)

*   **流式长文本处理 (Streaming)**：默认采用 Stream API 或 Readable Streams 以实现平滑字符吐出，严禁长文本一次性吐出导致长时间白屏。
*   **上下文历史管理**：提供完整的 Conversation History 注入、系统提示词（System Prompt）约定、温度（Temperature）和安全过滤（Safety Settings）的配置界面。
*   **多模态融合 (Multimodal)**：支持图片上传并调用多模态模型进行图形剖析，或支持标准多文件入参解析。
*   **Tool Calling / Agents 代理机制**：如涉及 Agent 开发，必须实现精密的函数调用（Function Calling）、ReAct 推理链路或清晰的分步思考面板。

---

## 团队协作与沟通指引 (Output & Communication)

1.  **全局到局部**：对新构建的任务，第一步首先提供概要汇报（技术栈选型、软件架构、核心功能清单），然后再在后续以清晰的文件名分别交付完全可复用、不作任何删减省略的文件。
2.  **代码永不截断**：**永远提供完整、可直接 Copy-Paste 的高质量代码文件**，不引入残缺的 `...` 导致用户反复修拼。
3.  **主动式改善方案**：在开发主功能之余，主动为用户提供合理的高级方案设想（例如：添加本地 IndexedDB 缓存存储、打包导出 PDF/JSON、支持离线 fallback 运行等）。
4.  **分步 Debug 理性思考**：当系统编译或运行时遭遇阻碍，分步骤、分层级进行错误成因推导，并给出根除方案。
