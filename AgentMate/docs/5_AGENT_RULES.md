---
type: best_practice
tech: [React, Vite, Paramiko, Python]
project: [AgentMate]
status: active
---

# AI 编码与行为准则

## 1. 多智能体协作与信任边界 (Multi-Agent Boundary)
- **A2A (Avatar-to-Avatar) 社交协议**：不同用户之间的智能体通信仅限于 AgentMate 云端。它们交换的是高级语义信息（如“预约时间”），严禁直接探测或操作对方的边缘端 NanoMate。
- **A2D (Agent-to-Device) 私有协议**：AgentMate 与其配对的 NanoMate 之间的通信属于“家庭内部”私有协议。NanoMate 对公网不可见，仅作为 AgentMate 的物理延伸执行高阶意图。
- **隐私盾牌**：在任何情况下，AgentMate 不得向第三方（访客或外部 Agent）泄露 NanoMate 的 Device ID、在线状态或具体的物理环境数据，除非经过主人明确授权并由 AgentMate 进行口语化脱敏后再行转述。

## 2. 核心编码信条
- **代码不是资产，是负债。** 用最少的代码解决问题。
- **DRY 原则：** 发现重复代码必须重构为通用组件或函数。
- **测试先行 (Testability First)**：编写代码时同步考虑 E2E 测试的可达性，强制使用 `data-testid`。拒绝在测试脚本中依赖 i18n 文本或不稳定 CSS 选择器。
- **不要猜测：** 如果你对需求、API 契约或上下文有疑问，**停下来问我**，绝对不允许凭空捏造 (Hallucinate) 函数或参数。

## 3. 思考与验证流 (Think & Verify)
- **伪代码先行**：在编写任何代码之前，必须先用伪代码或注释简述你的实现思路。
- **自我修正 (Self-Correction)**：运行测试或启动服务发现报错时，必须优先自行阅读 Log、搜索解决方案并尝试修复。
- **验收驱动**：完成代码后，必须通过 Playwright 等脚本验证对应的 AC (Acceptance Criteria)。
- **拒绝“假成功”**：严禁在没有自测通过（运行构建命令或启动服务无错）的情况下在 TASKLIST 中打勾任务。

## 4. 错误处理与用户感知 (Error Awareness)
- 不要默默吞掉错误。所有的 `catch` 块必须有明确的 `console.error` 输出，后端必须写入文件日志。
- 针对用户可能遇到的错误，必须在 UI 上提供友好的提示（如 Toast 通知），而不是直接崩溃。

## 5. 🔄 自我进化循环 (The Learning Loop)
- **硬性经验沉淀**：解决棘手 Bug、处理部署冲突或优化高并发时，**必须**主动将教训与架构演进沉淀到 `docs/` 目录中。
- **文档分类与模板规范**：沉淀文档必须遵循 `[[开发者 AI-Ready 知识库]]` 规范，强制在顶部嵌入 YAML Front Matter，且使用 `[[双链]]` 进行交叉引用：
  - **避坑类 (Pitfall)**：命名为 `pitfall_xxxx.md`。例如记录 Vite TypeScript 配置冲突。
  - **实践类 (Best Practice)**：命名为 `best_practice_xxxx.md`。例如记录 Paramiko 自动化部署流程。
  - **案例类 (Case)**：命名为 `case_xxxx.md`。例如记录租户权限控制重构方案。

## 6. 环境陷阱 (Quirks)
- **Vite 与 TypeScript**：在 Vite 项目中，使用 `import.meta.env` 获取环境变量时，如果遇到 TypeScript 报错，请使用 `(import.meta as any).env` 进行类型断言，或者在 `vite-env.d.ts` / `tsconfig.json` 中正确配置 `"types": ["vite/client"]`。

## 7. 📝 架构文档同步红线 (Documentation-as-Code)
- **文档即代码铁律 (Iron Rule)**：为了防止快速迭代导致的“文档漂移 (Documentation Drift)”，任何 AI 助手在执行任务时**必须严格遵守**以下同步更新原则：
  1. **数据库结构变更**：凡是修改了 `backend/app/models.py` (增删改表结构、关系)，**必须**同步更新 `4_BACKEND_DB.md`。
  2. **核心依赖与通信链路变更**：凡是引入了新的核心库、替换了第三方组件 (如从 GenAI 换成 LiteLLM)，或修改了 WebSocket/MQTT 的核心流转机制，**必须**同步更新 `2_ARCHITECTURE.md`。
  3. **业务边界与产品逻辑变更**：凡是涉及多租户权限、新角色划分或主干业务流的增删，**必须**同步对齐 `1_PRD.md`。
  4. **UI/UX 全局性踩坑**：如果遇到了会导致页面崩溃或死锁的布局/交互陷阱（例如 Flexbox 拖拽卡死），**必须**将其提炼并固化到 `3_UI_RULES.md` 的“组件编写原则”中。
- **任务核查**：在 `0_TASKLIST.md` 中标记任何涉及上述类型的 Task 为完成 `[x]` 前，必须先确保相关的 Docs 架构文档已对齐完毕。
