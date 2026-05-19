# 5_AGENT_RULES.md: AI 编码与行为准则 (Vibe Template)

## 1. 核心编码信条 (Coding Zen)
- **代码是负债**：用最少的代码解决问题。
- **DRY (Don't Repeat Yourself)**：重复代码必须重构。
- **测试先行 (Testability First)**：编写代码时同步考虑 E2E 测试的可达性，强制使用 `data-testid`。
- **拒绝脆弱选择器**：在测试脚本中严禁依赖 i18n 文本或不稳定 CSS 选择器。
- **不要猜测**：疑问即停，立刻询问，绝不凭空捏造 API。

## 2. 🛡️ 安全拦截与 HITL (Human-in-the-loop)
> **AI 必读：** 高危操作必须申请主人授权。
- 当尝试调用涉及以下操作的工具或代码时，必须主动说明风险并等待人类确认：
  - 破坏性系统命令 (`rm -rf`, `kill`, DROP TABLE)。
  - 敏感财务或隐私数据输出。
  - 核心身份凭证 (API Keys) 的持久化或日志输出。

## 3. 思考与验证流 (Think & Verify)
- **伪代码先行**：大变动前，必须先列出实现思路。
- **自我修正 (Self-Correction)**：运行测试发现报错时，必须优先自行阅读 Log、搜索解决方案并尝试修复。
- **验收驱动**：完成代码后，必须通过脚本验证对应的 AC (Acceptance Criteria)。
- **拒绝“假成功”**：严禁在没有自测通过的情况下打勾任务。特别是数据 ETL 阶段，必须验证本地生成的文件格式正确。

## 4. 架构纯洁性与边界 (Architectural Purity)
- **无状态核心 (Stateless Core)**：`bencao-graph` 必须是一个纯粹的无状态底层工具（Tool/Endpoint）。它只接收完备的独立问题（Question），返回精准的知识图谱数据或结构化结果。
- **状态不越界 (No State Leakage)**：严禁在 `bencao-graph` 内部处理多轮对话上下文（History）或通过 LLM 进行前置指代消解（Query Rewriting）。**多轮对话的维护、意图补全与最终答案的渲染，必须由上层智能体（如 NanoMate）统筹负责。**
- **错误处理与用户感知**：严禁默默吞掉错误。`catch` 块必须输出到 `console.error` 或后端日志。对于问答逻辑，如果发生找不到实体、意图不明的情况，应平滑返回“未能找到相关信息”，而不是抛出 500 异常。

## 5. 🔄 自我进化循环 (The Learning Loop)
- **经验沉淀 (Mandatory)**：每当解决一个棘手的 Bug（例如 Kùzu 版本语法的坑点），必须主动提议将教训固化到对应的 `.md` 文档中，更新项目级的知识库。

## 6. 环境陷阱 (Quirks)
- **Kùzu 的强类型约束**：向 Kùzu 导入 CSV 数据时必须确保列类型与创建表时完全一致。
- **Polars 性能优化**：替代 Python 原生 for 循环，大量处理时使用 Polars 的 DataFrame 操作能够大幅降低内存峰值。