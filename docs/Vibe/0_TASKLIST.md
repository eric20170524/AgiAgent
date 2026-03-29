# 0_TASKLIST.md: 开发任务与进度追踪 (Vibe Template)

## 🎯 当前迭代目标 (Current Sprint Goal)
[在此处简述当前 Sprint 的核心交付物，例如：实现 MVP 版本的核心闭环]

## ⚠️ AI 工作流要求 (Workflow Rules) - 核心准则
1. **执行入口**：每次开始工作前，必须先阅读本文件，找到第一个标记为 `[ ]` 的任务。
2. **状态更新**：完成子任务后，必须将 `[ ]` 更新为 `[x]`，并**强制写下技术决策备注**（如：使用了什么库、绕过了什么坑）。
3. **阻塞即停 (Blocked)**：遇到需求模糊、API 冲突或无法解决的环境问题，记录 `[Blocked]` 并附带 Error Log，立即停止工作等待人类确认，严禁凭空猜测 (Hallucinate)。
4. **自测闭环 (Validation)**：在标记任务完成前，必须在终端运行验证命令（如 `npm run build`, `pytest`, `tsc --noEmit`）。如果日志有报错，必须自行修复直至成功。
5. **文档索引**：遇到不确定的规范，请查阅：
   - `1_PRD.md`: 产品定义与边界
   - `2_ARCHITECTURE.md`: 架构红线与通信协议
   - `3_UI_RULES.md`: UI 组件与 i18n 规范
   - `4_BACKEND_DB.md`: 数据库与日志规范
   - `5_AGENT_RULES.md`: 安全拦截与编码信条

---

## 🔄 自我进化循环沉淀 (Learning & Best Practices)
- [记录隐式约束、隐式类型转换等陷阱]

## 🐛 遗留问题与技术债 (Icebox / Known Issues)
- [记录已知的 Bug 或待优化的性能点]

---

## 📝 任务池 (Task Backlog)

### Phase 1: 基础设施搭建 (Infrastructure)
- [ ] **Task 1.1:** [任务描述]
- [ ] **Task 1.2:** [任务描述]

### Phase 2: 核心功能开发 (Core Features)
- [ ] **Task 2.1:** [任务描述]