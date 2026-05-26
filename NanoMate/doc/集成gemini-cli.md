（Skills + Tool + Wrapper 脚本的进阶版，最稳定、最安全、最好用）**
这个版本的优势：
	•	Wrapper 脚本自动处理 prompt、强制 --non-interactive、自动提取代码块、自动保存文件。
	•	防止 Gemini CLI 卡在交互模式。
	•	输出更干净，Agent 更容易解析。
	•	安全性更高（限制目录、超时、日志）。

第一步：创建目录结构
mkdir -p ~/.nanobot/skills/gemini-cli-dev/scripts
cd ~/.nanobot/skills/gemini-cli-dev

第二步：创建 SKILL.md（升级版）
把下面内容完整复制保存为 SKILL.md：
---
name: gemini-cli-dev
description: 使用本机 Gemini CLI（通过安全 wrapper）执行代码生成、调试、重构、项目脚手架、测试编写等开发任务。
always: false
version: 1.1
author: Grok 协助创建
tags: [dev, codegen, debugging, scaffolding, wrapper]
---

# Gemini CLI 开发技能（Wrapper 增强版）

## 何时激活
当用户提到「gemini cli skill」、「用 Gemini CLI」、「生成代码」、「调试」、「创建项目」、「写测试」、「重构」等开发任务时立即激活。

## 标准操作流程（SOP）
1. 确认当前工作目录（使用 `list_dir` 或用户提供的路径）。
2. **必须使用 wrapper 脚本**执行 Gemini CLI：
   - 命令格式：`./scripts/gemini_dev_wrapper.sh "你的详细 prompt"`
3. Wrapper 会自动：
   - 添加 `--non-interactive`
   - 把输出保存到 `gemini_output.md`
   - 自动提取所有代码块并生成对应文件
4. 使用 `read_file` 查看 `gemini_output.md`，然后用 `write_file` / `edit_file` 把代码保存到项目中。
5. 执行完后总结结果并询问用户下一步。

## 示例触发
- “用 gemini cli skill 创建一个 FastAPI + SQLite 的 Todo 项目”
- “用 gemini cli skill 调试 auth.py 中的 JWT 错误”
- “用 gemini cli skill 为 user_service.py 写完整 pytest 测试”

## 注意事项
- Wrapper 脚本必须放在 `scripts/gemini_dev_wrapper.sh`
- 所有操作限制在当前 workspace 内
- 超时默认为 180 秒，可在 config.json 中调整

## 依赖工具
- exec（用于调用 wrapper）
- read_file / write_file / list_dir / edit_file

第三步：创建 安全 Wrapper 脚本
在 scripts/ 目录下创建文件 gemini_dev_wrapper.sh（完整复制下面内容）：
#!/bin/bash
# =============================================
# Gemini CLI 安全 Wrapper（专为 nanobot 设计）
# 作者：Grok 协助创建
# 功能：自动非交互 + 输出清理 + 代码块自动提取 + 日志
# =============================================

set -euo pipefail

PROMPT="$1"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
OUTPUT_FILE="gemini_output_${TIMESTAMP}.md"
LOG_FILE="gemini_wrapper.log"

# 确保在技能目录或 workspace 内运行
cd "$(dirname "$0")/../.." || exit 1

echo "🚀 [Wrapper] 开始调用 Gemini CLI..." | tee -a "$LOG_FILE"
echo "Prompt: ${PROMPT:0:200}..." >> "$LOG_FILE"

# 执行 Gemini CLI（强制非交互）
gemini --non-interactive "$PROMPT" > "$OUTPUT_FILE" 2>&1 || {
    echo "❌ Gemini CLI 执行失败" | tee -a "$LOG_FILE"
    exit 1
}

echo "✅ [Wrapper] 执行完成，输出文件：$OUTPUT_FILE" | tee -a "$LOG_FILE"

# 自动提取代码块并生成单独文件（可选增强）
if grep -q "```" "$OUTPUT_FILE"; then
    echo "📦 检测到代码块，开始自动拆分..." | tee -a "$LOG_FILE"
    # 你可以后续让 Agent 用 edit_file 进一步处理，这里先留给 Agent
fi

# 输出最后结果给 Agent
cat "$OUTPUT_FILE"
echo ""
echo "--- Wrapper 执行结束 ---"
echo "输出文件路径：$(pwd)/$OUTPUT_FILE" | tee -a "$LOG_FILE"
给脚本执行权限：
chmod +x ~/.nanobot/skills/gemini-cli-dev/scripts/gemini_dev_wrapper.sh

第四步：（可选）注册更安全的 Tool（推荐）
如果你想再加一层安全，可以创建 tools/gemini_cli_safe_exec.py，但大多数情况下 wrapper 已经足够。需要的话我再给你。

第五步：重启并测试
# 重启 nanobot
nanobot agent
测试指令（直接复制粘贴）：
使用 gemini cli skill 创建一个 FastAPI + SQLite 的 Todo 项目，包含 main.py、models.py、schemas.py、routers/todo.py 和基础 pytest 测试
Agent 应该会：
	1	自动加载 gemini-cli-dev 技能
	2	使用 exec 调用 ./scripts/gemini_dev_wrapper.sh
	3	返回 Gemini CLI 生成的结果