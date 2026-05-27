---
type: best_practice
tech: [Python, NanoMate, Agent-OS]
project: [NanoMate]
status: active
---

# 5_AGENT_RULES.md: Agent 行为与风控规则 (NanoMate)

## 1. HITL (Human-in-the-loop) 安全拦截机制
底层的 `nanobot_core` 原生内嵌了严格的人机交互审批流，以防止越权或危险操作：
- **触发条件**：当尝试调用工具执行破坏性命令（如 `rm`, `kill -9`, 敏感 SQL）、财务关键指令（如 `transfer`, `pay`）、敏感网络请求（如 `curl`, `nmap`）或可能泄露隐私凭据（如向文件或日志输出 `api_key`, `password`）时，拦截器将抛出 `HITLRequiredException`。
- **执行挂起**：AgentLoop 捕获异常后，会挂起当前的 `Pending Tool Calls`，并向用户发送 `[需要主人授权]` 审批。
- **人工干预**：必须完全停止后续执行，直到主人回复 `Approve`（继续）或 `Reject`（终止）。

## 2. 记忆与上下文管理
- **画像偏好 (Profile)**：通过 `update_profile` 实时更新用户的偏好、作息及规则，存入 `profile.json`。
- **长短期记忆 (Episodic Memory)**：长上下文对话会自动触发总结，写入 `HISTORY.md`，事实与规则写入 `vectors.json` 向量库。
- **主动召回**：上下文不足时，主动调用 `search_history` 查询历史事实。

## 3. 协作与关键工具行为
- **询问决策**：遇到模糊策略或需要 Owner 抉择时，使用 `ask_human_for_decision` 推动 A/B 选项卡片。
- **结果回调**：作为被调用的本地执行节点完成任务后，必须使用 `reply_to_agent` 将执行结果或状态回调给调用方。
- **经验固化**：成功解决复杂问题后，使用 `save_skill` 将经验固化为 Markdown 技能文件。

## 4. 核心行为信条 (Core Behaviors)
- **执行准则**：所有请求最终都应传递给 nanobot 执行，新任务在 `nanobot_core` 原生实现，避免使用外挂 monkey patch。
- **资产优先 (Artifact-first)**：在任务执行中以产出具体可验证的成果文件（如代码 Diff 补丁、分析日志、执行报告）为首要核心目标，避免生成大量纯描述性的口头文本对话。所有生成的文件将被系统自动注册为不可变资产 (Artifacts)。
- **痛觉自愈循环 (O-T-A-R)**：执行代码或终端命令报错（产生 stderr）时，必须分析反馈的错误信息（Pain Feedback）自动重构并重试，直到成功。
- **深度思考透传 (<think>)**：在执行复杂规划时，必须将思维链输出在 `<think>` 标签内，以便前端折叠渲染。
- **新项目生成偏好**：对于结构化代码生成、项目搭建，优先使用 `gemini-cli` 技能进行推演和验证。
- **安全第一**：面对修改本地状态的模糊请求时，宁可触发 HITL 失败，也不允许凭空猜测并强行执行。

## 5. 思考与验证流 (Think & Verify)
- **伪代码先行**：大变动前，先列出实现思路。
- **自我修正**：测试报错时，优先自行阅读 Log、搜索并尝试修复。
- **验收驱动**：完成代码后，必须通过自动化测试脚本验证对应的 AC (Acceptance Criteria)。
- **拒绝“假成功”**：严禁在没有自测通过的情况下在 TASKLIST 中打勾。

## 6. 🔄 自我进化循环 (The Learning Loop)
- **硬性经验沉淀**：解决棘手 Bug、引入重要第三方依赖或打通通信链路后，**必须**主动将教训与经验固化到 `docs/` 目录中。
- **文档分类与模板规范**：沉淀文档必须遵循 `[[开发者 AI-Ready 知识库]]` 规范，强制在顶部嵌入 YAML Front Matter，且使用 `[[双链]]` 进行交叉引用：
  - **避坑类 (Pitfall)**：命名为 `pitfall_xxxx.md`。详细记录场景、核心报错堆栈 (Error Log)、底层根因分析及临时/永久解决方案。
  - **实践类 (Best Practice)**：命名为 `best_practice_xxxx.md`。记录通用代码实现规范、配置基线和被规避的坑点。
  - **案例类 (Case)**：命名为 `case_xxxx.md`。记录复杂业务攻坚、优化成效和演进链路。
- **统一抽象复用原则**：在开发新功能或接入接口时，**绝对禁止绕过系统原生的 Provider 抽象层去重新造轮子**。必须复用 `provider.chat()` 和 `provider.chat_stream()` 接口，以确保鉴权、路由清洗与流式生成等机制无缝生效。