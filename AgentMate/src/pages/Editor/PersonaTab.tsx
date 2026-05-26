import React, { useState, useEffect } from 'react';
import { AgentConfig, NanoMateDevice } from '../../types';
import { Sparkles, HardDrive, Cpu, CheckCircle2, Circle } from 'lucide-react';
import { useLanguage } from '../../contexts/LanguageContext';
import { api } from '../../services/api';

interface Props {
  config: AgentConfig;
  updateConfig: (key: keyof AgentConfig, value: any) => void;
}

const PersonaTab: React.FC<Props> = ({ config, updateConfig }) => {
  const { t } = useLanguage();
  const [availableDevices, setAvailableDevices] = useState<NanoMateDevice[]>([]);
  const [loading, setLoading] = useState(true);
  const [isOptimizing, setIsOptimizing] = useState(false);

  useEffect(() => {
    const fetchDevices = async () => {
      try {
        const data = await api.getNanoMates();
        // Only show paired devices
        setAvailableDevices(data.filter(d => d.pairingStatus === 'paired'));
      } catch (error) {
        console.error("Failed to fetch NanoMates:", error);
      } finally {
        setLoading(false);
      }
    };
    fetchDevices();
  }, []);

  const toggleDevice = (deviceId: string) => {
    const current = config.linkedNanomateIds || [];
    const updated = current.includes(deviceId)
      ? current.filter(id => id !== deviceId)
      : [...current, deviceId];
    updateConfig('linkedNanomateIds', updated);
  };

  const handleOptimize = async () => {
    if (!config.description.trim()) return;
    setIsOptimizing(true);
    try {
        const res = await api.generatePrompt(config.description, config.name);
        if (res && res.prompt) {
            updateConfig('systemInstruction', res.prompt);
        }
    } catch (error) {
        console.error("Failed to optimize prompt:", error);
        alert("Failed to optimize prompt. Please check backend logs.");
    } finally {
        setIsOptimizing(false);
    }
  };

  return (
    <div className="space-y-8 animate-fade-in pb-12">
      <div>
        <h2 className="text-lg font-bold text-slate-800 mb-1">{t('identityRole')}</h2>
        <p className="text-sm text-slate-500 mb-4">{t('identityDesc')}</p>
        
        <div className="grid grid-cols-1 gap-6">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">{t('agentName')}</label>
            <input 
              type="text" 
              value={config.name}
              onChange={(e) => updateConfig('name', e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-4 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent outline-none transition-all"
              placeholder={t('agentNamePlaceholder')}
            />
          </div>
          
          <div className="bg-indigo-50 p-5 rounded-xl border border-indigo-100">
             <div className="flex items-center gap-2 mb-4">
                 <Sparkles className="text-indigo-600" size={18} />
                 <h3 className="font-bold text-indigo-900 text-sm">{t('roleDesc')} & {t('systemInstruction')}</h3>
             </div>
             
             <div className="space-y-4">
                 <div>
                     <label className="block text-xs font-medium text-indigo-800 mb-1.5">{t('roleDesc')} (Input)</label>
                     <textarea 
                        rows={2}
                        value={config.description}
                        onChange={(e) => updateConfig('description', e.target.value)}
                        className="w-full border border-indigo-200 rounded-lg px-4 py-2 text-sm focus:ring-2 focus:ring-indigo-500 outline-none transition-all bg-white"
                        placeholder={t('roleDescPlaceholder')}
                     />
                 </div>
                 
                 <div className="flex justify-center -my-2 relative z-10">
                      <button 
                        onClick={handleOptimize}
                        disabled={isOptimizing || !config.description.trim()}
                        className="px-4 py-1.5 bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-300 text-white text-xs font-medium rounded-full shadow-sm flex items-center gap-2 transition-all transform hover:-translate-y-0.5"
                      >
                        {isOptimizing ? <Sparkles size={14} className="animate-spin" /> : <Sparkles size={14} />}
                        {t('optimizeAI')}
                      </button>
                 </div>
                 
                 <div>
                     <label className="block text-xs font-medium text-indigo-800 mb-1">{t('systemInstruction')} (Output)</label>
                     <p className="text-[11px] text-indigo-600 mb-2 leading-relaxed opacity-80">
                        {t('systemInstructionDesc')}
                     </p>
                     <textarea 
                        rows={6}
                        value={config.systemInstruction}
                        onChange={(e) => updateConfig('systemInstruction', e.target.value)}
                        className="w-full border border-indigo-200 rounded-lg px-4 py-3 text-sm focus:ring-2 focus:ring-indigo-500 outline-none transition-all font-mono text-slate-700 bg-white"
                        placeholder="You are a helpful assistant..."
                     />
                 </div>
             </div>
          </div>
        </div>
      </div>

      {/* Authorized Devices Selection */}
      <div className="border-t border-slate-100 pt-8">
        <h3 className="text-sm font-bold text-slate-800 mb-1">{t('authorizedDevices')}</h3>
        <p className="text-xs text-slate-500 mb-4">{t('authorizedDevicesDesc')}</p>
        
        {loading ? (
          <div className="flex items-center gap-2 text-slate-400 text-xs italic py-4">
            <Sparkles size={14} className="animate-spin" /> Loading devices...
          </div>
        ) : availableDevices.length > 0 ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {availableDevices.map(device => {
              const isSelected = (config.linkedNanomateIds || []).includes(device.id);
              return (
                <button
                  key={device.id}
                  onClick={() => toggleDevice(device.id)}
                  className={`flex items-center gap-3 p-3 rounded-xl border transition-all text-left ${
                    isSelected 
                      ? 'border-indigo-500 bg-indigo-50 shadow-sm' 
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <div className={`p-2 rounded-lg ${isSelected ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-400'}`}>
                    <HardDrive size={20} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2">
                      <p className={`text-sm font-semibold truncate ${isSelected ? 'text-indigo-900' : 'text-slate-700'}`}>
                        {device.deviceName}
                      </p>
                      {isSelected ? (
                        <CheckCircle2 size={16} className="text-indigo-600 shrink-0" />
                      ) : (
                        <Circle size={16} className="text-slate-200 shrink-0" />
                      )}
                    </div>
                    <div className="flex items-center gap-2 mt-0.5">
                      <div className={`w-1.5 h-1.5 rounded-full ${device.status === 'online' ? 'bg-emerald-500' : 'bg-slate-300'}`} />
                      <span className="text-[10px] text-slate-400 uppercase tracking-wide font-medium">
                        {device.status === 'online' ? t('deviceStatusOnline') : t('deviceStatusOffline')}
                      </span>
                      {device.tags && device.tags.length > 0 && (
                        <span className="text-[10px] text-indigo-400 bg-indigo-50 px-1 rounded truncate max-w-[80px]">
                          {device.tags[0]}
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="bg-slate-50 rounded-xl p-6 text-center border border-dashed border-slate-200">
             <Cpu size={32} className="mx-auto text-slate-300 mb-2" />
             <p className="text-xs text-slate-500 leading-relaxed">
               {t('noAvailableDevices')}
             </p>
          </div>
        )}
      </div>

      <div className="border-t border-slate-100 pt-8">
         <h3 className="text-sm font-bold text-slate-800 mb-3">{t('greeting')}</h3>
         <input 
              type="text" 
              value={config.greeting}
              onChange={(e) => updateConfig('greeting', e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-4 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent outline-none transition-all mb-3"
              placeholder={t('greetingPlaceholder')}
         />
         <div className="flex flex-wrap gap-2">
            {[
              { label: t('greetingCasualLabel'), text: t('greetingCasualText') },
              { label: t('greetingFormalLabel'), text: t('greetingFormalText') },
              { label: t('greetingEnthusiasticLabel'), text: t('greetingEnthusiasticText') }
            ].map((tmpl, idx) => (
              <button
                key={idx}
                onClick={() => updateConfig('greeting', tmpl.text)}
                className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-600 hover:text-slate-800 text-xs rounded-full transition-colors border border-slate-200"
              >
                {tmpl.label}
              </button>
            ))}
         </div>
      </div>


    </div>
  );
};

export default PersonaTab;