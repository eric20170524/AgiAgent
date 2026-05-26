
import React, { useState, useEffect, useRef, useCallback } from 'react';
import { 
  User, Mic, Palette, MonitorPlay, Save, ChevronLeft, 
  Sparkles, Loader2, CheckCircle, Eye, Edit2
} from 'lucide-react';
import { useNavigate, useLocation } from 'react-router-dom';
import { DEFAULT_AGENT, AVATARS } from '../../constants';
import { AgentConfig, ChatMessage, AgentResponse, Avatar } from '../../types';
import { useLanguage } from '../../contexts/LanguageContext';
import { api } from '../../services/api';
import { useAgentSocket } from '../../hooks/useAgentSocket';

// Sub-components for tabs
import PersonaTab from './PersonaTab';
import AppearanceTab from './AppearanceTab';
import VoiceTab from './VoiceTab';
import AgentRenderer from '../../components/AgentRenderer';

const AgentEditor: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { t } = useLanguage();
  
  // State for the Agent Configuration
  const [config, setConfig] = useState<AgentConfig>(() => {
    if (location.state?.app) {
      const app = location.state.app;
      return {
        id: app.id,
        name: app.name,
        description: app.description,
        avatarId: app.avatarId || '',
        voiceId: app.voiceId || '',
        systemInstruction: app.systemInstruction || DEFAULT_AGENT.systemInstruction,
        greeting: app.greeting || DEFAULT_AGENT.greeting,
        suggestedQuestions: app.suggestedQuestions || DEFAULT_AGENT.suggestedQuestions,
        linkedNanomateIds: app.linkedNanomateIds || [],
        creatorName: app.creatorName,
        status: 'published',
        updatedAt: app.updatedAt
      };
    }
    return DEFAULT_AGENT;
  });
  
  // UI State
  const [activeTab, setActiveTab] = useState<'persona' | 'appearance' | 'voice'>('persona');
  const [mobileView, setMobileView] = useState<'edit' | 'preview'>('edit');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputMessage, setInputMessage] = useState('');
  const [isSaving, setIsSaving] = useState(false); 
  const [saveStatus, setSaveStatus] = useState<'idle' | 'success' | 'error'>('idle'); 
  
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const handleAgentMessage = useCallback((response: AgentResponse) => {
    if (response.text && response.status === 'speaking') {
      setMessages(prev => [...prev, { role: 'model', content: response.text! }]);
    }
  }, []);

  const { 
    status: agentStatus, 
    text: agentText, 
    audio: agentAudio, 
    emotion: agentEmotion, 
    connect, 
    disconnect, 
    sendMessage,
    isConnected
  } = useAgentSocket(handleAgentMessage);

  useEffect(() => {
    connect(config.id);
    return () => disconnect();
  }, [config.id, connect, disconnect]);

  const handleSendMessage = () => {
    if (!inputMessage.trim()) return;

    if (!isConnected) {
      alert(t('wsDisconnectedAlert'));
      return;
    }

    const userMsg = inputMessage;
    setInputMessage('');
    setMessages(prev => [...prev, { role: 'user', content: userMsg }]);
    
    // Send message via WebSocket
    sendMessage(userMsg, messages);
  };

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const updateConfig = (key: keyof AgentConfig, value: any) => {
    setConfig(prev => ({ ...prev, [key]: value }));
    setSaveStatus('idle');
  };

  const handleSave = async (status: 'draft' | 'published') => {
    if (status === 'published') {
      if (!config.avatarId) {
        alert(t('missingAvatarAlert'));
        setActiveTab('appearance');
        return;
      }
      if (!config.voiceId) {
        alert(t('missingVoiceAlert'));
        setActiveTab('voice');
        return;
      }
    }

    setIsSaving(true);
    setSaveStatus('idle');
    
    try {
      const isNew = config.id === 'new_agent';
      let savedAgent: AgentConfig;

      const payload = {
        ...config,
        status: status,
        isPublic: status === 'published',
      };

      if (isNew) {
        const { id, ...createPayload } = payload;
        savedAgent = await api.createAgent(createPayload);
      } else {
        savedAgent = await api.updateAgent(config.id, payload);
      }

      setConfig(savedAgent);
      setSaveStatus('success');

      if (status === 'published') {
        navigate('/avatars');
      } else {
        setTimeout(() => setSaveStatus('idle'), 3000);
      }
    } catch (error) {
      console.error("Failed to save agent:", error);
      setSaveStatus('error');
    } finally {
      setIsSaving(false);
    }
  };

  const TabButton = ({ id, icon: Icon, label }: { id: typeof activeTab, icon: any, label: string }) => (
    <button
      onClick={() => setActiveTab(id)}
      className={`flex items-center gap-2 px-4 py-3 font-medium text-sm rounded-t-lg border-b-2 transition-colors ${
        activeTab === id
          ? 'border-indigo-600 text-indigo-600 bg-indigo-50'
          : 'border-transparent text-slate-500 hover:text-slate-700 hover:bg-slate-50'
      }`}
    >
      <Icon size={16} />
      {label}
    </button>
  );

  const [currentAvatar, setCurrentAvatar] = useState<Avatar | null>(null);

  useEffect(() => {
    const fetchCurrentAvatar = async () => {
      if (config.avatarId) {
        try {
          const avatars = await api.getAvatars();
          const avatar = avatars.find(a => a.id === config.avatarId);
          setCurrentAvatar(avatar || null);
        } catch (error) {
          console.error("Failed to fetch current avatar:", error);
        }
      } else {
        setCurrentAvatar(null);
      }
    };
    fetchCurrentAvatar();
  }, [config.avatarId]);

  return (
    <div className="flex flex-col h-screen bg-slate-50 relative">
      {/* Top Bar */}
      <div className="h-16 bg-white border-b border-slate-200 flex items-center justify-between px-2 md:px-6 shadow-sm z-10 shrink-0">
        <div className="flex items-center gap-2 md:gap-4 min-w-0">
          <button onClick={() => navigate('/')} className="p-2 hover:bg-slate-100 rounded-lg text-slate-500 transition-colors shrink-0">
            <ChevronLeft size={20} />
          </button>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              {config.status === 'published' ? (
                  <span className="hidden md:inline-block px-2 py-0.5 bg-emerald-100 text-emerald-700 text-[10px] font-bold rounded-full uppercase tracking-wide">
                    PUBLISHED
                  </span>
              ) : (
                  <span className="hidden md:inline-block text-sm font-medium text-slate-500">{t('draft')}</span>
              )}
              
              <h1 className="font-bold text-slate-800 truncate text-sm md:text-base max-w-[100px] md:max-w-[200px] lg:max-w-none">{config.name}</h1>
              <MonitorPlay size={14} className="text-slate-400 hidden md:block" />
            </div>
          </div>
        </div>

        {/* Mobile View Toggler */}
        <div className="md:hidden flex bg-slate-100 p-1 rounded-lg shrink-0 mx-2">
           <button 
             onClick={() => setMobileView('edit')}
             className={`px-3 py-1 text-xs font-medium rounded-md transition-all flex items-center gap-1 ${mobileView === 'edit' ? 'bg-white shadow-sm text-indigo-600' : 'text-slate-500 hover:text-slate-700'}`}
           >
             <Edit2 size={12} /> {t('edit')}
           </button>
           <button 
             onClick={() => setMobileView('preview')}
             className={`px-3 py-1 text-xs font-medium rounded-md transition-all flex items-center gap-1 ${mobileView === 'preview' ? 'bg-white shadow-sm text-indigo-600' : 'text-slate-500 hover:text-slate-700'}`}
           >
             <Eye size={12} /> {t('preview')}
           </button>
        </div>

        <div className="flex items-center gap-2 md:gap-3 shrink-0">
           <span className="hidden lg:flex text-xs text-slate-400 items-center gap-1 transition-all">
             {isSaving ? (
               <><Loader2 size={12} className="animate-spin" /> Saving...</>
             ) : saveStatus === 'success' ? (
               <><CheckCircle size={12} className="text-emerald-500" /> Saved</>
             ) : saveStatus === 'error' ? (
               <span className="text-red-500">Save Failed</span>
             ) : config.updatedAt ? (
                `Last saved: ${new Date(config.updatedAt).toLocaleTimeString()}`
             ) : (
                t('autoSaved')
             )}
           </span>

           <button 
             onClick={() => handleSave('draft')}
             disabled={isSaving}
             className="hidden md:flex items-center gap-2 px-4 py-2 bg-white border border-slate-300 text-slate-700 rounded-lg hover:bg-slate-50 text-sm font-medium disabled:opacity-50"
           >
             {t('saveDraft')}
           </button>

           <button 
             onClick={() => handleSave('published')}
             disabled={isSaving}
             className="flex items-center gap-1.5 md:gap-2 px-3 md:px-4 py-1.5 md:py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 shadow-sm shadow-indigo-200 text-xs md:text-sm font-medium transition-all disabled:opacity-50"
           >
             {isSaving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
             <span className="hidden md:inline">{t('publishAgent')}</span>
             <span className="md:hidden">Publish</span>
           </button>
        </div>
      </div>

      <div className="flex-1 flex overflow-hidden relative">
        <div className={`${mobileView !== 'edit' ? 'hidden md:flex' : 'flex'} flex-1 flex-col min-w-0 md:max-w-[50%] lg:max-w-3xl border-r border-slate-200 bg-white w-full absolute md:relative inset-0 z-0`}>
          <div className="flex px-2 md:px-6 border-b border-slate-200 pt-2 md:pt-4 gap-1 md:gap-2 overflow-x-auto scrollbar-hide">
            <TabButton id="persona" icon={User} label={t('tabPersona')} />
            <TabButton id="appearance" icon={Palette} label={t('tabAppearance')} />
            <TabButton id="voice" icon={Mic} label={t('tabVoice')} />
          </div>

          <div className="flex-1 overflow-y-auto p-4 md:p-8">
            {activeTab === 'persona' && (
              <PersonaTab config={config} updateConfig={updateConfig} />
            )}
            {activeTab === 'appearance' && (
              <AppearanceTab config={config} updateConfig={updateConfig} />
            )}
             {activeTab === 'voice' && (
              <VoiceTab config={config} updateConfig={updateConfig} />
            )}
          </div>
        </div>

        {/* Right Panel: Preview */}
        <div className={`${mobileView !== 'preview' ? 'hidden md:flex' : 'flex'} w-full md:w-1/2 lg:w-[450px] bg-slate-50 p-4 md:p-8 flex-col items-center justify-center relative absolute md:relative inset-0 z-0`}>
            <div className="w-full max-w-[375px] h-[90%] max-h-[812px] bg-white md:rounded-[2.5rem] border-[4px] md:border-[8px] border-slate-900 shadow-2xl flex flex-col overflow-hidden relative">
                <div className="absolute top-0 left-1/2 -translate-x-1/2 w-32 h-6 bg-slate-900 rounded-b-xl z-20"></div>
                
                <div className="h-16 bg-white/90 backdrop-blur-sm absolute top-0 left-0 right-0 z-10 flex items-end justify-center pb-2 border-b border-slate-100">
                   <span className="font-semibold text-slate-800 text-sm">{config.name}</span>
                </div>

                <div className="h-3/5 w-full relative bg-gradient-to-b from-indigo-50 to-white overflow-hidden">
                   {currentAvatar && (
                     <div className="w-full h-full flex items-end justify-center relative">
                        {currentAvatar.type === 'live2d' && currentAvatar.modelUrl ? (
                            <AgentRenderer 
                                modelUrl={currentAvatar.modelUrl} 
                                className="w-full h-full"
                                status={agentStatus}
                                text={agentText}
                                audio={agentAudio}
                                emotion={agentEmotion}
                            />
                        ) : (
                            <img 
                                src={currentAvatar.imageUrl} 
                                alt="Avatar" 
                                className="w-full h-full object-cover"
                            />
                        )}
                     </div>
                   )}
                   
                   {currentAvatar?.type === 'live2d' && (
                      <div className="absolute top-20 left-4 bg-pink-500/90 text-white text-[10px] px-2 py-0.5 rounded-full backdrop-blur-sm font-bold z-10">
                          Live2D
                      </div>
                   )}
                </div>

                <div className="flex-1 bg-white relative flex flex-col">
                    <div className="flex-1 overflow-y-auto p-4 space-y-3 scrollbar-hide">
                        <div className="flex justify-start">
                             <div className="bg-indigo-50 text-indigo-800 p-3 rounded-2xl rounded-tl-none text-xs max-w-[85%] shadow-sm">
                                {config.greeting}
                             </div>
                        </div>
                        {messages.map((msg, i) => (
                          <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                             <div className={`p-3 rounded-2xl text-xs max-w-[85%] shadow-sm ${
                               msg.role === 'user' 
                               ? 'bg-indigo-600 text-white rounded-tr-none' 
                               : 'bg-indigo-50 text-indigo-800 rounded-tl-none'
                             }`}>
                                {msg.content}
                             </div>
                          </div>
                        ))}
                        {agentStatus === 'thinking' && (
                           <div className="flex justify-start">
                             <div className="bg-slate-100 p-3 rounded-2xl rounded-tl-none text-xs">
                                <span className="animate-pulse">...</span>
                             </div>
                           </div>
                        )}
                        <div ref={messagesEndRef} />
                    </div>

                    <div className="p-3 border-t border-slate-100">
                       <div className="relative flex items-center">
                          <input 
                            type="text" 
                            value={inputMessage}
                            onChange={(e) => setInputMessage(e.target.value)}
                            onKeyDown={(e) => e.key === 'Enter' && handleSendMessage()}
                            placeholder={t('typeMessage')}
                            className="w-full bg-slate-100 rounded-full pl-4 pr-10 py-2 text-xs focus:outline-none focus:ring-1 focus:ring-indigo-500"
                          />
                          <button 
                            onClick={handleSendMessage}
                            className="absolute right-1 p-1.5 bg-indigo-600 rounded-full text-white hover:bg-indigo-700 transition-colors"
                          >
                            <Sparkles size={12} />
                          </button>
                       </div>
                    </div>
                </div>
            </div>
            
            <div className="mt-6 text-center">
                <p className="text-sm font-medium text-slate-600">{t('livePreview')}</p>
                <p className="text-xs text-slate-400 mt-1">{t('previewFooter')}</p>
            </div>
        </div>
      </div>
    </div>
  );
};

export default AgentEditor;
