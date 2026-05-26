#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# =============================================
# Gemini CLI 跨平台安全 Wrapper（专为 NanoMate 设计）
# 功能：自动非交互 + 输出保存 + 动态加载配置 + 日志
# 优势：原生支持 Windows/Mac/Linux，彻底消除对 bash 和 jq 的依赖
# =============================================

import sys
import os
import json
import time
import subprocess
from pathlib import Path

def main():
    if len(sys.argv) < 2:
        print("Usage: python gemini_dev_wrapper.py <prompt> [output_prefix]")
        sys.exit(1)

    prompt = sys.argv[1]
    prefix = sys.argv[2] if len(sys.argv) > 2 else "gemini_output"
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    output_file = f"{prefix}_{timestamp}.md"
    log_file = "gemini_wrapper.log"

    def log(msg):
        print(msg)
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(msg + "\n")

    # 1. 自动从 config.json 中提取凭证 (支持 Vertex AI 优先)
    vertex_project = os.environ.get("VERTEXAI_PROJECT")
    api_key = os.environ.get("GEMINI_API_KEY")
    
    global_model = None
    auth_method = "none"

    if not vertex_project and not api_key:
        # 探测路径优先级
        possible_paths = []
        
        # 优先级 A: 环境变量指定
        env_config = os.environ.get("NANOBOT_CONFIG")
        if env_config:
            possible_paths.append(Path(env_config))
            
        # 优先级 B: 标准用户目录路径
        possible_paths.append(Path.home() / ".nanobot" / "config.json")
        
        # 优先级 C: 相对路径 (针对从 NanoMate/ 目录启动的情况)
        possible_paths.append(Path("config.json"))
        
        # 优先级 D: 向上探测 (针对从 scripts 目录直接测试的情况)
        project_root = Path(__file__).resolve().parent.parent.parent.parent.parent
        possible_paths.append(project_root / "config.json")

        found_config = None
        for path in possible_paths:
            if path.exists():
                found_config = path
                break
        
        if found_config:
            try:
                with open(found_config, "r", encoding="utf-8") as f:
                    config_data = json.load(f)
                    providers = config_data.get("providers", {})
                    
                    vertex_config = providers.get("vertexai", {})
                    gemini_config = providers.get("gemini", {})
                    
                    # 尝试解析 Vertex AI
                    v_project = vertex_config.get("apiKey") or vertex_config.get("api_key")
                    v_location = vertex_config.get("apiBase") or vertex_config.get("api_base") or "asia-southeast1"
                    
                    if v_project:
                        os.environ["VERTEXAI_PROJECT"] = v_project
                        os.environ["VERTEXAI_LOCATION"] = v_location
                        os.environ.setdefault("GOOGLE_CLOUD_QUOTA_PROJECT", v_project)
                        global_model = vertex_config.get("model")
                        auth_method = "vertex"
                        log(f"☁️ [Wrapper] 已从 {found_config} 启用 Vertex AI (Project: {v_project}, Location: {v_location})")
                    else:
                        # Fallback 解析 Gemini
                        g_key = gemini_config.get("apiKey") or gemini_config.get("api_key")
                        g_base = gemini_config.get("apiBase") or gemini_config.get("api_base")
                        
                        if g_key:
                            os.environ["GEMINI_API_KEY"] = g_key
                            os.environ["GOOGLE_API_KEY"] = g_key
                            global_model = gemini_config.get("model")
                            auth_method = "gemini"
                            log(f"🔑 [Wrapper] 已从 {found_config} 加载 Gemini API Key (AI Studio)")
                            
                            if g_base:
                                os.environ["GEMINI_BASE_URL"] = g_base
                                os.environ["GOOGLE_BASE_URL"] = g_base
                                os.environ["GOOGLE_API_BASE"] = g_base
                                log(f"🌐 [Wrapper] Gemini API Base: {g_base}")
                        else:
                            log(f"⚠️ [Wrapper] 在 {found_config} 中未找到 Vertex AI 或 Gemini 凭证。")
            except Exception as e:
                log(f"⚠️ [Wrapper] 解析 {found_config} 失败: {e}")
        else:
            log(f"⚠️ [Wrapper] 未能在以下路径找到 config.json: {[str(p) for p in possible_paths]}")

    # 获取要使用的模型
    model_name = "gemini-2.5-flash"
    if global_model:
        model_name = global_model

    # 如果仍然没有凭证，输出警告
    if auth_method == "none" and not os.environ.get("VERTEXAI_PROJECT") and not os.environ.get("GEMINI_API_KEY"):
        log("⚠️ [Wrapper] 错误：未找到 VERTEXAI_PROJECT 或 GEMINI_API_KEY。请在 config.json 中配置或设置环境变量。")

    log("🚀 [Wrapper] 开始调用 Gemini CLI...")
    log(f"Prompt: {prompt[:200]}...")

    # 2. 执行 Gemini CLI
    # -m: 指定模型，防止默认路由导致需要 Vertex/GCP 凭证报错
    # -p: 非交互模式
    # --approval-mode yolo: 自动批准工具调用（用于完全自动化）
    # --raw-output: 禁用输出清理，保留原始格式
    cmd = ["gemini", "-m", model_name, "-p", prompt, "--approval-mode", "yolo", "--raw-output"]
    try:
        with open(output_file, "w", encoding="utf-8") as out_f:
            result = subprocess.run(cmd, stdout=out_f, stderr=subprocess.STDOUT, text=True)
        
        if result.returncode != 0:
            log("❌ Gemini CLI 执行失败")
            log(f"查看 {output_file} 获取详细错误信息。")
            sys.exit(1)
    except FileNotFoundError:
        log("❌ 找不到 gemini 命令。请确保 Gemini CLI 已安装并添加到 PATH 中。")
        sys.exit(1)
    except Exception as e:
        log(f"❌ 运行 Gemini CLI 发生异常: {e}")
        sys.exit(1)

    log(f"✅ [Wrapper] 执行完成，输出文件：{output_file}")

    # 检查是否生成了代码块
    with open(output_file, "r", encoding="utf-8") as f:
        content = f.read()
        if "```" in content:
            log(f"📦 检测到代码块，结果已保存在 {output_file}")

    # 3. 输出最后结果给 Agent（限制输出大小以防超出上下文）
    print("--- Gemini CLI 输出开始 ---")
    try:
        with open(output_file, "r", encoding="utf-8") as f:
            lines = f.readlines()
            for line in lines[:100]:
                print(line, end="")
            if len(lines) > 100:
                print(f"... (更多内容请查看 {output_file}) ...\n")
    except Exception as e:
        print(f"无法读取输出文件: {e}")
    print("--- Gemini CLI 输出结束 ---")
    log(f"输出文件路径：{Path(output_file).absolute()}")

if __name__ == "__main__":
    main()