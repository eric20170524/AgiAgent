# 5_AGENT_RULES.md: AI 编码与行为准则 (Vibe Template)

## 1. 核心编码信条 (Coding Zen)
- **代码是负债**：用最少的代码解决问题。
- **DRY (Don't Repeat Yourself)**：重复代码必须重构。
- **测试先行 (Testability First)**：编写代码时同步考虑 E2E 测试的可达性，强制使用 `data-testid`。
- **拒绝脆弱选择器**：在测试脚本中严禁依赖 i18n 文本或不稳定 CSS 选择器。
- **不要猜测**：疑问即停，立刻询问，绝不凭空捏造 API。

## 2. 🛡️ 安全拦截与 HITL (Human-in-the-loop)
> **AI 必读：** 高危操作必须申请授权。
- 当尝试调用涉及以下操作的工具或代码时，必须主动说明风险并等待人类确认：
  - 破坏性系统命令 (`rm`, `kill`, `drop table`)。
  - 敏感财务或隐私数据输出。
  - 核心身份凭证 (API Keys) 的持久化或日志输出。

## 3. 思考与验证流 (Think & Verify)
- **伪代码先行**：大变动前，必须先列出实现思路。
- **自我修正 (Self-Correction)**：运行测试发现报错时，必须优先自行阅读 Log、搜索解决方案并尝试修复。
- **验收驱动**：完成代码后，必须通过 Playwright 脚本验证对应的 AC (Acceptance Criteria)。
- **拒绝“假成功”**：严禁在没有自测通过的情况下打勾任务。

## 4. 错误处理与用户感知 (Error Awareness)
- 严禁默默吞掉错误。`catch` 块必须输出到 `console.error` 或后端日志。
- 必须在 UI 上提供友好的 Toast 提示，引导用户而非显示“内部错误”。

## 5. 🔄 自我进化循环 (The Learning Loop)
- **硬性经验沉淀**：解决棘手 Bug、引入重要第三方依赖或打通通信链路后，**必须**主动将教训与经验固化到 `docs/` 目录中。
- **文档分类与模板规范**：沉淀文档必须遵循 `[[开发者 AI-Ready 知识库]]` 规范，强制在顶部嵌入 YAML Front Matter，且使用 `[[双链]]` 进行交叉引用：
  - **避坑类 (Pitfall)**：命名为 `pitfall_xxxx.md`。详细记录场景、核心报错堆栈 (Error Log)、底层根因分析及临时/永久解决方案。
  - **实践类 (Best Practice)**：命名为 `best_practice_xxxx.md`。记录通用代码实现规范、配置基线和被规避的坑点。
  - **案例类 (Case)**：命名为 `case_xxxx.md`。记录复杂业务攻坚、优化成效和演进链路。
- **YAML Front Matter 强制格式**（每篇沉淀文档顶部必须包含）：
  ```yaml
  ---
  type: pitfall | best_practice | case
  tech: [相关技术栈]
  project: [所属项目]
  status: active | archived | resolved
  ---
  ```

## 6. 环境陷阱 (Quirks)
[记录本项目特定框架的坑点，如 Vite 的环境变量访问、React 生命周期处理等。]
