#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# =============================================
# Claude Code CLI 跨平台安全 Wrapper（专为 NanoMate 设计）
# 功能：自动非交互 + 输出保存 + 动态加载配置 + 日志
# =============================================

import sys
import os
import json
import time
import subprocess
from pathlib import Path

def main():
    if len(sys.argv) < 2:
        print("Usage: python claude_dev_wrapper.py <prompt> [output_prefix]")
        sys.exit(1)

    prompt = sys.argv[1]
    prefix = sys.argv[2] if len(sys.argv) > 2 else "claude_output"
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    output_file = f"{prefix}_{timestamp}.md"
    log_file = "claude_wrapper.log"

    def log(msg):
        print(msg)
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(msg + "\n")

    # 1. 尝试读取 claude 的真实配置 (~/.claude/settings.json) 
    claude_settings_path = Path.home() / ".claude" / "settings.json"
    custom_env = {}
    if claude_settings_path.exists():
        try:
            with open(claude_settings_path, "r", encoding="utf-8") as f:
                claude_settings = json.load(f)
                custom_env = claude_settings.get("env", {})
                log(f"📄 [Wrapper] 已从 {claude_settings_path} 加载 Claude 配置")
        except Exception as e:
            log(f"⚠️ [Wrapper] 解析 {claude_settings_path} 失败: {e}")
    else:
        log(f"⚠️ [Wrapper] 未找到 {claude_settings_path}，将不加载额外的 Claude 环境变量")

    # 将环境变量强制注入到当前进程
    for k, v in custom_env.items():
        if k not in os.environ:
            os.environ[k] = str(v)

    # 自动从 config.json 中提取 API Key 并映射给 ANTHROPIC_AUTH_TOKEN
    if not os.environ.get("ANTHROPIC_AUTH_TOKEN") and not os.environ.get("ANTHROPIC_API_KEY"):
        # 探测路径优先级
        possible_paths = [
            Path(os.environ.get("NANOBOT_CONFIG", "")),
            Path.home() / ".nanobot" / "config.json",
            Path("config.json"),
            Path(__file__).resolve().parent.parent.parent.parent.parent / "config.json"
        ]

        found_config = None
        for path in possible_paths:
            if path and path.exists():
                found_config = path
                break
        
        if found_config:
            try:
                with open(found_config, "r", encoding="utf-8") as f:
                    config_data = json.load(f)
                    extracted_key = config_data.get("providers", {}).get("anthropic", {}).get("apiKey")
                    if extracted_key:
                        # 对于兼容端（如 MiniMax），claude code CLI 实际认的是 ANTHROPIC_AUTH_TOKEN
                        os.environ["ANTHROPIC_AUTH_TOKEN"] = extracted_key
                        # 保底也设置原始变量
                        os.environ["ANTHROPIC_API_KEY"] = extracted_key
                        log(f"🔑 [Wrapper] 已从 {found_config} 加载 API Key，并映射为 ANTHROPIC_AUTH_TOKEN")
                    else:
                        log(f"⚠️ [Wrapper] 在 {found_config} 中未找到 providers.anthropic.apiKey")
            except Exception as e:
                log(f"⚠️ [Wrapper] 解析 {found_config} 失败: {e}")

    if not os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        log("⚠️ [Wrapper] 未检测到 ANTHROPIC_AUTH_TOKEN，请确保在配置或环境变量中提供。")

    log("🚀 [Wrapper] 开始调用 Claude Code CLI...")
    log(f"Prompt: {prompt[:200]}...")

    # 2. 执行 Claude Code CLI
    # -p: 非交互模式/Prompt模式
    cmd = ["claude", "-p", prompt]
    try:
        with open(output_file, "w", encoding="utf-8") as out_f:
            result = subprocess.run(cmd, stdout=out_f, stderr=subprocess.STDOUT, text=True)
        
        if result.returncode != 0:
            log("❌ Claude Code CLI 执行失败")
            log(f"查看 {output_file} 获取详细错误信息。")
            sys.exit(1)
    except FileNotFoundError:
        log("❌ 找不到 claude 命令。请确保 Claude Code CLI 已安装并添加到 PATH 中 (npm install -g @anthropic-ai/claude-code)。")
        sys.exit(1)
    except Exception as e:
        log(f"❌ 运行 Claude Code CLI 发生异常: {e}")
        sys.exit(1)

    log(f"✅ [Wrapper] 执行完成，输出文件：{output_file}")

    # 3. 输出最后结果给 Agent
    print("--- Claude Code CLI 输出开始 ---")
    try:
        with open(output_file, "r", encoding="utf-8") as f:
            lines = f.readlines()
            for line in lines[:100]:
                print(line, end="")
            if len(lines) > 100:
                print(f"... (更多内容请查看 {output_file}) ...\n")
    except Exception as e:
        print(f"无法读取输出文件: {e}")
    print("--- Claude Code CLI 输出结束 ---")

if __name__ == "__main__":
    main()
