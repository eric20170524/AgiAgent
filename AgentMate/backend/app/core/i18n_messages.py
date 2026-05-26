
I18N_MESSAGES = {
    "en": {
        "tool_not_registered": "I wanted to execute {tool_name}, but it's not a valid tool in my registry.",
        "escalate_human": "I've notified the human owner to assist you. Reason: {reason}.",
        "log_not_found": "Log file not found at {log_path}",
        "read_logs_success": "Read logs successfully.",
        "metrics_retrieved": "System metrics retrieved.",
        "db_stats_retrieved": "Database stats retrieved.",
        "db_summary": "Database Assets Summary:\n- Users: {users}\n- Agent Configurations: {agents}\n- Avatars: {avatars}\n- Registered NanoMate Devices: {devices}",
        "weather_report": "The current weather: {weather_str}",
        "weather_error": "I couldn't retrieve the weather for {location} right now due to a network error.",
        "search_results": "I found {count} search results for '{query}' on Wikipedia.",
        "search_no_results": "I couldn't find any information about '{query}' on Wikipedia.",
        "search_error": "My search connection failed while looking up '{query}'.",
        "devices_found": "queried active devices. Found {count} device(s).",
        "task_dispatched": "Task dispatched to {device_id}.",
        "broadcast_success": "Broadcasted task to all devices.",
        "message_sent": "Message sent to {target_id}.",
        "playwright_success": "I have executed the Playwright script. Status: Success.",
        "playwright_failed": "I have executed the Playwright script. Status: Failed.",
        "playwright_timeout": "Timeout of {timeout}s exceeded while running the automation script.",
        "playwright_exec_error": "Failed to execute the automation script: {error}",
        "logic_missing": "The tool '{tool_name}' is registered but its execution logic is missing in the engine.",
        "not_sure": "I'm not sure what to do."
    },
    "zh": {
        "tool_not_registered": "我想执行 {tool_name}，但它不在我的工具注册表中。",
        "escalate_human": "我已通知主人来协助您。原因：{reason}。",
        "log_not_found": "在 {log_path} 未找到日志文件",
        "read_logs_success": "成功读取日志。",
        "metrics_retrieved": "系统指标已获取。",
        "db_stats_retrieved": "数据库统计信息已获取。",
        "db_summary": "数据库资产摘要：\n- 用户：{users}\n- 智能体配置：{agents}\n- 数字分身：{avatars}\n- 已注册 NanoMate 设备：{devices}",
        "weather_report": "当前天气状况：{weather_str}",
        "weather_error": "由于网络错误，我现在无法获取 {location} 的天气。",
        "search_results": "我在维基百科上找到了 {count} 条关于“{query}”的搜索结果。",
        "search_no_results": "我在维基百科上没找到关于“{query}”的信息。",
        "search_error": "在查询“{query}”时，我的搜索连接失败了。",
        "devices_found": "已查询活动设备。共发现 {count} 台设备。",
        "task_dispatched": "任务已分发至设备 {device_id}。",
        "broadcast_success": "任务已广播至所有设备。",
        "message_sent": "消息已发送至 {target_id}。",
        "playwright_success": "我已执行 Playwright 脚本。状态：成功。",
        "playwright_failed": "我已执行 Playwright 脚本。状态：失败。",
        "playwright_timeout": "运行自动化脚本时超过了 {timeout} 秒的超时限制。",
        "playwright_exec_error": "执行自动化脚本失败：{error}",
        "logic_missing": "工具“{tool_name}”已注册，但引擎中缺少其执行逻辑。",
        "not_sure": "我不确定该怎么做。"
    }
}

def get_message(key: str, lang: str = "en", **kwargs) -> str:
    """
    Retrieve a localized message template and format it with provided kwargs.
    Defaults to English if the language or key is not found.
    """
    lang_bundle = I18N_MESSAGES.get(lang, I18N_MESSAGES["en"])
    template = lang_bundle.get(key, I18N_MESSAGES["en"].get(key, key))
    try:
        return template.format(**kwargs)
    except Exception:
        return template
