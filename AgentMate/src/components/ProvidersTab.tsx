import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { useLanguage } from '../contexts/LanguageContext';
import { CheckCircle2, AlertCircle, Loader2, Save, Power, ChevronDown, ChevronUp } from 'lucide-react';

const getProviderGroups = (t: any) => [
  {
    id: 'standard',
    label: t('groupStandard'),
    providers: [
      { id: 'openai', name: 'OpenAI', defaultBase: '', defaultModel: 'gpt-4o' },
      { id: 'anthropic', name: 'Anthropic', defaultBase: '', defaultModel: 'claude-3-5-sonnet-20241022' },
      { id: 'gemini', name: 'Google Gemini', defaultBase: '', defaultModel: 'gemini-2.5-flash' },
      { id: 'deepseek', name: 'DeepSeek', defaultBase: '', defaultModel: 'deepseek-chat' },
      { id: 'moonshot', name: 'Moonshot (Kimi)', defaultBase: 'https://api.moonshot.cn/v1', defaultModel: 'moonshot-v1-8k' },
      { id: 'dashscope', name: 'DashScope (通义千问)', defaultBase: '', defaultModel: 'qwen-max' },
      { id: 'zhipu', name: 'Zhipu AI (智谱)', defaultBase: '', defaultModel: 'glm-4' },
      { id: 'minimax', name: 'MiniMax', defaultBase: 'https://api.minimaxi.com/v1', defaultModel: 'MiniMax-M2.7' },
    ]
  },
  {
    id: 'gateways',
    label: t('groupGateways'),
    providers: [
      { id: 'openrouter', name: 'OpenRouter', defaultBase: 'https://openrouter.ai/api/v1', defaultModel: '' },
      { id: 'siliconflow', name: 'SiliconFlow (硅基流动)', defaultBase: 'https://api.siliconflow.cn/v1', defaultModel: '' },
      { id: 'volcengine', name: 'VolcEngine (火山引擎)', defaultBase: 'https://ark.cn-beijing.volces.com/api/v3', defaultModel: '' }
    ]
  },
  {
    id: 'local',
    label: t('groupLocal'),
    providers: [
      { id: 'ollama', name: 'Ollama', defaultBase: 'http://localhost:11434', defaultModel: 'llama3' },
      { id: 'vllm', name: 'vLLM', defaultBase: '', defaultModel: '' },
      { id: 'custom', name: 'Custom OpenAI Compatible', defaultBase: '', defaultModel: '' }
    ]
  }
];

