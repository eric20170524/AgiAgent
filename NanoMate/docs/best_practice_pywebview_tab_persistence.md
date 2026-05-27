---
type: best_practice
tech: [React, CSS, PyWebView]
project: [NanoMate]
status: active
---

# 【最佳实践】PyWebView 容器下 React 标签页 (Tab) 状态防丢失与持久化

## 1. 应用场景与目标 (Scope & Objectives)
在基于 PyWebView + React 开发的桌面端或混合型 Web 应用中，右侧面板或辅助区通常包含多个并列的标签页（例如：Workspace Explorer 文件树、Engineering Tasks 任务监控看板、Logs 日志视图）。
传统的 React Tab 切换方案一般采用条件渲染，例如 `{activeTab === 'A' ? <ComponentA /> : <ComponentB />}`。
然而，在混合桌面开发中，这种方案会带来极差的用户体验：
* **输入内容丢失**：未激活的组件被销毁，用户在输入框内填写的草稿或目标（goalText）被直接抹去。
* **重加载闪烁**：从 B 切回 A 时，A 组件会重新挂载（Mount），并向后台拉取接口，带来短暂的 Loading 骨架屏闪烁。
* **长连接/轮询中断**：组件销毁导致后台的 `setInterval` 轮询或 WebSocket 订阅被迫取消，切回时需重新握手，极大增加网络冗余。

本实践旨在建立一个**“低消耗、高保活”**的 CSS 显示隐藏 Tab 方案，确保所有 Tab 状态完美持久化。

## 2. 标准配置/代码实现 (Standard Implementation)
利用 Tailwind 的 `block` / `hidden` 类控制子容器在 DOM 中的显示与隐藏，从而使得组件实例和 state 持续留在内存中：

```tsx
import React, { useState } from 'react';
import { WorkspaceExplorer } from './components/WorkspaceExplorer';
import { EngineeringTaskPanel } from './components/EngineeringTaskPanel';

export const TabContainer: React.FC = () => {
  const [activeRightTab, setActiveRightTab] = useState<'workspace' | 'engineering'>('engineering');

  return (
    <div className="flex flex-col h-full w-full bg-white">
      {/* 头部 Tab 切换按钮 */}
      <div className="flex border-b border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-500">
        <button 
          onClick={() => setActiveRightTab('engineering')}
          className={`flex-1 py-3 text-center border-b-2 transition-all ${
            activeRightTab === 'engineering' 
              ? 'border-indigo-600 text-indigo-600 bg-white font-bold' 
              : 'border-transparent hover:text-slate-700 hover:bg-slate-100'
          }`}
        >
          Engineering Tasks
        </button>
        <button 
          onClick={() => setActiveRightTab('workspace')}
          className={`flex-1 py-3 text-center border-b-2 transition-all ${
            activeRightTab === 'workspace' 
              ? 'border-indigo-600 text-indigo-600 bg-white font-bold' 
              : 'border-transparent hover:text-slate-700 hover:bg-slate-100'
          }`}
        >
          Workspace Explorer
        </button>
      </div>

      {/* 内容区域：通过 display: none 样式来切换，而不是条件卸载 */}
      <div className="flex-1 min-h-0 relative h-full">
        <div className={`h-full ${activeRightTab === 'engineering' ? 'block' : 'hidden'}`}>
          <EngineeringTaskPanel />
        </div>
        <div className={`h-full ${activeRightTab === 'workspace' ? 'block' : 'hidden'}`}>
          <WorkspaceExplorer />
        </div>
      </div>
    </div>
  );
};
```

## 3. 核心规范与守则 (Core Rules)
* **规则一：** 标签页切换必须优先考虑使用 CSS `hidden` 替代 React 销毁挂载。
* **规则二：** 挂载在不可见 DOM 内的组件，其后台副作用（如 `setInterval`）如果包含重度渲染，应考虑在不可见时降低频率，但在本应用等轻量轮询（3秒/次）的场景下，保持原有轮询节奏更符合数据流畅性。
* **规则三：** 每个隐藏的子容器必须设置 `h-full` 和 `w-full` 以确保在父容器 flex 布局下正确撑满大小。

## 4. 关联避坑指南 (Prevented Pitfalls)
* 采用此方案可避免切 Tab 导致的状态丢失问题：`[[case_agentos_last_mile_integration]]`。
