---
type: pitfall
tech: [TypeScript, Vite, React]
project: [NanoMate]
status: resolved
---

# 【避坑】TypeScript 严格审查规则导致生产打包失败 (Unused Variables Build Failure)

## 1. 触发场景 (Trigger Scenario)
在前端组件开发与快速迭代测试期间，由于临时修改逻辑，某些原本引入的 Lucide 图标（如 `AlertTriangle`、`ArrowRight`）或 React State 声明（如 `loadingThread`）在实际 TSX 布局代码中被注释或废弃，但其 `import` 和 `const` 定义仍遗留在文件顶部。
在本地开发环境（`npm run dev` / Vite Dev Server）下运行正常，未报任何阻碍性错误。但当执行自动化部署或生产打包（`npm run build`，内部包含 `tsc` 编译）时，打包任务突然中断并抛出编译错误。

## 2. 报错特征 (Error Signatures / Logs)
> [!IMPORTANT]
> 报错主要来自 TypeScript 编译器（`tsc`），常见日志如下：
```text
src/pages/Nanobot/components/EngineeringTaskPanel.tsx(3,35): error TS6133: 'AlertTriangle' is declared but its value is never read.
src/pages/Nanobot/components/EngineeringTaskPanel.tsx(4,3): error TS6133: 'ArrowRight' is declared but its value is never read.
src/pages/Nanobot/components/EngineeringTaskPanel.tsx(26,10): error TS6133: 'loadingThread' is declared but its value is never read.
```

## 3. 根因分析 (Root Cause)
项目的 `tsconfig.json` 配置中开启了严格的未定义与未使用变量审查规则：
* `"noUnusedLocals": true`
* `"noUnusedParameters": true`

这会导致 TypeScript 编译器在检测到任何已声明但从未使用（或者未被读取）的本地变量或导入模块时，直接将其作为**阻碍性 Error（而非 Warning）**处理，从而导致编译返回非零退出码（Exit Code: 2），打断生产级 Vite 构建。

## 4. 解决方案 (Solution)

### 临时修复 (Workaround)
在确认没有使用该变量时，将其从声明中直接移除。
对于解构赋值中必须占位但不需要读取的变量，可以使用逗号占位或下划线 `_` 命名法进行规避：
```typescript
// 错误写法：loadingThread 未被读取
const [loadingThread, setLoadingThread] = useState(true);

// 修复写法：直接用逗号忽略第一个解构参数，或者命名为 _loading
const [, setLoadingThread] = useState(true);
```

### 彻底修复 (Long-term Fix)
* **编辑器强提醒**：在 VS Code / WebStorm 中开启 ESLint 或 TypeScript Linter，并启用“自动删除未使用的 Import（Organize Imports）”快捷键（在 Mac 上是 `Option + Shift + O`）。
* **提早执行打包**：在向 TASKLIST 标记任务完成前，本地务必先执行一次 `npm run build`，而不是仅在 Dev 模式下测试通过。

## 5. 关联沉淀 (Related)
* 完整案例参考：`[[case_agentos_last_mile_integration]]`
