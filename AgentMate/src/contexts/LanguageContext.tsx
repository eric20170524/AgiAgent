
import React, { createContext, useContext, useState, ReactNode } from 'react';

type Language = 'en' | 'zh';

interface LanguageContextType {
  language: Language;
  setLanguage: (lang: Language) => void;
  t: (key: string, params?: Record<string, string>) => string;
}

const translations: Record<string, Record<Language, string>> = {
  // Sidebar
  'appName': { en: 'Agent Mate', zh: '智能体伙伴' },
  'dashboard': { en: 'Dashboard', zh: '仪表盘' },
  'appSpace': { en: 'App Space', zh: '应用空间' },
  'resources': { en: 'My Resources', zh: '我的资源库' },
  'humans': { en: 'Agent Humans', zh: '智能分身' },
  'templates': { en: 'Templates', zh: '模板中心' },
  'settings': { en: 'Settings', zh: '设置' },
  'createAgent': { en: 'Create Agent', zh: '创建智能分身' },
  'platform': { en: 'Platform', zh: '平台' },
  'management': { en: 'Management', zh: '管理' },
  'inbox': { en: 'Inbox', zh: '收件箱' },
  'noMessages': { en: 'No messages yet.', zh: '暂无消息。' },
  'filterByAgent': { en: 'Filter by Agent', zh: '按智能体筛选' },
  'allAgents': { en: 'All Agents', zh: '全部智能体' },
  'hasLeaveMessage': { en: 'Message Left', zh: '有留言' },
  'visitor': { en: 'Visitor', zh: '访客' },
  'selectConversation': { en: 'Select a conversation to view details', zh: '选择一个对话查看详情' },
  'needsAction': { en: 'Needs Action', zh: '待处理' },
  'resolved': { en: 'Resolved', zh: '已处理' },
  'takeOver': { en: 'Take Over', zh: '人工接管' },
  'markAsResolved': { en: 'Mark as Resolved', zh: '标记为已处理' },
  'humanReply': { en: 'Reply as Human...', zh: '人工回复...' },
  'aiTakingOver': { en: 'AI is handling. Click to intervene.', zh: 'AI 托管中。点击介入。' },
  'chatAudit': { en: 'Chat Audit', zh: '聊天记录审查' },
  'auditDesc': { en: 'Review communication records of all users', zh: '审查所有用户的沟通记录' },
  'allUsers': { en: 'All Users', zh: '所有用户' },
  'needsReview': { en: 'Needs Review', zh: '需复核' },

  // HITL Auth
  'authApprove': { en: 'Approve', zh: '授权执行' },
  'authReject': { en: 'Reject', zh: '拒绝操作' },

// Dashboard
  'welcomeBack': { en: 'Welcome back, {name}', zh: '欢迎回来, {name}' },
  'subtitle': { en: 'Unleash your creativity with AI digital humans.', zh: '用智能分身释放你的创造力。' },
  'search': { en: 'Search resources...', zh: '搜索资源...' },
  'startCreating': { en: 'Start Creating', zh: '开始创建' },
  'recTemplates': { en: 'Recommended Templates', zh: '推荐模板' },
  'viewAll': { en: 'View All', zh: '查看全部' },
  'recentProjects': { en: 'Recent Projects', zh: '最近的项目' },
  'tableName': { en: 'Name', zh: '名称' },
  'tableType': { en: 'Type', zh: '类型' },
  'tableLastEdited': { en: 'Last Edited', zh: '最后编辑' },
  'tableStatus': { en: 'Status', zh: '状态' },
  'tableAction': { en: 'Action', zh: '操作' },
  'statusPublished': { en: 'Published', zh: '已发布' },
  'statusDraft': { en: 'Draft', zh: '草稿' },
  
  // Dashboard New (Phase 14/15)
  'recentChats': { en: 'Recent Chats', zh: '近期互动' },
  'noRecentChats': { en: 'No recent interactions. Start chatting with an agent!', zh: '暂无近期互动。去和智能分身聊聊吧！' },
  'goToMyAgents': { en: 'Go to My Agents', zh: '前往我的分身' },
  'starredAgents': { en: 'Starred Agents', zh: '星标分身' },
  'noStarredAgents': { en: "You haven't starred any agents yet.", zh: '你还没有星标过任何分身。' },
  'discover': { en: 'Discover', zh: '发现' },
  'discoverDesc': { en: 'Explore recommended agents from the community.', zh: '探索社区推荐的智能分身。' },
  
  // HumansPage New (Phase 14/15)
  'myAgents': { en: 'My Agents', zh: '我的分身' },
  'myAgentBadge': { en: 'My Agent', zh: '我的分身' },
  'searchAgents': { en: 'Search Agents...', zh: '搜索分身...' },
  'previewApp': { en: 'Preview App', zh: '预览应用' },
  'preview': { en: 'Preview', zh: '预览' },
  'share': { en: 'Share', zh: '分享' },
  'edit': { en: 'Edit', zh: '编辑' },
  'all': { en: 'All', zh: '全部' },

  // Gender & Status
  'Male': { en: 'Male', zh: '男' },
  'Female': { en: 'Female', zh: '女' },
  'male': { en: 'Male', zh: '男' },
  'female': { en: 'Female', zh: '女' },
  'New': { en: 'New', zh: '新增' },
  'Style': { en: 'Style', zh: '风格' },
  'Gender': { en: 'Gender', zh: '性别' },
  'Language': { en: 'Language', zh: '语种' },
  'Realistic': { en: 'Realistic', zh: '写实' },
  'Anime': { en: 'Anime', zh: '动漫' },
  'Business': { en: 'Business', zh: '商务' },
  'Casual': { en: 'Casual', zh: '休闲' },
  'langZh': { en: 'Chinese', zh: '中文' },
  'langEn': { en: 'English', zh: '英语' },

  // Editor Header
  'draft': { en: 'Draft', zh: '草稿' },
  'autoSaved': { en: 'Auto-saved', zh: '自动保存' },
  'saveDraft': { en: 'Save Draft', zh: '保存草稿' },
  'publishAgent': { en: 'Publish Agent', zh: '发布智能分身' },
  'missingAvatarAlert': { en: 'Please select an avatar before saving.', zh: '保存前请先选择一个形象。' },
  'missingVoiceAlert': { en: 'Please select a voice before saving.', zh: '保存前请先选择一个声音。' },

  // Tabs
  'tabPersona': { en: 'Persona & Knowledge', zh: '人设与知识' },
  'tabAppearance': { en: 'Appearance', zh: '形象' },
  'tabVoice': { en: 'Voice & Tone', zh: '声音与语气' },

  // Persona Tab
  'identityRole': { en: 'Identity & Role', zh: '身份与角色' },
  'identityDesc': { en: 'Define who your digital human is and how they should behave.', zh: '定义你的Agent是谁以及他们应该如何表现。' },
  'agentName': { en: 'Agent Name', zh: '智能分身名称' },
  'agentNamePlaceholder': { en: 'e.g., Sarah the Assistant', zh: '例如：助手 Sarah' },
  'roleDesc': { en: 'Role Description', zh: '角色描述' },
  'roleDescPlaceholder': { en: 'Short description of the agent\'s purpose...', zh: '简短描述智能分身的用途...' },
  'systemInstruction': { en: 'System Instruction (Prompt)', zh: '系统指令 (Prompt)' },
  'systemInstructionDesc': { en: 'This is the core "brain" of your agent. Be specific about tone, knowledge base, and limitations.', zh: '这是智能分身的核心“大脑”。请具体说明语气、知识库和限制。' },
  'optimizeAI': { en: 'Optimize with AI', zh: 'AI 优化' },
  'greeting': { en: 'Opening Greeting', zh: '开场白' },
  'greetingPlaceholder': { en: 'Hello! I\'m ready to help.', zh: '你好！我随时为你服务。' },
  'greetingCasualLabel': { en: 'Casual', zh: '休闲' },
  'greetingCasualText': { en: 'Hi there! How can I help you today?', zh: '你好！今天能为你做些什么呢？' },
  'greetingFormalLabel': { en: 'Formal', zh: '商务' },
  'greetingFormalText': { en: 'Hello. I am your assistant, ready to help.', zh: '您好。我是您的专属助理，随时准备为您提供协助。' },
  'greetingEnthusiasticLabel': { en: 'Enthusiastic', zh: '热情' },
  'greetingEnthusiasticText': { en: 'Hey! So great to see you! What are we doing today?', zh: '嗨！太高兴见到你了！我们今天要做点什么？' },

  // Authorized Devices (New)
  'authorizedDevices': { en: 'Authorized Devices (NanoMates)', zh: '授权端侧设备 (NanoMates)' },
  'authorizedDevicesDesc': { en: 'Select which edge devices this agent is allowed to access and command.', zh: '选择此智能分身允许访问和指挥的边缘设备。' },
  'noAvailableDevices': { en: 'No NanoMates available. Please add a device in the NanoMates page first.', zh: '暂无可用的 NanoMate。请先在端侧设备页面添加设备。' },
  'deviceStatusOnline': { en: 'Online', zh: '在线' },
  'deviceStatusOffline': { en: 'Offline', zh: '离线' },

  // Appearance Tab
  'avatarTitle': { en: 'Digital Human Avatar', zh: 'Agent形象' },
  'avatarDesc': { en: 'Select the 2D model (Live2D or Photo) that represents your agent.', zh: '选择代表你智能分身的 2D 模型（Live2D 或照片）。' },
  'filterAll': { en: 'All', zh: '全部' },
  'filterLive2D': { en: 'Live2D', zh: 'Live2D' },
  'filterPhoto': { en: 'Photo', zh: '照片Agent' },
  'filterRealistic': { en: 'Realistic', zh: '写实' },
  'filterAnime': { en: 'Anime', zh: '动漫' },
  'filterBusiness': { en: 'Business', zh: '商务' },
  'filterCasual': { en: 'Casual', zh: '休闲' },

  // Voice Tab
  'voiceTitle': { en: 'Voice & Tone', zh: '声音与语气' },
  'voiceDesc': { en: 'Choose a voice that matches your agent\'s personality.', zh: '选择符合智能分身个性的声音。' },
  'speechSettings': { en: 'Speech Settings', zh: '语音设置' },
  'speed': { en: 'Speed', zh: '语速' },
  'pitch': { en: 'Pitch', zh: '语调' },
  'voiceLanguage': { en: 'Voice Language', zh: '语音语种' },

  'voiceCloning': { en: 'Voice Cloning', zh: '声音克隆' },
  'cloneVoice': { en: 'Clone Voice', zh: '克隆声音' },
  'voiceCloningDesc': { en: 'Clone your own voice or upload a sample to create a unique voice.', zh: '克隆你自己的声音或上传样本以创建独特的声音。' },
  'record': { en: 'Record', zh: '录音' },
  'upload': { en: 'Upload Audio', zh: '上传音频' },
  'startRec': { en: 'Start Recording', zh: '开始录音' },
  'stopRec': { en: 'Stop Recording', zh: '停止录音' },
  'recording': { en: 'Recording...', zh: '正在录音...' },
  'cloning': { en: 'Cloning Voice...', zh: '正在克隆声音...' },
  'cloneSuccess': { en: 'Voice Cloned Successfully!', zh: '声音克隆成功！' },
  'customVoice': { en: 'Custom Voice', zh: '自定义声音' },

  // Preview
  'livePreview': { en: 'Live Preview', zh: '实时预览' },
  'previewFooter': { en: 'Powered by Gemini 2.5 Flash', zh: '由 Gemini 2.5 Flash 驱动' },
  'typeMessage': { en: 'Type a message...', zh: '输入消息...' },

  // Humans Manager Page (New)
  'tabImage': { en: 'Image', zh: '形象' },
  'tabTimbre': { en: 'Voice', zh: '音色' },
  'filterGender': { en: 'Gender', zh: '性别' },
  'filterEthnicity': { en: 'Ethnicity', zh: '族裔' },
  'filterColorScheme': { en: 'Color', zh: '色系' },
  'filterAge': { en: 'Age', zh: '年龄' },
  'filterStyle': { en: 'Style', zh: '风格' },
  'filterClothing': { en: 'Clothing', zh: '服装类型' },
  'filterLanguage': { en: 'Language', zh: '语种' },
  'filterScenario': { en: 'Scenario', zh: '应用场景' },
  'filterStyleChar': { en: 'Style Characteristics', zh: '风格特点' },
  'searchAvatar': { en: 'Enter avatar name', zh: '请输入形象名称' },
  'searchVoice': { en: 'Enter voice name', zh: '请输入音色名称' },
  'startPreview': { en: 'Start Preview', zh: '开始预览' },
  'injectVoice': { en: 'Inject Voice', zh: '注音' },
  'addNew': { en: 'Add New', zh: '新增' },
  'noVoiceInjected': { en: 'No Voice Injected', zh: '暂无注音' },
  'webReading': { en: 'Web Reading', zh: '网址朗读' },
  'webReadingDesc': { en: 'Read when URL appears', zh: '回复内容出现网址时，朗读' },
  'styleSweet': { en: 'Sweet & Cute', zh: '甜美可爱' },
  'stylePeaceful': { en: 'Natural & Peaceful', zh: '自然平和' },
  'stylePassionate': { en: 'Full & Passionate', zh: '饱满激昂' },
  'styleFormal': { en: 'Formal Official', zh: '正式官方' },
  'styleWarm': { en: 'Gentle & Warm', zh: '温柔亲切' },

  // Avatar Creation Modal
  'addNewAvatar': { en: 'Add New Avatar', zh: '添加新形象' },
  'live2dModel': { en: 'Live2D Model', zh: 'Live2D 模型' },
  'staticPhoto': { en: 'Static Photo', zh: '静态图片' },
  'avatarNameLabel': { en: 'Avatar Name', zh: '形象名称' },
  'avatarNamePlaceholder': { en: 'e.g. Hiyori, Cyber Girl', zh: '例如: Hiyori, Cyber Girl' },
  'styleLabel': { en: 'Style', zh: '风格' },
  'genderLabel': { en: 'Gender', zh: '性别' },
  'previewImageUrl': { en: 'Preview Image URL', zh: '预览图链接' },
  'photoImageUrl': { en: 'Photo Image URL', zh: '照片链接' },
  'imagePlaceholder': { en: 'https://... or /static/assets/...', zh: 'https://... 或 /static/assets/...' },
  'modelUrlLabel': { en: 'Model URL (.model3.json)', zh: '模型链接 (.model3.json)' },
  'nginxProxy': { en: 'Nginx Proxy supported', zh: '支持 Nginx 代理' },
  'modelUrlPlaceholder': { en: '/static/assets/your-model/your-model.model3.json', zh: '/static/assets/你的模型/你的模型.model3.json' },
  'localPathTip': { en: 'Tip: Local assets are proxied via Nginx on port 80. Use /static/assets/...', zh: '提示：本地资源已通过 Nginx 代理至 80 端口，请使用 /static/assets/... 路径' },
  'createAvatarBtn': { en: 'Create Avatar', zh: '创建形象' },
  'updateAvatarBtn': { en: 'Update Avatar', zh: '更新形象' },
  'editAvatar': { en: 'Edit Avatar', zh: '编辑形象' },
  'deleteAvatarConfirm': { en: 'Are you sure you want to delete this avatar?', zh: '确定要删除这个形象吗？' },
  'deleteAgentConfirm': { en: 'Are you sure you want to delete this agent?', zh: '确定要删除这个分身吗？' },
  'fillNameImage': { en: 'Please fill in Name and Image URL', zh: '请填写名称和图片链接' },
  'fillModelUrl': { en: 'Please fill in Model URL for Live2D', zh: '请填写 Live2D 模型的链接' },
  'createSuccess': { en: 'Avatar created successfully!', zh: '形象创建成功！' },
  'updateSuccess': { en: 'Avatar updated successfully!', zh: '形象更新成功！' },
  'deleteSuccess': { en: 'Avatar deleted successfully!', zh: '形象删除成功！' },
  'createFailed': { en: 'Failed to create avatar', zh: '形象创建失败' },
  'updateFailed': { en: 'Failed to update avatar', zh: '形象更新失败' },
  'deleteFailed': { en: 'Failed to delete avatar', zh: '形象删除失败' },

  // App Space
  'onlineAgent': { en: 'Online Agent', zh: '线上智能分身' },
  'offlineScreen': { en: 'Offline Screen', zh: '线下大屏' },
  'create': { en: 'Create', zh: '创建' },

  // Common
  'comingSoon': { en: 'This feature is coming soon.', zh: '此功能即将推出。' },
  'cancel': { en: 'Cancel', zh: '取消' },
  'save': { en: 'Save', zh: '保存' },
  'delete': { en: 'Delete', zh: '删除' },

  // NanoMates
  'nanomatesTitle': { en: 'NanoMates', zh: '端侧设备' },
  'nanomatesDesc': { en: 'Manage your edge devices and local agents.', zh: '管理您的边缘计算设备和本地智能体。' },
  'uploadPackage': { en: 'Upload NanoMate Client', zh: '上传 NanoMate 客户端' },
  'versionManagement': { en: 'Version Management', zh: '版本管理' },
  'enable': { en: 'Enable', zh: '启用' },
  'enabled': { en: 'Enabled', zh: '已启用' },
  'confirmDelete': { en: 'Are you sure you want to delete this package?', zh: '确定要删除这个包吗？' },
  'version': { en: 'Version', zh: '版本' },
  'uploadTime': { en: 'Upload Time', zh: '上传时间' },
  'action': { en: 'Action', zh: '操作' },
  'enableSuccess': { en: 'Package enabled successfully', zh: '包启用成功' },
  'downloadClient': { en: 'Download Client', zh: '下载客户端' },
  'windowsVersion': { en: 'Windows Version', zh: 'Windows 版本' },
  'macVersion': { en: 'Mac Version', zh: 'Mac 版本' },
  'clientVersion': { en: 'Version', zh: '版本号' },
  'fileToUpload': { en: 'Select File', zh: '选择安装包文件' },
  'uploadSuccess': { en: 'Upload successful!', zh: '上传成功！' },
  'uploading': { en: 'Uploading...', zh: '上传中...' },
  'addDevice': { en: 'Add Device', zh: '添加设备' },
  'newDevice': { en: 'New NanoMate Device', zh: '新增端侧设备' },
  'deviceIdInputPlaceholder': { en: 'Device ID (DID)', zh: '设备 ID (DID)' },
  'pairingPinPlaceholder': { en: '6-digit Pairing PIN', zh: '6位配对码 (Pairing PIN)' },
  'deviceNamePlaceholder': { en: 'Device Name (e.g., MacBook Pro)', zh: '设备名称 (例如: MacBook Pro)' },
  'statusOnline': { en: 'Online', zh: '在线' },
  'statusOffline': { en: 'Offline', zh: '离线' },
  'statusBusy': { en: 'Busy', zh: '忙碌' },
  'statusPending': { en: 'Pairing...', zh: '配对中...' },
  'statusPaired': { en: 'Paired', zh: '已配对' },
  'deviceId': { en: 'Device ID', zh: '设备 ID' },
  'tagsLabel': { en: 'Capability Tags', zh: '能力标签' },
  'tagsPlaceholder': { en: 'Tags (comma separated, e.g., printer, work_env)', zh: '标签 (逗号分隔，如: printer, work_env)' },
  'noTags': { en: 'No tags defined', zh: '暂无标签' },
  'noNanoMates': { en: 'No NanoMates found', zh: '未找到任何端侧设备' },
  'addDevicePrompt': { en: 'Add a device to start managing edge nodes.', zh: '添加一个设备以开始管理边缘节点。' },
  'deleteConfirm': { en: 'Are you sure you want to delete this NanoMate device?', zh: '确定要删除此端侧设备吗？' },

  // NanoMate Diagnostics
  'diagnose': { en: 'Diagnose', zh: '诊断' },
  'diagnosing': { en: 'Diagnosing...', zh: '诊断中...' },
  'diagnosticReport': { en: 'Diagnostic Report', zh: '诊断报告' },
  'checkRegistry': { en: 'Registry Check', zh: '注册状态检查' },
  'checkMQTT': { en: 'MQTT Connectivity', zh: 'MQTT 链路连通性' },
  'checkSystem': { en: 'System Status', zh: '系统负载自检' },
  'checkExecutor': { en: 'Task Executor', zh: '任务执行引擎' },
  'pass': { en: 'PASS', zh: '通过' },
  'fail': { en: 'FAIL', zh: '失败' },
  'latency': { en: 'Latency', zh: '时延' },
  'osVersion': { en: 'OS Version', zh: '操作系统' },
  'cpuCores': { en: 'CPU Cores', zh: 'CPU 核心数' },
  'diskUsage': { en: 'Disk Usage', zh: '磁盘占用' },
  'loadAvg': { en: 'Load Average', zh: '负载指数' },
  'deviceOffline': { en: 'Device is offline or unreachable.', zh: '设备离线或无法触达。' },
  'sendTestTask': { en: 'Send Test Task', zh: '发送测试任务' },
  'testTaskSent': { en: 'Test task dispatched.', zh: '测试任务已下发。' },
  'didMismatchTitle': { en: 'Device ID Mismatch', zh: '设备 ID 不匹配' },
  'didMismatchDesc': { en: 'The device reported a different ID than registered. This can happen after an update or if the config was changed.', zh: '设备报告的 ID 与注册 ID 不符。这可能发生在版本更新或配置更改后。' },

  // Auth
  'login': { en: 'Login', zh: '登录' },
  'register': { en: 'Register', zh: '注册' },
  'email': { en: 'Email', zh: '邮箱' },
  'phone': { en: 'Phone', zh: '手机号' },
  'password': { en: 'Password', zh: '密码' },
  'fullName': { en: 'Full Name', zh: '全名' },
  'loginDesc': { en: 'Log in to manage your agents.', zh: '登录以管理您的智能分身。' },
  'registerDesc': { en: 'Create an account to start your AI journey.', zh: '创建一个账户开始您的 AI 旅程。' },
  'noAccount': { en: "Don't have an account?", zh: '没有账号？' },
  'haveAccount': { en: 'Already have an account?', zh: '已有账号？' },
  'loginSuccess': { en: 'Login successful!', zh: '登录成功！' },
  'registerSuccess': { en: 'Registration successful!', zh: '注册成功！' },
  'loginFailed': { en: 'Login failed', zh: '登录失败' },
  'registerFailed': { en: 'Registration failed', zh: '注册失败' },
  'logout': { en: 'Logout', zh: '退出登录' },

  // Settings
  'userManagement': { en: 'User Management', zh: '用户管理' },
  'accountSettings': { en: 'Account Settings', zh: '账户设置' },
  'changePassword': { en: 'Change Password', zh: '修改密码' },
  'oldPassword': { en: 'Old Password', zh: '原密码' },
  'newPassword': { en: 'New Password', zh: '新密码' },
  'resetPassword': { en: 'Reset Password', zh: '重置密码' },
  'deactivate': { en: 'Deactivate', zh: '禁用' },
  'activate': { en: 'Activate', zh: '启用' },
  'role': { en: 'Role', zh: '角色' },
  'status': { en: 'Status', zh: '状态' },

  // VisitorCard
  'vcTitle': { en: "{name}'s Digital Twin", zh: "{name} 的数字孪生" },
  'vcSubtitle': { en: 'Powered by NanoMate OS', zh: '由 NanoMate OS 驱动' },
  'vcConnected': { en: 'Connected', zh: '已连接' },
  'vcDisconnected': { en: 'Disconnected', zh: '已断开' },
  'vcGreeting': { en: 'Say hello to my digital twin!', zh: '快来和我的数字孪生打个招呼吧！' },
  'vcActionLeaveMessage': { en: 'Leave a Message', zh: '给主人留言' },
  'vcLeaveMessageTitle': { en: 'Leave a message for master', zh: '给主人留言' },
  'vcLeaveMessagePlaceholder': { en: 'Please enter your message...', zh: '请输入您的留言内容...' },
  'vcCancel': { en: 'Cancel', zh: '取消' },
  'vcSubmit': { en: 'Submit', zh: '提交' },
  'vcActionRecent': { en: 'Recent Projects', zh: '查看最近项目' },
  'vcPlaceholder': { en: 'Chat with my digital twin...', zh: '和我的数字分身聊聊...' },
  'vcLoading': { en: 'Loading Digital Business Card...', zh: '正在加载数字名片...' },
  'wsDisconnectedAlert': { en: 'Connection lost, please refresh the page to try again.', zh: '连接已断开，请刷新页面重试。' },
  'voiceNotSupported': { en: 'Your browser does not support voice input. Please use Chrome, Edge or Safari 14.1+.', zh: '您的浏览器不支持语音输入功能，请使用 Chrome、Edge 或 Safari 14.1 以上版本。' },
  'voiceNetworkError': { en: 'Network error: Speech service is unreachable. (If you are using Chrome in China, you may need a proxy)', zh: '网络错误：语音识别服务不可达。(若您在国内使用 Chrome，可能需要代理才能访问谷歌语音服务)' },
  'voiceNotAllowedError': { en: 'Microphone access denied or system dictation is disabled. (Safari: Please enable Dictation in System Settings)', zh: '麦克风权限被拒绝，或系统未开启听写功能。(Safari用户请在系统设置中确保已开启“听写”)' },
  'listeningPlaceholder': { en: 'Listening...', zh: '正在聆听...' },
  'startVoice': { en: 'Start Voice Input', zh: '开始语音输入' },
  'stopVoice': { en: 'Stop Voice Input', zh: '停止语音输入' },

  // Providers Tab
  'llmProviders': { en: 'LLM Providers', zh: '大模型供应商' },
  'llmProvidersDesc': { en: 'Configure global LLM access for all users.', zh: '为所有平台用户配置全局大语言模型访问。' },
  'groupStandard': { en: 'Standard Providers', zh: '标准供应商' },
  'groupGateways': { en: 'Gateways', zh: '聚合网关' },
  'groupLocal': { en: 'Local / Custom', zh: '本地 / 自定义' },
  'apiKey': { en: 'API Key', zh: 'API 密钥' },
  'apiKeyPlaceholder': { en: 'Enter API Key', zh: '输入 API 密钥' },
  'apiBase': { en: 'Base URL', zh: '基础 URL' },
  'defaultPlaceholder': { en: 'Default', zh: '默认' },
  'defaultModelId': { en: 'Default Model ID', zh: '默认模型 ID' },
  'saveConfig': { en: 'Save Config', zh: '保存配置' },
  'setActive': { en: 'Set Active', zh: '设为激活' },
  'activeStatus': { en: 'Active', zh: '已激活' },
  'savedSuccessfully': { en: 'Saved successfully', zh: '保存成功' },
  'saveFailed': { en: 'Save failed', zh: '保存失败' },
  'activatedSuccessfully': { en: 'Activated {provider}', zh: '已激活 {provider}' },
  'activationFailed': { en: 'Activation failed', zh: '激活失败' },
  'failedToLoadProviders': { en: 'Failed to load providers', zh: '加载供应商失败' },
};

const LanguageContext = createContext<LanguageContextType | undefined>(undefined);

export const LanguageProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [language, setLanguage] = useState<Language>('zh'); // Default to Chinese

  const t = (key: string, params?: Record<string, string>): string => {
    let text = translations[key]?.[language] || key;
    if (params) {
      Object.entries(params).forEach(([k, v]) => {
        text = text.replace(`{${k}}`, v);
      });
    }
    return text;
  };

  return (
    <LanguageContext.Provider value={{ language, setLanguage, t }}>
      {children}
    </LanguageContext.Provider>
  );
};

export const useLanguage = () => {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error('useLanguage must be used within a LanguageProvider');
  }
  return context;
};
