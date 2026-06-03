import React, { createContext, useContext, useState, ReactNode } from 'react';

export type Locale = 'zh' | 'en';

interface Translations {
  [key: string]: string;
}

interface I18nContextType {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: string) => string;
}

const translations: Record<Locale, Translations> = {
  zh: {
    // App
    'app.chat': '对话',
    'app.dashboard': '仪表盘',
    'app.knowledgeBase': '知识库',
    'app.user': '用户',
    'app.email': '邮件',

    // Chat
    'chat.newChat': '新建对话',
    'chat.noMessages': '暂无消息',
    'chat.typing': '正在输入...',
    'chat.placeholder': '输入消息...',
    'chat.send': '发送',
    'chat.enterTip': '按 Enter 发送，Shift+Enter 换行',
    'chat.copy': '复制',
    'chat.copied': '已复制',
    'chat.delete': '删除',
    'chat.session': '个对话',
    'chat.sessions': '个对话',
    'chat.noMessagesTip': '暂无消息',
    'chat.defaultGreeting': '你好！我是 NanoMate，你的 AI 助手。有什么可以帮助你的吗？',
    'chat.thinking': '正在思考...',
    'chat.thoughtProcess': '思考过程',
    'chat.refresh': '刷新',
    'chat.noLogFiles': '未找到日志文件',
    'chat.openLog': '打开日志',
    'chat.onlyInDesktop': '打开日志文件功能仅在桌面端可用。',
    'chat.openLogError': '打开日志文件时出错：',
    'chat.terminalName': 'NanoMate PTY 终端',
    'chat.terminalNewSession': '新会话 (/new)',
    'chat.terminalClear': '清空缓冲',
    'chat.terminalReset': '重置终端',
    'chat.terminalCopy': '复制',
    'chat.terminalPaste': '粘贴',

    'chat.gatewayStatus': '网关状态',
    'chat.gatewayProcess': '网关进程',
    'chat.running': '运行中',
    'chat.stopped': '已停止',
    'chat.startGateway': '启动网关',
    'chat.stopGateway': '停止网关',
    'chat.startFailed': '启动失败',
    'chat.stopFailed': '停止失败',
    'chat.updateFailed': '更新失败',
    'chat.logs': '日志',
    'chat.providers': '供应商',
    'chat.openNativeLogs': '原生日志',
    'sidebar.newTask': '新建任务',
    'sidebar.search': '搜索',
    'sidebar.history': '任务记录',
    'sidebar.settings': '设置',
    'preview.title': '预览区域',
    'preview.process': '当前进程',
    'preview.files': '文件',
    'preview.empty': '暂无预览',
    // Error messages
    'error.connection': '抱歉，连接后端时遇到错误，请确保后端正在运行。',
    'error.failed': '获取响应失败',

    // Dashboard
    'dashboard.title': 'NanoMate 仪表盘',
    'dashboard.manage': '管理你的 AI 助手',
    'dashboard.refresh': '刷新',
    'dashboard.loading': '加载中...',

    // Dashboard tabs
    'tab.status': '状态',
    'tab.gateway': '网关',
    'tab.channels': '频道',
    'tab.cron': '定时任务',
    'tab.providers': '供应商',
    'tab.logs': '日志',

    // Status tab
    'status.config': '配置',
    'status.status': '状态',
    'status.configured': '已配置',
    'status.notConfigured': '未配置',
    'status.model': '模型',
    'status.notSet': '未设置',
    'status.providers': '供应商',
    'status.initialize': '初始化 NanoMate',
    'status.agent': 'Agent 控制',
    'status.gateway': '网关控制',
    'status.modelConfig': '模型配置',
    'status.provider': '供应商',
    'status.auto': '自动',
    'status.placeholder.model': '例如: anthropic/claude-3-7-sonnet-latest',
    'status.save': '保存',
    'status.pairing': '安全配对',
    'status.saving': '保存中...',
    'status.saveSuccess': '保存成功',
    'status.saveFailed': '保存失败',
    'status.agentRunning': '运行中',
    'status.agentStopped': '已停止',
    'status.start': '启动',
    'status.stop': '停止',
    'status.starting': '启动中...',
    'status.stopping': '停止中...',

    // Gateway tab
    'gateway.control': '网关控制',
    'gateway.running': '运行中',
    'gateway.stopped': '已停止',
    'gateway.pid': 'PID',
    'gateway.start': '启动',
    'gateway.stop': '停止',
    'gateway.starting': '启动中...',
    'gateway.stopping': '停止中...',
    'gateway.port': '默认端口',

    // Channels tab
    'channels.status': '频道状态',
    'channels.notConfigured': '未配置',
    'channels.configureTip': '请在 ~/.nanobot/config.json 中配置频道',
    'channels.configure': '配置',
    'channels.enabled': '启用',
    'channels.enable': '启用',
    'channels.disable': '禁用',
    'channels.connected': '已连接',
    'channels.disconnected': '未连接',
    'channels.save': '保存',
    'channels.saving': '保存中...',
    'channels.cancel': '取消',
    // Channel fields
    'channels.bridgeUrl': 'Bridge URL',
    'channels.bridgeToken': 'Bridge Token',
    'channels.botToken': 'Bot Token',
    'channels.proxy': '代理',
    'channels.replyToMessage': '回复消息',
    'channels.gatewayUrl': 'Gateway URL',
    'channels.appId': 'App ID',
    'channels.appSecret': 'App Secret',
    'channels.encryptKey': '加密密钥',
    'channels.verificationToken': '验证令牌',
    'channels.baseUrl': '基础URL',
    'channels.socketUrl': 'Socket URL',
    'channels.clawToken': 'Claw Token',
    'channels.agentUserId': 'Agent User ID',
    'channels.clientId': 'Client ID',
    'channels.clientSecret': 'Client Secret',
    'channels.appToken': 'App Token',
    'channels.imapHost': 'IMAP 服务器',
    'channels.imapPort': 'IMAP 端口',
    'channels.imapUsername': 'IMAP 用户名',
    'channels.imapPassword': 'IMAP 密码',
    'channels.smtpHost': 'SMTP 服务器',
    'channels.smtpPort': 'SMTP 端口',
    'channels.smtpUsername': 'SMTP 用户名',
    'channels.smtpPassword': 'SMTP 密码',
    'channels.fromAddress': '发件地址',
    'channels.userId': '用户 ID',
    // QQ
    'channels.secret': '密钥',
    'channels.appIdPlaceholder': '输入 App ID',
    // AgentMate
    'channels.broker': 'MQTT 服务器',
    'channels.port': '端口',
    'channels.username': '用户名',
    'channels.password': '密码',
    'channels.deviceId': '设备 ID',
    'channels.pairingPin': '配对码 (Pairing PIN)',
    'channels.pairingTip': '请在您的 AgentMate 云端后台添加设备时输入上述凭证完成绑定。',
    'channels.copySuccess': '复制成功',
    'channels.copyFailed': '复制失败',

    // Cron tab
    'cron.add': '添加任务',
    'cron.addJob': '添加定时任务',
    'cron.name': '名称',
    'cron.namePlaceholder': '任务名称',
    'cron.message': '消息',
    'cron.messagePlaceholder': '要发送的消息',
    'cron.every': '间隔（秒）',
    'cron.adding': '添加中...',
    'cron.cancel': '取消',
    'cron.scheduled': '计划任务',
    'cron.noJobs': '暂无计划任务',
    'cron.runNow': '立即运行',
    'cron.toggle': '切换',
    'cron.delete': '删除',

    // Providers tab
    'providers.gateway': '网关 (Gateway)',
    'providers.standard': '标准 (Standard)',
    'providers.local': '本地 (Local)',
    'providers.oauth': 'OAuth 供应商',
    'providers.oauthType': 'OAuth',
    'providers.oauthTip': 'OAuth 登录需要交互式浏览器，部分供应商可能需要通过 CLI 配置。',
    'providers.configure': '配置',
    'providers.save': '保存',
    'providers.saving': '保存中...',
    'providers.cancel': '取消',
    'providers.apiKey': 'API Key',
    'providers.vertexProject': 'Vertex Project ID',
    'providers.vertexProjectPlaceholder': '例如: my-cloud-project',
    'providers.vertexLocation': 'Vertex Location',
    'providers.vertexLocationPlaceholder': '例如: us-central1 (默认)',
    'providers.apiKeyPlaceholder': '输入 API Key',
    'providers.apiKeyMaskedPlaceholder': '已配置 (留空以保留，输入新值可覆盖)',
    'providers.apiBase': 'API Base URL',
    'providers.apiBasePlaceholder': '输入 API Base URL (可选)',
    'providers.model': '模型名称',
    'providers.modelPlaceholder': '例如: gpt-4o (可选)',
    'providers.configured': '已配置',
    'providers.notConfigured': '未配置',
    'providers.login': '登录',
    'providers.loggingIn': '登录中...',
    'providers.test': '测试连接',
    'providers.testing': '测试中...',
    'providers.testSuccess': '连接成功',
    'providers.testFailed': '连接失败',
    'providers.clear': '清除配置',
    'providers.clearConfirm': '确定要清除所有配置吗？此操作不可恢复。',
    'providers.clearConfirmTitle': '清除配置',
    'providers.clearConfirmMessage': '确定要清除此供应商的配置吗？清除后需要重新输入才能使用。',
    'providers.apiKeyPlaceholderConfigured': '已配置，留空以保留，输入新值覆盖',

    // Logs tab
    'logs.all': '全部',
    'logs.info': '信息',
    'logs.warn': '警告',
    'logs.error': '错误',
    'logs.debug': '调试',
    'logs.autoScroll': '自动滚动',
    'logs.addSample': '添加示例日志',
    'logs.clear': '清除',
    'logs.noLogs': '暂无日志，请查看后端日志文件或等待新日志产生。',
    'logs.total': '总计',
    'logs.allTypes': '全部类型',
    'logs.connected': '已连接',
    'logs.connecting': '连接中',
    'logs.disconnected': '已断开',
    'logs.refresh': '刷新历史',

    // Diagnostics
    'diagnostics.diagnose': '主动诊断连通性',
    'diagnostics.reportTitle': '云端连通性诊断报告',
    'diagnostics.diagnosing': '正在发起探测请求，请稍候...',
    'diagnostics.cloudConnection': '云端 AgentMate 连通性',
    'diagnostics.pass': '畅通 (Pass)',
    'diagnostics.failed': '连接失败 (Failed)',
    'diagnostics.latency': '往返时延 (RTT)',
    'diagnostics.cloudInfo': '云端节点信息',
    'diagnostics.service': '服务名称',
    'diagnostics.version': 'API 版本',

    // Language
    'lang.switch': '切换语言',
    'lang.zh': '中文',
    'lang.en': 'English',

    // Common
    'common.next': '下一步',
    'common.back': '上一步',

    // Setup Wizard
    'setup.title': 'NanoMate 快速配置向导',
    'setup.welcome': '欢迎使用 NanoMate！只需两步，即可开启您的 AI 助手之旅。',
    'setup.step1': '第一步：配置大模型',
    'setup.step1Desc': '选择一个供应商并填入 API Key，作为助手的大脑。',
    'setup.step2': '第二步：启动网关服务',
    'setup.step2Desc': '启动本地网关，让助手开始接收并执行指令。',
    'setup.activeModel': '当前活动模型',
    'setup.applyAndStart': '保存并启动网关',
    'setup.diagnose': '连通性测试',
    'setup.finish': '完成配置',
    'setup.skip': '稍后配置',
    'setup.pin': '配对码',
    'setup.did': '设备 ID',

    // Workspace / File Tree Right-click menu
    'workspace.openInFileManager': '打开所在文件夹',
    'workspace.openInTerminal': '在终端中打开',
    'workspace.runCommand': '执行终端命令...',
    'workspace.openFile': '打开文件',
    'workspace.runCommandTitle': '执行终端命令',
    'workspace.runCommandPlaceholder': '输入要在该目录下执行的命令，例如: npm run dev',
    'workspace.runCommandBtn': '执行',
    'workspace.runCommandCancel': '取消',
    'workspace.runCommandSuccess': '已发送到终端执行',
    'workspace.runCommandFailed': '执行终端命令失败：',
    'workspace.runCommandQuickSelect': '快捷命令：',

    // License
    'license.title': 'NanoMate 授权激活',
    'license.subtitle': '首次启动需要输入内测邀请码，以绑定您的设备',
    'license.machineCode': '您的机器指纹 (Machine Code)',
    'license.placeholder': '请输入 16 位邀请码 (例如: E1D2C3B4A5968770)',
    'license.activateBtn': '激活并进入应用',
    'license.activating': '正在与服务器通信，请稍候...',
    'license.invalidCode': '邀请码格式错误',
    'license.success': '激活成功！欢迎使用 NanoMate',
    'license.networkError': '连接授权服务器失败，请检查网络。',
    'license.helpText': '若未获得邀请码，请将机器指纹发送给管理员进行生成和绑定。',
  },
  en: {
    // App
    'app.chat': 'Chat',
    'app.dashboard': 'Dashboard',
    'app.knowledgeBase': 'Knowledge Base',
    'app.user': 'User',
    'app.email': 'Email',

    // Chat
    'chat.newChat': 'New Chat',
    'chat.noMessages': 'No messages',
    'chat.typing': 'Thinking...',
    'chat.placeholder': 'Type your message...',
    'chat.send': 'Send',
    'chat.enterTip': 'Press Enter to send, Shift+Enter for new line',
    'chat.copy': 'Copy',
    'chat.copied': 'Copied',
    'chat.delete': 'Delete',
    'chat.session': 'session',
    'chat.sessions': 'sessions',
    'chat.noMessagesTip': 'No messages',
    'chat.defaultGreeting': 'Hello! I am NanoMate, your AI assistant. How can I help you today?',
    'chat.thinking': 'Thinking...',
    'chat.thoughtProcess': 'Thought Process',
    'chat.refresh': 'Refresh',
    'chat.noLogFiles': 'No log files found',
    'chat.openLog': 'Open Log',
    'chat.onlyInDesktop': 'Log file opening is only available in the Native Desktop Application.',
    'chat.openLogError': 'Error opening log file: ',
    'chat.terminalName': 'NanoMate PTY Terminal',
    'chat.terminalNewSession': 'New Session (/new)',
    'chat.terminalClear': 'Clear Buffer',
    'chat.terminalReset': 'Reset Terminal',
    'chat.terminalCopy': 'Copy',
    'chat.terminalPaste': 'Paste',

    'chat.gatewayStatus': 'Gateway Status',
    'chat.gatewayProcess': 'Gateway Process',
    'chat.running': 'Running',
    'chat.stopped': 'Stopped',
    'chat.startGateway': 'Start Gateway',
    'chat.stopGateway': 'Stop Gateway',
    'chat.startFailed': 'Start Failed',
    'chat.stopFailed': 'Stop Failed',
    'chat.updateFailed': 'Update Failed',
    'chat.logs': 'Logs',
    'chat.providers': 'Providers',
    'chat.openNativeLogs': 'Native Logs',
    'sidebar.newTask': 'New Task',
    'sidebar.search': 'Search',
    'sidebar.history': 'Task History',
    'sidebar.settings': 'Settings',
    'preview.title': 'Preview Area',
    'preview.process': 'Current Process',
    'preview.files': 'Files',
    'preview.empty': 'No preview available',
    // Error messages
    'error.connection': 'Sorry, I encountered an error connecting to the backend. Please make sure the backend is running.',
    'error.failed': 'Error: Failed to get response',

    // Dashboard
    'dashboard.title': 'NanoMate Dashboard',
    'dashboard.manage': 'Manage your AI assistant',
    'dashboard.refresh': 'Refresh',
    'dashboard.loading': 'Loading...',

    // Dashboard tabs
    'tab.status': 'Status',
    'tab.gateway': 'Gateway',
    'tab.channels': 'Channels',
    'tab.cron': 'Cron Jobs',
    'tab.providers': 'Providers',
    'tab.logs': 'Logs',

    // Status tab
    'status.config': 'Configuration',
    'status.status': 'Status',
    'status.configured': 'Configured',
    'status.notConfigured': 'Not Configured',
    'status.model': 'Model',
    'status.notSet': 'Not set',
    'status.providers': 'Providers',
    'status.initialize': 'Initialize NanoMate',
    'status.agent': 'Agent Control',
    'status.gateway': 'Gateway Control',
    'status.modelConfig': 'Model Config',
    'status.provider': 'Provider',
    'status.auto': 'Auto',
    'status.placeholder.model': 'e.g. anthropic/claude-3-7-sonnet-latest',
    'status.save': 'Save',
    'status.pairing': 'Security Pairing',
    'status.saving': 'Saving...',
    'status.saveSuccess': 'Saved successfully',
    'status.saveFailed': 'Save failed',
    'status.agentRunning': 'Running',
    'status.agentStopped': 'Stopped',
    'status.start': 'Start',
    'status.stop': 'Stop',
    'status.starting': 'Starting...',
    'status.stopping': 'Stopping...',

    // Gateway tab
    'gateway.control': 'Gateway Control',
    'gateway.running': 'Running',
    'gateway.stopped': 'Stopped',
    'gateway.pid': 'PID',
    'gateway.start': 'Start',
    'gateway.stop': 'Stop',
    'gateway.starting': 'Starting...',
    'gateway.stopping': 'Stopping...',
    'gateway.port': 'Default port',

    // Channels tab
    'channels.status': 'Channel Status',
    'channels.notConfigured': 'Not configured',
    'channels.configureTip': 'Configure channels in ~/.nanobot/config.json',
    'channels.configure': 'Configure',
    'channels.enabled': 'Enabled',
    'channels.enable': 'Enable',
    'channels.disable': 'Disable',
    'channels.connected': 'Connected',
    'channels.disconnected': 'Disconnected',
    'channels.save': 'Save',
    'channels.saving': 'Saving...',
    'channels.cancel': 'Cancel',
    // Channel fields
    'channels.bridgeUrl': 'Bridge URL',
    'channels.bridgeToken': 'Bridge Token',
    'channels.botToken': 'Bot Token',
    'channels.proxy': 'Proxy',
    'channels.replyToMessage': 'Reply to Message',
    'channels.gatewayUrl': 'Gateway URL',
    'channels.appId': 'App ID',
    'channels.appSecret': 'App Secret',
    'channels.encryptKey': 'Encrypt Key',
    'channels.verificationToken': 'Verification Token',
    'channels.baseUrl': 'Base URL',
    'channels.socketUrl': 'Socket URL',
    'channels.clawToken': 'Claw Token',
    'channels.agentUserId': 'Agent User ID',
    'channels.clientId': 'Client ID',
    'channels.clientSecret': 'Client Secret',
    'channels.appToken': 'App Token',
    'channels.imapHost': 'IMAP Host',
    'channels.imapPort': 'IMAP Port',
    'channels.imapUsername': 'IMAP Username',
    'channels.imapPassword': 'IMAP Password',
    'channels.smtpHost': 'SMTP Host',
    'channels.smtpPort': 'SMTP Port',
    'channels.smtpUsername': 'SMTP Username',
    'channels.smtpPassword': 'SMTP Password',
    'channels.fromAddress': 'From Address',
    'channels.userId': 'User ID',
    // QQ
    'channels.secret': 'Secret',
    'channels.appIdPlaceholder': 'Enter App ID',
    // AgentMate
    'channels.broker': 'MQTT Broker',
    'channels.port': 'Port',
    'channels.username': 'Username',
    'channels.password': 'Password',
    'channels.deviceId': 'Device ID',
    'channels.pairingPin': 'Pairing PIN',
    'channels.pairingTip': 'Please enter these credentials when adding a device in your AgentMate Cloud Dashboard to complete the binding.',
    'channels.copySuccess': 'Copied successfully',
    'channels.copyFailed': 'Failed to copy',

    // Cron tab
    'cron.add': 'Add Job',
    'cron.addJob': 'Add Cron Job',
    'cron.name': 'Name',
    'cron.namePlaceholder': 'Job name',
    'cron.message': 'Message',
    'cron.messagePlaceholder': 'Message to send',
    'cron.every': 'Every (seconds)',
    'cron.adding': 'Adding...',
    'cron.cancel': 'Cancel',
    'cron.scheduled': 'Scheduled Jobs',
    'cron.noJobs': 'No scheduled jobs',
    'cron.runNow': 'Run now',
    'cron.toggle': 'Toggle',
    'cron.delete': 'Delete',

    // Providers tab
    'providers.gateway': 'Gateway',
    'providers.standard': 'Standard',
    'providers.local': 'Local',
    'providers.oauth': 'OAuth Providers',
    'providers.oauthType': 'OAuth',
    'providers.oauthTip': 'Note: OAuth login requires interactive browser. Some providers may need to be configured via CLI.',
    'providers.configure': 'Configure',
    'providers.save': 'Save',
    'providers.saving': 'Saving...',
    'providers.cancel': 'Cancel',
    'providers.apiKey': 'API Key',
    'providers.vertexProject': 'Vertex Project ID',
    'providers.vertexProjectPlaceholder': 'e.g. my-cloud-project',
    'providers.vertexLocation': 'Vertex Location',
    'providers.vertexLocationPlaceholder': 'e.g. us-central1 (default)',
    'providers.apiKeyPlaceholder': 'Enter API Key',
    'providers.apiBase': 'API Base URL',
    'providers.apiBasePlaceholder': 'Enter API Base URL (optional)',
    'providers.model': 'Model Name',
    'providers.modelPlaceholder': 'e.g. gpt-4o (optional)',
    'providers.configured': 'Configured',
    'providers.notConfigured': 'Not configured',
    'providers.login': 'Login',
    'providers.loggingIn': 'Logging in...',
    'providers.test': 'Test Connection',
    'providers.testing': 'Testing...',
    'providers.testSuccess': 'Connection successful',
    'providers.testFailed': 'Connection failed',
    'providers.clear': 'Clear Config',
    'providers.clearConfirm': 'Are you sure you want to clear all configuration? This cannot be undone.',
    'providers.clearConfirmTitle': 'Clear Configuration',
    'providers.clearConfirmMessage': 'Are you sure you want to clear this provider configuration? You will need to re-enter to use it.',
    'providers.apiKeyPlaceholderConfigured': 'Configured, leave empty to keep, enter new value to overwrite',

    // Logs tab
    'logs.all': 'All Logs',
    'logs.info': 'Info',
    'logs.warn': 'Warning',
    'logs.error': 'Error',
    'logs.debug': 'Debug',
    'logs.autoScroll': 'Auto scroll',
    'logs.addSample': 'Add Sample Logs',
    'logs.clear': 'Clear',
    'logs.noLogs': 'No logs yet. Check backend log files or wait for new logs.',
    'logs.total': 'Total',
    'logs.allTypes': 'All Types',
    'logs.connected': 'Connected',
    'logs.connecting': 'Connecting',
    'logs.disconnected': 'Disconnected',
    'logs.refresh': 'Refresh History',

    // Diagnostics
    'diagnostics.diagnose': 'Diagnose Connectivity',
    'diagnostics.reportTitle': 'Cloud Connectivity Report',
    'diagnostics.diagnosing': 'Sending probe request, please wait...',
    'diagnostics.cloudConnection': 'AgentMate Cloud Connection',
    'diagnostics.pass': 'Pass',
    'diagnostics.failed': 'Failed',
    'diagnostics.latency': 'Round-trip Time (RTT)',
    'diagnostics.cloudInfo': 'Cloud Node Info',
    'diagnostics.service': 'Service Name',
    'diagnostics.version': 'API Version',
    'diagnostics.statusMismatchTitle': 'Probe successful, but channel disconnected',
    'diagnostics.statusMismatchDesc': 'This usually happens if you modified the config without restarting the gateway, or the channel is disabled. Please ensure it is enabled and restart the gateway.',

    // Language
    'lang.switch': 'Switch Language',
    'lang.zh': '中文',
    'lang.en': 'English',

    // Common
    'common.next': 'Next',
    'common.back': 'Back',

    // Setup Wizard
    'setup.title': 'NanoMate Quick Setup Wizard',
    'setup.welcome': 'Welcome to NanoMate! Get your AI assistant ready in just two steps.',
    'setup.step1': 'Step 1: LLM Configuration',
    'setup.step1Desc': 'Select a provider and enter your API Key to power your assistant.',
    'setup.step2': 'Step 2: Launch Gateway',
    'setup.step2Desc': 'Start the local gateway to begin receiving and executing tasks.',
    'setup.activeModel': 'Active Model',
    'setup.applyAndStart': 'Save & Start Gateway',
    'setup.diagnose': 'Test Connectivity',
    'setup.finish': 'Finish Setup',
    'setup.skip': 'Setup Later',
    'setup.pin': 'Pairing PIN',
    'setup.did': 'Device ID',

    // Workspace / File Tree Right-click menu
    'workspace.openInFileManager': 'Reveal in Finder/File Explorer',
    'workspace.openInTerminal': 'Open in Terminal',
    'workspace.runCommand': 'Run Terminal Command...',
    'workspace.openFile': 'Open File',
    'workspace.runCommandTitle': 'Run Terminal Command',
    'workspace.runCommandPlaceholder': 'Enter command to execute in this directory, e.g. npm run dev',
    'workspace.runCommandBtn': 'Execute',
    'workspace.runCommandCancel': 'Cancel',
    'workspace.runCommandSuccess': 'Command sent to terminal',
    'workspace.runCommandFailed': 'Failed to execute command: ',
    'workspace.runCommandQuickSelect': 'Quick commands: ',

    // License
    'license.title': 'NanoMate Activation',
    'license.subtitle': 'Initial startup requires an authorization code to bind your device.',
    'license.machineCode': 'Your Machine Fingerprint (Machine Code)',
    'license.placeholder': 'Enter 16-character license code (e.g. E1D2C3B4A5968770)',
    'license.activateBtn': 'Activate and Launch',
    'license.activating': 'Activating, please wait...',
    'license.invalidCode': 'Invalid license code format',
    'license.success': 'Activation successful! Welcome to NanoMate.',
    'license.networkError': 'Failed to connect to license server, please check network.',
    'license.helpText': 'If you do not have a license code, please send your Machine Code to the administrator to generate and bind.',
  }
};

const I18nContext = createContext<I18nContextType | undefined>(undefined);

const STORAGE_KEY = 'nanomate_locale';

export const I18nProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [locale, setLocaleState] = useState<Locale>(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === 'zh' || saved === 'en') {
      return saved;
    }
    return 'zh'; // 默认中文
  });

  const setLocale = (newLocale: Locale) => {
    setLocaleState(newLocale);
    localStorage.setItem(STORAGE_KEY, newLocale);
  };

  const t = (key: string): string => {
    return translations[locale][key] || key;
  };

  return (
    <I18nContext.Provider value={{ locale, setLocale, t }}>
      {children}
    </I18nContext.Provider>
  );
};

export const useI18n = (): I18nContextType => {
  const context = useContext(I18nContext);
  if (!context) {
    throw new Error('useI18n must be used within an I18nProvider');
  }
  return context;
};

