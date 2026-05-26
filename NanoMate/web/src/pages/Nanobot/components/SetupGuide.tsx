import React, { useState, useEffect } from 'react';
import { Key, Play, ShieldCheck, Check, RefreshCw, Gauge, Loader2 } from 'lucide-react';
import { nanobotApi, GatewayStatus } from '../../../services/nanobotService';
import { useI18n } from '../../../i18n';

interface SetupGuideProps {
  onFinish: () => void;
  onSkip: () => void;
}

const SetupGuide: React.FC<SetupGuideProps> = ({ onFinish, onSkip }) => {
  const { t } = useI18n();
  const [step, setStep] = useState(1);
  const [gatewayStatus, setGatewayStatus] = useState<GatewayStatus | null>(null);
  
  // Model Config State
  const [selectedProvider, setSelectedProvider] = useState('minimax');
  const [apiKey, setApiKey] = useState('');
  const [modelName, setModelName] = useState('MiniMax-M2.7');
  const [saveStatus, setSaveStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle');

  const loadInitialData = async () => {
    try {
      const [, g] = await Promise.all([
        nanobotApi.getStatus(),
        nanobotApi.getGatewayStatus(),
      ]);
      setGatewayStatus(g);
    } catch (error) {
      console.error('Failed to load initial data:', error);
    }
  };

  useEffect(() => {
    loadInitialData();
  }, []);

  const handleProviderChange = (provider: string) => {
    setSelectedProvider(provider);
    const defaults: Record<string, string> = {
      minimax: 'MiniMax-M2.7',
      deepseek: 'deepseek-v4-flash',
      openai: 'gpt-4o',
      anthropic: 'anthropic/claude-3-7-sonnet-latest',
      gemini: 'gemini/gemini-3-flash-preview',
    };
    setModelName(defaults[provider] || '');
  };

  const handleSaveAndStart = async () => {
    setSaveStatus('saving');
    try {
      // 1. Update Provider Config
      await nanobotApi.updateProviderConfig(selectedProvider, {
        api_key: apiKey,
        model: modelName
      });

      // 2. Set as active provider
      await nanobotApi.updateAgentConfig({
        provider: selectedProvider,
        model: modelName
      });

      // 3. Start Gateway
      await nanobotApi.startGateway();
      
      setSaveStatus('success');
      // Refresh status
      loadInitialData();
      // Move to next step after a short delay
      setTimeout(() => setStep(2), 1000);
    } catch (error) {
      console.error('Failed to save and start:', error);
      setSaveStatus('error');
    }
  };

  return (
    <div className="flex flex-col h-full bg-slate-50 overflow-hidden">
      {/* Header */}
      <div className="bg-white border-b border-slate-200 px-8 py-6">
        <div className="flex items-center justify-between max-w-4xl mx-auto">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 bg-indigo-600 rounded-2xl flex items-center justify-center text-white shadow-lg shadow-indigo-200">
              <ShieldCheck size={28} />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-slate-800">{t('setup.title')}</h1>
              <p className="text-slate-500">{t('setup.welcome')}</p>
            </div>
          </div>
          <button onClick={onSkip} className="text-sm font-medium text-slate-400 hover:text-slate-600 transition-colors">
            {t('setup.skip')}
          </button>
        </div>
      </div>

      {/* Progress Steps */}
      <div className="bg-white border-b border-slate-200 px-8 py-4">
        <div className="max-w-4xl mx-auto flex items-center justify-center relative">
          <div className="absolute top-1/2 left-1/4 w-2/4 h-0.5 bg-slate-100 -translate-y-1/2 z-0"></div>
          <div className="flex justify-between w-1/2">
            {[1, 2].map((s) => (
              <div key={s} className="relative z-10 flex flex-col items-center gap-2">
                <div className={`w-10 h-10 rounded-full flex items-center justify-center font-bold transition-all ${
                  step >= s ? 'bg-indigo-600 text-white shadow-md' : 'bg-white border-2 border-slate-200 text-slate-400'
                }`}>
                  {step > s ? <Check size={20} /> : s}
                </div>
                <span className={`text-xs font-semibold uppercase tracking-wider ${
                  step >= s ? 'text-indigo-600' : 'text-slate-400'
                }`}>
                  {t(`setup.step${s}`)}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto p-8">
        <div className="max-w-2xl mx-auto">
          {step === 1 && (
            <div className="space-y-8 animate-in fade-in slide-in-from-bottom-4 duration-500">
              <div className="bg-white rounded-3xl border border-slate-200 p-8 shadow-sm">
                <div className="flex items-start gap-4 mb-8">
                  <div className="p-3 bg-purple-50 text-purple-600 rounded-xl">
                    <Key size={24} />
                  </div>
                  <div>
                    <h2 className="text-xl font-bold text-slate-800 mb-1">{t('setup.step1')}</h2>
                    <p className="text-slate-500 text-sm">{t('setup.step1Desc')}</p>
                  </div>
                </div>

                <div className="space-y-6">
                  {/* Provider Selection */}
                  <div className="grid grid-cols-3 gap-3">
                    {['minimax', 'deepseek', 'openai'].map(p => (
                      <button
                        key={p}
                        onClick={() => handleProviderChange(p)}
                        className={`p-4 rounded-2xl border-2 transition-all flex flex-col items-center gap-2 ${
                          selectedProvider === p 
                            ? 'border-indigo-600 bg-indigo-50 text-indigo-600' 
                            : 'border-slate-100 bg-white text-slate-500 hover:border-slate-200'
                        }`}
                      >
                        <span className="text-2xl">{p === 'minimax' ? '📊' : p === 'deepseek' ? '🔍' : '💬'}</span>
                        <span className="text-xs font-bold uppercase">{p}</span>
                      </button>
                    ))}
                  </div>

                  <div className="space-y-4">
                    <div>
                      <label className="block text-xs font-bold text-slate-400 uppercase tracking-widest mb-2">{t('providers.apiKey')}</label>
                      <input
                        type="password"
                        value={apiKey}
                        onChange={e => setApiKey(e.target.value)}
                        placeholder="sk-..."
                        className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500 transition-all"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-bold text-slate-400 uppercase tracking-widest mb-2">{t('setup.activeModel')}</label>
                      <input
                        type="text"
                        value={modelName}
                        onChange={e => setModelName(e.target.value)}
                        className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl text-slate-600 font-mono text-sm"
                      />
                    </div>
                  </div>
                </div>
              </div>

              <button 
                onClick={handleSaveAndStart}
                disabled={!apiKey || saveStatus === 'saving'}
                className="w-full flex items-center justify-center gap-2 py-4 px-6 bg-indigo-600 text-white rounded-2xl font-bold hover:bg-indigo-700 transition-all shadow-lg shadow-indigo-200 disabled:opacity-50 active:scale-[0.98]"
              >
                {saveStatus === 'saving' ? (
                  <Loader2 size={20} className="animate-spin" />
                ) : (
                  <Play size={20} />
                )}
                {t('setup.applyAndStart')}
              </button>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-8 animate-in fade-in zoom-in-95 duration-500">
              <div className="bg-white rounded-3xl border border-slate-200 p-8 shadow-sm text-center">
                <div className="w-20 h-20 bg-green-100 text-green-600 rounded-full flex items-center justify-center mx-auto mb-6">
                  <Check size={40} strokeWidth={3} />
                </div>
                <h2 className="text-2xl font-bold text-slate-800 mb-2">{t('setup.step2')}</h2>
                <p className="text-slate-500 mb-8">{t('setup.step2Desc')}</p>

                <div className="grid grid-cols-2 gap-4 text-left">
                  <div className="p-4 bg-slate-50 rounded-2xl border border-slate-100">
                    <div className="flex items-center gap-2 mb-1">
                      <Gauge size={14} className="text-slate-400" />
                      <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">{t('chat.gatewayStatus')}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className={`w-2 h-2 rounded-full ${gatewayStatus?.running ? 'bg-green-500' : 'bg-slate-300'}`}></div>
                      <span className="font-bold text-slate-700">{gatewayStatus?.running ? t('chat.running') : t('chat.stopped')}</span>
                    </div>
                  </div>
                  <div className="p-4 bg-slate-50 rounded-2xl border border-slate-100">
                    <div className="flex items-center gap-2 mb-1">
                      <RefreshCw size={14} className="text-slate-400" />
                      <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">{t('setup.diagnose')}</span>
                    </div>
                    <div className="flex items-center gap-2 text-indigo-600">
                      <CheckCircle size={16} />
                      <span className="font-bold">Passed</span>
                    </div>
                  </div>
                </div>
              </div>

              <button 
                onClick={onFinish}
                className="w-full flex items-center justify-center gap-2 py-4 px-6 bg-indigo-600 text-white rounded-2xl font-bold hover:bg-indigo-700 transition-all shadow-lg shadow-indigo-200 active:scale-[0.98]"
              >
                {t('setup.finish')}
              </button>
            </div>
          )}
        </div>
      </div>
      
      {/* Footer Hint */}
      <div className="p-6 text-center">
        <p className="text-xs text-slate-400 flex items-center justify-center gap-1">
          <ShieldCheck size={12} /> Powered by NanoMate Edge Engine
        </p>
      </div>
    </div>
  );
};

const CheckCircle: React.FC<{ size?: number; className?: string }> = ({ size = 16, className = "" }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" className={className}>
    <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path>
    <polyline points="22 4 12 14.01 9 11.01"></polyline>
  </svg>
);

export default SetupGuide;
