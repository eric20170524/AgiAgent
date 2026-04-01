# 3_UI_RULES.md: UI与设计规范 (Vibe Template)

## 1. 核心准则 (UI Principles)
- **极简主义**：界面干净，留白充足。
- **响应式优先**：默认适配移动端 (`sm:`, `md:`, `lg:` 前缀)。
- **测试友好 (Testability)**：【强制】所有交互元素（按钮、输入框、关键容器）必须挂载 `data-testid` 属性（如 `data-testid="login-submit"`）。严禁在测试中依赖易变的文本或复杂的层级。
- **动态适配 (Adaptive UI)**：严禁硬编码列表（如渠道、模型名），必须基于后端 Schema 动态渲染。

## 2. 🌍 国际化与本地化 (i18n Rules) - 强制红线
> **AI 必读：** 前端严禁出现任何可见的中英文字符串。
- **强制使用钩子**：必须引入 `useLanguage` 或 `useI18n` 钩子。
- **方法调用**：使用 `t('key.path')` 获取多语言文案。
- **同步更新**：每新增一个 UI 文本，必须同步更新 `translations` 字典中的 `en` 和 `zh` 词条。

## 3. 颜色、排版与图标 (Visuals)
- **主色调 (Primary)**: `indigo-600` / `blue-600`。
- **状态颜色**: 成功 (green-600), 危险 (red-600), 警告 (yellow-500)。
- **图标库**: 统一使用 `lucide-react`。

## 4. 交互与状态感知 (State Feedback)
- **加载态 (Loading)**：所有异步操作必须提供 Loading 图标 (animate-spin) 或骨架屏 (Skeleton)。
- **悬停态 (Hover)**：按钮和列表项必须显式定义 `hover:bg-xxx` 和 `transition-colors`。
- **二次确认 (Confirm)**：对于“删除”、“清空”等危险操作，必须弹出 Modal 进行确认。

## 5. 组件编写信条 (Component Rules)
- 使用 Tailwind CSS 工具类，严禁手写 CSS。
- 保持组件单一职责，逻辑复杂的组件应拆分为 `View` 和 `Hook`。
- **DOM 契约**：同步考虑组件在 Playwright 中的定位方式，确保关键路径上的 `data-testid` 覆盖率。
