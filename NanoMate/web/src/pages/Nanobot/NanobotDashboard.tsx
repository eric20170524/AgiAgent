import React, { useState, useEffect } from 'react';
import { Bot, Clock, Key, RefreshCw, Check, AlertCircle, Edit2, Save, Wifi, Trash2, Plus, Play, Copy, Activity, ShieldCheck, CheckCircle, XCircle, Wand2, Settings, Gauge, FileText, ExternalLink, Loader2, Square } from 'lucide-react';
import { nanobotApi, NanobotStatus, ChannelStatus, CronJob, CronAddRequest, ChannelConfig, GatewayStatus } from '../../services/nanobotService';
import { useI18n } from '../../i18n';
import SetupGuide from './components/SetupGuide';


// ============== 日志类型 ==============

const NanobotDashboard: React.FC = () => {
  const { t } = useI18n();
  const [activeTab, setActiveTab] = useState<'channels' | 'cron' | 'providers' | 'gateway' | 'logs'>('cron');
  const [status, setStatus] = useState<NanobotStatus | null>(null);
  const [channelsStatus, setChannelsStatus] = useState<ChannelStatus | null>(null);
  const [cronJobs, setCronJobs] = useState<CronJob[]>([]);
  const [loading, setLoading] = useState(false);
  const [showSetup, setShowSetup] = useState(false);
  const [hasCheckedSetup, setHasCheckedSetup] = useState(false);

  const [gatewayStatus, setGatewayStatus] = useState<GatewayStatus | null>(null);
  const [panelLoading, setPanelLoading] = useState(false);
  const [logFiles, setLogFiles] = useState<Array<{ name: string, path: string, size: number, modified: number }>>([]);
  const [gatewayStarting, setGatewayStarting] = useState(false);
  const [gatewayStopping, setGatewayStopping] = useState(false);
  const [agentConfig, setAgentConfig] = useState<{ provider: string } | null>(null);

  const fetchPanelData = async () => {
    try {
      setPanelLoading(true);
      if (activeTab === 'gateway') {
        const gwStatus = await nanobotApi.getGatewayStatus();
        setGatewayStatus(gwStatus);
        const config = await nanobotApi.getAgentConfig();
        setAgentConfig(config);
      } else if (activeTab === 'logs') {
        const res = await nanobotApi.getLogFiles();
        if (res && res.files) {
          setLogFiles(res.files);
        }
      }
    } catch (error) {
      console.error('Failed to fetch panel data:', error);
    } finally {
      setPanelLoading(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'gateway' || activeTab === 'logs') {
      fetchPanelData();
    }
    if (activeTab === 'gateway') {
      const interval = setInterval(() => {
        fetchPanelData();
      }, 5000);
      return () => clearInterval(interval);
    }
  }, [activeTab]);

  const handleStartGateway = async () => {
    try {
      setGatewayStarting(true);
      await nanobotApi.startGateway();
      await fetchPanelData();
    } catch (error) {
      console.error('Failed to start gateway:', error);
      alert(t('chat.startFailed'));
    } finally {
      setGatewayStarting(false);
    }
  };

  const handleStopGateway = async () => {
    try {
      setGatewayStopping(true);
      await nanobotApi.stopGateway();
      await fetchPanelData();
    } catch (error) {
      console.error('Failed to stop gateway:', error);
      alert(t('chat.stopFailed'));
    } finally {
      setGatewayStopping(false);
    }
  };

  const handleProviderChange = async (providerId: string) => {
    try {
      setPanelLoading(true);
      const configUpdate: { provider: string; model?: string } = { provider: providerId };

      const defaultModelMap: Record<string, string> = {
        anthropic: 'anthropic/claude-3-7-sonnet-latest',
        openai: 'gpt-4o',
        gemini: 'gemini/gemini-3-flash-preview',
        deepseek: 'deepseek-v4-flash',
        zhipu: 'zhipu/glm-4-plus',
        dashscope: 'dashscope/qwen-max',
        moonshot: 'moonshot/moonshot-v1-32k',
        minimax: 'MiniMax-M2.7',
        volcengine: 'volcengine/ep-20250212170347-vw5d2',
      };

      try {
        const providerConfig = await nanobotApi.getProviderConfig(providerId);
        if (providerConfig && providerConfig.model) {
          configUpdate.model = providerConfig.model;
        } else if (defaultModelMap[providerId]) {
          configUpdate.model = defaultModelMap[providerId];
        }
      } catch (err) {
        console.warn(`Could not fetch config for provider ${providerId}:`, err);
        if (defaultModelMap[providerId]) {
          configUpdate.model = defaultModelMap[providerId];
        }
      }

      await nanobotApi.updateAgentConfig(configUpdate);
      await fetchPanelData();
    } catch (error) {
      console.error('Failed to update provider:', error);
      alert(t('chat.updateFailed'));
    } finally {
      setPanelLoading(false);
    }
  };

  const handleOpenLogFile = (path?: string) => {
    const win = window as any;
    if (win.pywebview && win.pywebview.api && win.pywebview.api.open_log_file) {
      win.pywebview.api.open_log_file(path || undefined).then((res: any) => {
        if (res.status === 'error') {
          alert(`${t('chat.openLogError')} ${res.error}`);
        }
      }).catch((e: any) => {
        console.error('Error calling PyWebView API:', e);
      });
    } else {
      alert(t('chat.onlyInDesktop'));
    }
  };

  // 加载数据
  const loadData = async () => {
    setLoading(true);
    try {
      const [statusData, channelsData, cronData] = await Promise.all([
        nanobotApi.getStatus(),
        nanobotApi.getChannelsStatus(),
        nanobotApi.getCronJobs(true),
      ]);
      setStatus(statusData);
      setChannelsStatus(channelsData);
      setCronJobs(cronData.jobs);

      // 首次加载且未配置 Provider 时，自动弹出向导
      if (!hasCheckedSetup && !statusData.configured) {
        setShowSetup(true);
      }
      setHasCheckedSetup(true);
    } catch (error) {
      console.error('Failed to load data:', error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  // Tab 配置
  const tabs = [
    { id: 'cron', label: t('tab.cron'), icon: Clock },
    { id: 'channels', label: t('tab.channels'), icon: Bot },
    { id: 'providers', label: t('tab.providers'), icon: Key },
    { id: 'gateway', label: t('chat.gatewayStatus'), icon: Gauge },
    { id: 'logs', label: t('chat.logs'), icon: FileText },
  ];

  return (
    <div className="flex flex-col h-full bg-slate-50">
      {/* 头部 */}
      <div className="bg-white border-b border-slate-200 px-6 py-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-xl flex items-center justify-center text-white">
              <Bot size={24} />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-800">{t('dashboard.title')}</h1>
              <p className="text-sm text-slate-500">{t('dashboard.manage')}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowSetup(true)}
              className="flex items-center gap-2 px-4 py-2 bg-indigo-50 text-indigo-600 hover:bg-indigo-100 rounded-lg transition-colors font-medium border border-indigo-100"
            >
              <Wand2 size={16} />
              {t('setup.title')}
            </button>
            <button
              onClick={() => setActiveTab('gateway')}
              className="flex items-center gap-2 px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg transition-colors font-medium border border-slate-200"
            >
              <Settings size={16} />
              {t('sidebar.settings')}
            </button>
            <button
              onClick={loadData}
              disabled={loading}
              className="flex items-center gap-2 px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg transition-colors"
            >
              <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
              {t('dashboard.refresh')}
            </button>
          </div>
        </div>
      </div>

      {/* Tab 导航 */}
      <div className="bg-white border-b border-slate-200 px-6">
        <div className="flex gap-1">
          {tabs.map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`flex items-center gap-2 px-4 py-3 text-sm font-medium border-b-2 transition-colors ${activeTab === tab.id
                  ? 'border-indigo-600 text-indigo-600'
                  : 'border-transparent text-slate-500 hover:text-slate-700'
                }`}
            >
              <tab.icon size={16} />
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* 内容区域 */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-4xl mx-auto">
          {activeTab === 'channels' && (
            <ChannelsTab
              status={channelsStatus}
              onRefresh={() => nanobotApi.getChannelsStatus().then(setChannelsStatus)}
            />
          )}
          {activeTab === 'cron' && (
            <CronTab
              jobs={cronJobs}
              onRefresh={() => nanobotApi.getCronJobs(true).then(r => setCronJobs(r.jobs))}
            />
          )}
          {activeTab === 'providers' && (
            <ProvidersTab
              status={status}
              onRefresh={() => nanobotApi.getStatus().then(setStatus)}
            />
          )}
          {activeTab === 'gateway' && (
            <GatewayTab
              gatewayStatus={gatewayStatus}
              gatewayStarting={gatewayStarting}
              gatewayStopping={gatewayStopping}
              agentConfig={agentConfig}
              panelLoading={panelLoading}
              onStartGateway={handleStartGateway}
              onStopGateway={handleStopGateway}
              onProviderChange={handleProviderChange}
            />
          )}
          {activeTab === 'logs' && (
            <LogsTab
              logFiles={logFiles}
              panelLoading={panelLoading}
              onRefresh={fetchPanelData}
              onOpenLogFile={handleOpenLogFile}
            />
          )}
        </div>
      </div>

      {showSetup && (
        <div className="fixed inset-0 z-50 animate-in fade-in duration-300">
          <SetupGuide
            onFinish={() => {
              setShowSetup(false);
              loadData();
            }}
            onSkip={() => setShowSetup(false)}
          />
        </div>
      )}
    </div>
  );
};



// ============== Channels Tab ==============

// 通道列表配置
const getChannelList = (t: (key: string) => string) => [
  { id: 'whatsapp', name: 'WhatsApp', icon: '💬' },
  { id: 'telegram', name: 'Telegram', icon: '✈️' },
  { id: 'discord', name: 'Discord', icon: '🎮' },
  { id: 'feishu', name: 'Feishu', icon: '📱' },
  { id: 'mochat', name: 'MoChat', icon: '💼' },
  { id: 'dingtalk', name: 'DingTalk', icon: '🔔' },
  { id: 'slack', name: 'Slack', icon: '💼' },
  { id: 'email', name: t('app.email'), icon: '📧' },
  { id: 'qq', name: 'QQ', icon: '🐧' },
  { id: 'agentmate', name: 'AgentMate', icon: '🤖' },
];

// 通道配置表单组件
const ChannelConfigForm: React.FC<{
  channelId: string;
  channelName: string;
  config: ChannelConfig | null;
  onSave: (config: Partial<ChannelConfig>) => Promise<void>;
  onCancel: () => void;
}> = ({ channelId, channelName, config, onSave, onCancel }) => {
  const { t } = useI18n();
  const [formData, setFormData] = useState<ChannelConfig>({
    enabled: config?.enabled ?? false,
    // WhatsApp
    bridge_url: config?.bridge_url ?? 'ws://localhost:3001',
    bridge_token: config?.bridge_token ?? '',
    allow_from: config?.allow_from ?? ['*'],
    // Telegram
    token: config?.token ?? '',
    proxy: config?.proxy ?? '',
    reply_to_message: config?.reply_to_message ?? false,
    // Discord
    gateway_url: config?.gateway_url ?? 'wss://gateway.discord.gg/?v=10&encoding=json',
    intents: config?.intents ?? 37377,
    // Feishu
    app_id: config?.app_id ?? '',
    app_secret: config?.app_secret ?? '',
    encrypt_key: config?.encrypt_key ?? '',
    verification_token: config?.verification_token ?? '',
    react_emoji: config?.react_emoji ?? 'THUMBSUP',
    // Mochat
    base_url: config?.base_url ?? 'https://mochat.io',
    socket_url: config?.socket_url ?? '',
    claw_token: config?.claw_token ?? '',
    agent_user_id: config?.agent_user_id ?? '',
    sessions: config?.sessions ?? [],
    panels: config?.panels ?? [],
    // DingTalk
    client_id: config?.client_id ?? '',
    client_secret: config?.client_secret ?? '',
    // Email
    imap_host: config?.imap_host ?? '',
    imap_port: config?.imap_port ?? 993,
    imap_username: config?.imap_username ?? '',
    imap_password: config?.imap_password ?? '',
    smtp_host: config?.smtp_host ?? '',
    smtp_port: config?.smtp_port ?? 587,
    smtp_username: config?.smtp_username ?? '',
    smtp_password: config?.smtp_password ?? '',
    from_address: config?.from_address ?? '',
    // Slack
    app_token: config?.app_token ?? '',
    bot_token: config?.bot_token ?? '',
    // QQ
    uin: config?.uin ?? '',
    password: config?.password ?? '',
    secret: config?.secret ?? '',
    // AgentMate
    broker: config?.broker ?? 'www.neosoul.me',
    port: config?.port ?? 1883,
    username: config?.username ?? '',
    use_tls: config?.use_tls ?? false,
    device_id: config?.device_id ?? '',
    pairing_info: config?.pairing_info,
  });
  const [saving, setSaving] = useState(false);
  const [copiedField, setCopiedField] = useState<string | null>(null);

  const handleCopy = (text: string, field: string) => {
    navigator.clipboard.writeText(text).then(() => {
      setCopiedField(field);
      setTimeout(() => setCopiedField(null), 2000);
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await onSave(formData);
    } finally {
      setSaving(false);
    }
  };

  const updateField = <K extends keyof ChannelConfig>(field: K, value: ChannelConfig[K]) => {
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  // 根据通道类型渲染不同的表单项
  const renderFields = () => {
    switch (channelId) {
      case 'whatsapp':
        return (
          <>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.bridgeUrl')}</label>
              <input
                type="text"
                value={formData.bridge_url}
                onChange={e => updateField('bridge_url', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.bridgeToken')}</label>
              <input
                type="password"
                value={formData.bridge_token}
                onChange={e => updateField('bridge_token', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </>
        );
      case 'telegram':
        return (
          <>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.botToken')}</label>
              <input
                type="password"
                value={formData.token}
                onChange={e => updateField('token', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.proxy')}</label>
              <input
                type="text"
                value={formData.proxy}
                onChange={e => updateField('proxy', e.target.value)}
                placeholder="http://127.0.0.1:7890"
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="reply_to_message"
                checked={formData.reply_to_message}
                onChange={e => updateField('reply_to_message', e.target.checked)}
                className="rounded border-slate-300"
              />
              <label htmlFor="reply_to_message" className="text-sm text-slate-700">{t('channels.replyToMessage')}</label>
            </div>
          </>
        );
      case 'discord':
        return (
          <>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.botToken')}</label>
              <input
                type="password"
                value={formData.token}
                onChange={e => updateField('token', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.gatewayUrl')}</label>
              <input
                type="text"
                value={formData.gateway_url}
                onChange={e => updateField('gateway_url', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </>
        );
      case 'feishu':
        return (
          <>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.appId')}</label>
              <input
                type="text"
                value={formData.app_id}
                onChange={e => updateField('app_id', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.appSecret')}</label>
              <input
                type="password"
                value={formData.app_secret}
                onChange={e => updateField('app_secret', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.encryptKey')}</label>
              <input
                type="text"
                value={formData.encrypt_key}
                onChange={e => updateField('encrypt_key', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.verificationToken')}</label>
              <input
                type="text"
                value={formData.verification_token}
                onChange={e => updateField('verification_token', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </>
        );
      case 'mochat':
        return (
          <>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.baseUrl')}</label>
              <input
                type="text"
                value={formData.base_url}
                onChange={e => updateField('base_url', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.socketUrl')}</label>
              <input
                type="text"
                value={formData.socket_url}
                onChange={e => updateField('socket_url', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.clawToken')}</label>
              <input
                type="password"
                value={formData.claw_token}
                onChange={e => updateField('claw_token', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.agentUserId')}</label>
              <input
                type="text"
                value={formData.agent_user_id}
                onChange={e => updateField('agent_user_id', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </>
        );
      case 'dingtalk':
        return (
          <>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.clientId')}</label>
              <input
                type="text"
                value={formData.client_id}
                onChange={e => updateField('client_id', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.clientSecret')}</label>
              <input
                type="password"
                value={formData.client_secret}
                onChange={e => updateField('client_secret', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </>
        );
      case 'slack':
        return (
          <>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.appToken')}</label>
              <input
                type="password"
                value={formData.app_token}
                onChange={e => updateField('app_token', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.botToken')}</label>
              <input
                type="password"
                value={formData.bot_token}
                onChange={e => updateField('bot_token', e.target.value)}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </>
        );
      case 'email':
        return (
          <>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.imapHost')}</label>
                <input
                  type="text"
                  value={formData.imap_host}
                  onChange={e => updateField('imap_host', e.target.value)}
                  placeholder="imap.example.com"
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.imapPort')}</label>
                <input
                  type="number"
                  value={formData.imap_port}
                  onChange={e => updateField('imap_port', parseInt(e.target.value))}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.imapUsername')}</label>
                <input
                  type="text"
                  value={formData.imap_username}
                  onChange={e => updateField('imap_username', e.target.value)}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.imapPassword')}</label>
                <input
                  type="password"
                  value={formData.imap_password}
                  onChange={e => updateField('imap_password', e.target.value)}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.smtpHost')}</label>
                <input
                  type="text"
                  value={formData.smtp_host}
                  onChange={e => updateField('smtp_host', e.target.value)}
                  placeholder="smtp.example.com"
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.smtpPort')}</label>
                <input
                  type="number"
                  value={formData.smtp_port}
                  onChange={e => updateField('smtp_port', parseInt(e.target.value))}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.smtpUsername')}</label>
                <input
                  type="text"
                  value={formData.smtp_username}
                  onChange={e => updateField('smtp_username', e.target.value)}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.smtpPassword')}</label>
                <input
                  type="password"
                  value={formData.smtp_password}
                  onChange={e => updateField('smtp_password', e.target.value)}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.fromAddress')}</label>
              <input
                type="email"
                value={formData.from_address}
                onChange={e => updateField('from_address', e.target.value)}
                placeholder="bot@example.com"
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </>
        );
      case 'qq':
        return (
          <>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.appId')}</label>
                <input
                  type="text"
                  value={formData.app_id}
                  onChange={e => updateField('app_id', e.target.value)}
                  placeholder={t('channels.appIdPlaceholder')}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.secret')}</label>
                <input
                  type="password"
                  value={formData.secret}
                  onChange={e => updateField('secret', e.target.value)}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
          </>
        );
      case 'agentmate':
        return (
          <>
            {formData.pairing_info && (
              <div className="bg-indigo-50 border border-indigo-100 rounded-lg p-4 mb-4">
                <h4 className="text-sm font-semibold text-indigo-900 mb-2 flex items-center gap-2">
                  <Key size={16} />
                  {t('status.config')} - {t('status.pairing')}
                </h4>
                <p className="text-xs text-indigo-700 mb-3">{t('channels.pairingTip')}</p>
                <div className="space-y-2">
                  <div className="flex items-center justify-between bg-white px-3 py-2 rounded border border-indigo-50">
                    <div>
                      <span className="text-xs text-slate-500 block">{t('channels.deviceId')} (DID)</span>
                      <code className="text-sm font-mono text-slate-800">{formData.pairing_info.device_id}</code>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleCopy(formData.pairing_info!.device_id, 'did')}
                      className="p-1.5 text-indigo-600 hover:bg-indigo-50 rounded transition-colors"
                      title={t('chat.copy')}
                    >
                      {copiedField === 'did' ? <Check size={16} className="text-green-500" /> : <Copy size={16} />}
                    </button>
                  </div>
                  <div className="flex items-center justify-between bg-white px-3 py-2 rounded border border-indigo-50">
                    <div>
                      <span className="text-xs text-slate-500 block">{t('channels.pairingPin')}</span>
                      <code className="text-sm font-mono font-bold text-indigo-700 tracking-widest">{formData.pairing_info.pairing_pin}</code>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleCopy(formData.pairing_info!.pairing_pin, 'pin')}
                      className="p-1.5 text-indigo-600 hover:bg-indigo-50 rounded transition-colors"
                      title={t('chat.copy')}
                    >
                      {copiedField === 'pin' ? <Check size={16} className="text-green-500" /> : <Copy size={16} />}
                    </button>
                  </div>
                </div>
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.broker')}</label>
                <input
                  type="text"
                  value={formData.broker}
                  onChange={e => updateField('broker', e.target.value)}
                  placeholder="www.neosoul.me"
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.port')}</label>
                <input
                  type="number"
                  value={formData.port}
                  onChange={e => updateField('port', parseInt(e.target.value))}
                  placeholder="1883"
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.username')}</label>
                <input
                  type="text"
                  value={formData.username}
                  onChange={e => updateField('username', e.target.value)}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">{t('channels.password')}</label>
                <input
                  type="password"
                  value={formData.password}
                  onChange={e => updateField('password', e.target.value)}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
          </>
        );
      default:
        return null;
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl w-full max-w-lg max-h-[80vh] overflow-y-auto m-4">
        <div className="p-6">
          <h3 className="text-lg font-semibold text-slate-800 mb-4">
            {t('channels.configure')}: {channelName}
          </h3>

          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Enabled Toggle */}
            <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg">
              <span className="font-medium text-slate-700">{t('channels.enabled')}</span>
              <button
                type="button"
                onClick={() => updateField('enabled', !formData.enabled)}
                className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${formData.enabled ? 'bg-green-600' : 'bg-slate-300'
                  }`}
              >
                <span
                  className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${formData.enabled ? 'translate-x-6' : 'translate-x-1'
                    }`}
                />
              </button>
            </div>

            {/* Channel-specific fields */}
            <div className="space-y-4">
              {renderFields()}
            </div>

            {/* Actions */}
            <div className="flex gap-2 pt-4">
              <button
                type="submit"
                disabled={saving}
                className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg transition-colors disabled:opacity-50"
              >
                <Save size={16} />
                {saving ? t('channels.saving') : t('channels.save')}
              </button>
              <button
                type="button"
                onClick={onCancel}
                className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg transition-colors"
              >
                {t('channels.cancel')}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};

const ChannelsTab: React.FC<{
  status: ChannelStatus | null;
  onRefresh: () => void;
}> = ({ status, onRefresh }) => {
  const { t } = useI18n();
  const channelList = getChannelList(t);
  const [editingChannel, setEditingChannel] = useState<string | null>(null);
  const [channelConfig, setChannelConfig] = useState<ChannelConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(false);
  const [saving, setSaving] = useState(false);
  const [copiedField, setCopiedField] = useState<string | null>(null);

  // Diagnostic State
  const [diagnosing, setDiagnosing] = useState(false);
  const [diagnosticResult, setDiagnosticResult] = useState<any>(null);
  const [showDiagnosticModal, setShowDiagnosticModal] = useState(false);

  const handleDiagnose = async () => {
    setDiagnosing(true);
    setShowDiagnosticModal(true);
    setDiagnosticResult(null);
    try {
      const result = await nanobotApi.probeAgentMate();
      setDiagnosticResult(result);
    } catch (error) {
      setDiagnosticResult({ status: 'error', error: String(error) });
    } finally {
      setDiagnosing(false);
    }
  };

  const handleCopy = (text: string, field: string) => {
    navigator.clipboard.writeText(text).then(() => {
      setCopiedField(field);
      setTimeout(() => setCopiedField(null), 2000);
    });
  };

  // Use saving state to avoid TypeScript warning
  useEffect(() => {
    if (saving) {
      // Saving in progress
    }
  }, [saving]);

  const handleEditChannel = async (channelId: string) => {
    setLoadingConfig(true);
    try {
      const config = await nanobotApi.getChannelConfig(channelId);
      setChannelConfig(config);
      setEditingChannel(channelId);
    } catch (error) {
      console.error('Failed to load channel config:', error);
    } finally {
      setLoadingConfig(false);
    }
  };

  const handleSaveConfig = async (config: Partial<ChannelConfig>) => {
    if (!editingChannel) return;
    setSaving(true);
    try {
      const isAgentMate = editingChannel === 'agentmate';
      await nanobotApi.updateChannelConfig(editingChannel, config);
      setEditingChannel(null);
      setChannelConfig(null);
      onRefresh(); // Refresh the channel statuses
      if (isAgentMate) {
        window.alert(t('channels.restartRequired'));
      }
    } catch (error) {
      console.error('Failed to save channel config:', error);
    } finally {
      setSaving(false);
    }
  };

  const handleToggleChannel = async (channelId: string, enabled: boolean) => {
    try {
      await nanobotApi.toggleChannel(channelId, enabled);
      onRefresh(); // Refresh the channel statuses
    } catch (error) {
      console.error('Failed to toggle channel:', error);
    }
  };

  const getChannelName = (channelId: string) => {
    const channel = channelList.find(c => c.id === channelId);
    return channel ? channel.name : channelId;
  };

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <h2 className="text-lg font-semibold text-slate-800 mb-4">{t('channels.status')}</h2>

        <div className="grid grid-cols-2 gap-3">
          {channelList.map(channel => {
            const channelStatus = status?.[channel.id];
            const isEnabled = channelStatus?.enabled ?? false;

            return (
              <div
                key={channel.id}
                className="flex items-center justify-between p-3 bg-slate-50 rounded-lg"
              >
                <div className="flex items-center gap-3">
                  <span className="text-lg">{channel.icon}</span>
                  <div className="flex flex-col">
                    <span className="font-medium text-slate-700">{channel.name}</span>
                    {isEnabled && channelStatus?.connected !== undefined && (
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className={`w-1.5 h-1.5 rounded-full ${channelStatus.connected ? 'bg-green-500' : 'bg-red-500'}`} />
                        <span className="text-xs text-slate-500">
                          {channelStatus.connected ? t('channels.connected') : t('channels.disconnected')}
                        </span>
                      </div>
                    )}
                    {channel.id === 'agentmate' && channelStatus?.user_id && (
                      <div className="mt-1 text-[10px] text-indigo-600 bg-indigo-50 px-1.5 py-0.5 rounded border border-indigo-100 w-fit font-mono max-w-[150px] truncate" title={channelStatus.user_id}>
                        {channelStatus.user_id}
                      </div>
                    )}
                    {channel.id === 'agentmate' && (channelStatus?.pairing_pin || channelStatus?.device_id) && (
                      <div className="mt-1 flex flex-col gap-1">
                        {channelStatus?.pairing_pin && (
                          <div className="flex items-center gap-1.5">
                            <div className="text-[10px] text-indigo-700 bg-indigo-50 px-1.5 py-0.5 rounded border border-indigo-200 font-bold font-mono">
                              {t('channels.pairingPin')}: {channelStatus.pairing_pin}
                            </div>
                            <button
                              onClick={() => handleCopy(channelStatus.pairing_pin!, 'pin-' + channel.id)}
                              className="p-1 text-slate-400 hover:text-indigo-600 transition-colors"
                              title={t('chat.copy')}
                            >
                              {copiedField === 'pin-' + channel.id ? <Check size={10} className="text-green-500" /> : <Copy size={10} />}
                            </button>
                          </div>
                        )}
                        {channelStatus?.device_id && (
                          <div className="flex items-center gap-1.5">
                            <div className="text-[10px] text-slate-600 bg-slate-50 px-1.5 py-0.5 rounded border border-slate-200 font-mono" title={channelStatus.device_id}>
                              {t('channels.deviceId')}: {channelStatus.device_id.substring(0, 12)}...
                            </div>
                            <button
                              onClick={() => handleCopy(channelStatus.device_id!, 'did-' + channel.id)}
                              className="p-1 text-slate-400 hover:text-indigo-600 transition-colors"
                              title={t('chat.copy')}
                            >
                              {copiedField === 'did-' + channel.id ? <Check size={10} className="text-green-500" /> : <Copy size={10} />}
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {channel.id === 'agentmate' && (
                    <button
                      onClick={handleDiagnose}
                      disabled={diagnosing || !isEnabled}
                      className={`p-1 rounded transition-colors ${diagnosing ? 'text-indigo-400 bg-indigo-50' : 'text-slate-500 hover:bg-indigo-50 hover:text-indigo-600 disabled:opacity-50'}`}
                      title={t('diagnostics.diagnose')}
                    >
                      <Activity size={14} className={diagnosing ? 'animate-pulse' : ''} />
                    </button>
                  )}
                  <button
                    onClick={() => handleToggleChannel(channel.id, !isEnabled)}
                    className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors ${isEnabled ? 'bg-green-600' : 'bg-slate-300'
                      }`}
                    title={isEnabled ? t('channels.disable') : t('channels.enable')}
                  >
                    <span
                      className={`inline-block h-3 w-3 transform rounded-full bg-white transition-transform ${isEnabled ? 'translate-x-5' : 'translate-x-1'
                        }`}
                    />
                  </button>
                  <button
                    onClick={() => handleEditChannel(channel.id)}
                    disabled={loadingConfig}
                    className="p-1 hover:bg-slate-200 rounded"
                    title={t('channels.configure')}
                  >
                    <Edit2 size={14} className="text-slate-500" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Diagnostic Modal */}
      {showDiagnosticModal && (
        <div className="fixed inset-0 bg-slate-900/50 flex items-center justify-center p-4 z-[60]">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md flex flex-col max-h-[90vh]">
            <div className="p-4 border-b border-slate-100 flex items-center justify-between">
              <h3 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
                <ShieldCheck className="text-indigo-600" size={20} />
                {t('diagnostics.reportTitle')}
              </h3>
              <button
                onClick={() => setShowDiagnosticModal(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                ×
              </button>
            </div>
            <div className="p-4 overflow-y-auto space-y-4">
              {diagnosing ? (
                <div className="flex flex-col items-center justify-center py-8">
                  <Activity className="animate-spin text-indigo-500 mb-4" size={32} />
                  <p className="text-slate-500 text-sm">{t('diagnostics.diagnosing')}</p>
                </div>
              ) : diagnosticResult ? (
                <div className="space-y-3">
                  {diagnosticResult.error ? (
                    <div className="bg-red-50 text-red-700 p-3 rounded-lg flex items-start gap-2 text-sm">
                      <XCircle size={16} className="mt-0.5 shrink-0" />
                      <div>
                        <p className="font-semibold">{t('diagnostics.failed')}</p>
                        <p className="mt-1 text-xs opacity-90">{diagnosticResult.error}</p>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg">
                        <span className="text-sm font-medium text-slate-700">{t('diagnostics.cloudConnection')}</span>
                        <span className="flex items-center gap-1 text-sm font-semibold text-green-600">
                          <CheckCircle size={16} /> {t('diagnostics.pass')}
                        </span>
                      </div>
                      <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg">
                        <span className="text-sm font-medium text-slate-700">{t('diagnostics.latency')}</span>
                        <span className="text-sm font-semibold text-slate-800">
                          {diagnosticResult.latency_ms} ms
                        </span>
                      </div>
                      {diagnosticResult.cloud_info && (
                        <div className="p-3 bg-slate-50 rounded-lg space-y-2">
                          <p className="text-sm font-medium text-slate-700 mb-2">{t('diagnostics.cloudInfo')}</p>
                          <div className="grid grid-cols-2 gap-2 text-xs">
                            <span className="text-slate-500">{t('diagnostics.service')}:</span>
                            <span className="font-medium text-slate-800 text-right">{diagnosticResult.cloud_info.service}</span>
                            <span className="text-slate-500">{t('diagnostics.version')}:</span>
                            <span className="font-medium text-slate-800 text-right">{diagnosticResult.cloud_info.version}</span>
                          </div>
                        </div>
                      )}
                      {status?.agentmate?.connected === false && (
                        <div className="p-3 bg-yellow-50 text-yellow-800 rounded-lg flex items-start gap-2">
                          <AlertCircle size={16} className="mt-0.5 shrink-0" />
                          <div>
                            <p className="font-semibold text-sm">{t('diagnostics.statusMismatchTitle')}</p>
                            <p className="mt-1 text-xs opacity-90">{t('diagnostics.statusMismatchDesc')}</p>
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </div>
              ) : null}
            </div>
            <div className="p-4 border-t border-slate-100 flex justify-end">
              <button
                onClick={() => setShowDiagnosticModal(false)}
                className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-sm font-medium transition-colors"
              >
                {t('common.close')}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Config Modal */}
      {editingChannel && (
        <ChannelConfigForm
          channelId={editingChannel}
          channelName={getChannelName(editingChannel)}
          config={channelConfig}
          onSave={handleSaveConfig}
          onCancel={() => {
            setEditingChannel(null);
            setChannelConfig(null);
          }}
        />
      )}
    </div>
  );
};

// ============== Cron Tab ==============

const CronTab: React.FC<{
  jobs: CronJob[];
  onRefresh: () => Promise<void>;
}> = ({ jobs, onRefresh }) => {
  const { t } = useI18n();
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState<CronAddRequest>({
    name: '',
    message: '',
    every: 3600,
  });
  const [adding, setAdding] = useState(false);

  const handleAdd = async () => {
    if (!form.name || !form.message) return;
    setAdding(true);
    try {
      await nanobotApi.addCronJob(form);
      await onRefresh();
      setShowAdd(false);
      setForm({ name: '', message: '', every: 3600 });
    } finally {
      setAdding(false);
    }
  };

  const handleDelete = async (id: string) => {
    await nanobotApi.removeCronJob(id);
    await onRefresh();
  };

  const handleToggle = async (id: string, currentEnabled: boolean) => {
    await nanobotApi.toggleCronJob(id, currentEnabled);
    await onRefresh();
  };

  const handleRun = async (id: string) => {
    await nanobotApi.runCronJob(id);
  };

  return (
    <div className="space-y-6">
      {/* 添加按钮 */}
      <div className="flex justify-end">
        <button
          onClick={() => setShowAdd(!showAdd)}
          className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg transition-colors"
        >
          <Plus size={16} />
          {t('cron.add')}
        </button>
      </div>

      {/* 添加表单 */}
      {showAdd && (
        <div className="bg-white rounded-xl border border-slate-200 p-6">
          <h3 className="text-lg font-semibold text-slate-800 mb-4">{t('cron.addJob')}</h3>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('cron.name')}</label>
              <input
                type="text"
                value={form.name}
                onChange={e => setForm({ ...form, name: e.target.value })}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                placeholder={t('cron.namePlaceholder')}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('cron.message')}</label>
              <textarea
                value={form.message}
                onChange={e => setForm({ ...form, message: e.target.value })}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                rows={3}
                placeholder={t('cron.messagePlaceholder')}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('cron.every')}</label>
              <input
                type="number"
                value={form.every}
                onChange={e => setForm({ ...form, every: parseInt(e.target.value) })}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div className="flex gap-2">
              <button
                onClick={handleAdd}
                disabled={adding || !form.name || !form.message}
                className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg transition-colors disabled:opacity-50"
              >
                {adding ? t('cron.adding') : t('cron.add')}
              </button>
              <button
                onClick={() => setShowAdd(false)}
                className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg transition-colors"
              >
                {t('cron.cancel')}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 任务列表 */}
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <h3 className="text-lg font-semibold text-slate-800 mb-4">{t('cron.scheduled')}</h3>

        {jobs.length === 0 ? (
          <p className="text-slate-400 text-center py-4">{t('cron.noJobs')}</p>
        ) : (
          <div className="space-y-2">
            {jobs.map(job => (
              <div
                key={job.id}
                className="flex items-center justify-between p-3 bg-slate-50 rounded-lg"
              >
                <div>
                  <p className="font-medium text-slate-700">{job.name}</p>
                  <p className="text-sm text-slate-400">{job.schedule}</p>
                </div>
                <div className="flex items-center gap-2">
                  <span className={`text-xs px-2 py-1 rounded ${job.status.includes('enabled') ? 'bg-green-100 text-green-700' : 'bg-slate-100 text-slate-500'
                    }`}>
                    {job.status}
                  </span>
                  <button
                    onClick={() => handleRun(job.id)}
                    className="p-1 hover:bg-slate-200 rounded"
                    title={t('cron.runNow')}
                  >
                    <Play size={14} className="text-slate-500" />
                  </button>
                  <button
                    onClick={() => handleToggle(job.id, job.status.includes('enabled'))}
                    className="p-1 hover:bg-slate-200 rounded"
                    title={t('cron.toggle')}
                  >
                    <RefreshCw size={14} className="text-slate-500" />
                  </button>
                  <button
                    onClick={() => handleDelete(job.id)}
                    className="p-1 hover:bg-red-100 rounded"
                    title={t('cron.delete')}
                  >
                    <Trash2 size={14} className="text-red-500" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

// ============== Providers Tab ==============

// 供应商分组配置
const getProviderGroups = (t: (key: string) => string) => [
  {
    id: 'gateway',
    name: t('providers.gateway'),
    providers: [
      { id: 'openrouter', name: 'OpenRouter', icon: '🌐', hasApiKey: true },
      { id: 'aihubmix', name: 'AiHubMix', icon: '🧩', hasApiKey: true },
      { id: 'siliconflow', name: 'SiliconFlow', icon: '💧', hasApiKey: true },
      { id: 'volcengine', name: 'VolcEngine', icon: '🌋', hasApiKey: true },
    ],
  },
  {
    id: 'standard',
    name: t('providers.standard'),
    providers: [
      { id: 'anthropic', name: 'Anthropic', icon: '🧠', hasApiKey: true },
      { id: 'openai', name: 'OpenAI', icon: '💬', hasApiKey: true },
      { id: 'deepseek', name: 'DeepSeek', icon: '🔍', hasApiKey: true },
      { id: 'gemini', name: 'Gemini', icon: '✨', hasApiKey: true },
      { id: 'vertexai', name: 'Vertex AI', icon: '☁️', hasApiKey: true },
      { id: 'zhipu', name: 'Zhipu AI', icon: '🦉', hasApiKey: true },
      { id: 'dashscope', name: 'DashScope', icon: '🐱', hasApiKey: true },
      { id: 'moonshot', name: 'Moonshot', icon: '🌙', hasApiKey: true },
      { id: 'minimax', name: 'MiniMax', icon: '📊', hasApiKey: true },
    ],
  },
  {
    id: 'local',
    name: t('providers.local'),
    providers: [
      { id: 'ollama', name: 'Ollama', icon: '🦙', hasApiKey: false },
      { id: 'vllm', name: 'vLLM/Local', icon: '🖥️', hasApiKey: true },
      { id: 'custom', name: 'Custom', icon: '⚙️', hasApiKey: true },
    ],
  },
  {
    id: 'oauth',
    name: t('providers.oauth'),
    providers: [
      { id: 'openai_codex', name: 'OpenAI Codex', icon: '📝', hasApiKey: false },
      { id: 'github_copilot', name: 'GitHub Copilot', icon: '🐙', hasApiKey: false },
    ],
  },
];

// 供应商配置表单组件
export const ProviderConfigForm: React.FC<{
  providerId: string;
  providerName: string;
  config: import('../../services/nanobotService').ProviderConfig | null;
  onSave: (config: import('../../services/nanobotService').ProviderUpdateRequest) => Promise<void>;
  onClear: () => Promise<void>;
  onCancel: () => void;
}> = ({ providerId, providerName, config, onSave, onClear, onCancel }) => {
  const { t } = useI18n();

  const getDefaultBase = (id: string) => {
    if (id === 'vllm') return 'http://localhost:8000/v1';
    if (id === 'custom') return 'http://localhost:1234/v1';
    if (id === 'ollama') return 'http://localhost:11434';
    return '';
  };

  const getDefaultModel = (id: string) => {
    if (id === 'vllm') return 'meta-llama/Meta-Llama-3-8B-Instruct';
    if (id === 'custom') return 'local-model';
    if (id === 'ollama') return 'qwen3.5:9b';
    return '';
  };

  const [formData, setFormData] = useState<import('../../services/nanobotService').ProviderUpdateRequest>({
    api_key: config?.api_key ?? '',
    api_base: config?.api_base || getDefaultBase(providerId),
    model: config?.model || getDefaultModel(providerId),
    extra_headers: config?.extra_headers ?? {},
  });
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ success: boolean; message: string } | null>(null);
  const [showClearConfirm, setShowClearConfirm] = useState(false);

  // 判断是否已配置（通过 config 是否有 api_key）
  const isConfigured = !!(config && config.api_key);

  useEffect(() => {
    setFormData({
      api_key: config?.api_key ?? '',
      api_base: config?.api_base || getDefaultBase(providerId),
      model: config?.model || getDefaultModel(providerId),
      extra_headers: config?.extra_headers ?? {},
    });
    setTestResult(null);
  }, [config, providerId]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setTestResult(null);
    try {
      await onSave(formData);
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const result = await nanobotApi.testProviderConnection(providerId, formData);
      setTestResult({
        success: result.success,
        message: result.success ? (result.message || t('providers.testSuccess')) : (result.error || t('providers.testFailed'))
      });
    } catch (error) {
      setTestResult({
        success: false,
        message: error instanceof Error ? error.message : t('providers.testFailed')
      });
    } finally {
      setTesting(false);
    }
  };

  const handleClear = async () => {
    setShowClearConfirm(false);
    try {
      await onClear();
    } catch (error) {
      console.error('Failed to clear provider config:', error);
    }
  };

  const updateField = (field: keyof import('../../services/nanobotService').ProviderUpdateRequest, value: string | undefined) => {
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl w-full max-w-lg m-4">
        <div className="p-6">
          <h3 className="text-lg font-semibold text-slate-800 mb-4">
            {t('providers.configure')}: {providerName}
          </h3>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{providerId === 'vertexai' ? t('providers.vertexProject') : t('providers.apiKey')}</label>
              <input
                type="password"
                value={formData.api_key}
                onChange={e => updateField('api_key', e.target.value)}
                placeholder={isConfigured ? t('providers.apiKeyPlaceholderConfigured') : (providerId === 'vertexai' ? t('providers.vertexProjectPlaceholder') : t('providers.apiKeyPlaceholder'))}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{providerId === 'vertexai' ? t('providers.vertexLocation') : t('providers.apiBase')}</label>
              <input
                type="text"
                value={formData.api_base}
                onChange={e => updateField('api_base', e.target.value)}
                placeholder={providerId === 'vertexai' ? t('providers.vertexLocationPlaceholder') : t('providers.apiBasePlaceholder')}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">{t('providers.model')}</label>
              <input
                type="text"
                value={formData.model}
                onChange={e => updateField('model', e.target.value)}
                placeholder={t('providers.modelPlaceholder')}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            {/* 测试连接结果 */}
            {testResult && (
              <div className={`p-3 rounded-lg text-sm ${testResult.success ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
                {testResult.success ? <Check size={16} className="inline mr-1" /> : <AlertCircle size={16} className="inline mr-1" />}
                {testResult.message}
              </div>
            )}

            <div className="flex gap-2 pt-4">
              <button
                type="submit"
                disabled={saving}
                className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg transition-colors disabled:opacity-50"
              >
                <Save size={16} />
                {saving ? t('providers.saving') : t('providers.save')}
              </button>
              <button
                type="button"
                onClick={handleTest}
                disabled={testing}
                className="px-4 py-2 bg-blue-100 hover:bg-blue-200 text-blue-700 rounded-lg transition-colors disabled:opacity-50"
                title={t('providers.test')}
              >
                {testing ? <RefreshCw size={16} className="animate-spin" /> : <Wifi size={16} />}
              </button>
              {isConfigured && (
                <button
                  type="button"
                  onClick={() => setShowClearConfirm(true)}
                  className="px-4 py-2 bg-red-100 hover:bg-red-200 text-red-700 rounded-lg transition-colors"
                  title={t('providers.clear')}
                >
                  <Trash2 size={16} />
                </button>
              )}
              <button
                type="button"
                onClick={onCancel}
                className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg transition-colors"
              >
                {t('providers.cancel')}
              </button>
            </div>
          </form>
        </div>
      </div>

      {/* 清除配置确认弹窗 */}
      {showClearConfirm && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-[60]">
          <div className="bg-white rounded-xl w-full max-w-sm m-4 p-6">
            <h3 className="text-lg font-semibold text-slate-800 mb-2">{t('providers.clearConfirmTitle')}</h3>
            <p className="text-sm text-slate-600 mb-4">{t('providers.clearConfirmMessage')}</p>
            <div className="flex gap-2 justify-end">
              <button
                onClick={() => setShowClearConfirm(false)}
                className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg transition-colors"
              >
                {t('providers.cancel')}
              </button>
              <button
                onClick={handleClear}
                className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-lg transition-colors"
              >
                {t('providers.clear')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

const ProvidersTab: React.FC<{ status: NanobotStatus | null; onRefresh?: () => void }> = ({ status: _status, onRefresh }) => {
  const { t } = useI18n();
  const [loggingIn, setLoggingIn] = useState<string | null>(null);
  const [editingProvider, setEditingProvider] = useState<string | null>(null);
  const [providerConfig, setProviderConfig] = useState<import('../../services/nanobotService').ProviderConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(false);

  const handleLogin = async (providerId: string) => {
    setLoggingIn(providerId);
    try {
      await nanobotApi.providerLogin(providerId);
    } finally {
      setLoggingIn(null);
    }
  };

  const handleEditProvider = async (providerId: string) => {
    setLoadingConfig(true);
    try {
      const config = await nanobotApi.getProviderConfig(providerId);
      setProviderConfig(config);
      setEditingProvider(providerId);
    } catch (error) {
      console.error('Failed to load provider config:', error);
    } finally {
      setLoadingConfig(false);
    }
  };

  const handleSaveConfig = async (config: import('../../services/nanobotService').ProviderUpdateRequest) => {
    if (!editingProvider) return;
    try {
      await nanobotApi.updateProviderConfig(editingProvider, config);
      setEditingProvider(null);
      setProviderConfig(null);
      // 刷新状态
      if (onRefresh) {
        onRefresh();
      }
    } catch (error) {
      console.error('Failed to save provider config:', error);
    }
  };

  const handleClearConfig = async () => {
    if (!editingProvider) return;
    try {
      await nanobotApi.clearProviderConfig(editingProvider);
      setEditingProvider(null);
      setProviderConfig(null);
      // 刷新状态
      if (onRefresh) {
        onRefresh();
      }
    } catch (error) {
      console.error('Failed to clear provider config:', error);
    }
  };

  const providerGroups = getProviderGroups(t);

  const getProviderName = (providerId: string) => {
    for (const group of providerGroups) {
      const provider = group.providers.find(p => p.id === providerId);
      if (provider) return provider.name;
    }
    return providerId;
  };

  return (
    <div className="space-y-6">
      {/* OAuth 登录部分 */}
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <h2 className="text-lg font-semibold text-slate-800 mb-4">{t('providers.oauth')}</h2>

        <div className="grid grid-cols-2 gap-3">
          {providerGroups
            .find(g => g.id === 'oauth')
            ?.providers.map(provider => (
              <div
                key={provider.id}
                className="flex items-center justify-between p-4 bg-slate-50 rounded-lg"
              >
                <div className="flex items-center gap-3">
                  <span className="text-xl">{provider.icon}</span>
                  <div>
                    <p className="font-medium text-slate-700">{provider.name}</p>
                    <p className="text-xs text-slate-400">{t('providers.oauthType')}</p>
                  </div>
                </div>

                <button
                  onClick={() => handleLogin(provider.id)}
                  disabled={loggingIn !== null}
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm transition-colors disabled:opacity-50"
                >
                  {loggingIn === provider.id ? t('providers.loggingIn') : t('providers.login')}
                </button>
              </div>
            ))}
        </div>
      </div>

      {/* API Key 配置部分 */}
      {providerGroups
        .filter(g => g.id !== 'oauth')
        .map(group => (
          <div key={group.id} className="bg-white rounded-xl border border-slate-200 p-6">
            <h2 className="text-lg font-semibold text-slate-800 mb-4">{group.name}</h2>

            <div className="grid grid-cols-2 gap-3">
              {group.providers.map(provider => {
                const providerStatus = _status?.providers?.[provider.id];
                const isConfigured = providerStatus || (providerConfig && providerConfig.api_key);

                return (
                  <div
                    key={provider.id}
                    className="flex items-center justify-between p-4 bg-slate-50 rounded-lg"
                  >
                    <div className="flex items-center gap-3">
                      <span className="text-xl">{provider.icon}</span>
                      <div>
                        <p className="font-medium text-slate-700">{provider.name}</p>
                        <p className="text-xs text-slate-400">
                          {isConfigured ? t('providers.configured') : t('providers.notConfigured')}
                        </p>
                      </div>
                    </div>
                    <button
                      onClick={() => handleEditProvider(provider.id)}
                      disabled={loadingConfig}
                      className="flex items-center gap-1 px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-sm transition-colors"
                    >
                      <Edit2 size={14} />
                      {t('providers.configure')}
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        ))}

      {/* 配置弹窗 */}
      {editingProvider && (
        <ProviderConfigForm
          providerId={editingProvider}
          providerName={getProviderName(editingProvider)}
          config={providerConfig}
          onSave={handleSaveConfig}
          onClear={handleClearConfig}
          onCancel={() => {
            setEditingProvider(null);
            setProviderConfig(null);
          }}
        />
      )}
    </div>
  );
};



// ============== Gateway Tab ==============

interface GatewayTabProps {
  gatewayStatus: GatewayStatus | null;
  gatewayStarting: boolean;
  gatewayStopping: boolean;
  agentConfig: { provider: string } | null;
  panelLoading: boolean;
  onStartGateway: () => Promise<void>;
  onStopGateway: () => Promise<void>;
  onProviderChange: (providerId: string) => Promise<void>;
}

const GatewayTab: React.FC<GatewayTabProps> = ({
  gatewayStatus,
  gatewayStarting,
  gatewayStopping,
  agentConfig,
  panelLoading,
  onStartGateway,
  onStopGateway,
  onProviderChange,
}) => {
  const { t } = useI18n();
  const providerGroups = getProviderGroups(t);

  return (
    <div className="space-y-6 relative">
      {panelLoading && (
        <div className="absolute top-0 right-0">
          <Loader2 size={16} className="text-slate-400 animate-spin" />
        </div>
      )}

      {/* Gateway Status Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-slate-800">{t('chat.gatewayProcess')}</h3>
            <p className="text-sm text-slate-500 mt-1">{t('chat.gatewayProcessDesc') || 'Manage and monitor the local agent gateway process'}</p>
          </div>
          {gatewayStatus?.running ? (
            <span className="flex items-center gap-1.5 text-xs font-medium text-green-600 bg-green-50 px-3 py-1.5 rounded-full border border-green-200">
              <span className="w-1.5 h-1.5 rounded-full bg-green-500 animate-pulse"></span>
              {t('chat.running')}
            </span>
          ) : (
            <span className="flex items-center gap-1.5 text-xs font-medium text-slate-500 bg-slate-100 px-3 py-1.5 rounded-full border border-slate-200">
              <span className="w-1.5 h-1.5 rounded-full bg-slate-400"></span>
              {t('chat.stopped')}
            </span>
          )}
        </div>
        <div className="flex gap-3">
          {!gatewayStatus?.running ? (
            <button
              onClick={onStartGateway}
              disabled={gatewayStarting}
              className="flex-1 flex items-center justify-center gap-2 py-2.5 px-4 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 transition-colors disabled:opacity-50"
            >
              {gatewayStarting ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />}
              {t('chat.startGateway')}
            </button>
          ) : (
            <button
              onClick={onStopGateway}
              disabled={gatewayStopping}
              className="flex-1 flex items-center justify-center gap-2 py-2.5 px-4 bg-rose-600 text-white text-sm font-medium rounded-lg hover:bg-rose-700 transition-colors disabled:opacity-50"
            >
              {gatewayStopping ? <Loader2 size={16} className="animate-spin" /> : <Square size={16} />}
              {t('chat.stopGateway')}
            </button>
          )}
        </div>
      </div>

      {/* Provider Selector Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <div>
          <h3 className="text-lg font-semibold text-slate-800">{t('chat.providers')}</h3>
          <p className="text-sm text-slate-500 mt-1">{t('chat.activeProviderDesc') || 'Select the active LLM provider for the gateway'}</p>
        </div>
        {providerGroups.map((group) => (
          <div key={group.id} className="space-y-2">
            <h4 className="text-xs font-medium text-slate-500 uppercase tracking-wider">{group.name}</h4>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {group.providers.map((p) => {
                const isCurrent = agentConfig?.provider === p.id;
                return (
                  <button
                    key={p.id}
                    onClick={() => onProviderChange(p.id)}
                    className={`p-3 rounded-lg border text-sm flex items-center gap-2 transition-all text-left ${isCurrent
                        ? 'border-indigo-200 bg-indigo-50 shadow-sm ring-1 ring-indigo-500/10'
                        : 'border-slate-200 bg-white hover:border-slate-300'
                      }`}
                  >
                    <span className="text-base leading-none">{p.icon}</span>
                    <span className={`font-medium truncate ${isCurrent ? 'text-indigo-900' : 'text-slate-700'}`}>
                      {p.name}
                    </span>
                    {isCurrent && <div className="ml-auto w-1.5 h-1.5 rounded-full bg-indigo-500 animate-pulse"></div>}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

// ============== Logs Tab ==============

interface LogsTabProps {
  logFiles: Array<{ name: string; path: string; size: number; modified: number }>;
  panelLoading: boolean;
  onRefresh: () => Promise<void>;
  onOpenLogFile: (path?: string) => void;
}

const LogsTab: React.FC<LogsTabProps> = ({
  logFiles,
  panelLoading,
  onRefresh,
  onOpenLogFile,
}) => {
  const { t } = useI18n();

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-lg font-semibold text-slate-800">{t('chat.logs')}</h3>
          <p className="text-sm text-slate-500 mt-1">{t('chat.openNativeLogs')}</p>
        </div>
        <button
          onClick={onRefresh}
          disabled={panelLoading}
          className="p-2 hover:bg-slate-100 rounded-lg transition-colors text-slate-500 border border-slate-200 flex items-center justify-center"
          title={t('chat.refresh')}
        >
          <RefreshCw size={16} className={panelLoading ? 'animate-spin' : ''} />
        </button>
      </div>

      <div className="space-y-2 max-h-[60vh] overflow-y-auto pr-1">
        {logFiles.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 space-y-3 text-slate-400">
            <FileText size={40} />
            <span className="text-sm">{t('chat.noLogFiles')}</span>
          </div>
        ) : (
          logFiles.map((file, idx) => (
            <div
              key={idx}
              className="flex items-center justify-between p-3.5 bg-slate-50 border border-slate-200 rounded-xl hover:border-indigo-300 hover:shadow-sm transition-all group"
            >
              <div className="flex flex-col min-w-0">
                <span className="text-sm font-medium text-slate-800 truncate" title={file.path}>
                  {file.name}
                </span>
                <span className="text-xs text-slate-500 mt-0.5">
                  {(file.size / 1024).toFixed(1)} KB • {new Date(file.modified * 1000).toLocaleString()}
                </span>
              </div>
              <button
                onClick={() => onOpenLogFile(file.path)}
                className="p-2 text-indigo-600 bg-indigo-50 hover:bg-indigo-100 rounded-lg opacity-0 group-hover:opacity-100 transition-all shrink-0 border border-indigo-100/50"
                title={t('chat.openLog')}
              >
                <ExternalLink size={16} />
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
};

export default NanobotDashboard;
