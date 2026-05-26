# UI与设计规范

## 1. 设计系统 (Design System)
- 我们使用原生的 HTML 元素配合 Tailwind CSS 工具类来构建自定义组件，目前暂未使用 shadcn/ui 或其他重型的组件库。
- 严禁手写复杂的 CSS，必须使用 Tailwind CSS 的工具类 (Utility classes) 进行样式开发（少量的全局滚动条样式等除外）。

## 2. 颜色与排版 (Colors & Typography)
- 主色调 (Primary): `indigo-600` (如 `bg-indigo-600`, `text-indigo-600`)，搭配紫色的渐变 (`purple-600`) 用于高光区域。
- 状态色 (Status): 成功/在线使用 `green-500`，警告使用 `amber-500`，错误/离线使用 `red-500`。
- 背景色 (Background): `bg-slate-50` (浅色模式主背景), `bg-white` (卡片/容器背景)。深色模式暂未全局应用。
- 字体：使用 Inter 字体族。

## 3. 组件编写原则 (Component Rules)
- **测试友好 (Testability)**：【强制】所有交互元素（按钮、输入框、关键容器）必须挂载 `data-testid` 属性（如 `data-testid="login-submit"`）。严禁在测试中依赖易变的 i18n 文本或复杂的 CSS 层级。
- **极简主义：** 界面保持干净，留白充足。采用现代感设计（圆角大边框、弥散阴影、毛玻璃效果）。
- **响应式优先 (Mobile-First)：**
  - 所有的 UI 必须默认适配移动端 (`sm:`, `md:`, `lg:` 前缀)。
  - **侧边栏 (Sidebar) 响应式规范**：
    - 桌面端 (`md:`)：侧边栏固定在左侧 (`sticky`)。
    - 移动端：侧边栏通过 `MainLayout` 的 `isSidebarOpen` 状态控制，以 `fixed` 抽屉形式展现，并带有 `z-[50]` 层级。
    - 必须配合 `MainLayout` 提供的移动端 Header (`md:hidden`) 进行菜单触发。
    - 侧边栏弹出时必须有 `bg-slate-900/50` 的背景遮罩 (`z-[40]`)。
- **层级管理 (Z-Index Rules)：**
  - 基础内容：`z-0`
  - 移动端 Header：`z-30`
  - 背景遮罩 (Backdrop)：`z-[40]`
  - 侧边栏/抽屉：`z-[50]`
  - 全局控制台 (AgentOSConsole) 按钮：`z-[999]`
  - 全局控制台 (AgentOSConsole) 面板：`z-[1000]`
- **Flexbox 拖拽面板陷阱 (Flex Layout & Resize)：**
  - **红线规则**：在实现可拖拽调整大小的面板（如分栏布局）时，作为可变尺寸容器的 Flex 子元素必须显式添加 `min-w-0 min-h-0 overflow-hidden`，打破内在尺寸隐式约束。容器内部的复杂内容（Canvas/Image）应使用 `absolute inset-0` 绝对定位包裹，防止拖拽卡死。
- **交互反馈：** 所有的按钮和可点击元素必须有 `hover` (如 `hover:-translate-y-1`, `hover:shadow-xl`) 和 `active` 状态，并且加载时要有 loading 状态。
- **数据加载状态：** 在与真实数据库交互时必须处理并展示加载动画。对于危险操作（如删除分身、重置密码），必须有确认弹窗或逻辑。

## 4. 图标库 (Icons)
- 统一使用 `lucide-react` 图标库。

## 5. 🌍 国际化与本地化 (i18n Rules) - 强制红线
- **【强制规则】**：在实现任何新的前端页面或组件时，**严禁硬编码 (Hardcode)** 用户可见的中英文字符串。
- 必须引入 `useLanguage` Hook (`import { useLanguage } from '../contexts/LanguageContext'`)，并使用 `t('key')` 方法获取多语言文案。
- 如果上下文中缺少对应的 key，必须主动在 `src/contexts/LanguageContext.tsx` 的 `translations` 字典中同步补充中英双语（`en` 和 `zh`）词条。
