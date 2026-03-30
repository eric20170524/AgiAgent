# 🛠️ AgentMate Tools & Skills 使用指南

本目录包含用于 AgentMate 项目开发的辅助工具脚本，以及专门为 **Gemini CLI** 提供扩展能力的智能体“技能包（Skills）”。

## 目录结构

```text
tools/
├── package_project.py                   # 项目打包辅助脚本
├── test_mqtt_connectivity.py            # MQTT 连通性测试脚本
└── skills/                              # Gemini CLI 专属技能包源码及安装文件
    ├── playwright-ui-automation/        # UI 自动化测试技能源码
    └── playwright-ui-automation.skill   # 已打包的安装文件
```

---

## 🤖 关于 Gemini CLI 技能包 (Skills)

“技能包”是赋予 Gemini CLI 处理特定垂直领域任务的增强型知识库。通过安装技能包，AI Agent 在面对相关任务时，会自动应用项目中沉淀的最佳实践、规避已知陷阱，并利用现成的模板来编写代码。

### 1. 核心技能：Playwright UI 自动化测试
`playwright-ui-automation` 技能包浓缩了我们在测试 React + Tailwind + WebSocket 架构时积累的核心经验：
- **React 表单输入陷阱**：避免直接 `fill` 导致 React 的 Synthetic Event (`onChange`) 丢失，改用 `focus` + `type` 模拟真实键入。
- **Tailwind 选择器转义坑**：禁用包含 `/` 等特殊字符的 CSS 类名（如 `bg-slate-700/80`），防止 Playwright 查找元素失败。
- **全链路 Payload 陷阱**：提醒 Agent 校验前后端 `snake_case` 和 `camelCase` 的序列化转换问题。
- **上帝视角 Debug**：自动在测试脚本中植入对 `page.on("console")` 的拦截，将前端报错、WebSocket 断连信息直接打印在终端。

### 2. 如何安装和启用技能包

要让您的 Gemini CLI 具备此项技能，请在当前项目根目录下打开终端，执行以下命令：

**第一步：安装技能包**
您可以选择将其安装到全局用户空间（推荐），这样在任何项目中都可以使用该测试技能：
```bash
gemini skills install tools/skills/playwright-ui-automation.skill --scope user
```
*(如果是局域网或团队协作，也可修改为 `--scope workspace` 安装在当前项目)*

**第二步：重新加载技能**
在您已经打开的 **Gemini CLI 交互式对话框** 中，输入以下命令让技能立即生效：
```
/skills reload
```
您可以使用 `/skills list` 来验证是否加载成功。

### 3. 如何使用

安装并生效后，下次您需要为前端页面或特定流程编写测试时，只需直接告诉 Agent：
> “帮我用 playwright 写一个聊天页面的 UI 自动化测试脚本，要测试发消息和收到回复的过程。”
> "功能实现后，请自驱验证功能，注意可调用：playwright-ui-automation.skill"

Gemini CLI 会自动识别您的意图，激活该技能包，提取 `assets/playwright_template.py` 模板，并遵守指南中提到的所有 React 和 Tailwind 避坑原则为您生成最健壮的测试代码！

---

## 🛠️ 如何修改或打包新的技能？

如果您对 UI 自动化技能有更新，或想创建新的技能包：

1. **修改源码**：直接修改 `tools/skills/playwright-ui-automation/SKILL.md` 或是它的 `assets/` 模板内容。
2. **重新打包**：让 Gemini CLI 帮您重新执行 `package_skill` 命令，或者您可以主动告诉它：“我修改了工具目录下的 UI 测试技能源码，请帮我重新打包一下”。
3. **覆盖安装**：重新运行 `gemini skills install ...` 命令。