export const ProvidersTab: React.FC = () => {
  const { t } = useLanguage();
  const PROVIDER_GROUPS = getProviderGroups(t);
  const [loading, setLoading] = useState(true);
  const [providers, setProviders] = useState<any[]>([]);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ type: 'success' | 'error', text: string } | null>(null);
  const [formData, setFormData] = useState<Record<string, { apiKey: string, apiBase: string, defaultModel: string }>>({});
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const fetchProviders = async () => {
    try {
      const data = await api.getProviders();
      setProviders(data);
      
      const newFormData: Record<string, any> = {};
      data.forEach(p => {
        let staticDefault = '';
        PROVIDER_GROUPS.forEach(g => {
          const found = g.providers.find(x => x.id === p.providerName);
          if (found && found.defaultModel) staticDefault = found.defaultModel;
        });

        newFormData[p.providerName] = {
          apiKey: p.apiKey && p.apiKey.includes('*') ? p.apiKey : '',
          apiBase: p.apiBase || '',
          defaultModel: p.defaultModel || staticDefault
        };
      });
      setFormData(prev => ({ ...prev, ...newFormData }));
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || t('failedToLoadProviders') });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProviders();
  }, []);

  const getProviderStaticDefault = (providerId: string) => {
    let staticDefault = '';
    PROVIDER_GROUPS.forEach(g => {
      const found = g.providers.find(x => x.id === providerId);
      if (found && found.defaultModel) staticDefault = found.defaultModel;
    });
    return staticDefault;
  };

  const handleSave = async (providerId: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    setSavingId(providerId);
    setStatusMsg(null);
    try {
      const data = formData[providerId] || { apiKey: '', apiBase: '', defaultModel: getProviderStaticDefault(providerId) };
      await api.updateProvider(providerId, data);
      setStatusMsg({ type: 'success', text: t('savedSuccessfully') });
      await fetchProviders();
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || t('saveFailed') });
    } finally {
      setSavingId(null);
    }
  };

  const handleSaveAndActivate = async (providerId: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    setSavingId(`save-activate-${providerId}`);
    setStatusMsg(null);
    try {
      const data = formData[providerId] || { apiKey: '', apiBase: '', defaultModel: getProviderStaticDefault(providerId) };
      await api.updateProvider(providerId, data);
      await api.activateProvider(providerId);
      setStatusMsg({ type: 'success', text: t('activatedSuccessfully', { provider: providerId }) });
      await fetchProviders();
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || t('activationFailed') });
    } finally {
      setSavingId(null);
    }
  };

  const handleActivate = async (providerId: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    setSavingId(`activate-${providerId}`);
    setStatusMsg(null);
    try {
      await api.activateProvider(providerId);
      setStatusMsg({ type: 'success', text: t('activatedSuccessfully', { provider: providerId }) });
      await fetchProviders();
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || t('activationFailed') });
    } finally {
      setSavingId(null);
    }
  };

  const handleInputChange = (providerId: string, field: string, value: string) => {
    let staticDefault = '';
    PROVIDER_GROUPS.forEach(g => {
      const found = g.providers.find(x => x.id === providerId);
      if (found && found.defaultModel) staticDefault = found.defaultModel;
    });

    setFormData(prev => ({
      ...prev,
      [providerId]: {
        ...(prev[providerId] || { apiKey: '', apiBase: '', defaultModel: staticDefault }),
        [field]: value
      }
    }));
  };

  const toggleExpand = (id: string) => {
    setExpandedId(prev => (prev === id ? null : id));
  };

  if (loading) {
    return <div className="flex justify-center p-8"><Loader2 className="animate-spin text-indigo-600" size={32} /></div>;
  }

  return (
    <div className="space-y-8">
      <div className="flex justify-between items-center mb-6">
        <div>
          <h3 className="text-lg font-bold text-slate-900">{t('llmProviders')}</h3>
          <p className="text-sm text-slate-500">{t('llmProvidersDesc')}</p>
        </div>
      </div>
      
      {statusMsg && (
        <div className={`p-4 rounded-xl flex items-center gap-3 text-sm font-medium ${
          statusMsg.type === 'success' ? 'bg-green-50 text-green-700 border border-green-100' : 'bg-red-50 text-red-700 border border-red-100'
        }`}>
          {statusMsg.type === 'success' ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
          {statusMsg.text}
        </div>
      )}

      {PROVIDER_GROUPS.map(group => (
        <div key={group.id} className="mb-8">
          <h4 className="text-md font-bold text-slate-800 mb-4">{group.label}</h4>
          <div className="space-y-4">
            {group.providers.map(p => {
              const dbRecord = providers.find(dp => dp.providerName === p.id);
              const isActive = dbRecord?.isActive;
              const currentForm = formData[p.id] || { apiKey: '', apiBase: '', defaultModel: p.defaultModel || '' };
              const hasConfig = Boolean(dbRecord?.apiKey || dbRecord?.apiBase);
              const isExpanded = expandedId === p.id;

              return (
                <div key={p.id} className={`border rounded-2xl overflow-hidden transition-all ${isActive ? 'border-indigo-500 shadow-md bg-indigo-50/10' : 'border-slate-200 bg-white'}`}>
                  {/* Summary Header (Clickable) */}
                  <div 
                    className="flex justify-between items-center p-4 cursor-pointer hover:bg-slate-50 transition-colors"
                    onClick={() => toggleExpand(p.id)}
                  >
                    <div className="flex items-center gap-3">
                      <div className={`w-3 h-3 rounded-full ${isActive ? 'bg-green-500' : (hasConfig ? 'bg-blue-500' : 'bg-slate-300')}`}></div>
                      <h5 className="font-bold text-slate-900">{p.name}</h5>
                    </div>
                    
                    <div className="flex items-center gap-4">
                      {/* Status Label */}
                      <span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${
                        isActive 
                          ? 'bg-green-50 text-green-700 border-green-200' 
                          : (hasConfig 
                              ? 'bg-blue-50 text-blue-700 border-blue-200' 
                              : 'bg-slate-100 text-slate-500 border-slate-200')
                      }`}>
                        {isActive ? '✅ Current Active' : (hasConfig ? 'Configured' : 'Unconfigured')}
                      </span>
                      
                      {/* Accordion Icon */}
                      <button className="text-slate-400 hover:text-slate-600 transition-colors">
                        {isExpanded ? <ChevronUp size={20} /> : <ChevronDown size={20} />}
                      </button>
                    </div>
                  </div>

                  {/* Expanded Form */}
                  {isExpanded && (
                    <div className="p-5 border-t border-slate-100 bg-white">
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                          <label className="block text-xs font-bold text-slate-500 uppercase mb-1">{t('apiKey')}</label>
                          <input 
                            type="password"
                            value={currentForm.apiKey}
                            onChange={e => handleInputChange(p.id, 'apiKey', e.target.value)}
                            placeholder={dbRecord?.apiKey ? "********" : t('apiKeyPlaceholder')}
                            className="w-full bg-slate-50 border border-slate-200 rounded-lg py-2 px-3 text-sm focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-bold text-slate-500 uppercase mb-1">{t('apiBase')}</label>
                          <input 
                            type="text"
                            value={currentForm.apiBase}
                            onChange={e => handleInputChange(p.id, 'apiBase', e.target.value)}
                            placeholder={p.defaultBase || t('defaultPlaceholder')}
                            className="w-full bg-slate-50 border border-slate-200 rounded-lg py-2 px-3 text-sm focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
                          />
                        </div>
                        <div className="md:col-span-2">
                          <label className="block text-xs font-bold text-slate-500 uppercase mb-1">{t('defaultModelId')}</label>
                          <input 
                            type="text"
                            value={currentForm.defaultModel}
                            onChange={e => handleInputChange(p.id, 'defaultModel', e.target.value)}
                            placeholder="e.g., gpt-4o, claude-3-5-sonnet-20241022"
                            className="w-full bg-slate-50 border border-slate-200 rounded-lg py-2 px-3 text-sm focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
                          />
                        </div>
                      </div>
                      
                      <div className="flex justify-end gap-3 mt-4">
                        <button 
                          onClick={(e) => handleSave(p.id, e)}
                          disabled={savingId === p.id}
                          className="flex items-center gap-1.5 px-4 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium text-sm rounded-lg transition-colors"
                        >
                          {savingId === p.id ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
                          {t('saveConfig')}
                        </button>
                        <button 
                          onClick={(e) => handleSaveAndActivate(p.id, e)}
                          disabled={savingId === `save-activate-${p.id}` || isActive}
                          className={`flex items-center gap-1.5 px-4 py-1.5 font-medium text-sm rounded-lg transition-colors ${
                            isActive 
                              ? 'bg-indigo-100 text-indigo-400 cursor-not-allowed' 
                              : 'bg-indigo-600 hover:bg-indigo-700 text-white shadow-sm'
                          }`}
                        >
                          {savingId === `save-activate-${p.id}` ? <Loader2 size={16} className="animate-spin" /> : <Power size={16} />}
                          Save & Activate
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
};
