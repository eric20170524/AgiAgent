# Long-term Memory

This file stores important information that should persist across sessions.

## User Information

(Important facts about the user)

## Preferences

(User preferences learned over time)

## Project Context

(Information about ongoing projects)

## Important Notes

(Things to remember)

---

*This file is automatically updated by nanobot when important information should be remembered.*

### 用户偏好与全局约束
- **代码生成偏好**：在处理“新项目代码生成”、“复杂逻辑重构”或“结构化项目搭建”任务时，** 必须优先激活并使用 `gemini-cli` 技能**。
  - **核心逻辑**：通过 `gemini_dev_wrapper.py` 调用 Google Gemini CLI 进行推演。
  - **备用方案**：仅在无 API Key 或网络彻底断开时，才考虑手动编写代码。
- **强制技能链**：使用 `gemini-cli` 时，必须同时遵循 `vibe-coder`（任务列表驱动）和 `closed-loop-execution`（自测闭环）的规范。

### 项目上下文
- **Vibe 模式**：坚持文档驱动开发，所有变更需同步更新 `0_TASKLIST.md`。

