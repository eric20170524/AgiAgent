# 3_UI_RULES.md: UI与设计规范 (NanoMate)

## 1. 设计系统 (Design System)
- **核心框架**：基于 React 18 + Vite 构建，运行于 pywebview 提供的原生桌面窗口中。
- **组件实现**：目前采用原生 Tailwind CSS 结合功能性组件实现，未引入复杂的外部 UI 库（如 shadcn/ui），保持轻量级和高度可定制性。
- **样式规范**：严禁在 `.css` 文件中编写业务逻辑样式，必须使用 Tailwind CSS 的工具类 (Utility classes)。

## 2. 颜色与排版 (Colors & Typography)
- **主色调 (Primary)**：`indigo-600` (`#4f46e5`)。按钮、激活态、核心图标均使用 `bg-indigo-600` 或 `text-indigo-600`。
- **辅助色 (Secondary)**：
  - 成功：`green-600` (状态灯、启用开关)。
  - 危险/删除：`red-600` (删除按钮、停止网关)。
  - 警告：`yellow-500`。
- **背景色 (Background)**：
  - 基础背景：`bg-slate-50`。
  - 容器背景：`bg-white` 配合 `border-slate-200`。
  - 终端原生背景：`bg-[#1e1e1e]` (xterm.js 默认暗色主题)。
- **字体**：默认系统字体族（Apple System, BlinkMacSystemFont, Segoe UI 等），保证在各平台下的原生显示效果。终端字体必须使用等宽字体 (Monospace)。

## 3. 组件编写原则 (Component Rules)
- **DOM 契约与测试友好 (Testability)**：【强制】所有交互元素（按钮、输入框、关键容器）必须挂载 `data-testid` 属性（如 `data-testid="save-btn"`）。同步考虑组件在 Playwright 中的定位方式，严禁依赖易变的 i18n 文本。
- **响应式与布局**：
  - 侧边栏模式：整体采用左侧边导航 + 中间主内容区 (终端) + 右侧资源管理器 (Workspace Explorer) 的三栏布局。
- **动态适配 (Adaptive UI)**：
  - 严禁硬编码通道、提供商或技能列表。
  - 组件必须通过后端返回的 Registry 数据或配置 Schema 进行动态渲染，以兼容动态挂载的业务插件（如 `nanomate_ext` 中的自定义 Channels）及底层 `nanobot_core` 的海量外部技能库。
- **交互反馈**：
  - **加载态**：所有的异步操作（刷新、保存、诊断）必须提供 `loading` 状态（如 `animate-spin` 旋转图标）及 `disabled` 禁用状态。
  - **悬停态**：按钮和列表项必须显式定义 `hover:bg-xxx` 和 `transition-colors`。
  - **操作确认**：对于“清除配置”、“删除任务”等不可逆操作，必须弹出二次确认 Modal（参见 `ProviderConfigForm` 实现）。
- **🌍 国际化与本地化 (i18n Rules) - 强制规定**：
  - **【强制规则】**：在实现任何新的前端页面或组件时，**严禁硬编码 (Hardcode)** 用户可见的中英文字符串（如标题、按钮文案、提示信息等）。
  - 必须通过 `useI18n` hook 使用 `t('key.path')` 进行调用。
  - 如果上下文中缺少对应的 key，必须主动在 `web/src/i18n/` 的字典文件中同步补充中英双语词条。

## 4. 关键交互模式 (Key Interaction Patterns)
- **原生终端渲染 (Native Terminal)**：Chat 界面已废弃传统的基于 Chat UI 和 SSE 的流式渲染，改为集成 `xterm.js`。前端仅负责承载 PTY 画布，所有 ANSI 颜色、控制符、进度动画均由底层的终端进程直接驱动。
- **工作空间资源管理器 (Workspace Explorer)**：右侧面板提供文件树视图，动态读取 `~/.nanobot/workspace/` 目录。点击文件时，通过 PyWebView 的 JS Bridge (`window.pywebview.api`) 调用系统默认程序打开，替代了臃肿的内置文本查看器。
- **可切换 Modal/Tab**：Dashboard 核心配置（多渠道、定时任务、大模型凭证）被收纳到底部设置按钮弹出的 Modal 中，保持主界面沉浸式的终端体验。
- **安全凭证展示 (Security Pairing)**：针对敏感的 DID 设备标识与配对码（Pairing PIN），通过独立的只读信息卡片（如 `AgentMate` 频道的配置表单上方）进行醒目展示，并提供基于 `lucide-react` 的一键复制功能。

## 5. 图标库 (Icons)
- 统一使用 `lucide-react`。图标尺寸规范：常规按钮使用 `size={16}`，标题或大图标使用 `size={20}` 或 `size={24}`。