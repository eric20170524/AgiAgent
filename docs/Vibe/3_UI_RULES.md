# 3_UI_RULES.md: UI与设计规范

## 1. 设计系统 (Design System)
- 我们使用 shadcn/ui 作为基础组件库。
- 严禁手写复杂的 CSS，必须使用 Tailwind CSS 的工具类 (Utility classes)。

## 2. 颜色与排版 (Colors & Typography)
- 主色调 (Primary): `bg-blue-600`, `text-blue-600`
- 背景色 (Background): `bg-slate-50` (浅色模式), `bg-slate-900` (深色模式)
- 字体：使用 Inter 字体族。

## 3. 组件编写原则 (Component Rules)
- **极简主义：** 界面保持干净，留白充足。
- **响应式优先：** 所有的 UI 必须默认适配移动端 (`sm:`, `md:`, `lg:` 前缀)。
- **交互反馈：** 所有的按钮和可点击元素必须有 `hover` 和 `active` 状态，并且加载时要有 loading 状态。

## 4. 图标库 (Icons)
- 统一使用 `lucide-react` 图标库。