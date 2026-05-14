# 3_UI_RULES.md: UI与设计规范 (Vibe Template)

> **注：本项目当前阶段核心为纯后端及 API 层，暂未设计复杂前端。以下规范仅为预留占位。**

## 1. 核心准则 (UI Principles)
- **极简主义**：界面干净，留白充足。
- **响应式优先**：默认适配移动端 (`sm:`, `md:`, `lg:` 前缀)。
- **测试友好 (Testability)**：【强制】所有交互元素（按钮、输入框、关键容器）必须挂载 `data-testid` 属性（如 `data-testid="login-submit"`）。严禁在测试中依赖易变的文本或复杂的层级。
- **动态适配 (Adaptive UI)**：严禁硬编码列表（如渠道、模型名），必须基于后端 Schema 动态渲染。

## 2. 🌍 国际化与本地化 (i18n Rules) - 强制红线
- 暂未启用前端国际化。

## 3. 颜色、排版与图标 (Visuals)
- 暂无。

## 4. 交互与状态感知 (State Feedback)
- 暂无。

## 5. 组件编写信条 (Component Rules)
- 暂无。