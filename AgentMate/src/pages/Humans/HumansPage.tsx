import React, { useState, useRef, useEffect } from 'react';
import { Search, Plus, Zap, Image as ImageIcon, Check, Play, Pause, ChevronDown, Volume2, X, Loader2, Filter, Mic, StopCircle, Upload, Globe, User, Edit2, Trash2, ArrowRight, Share2, Eye, Clock, Pencil } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useLanguage } from '../../contexts/LanguageContext';
import { AVATAR_FILTERS, VOICE_FILTERS } from '../../constants';
import { Avatar, Voice, AppProject, AgentConfig } from '../../types';
import { api } from '../../services/api';
import Live2DViewer, { Live2DViewerRef } from '../../components/Live2DViewer';
import AppPreviewModal from '../../components/AppPreviewModal';

const HumansPage: React.FC = () => {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<'agents' | 'image' | 'voice'>('agents');
  
  // App Space States
  const [appFilter, setAppFilter] = useState<'All' | 'live2d' | 'photo'>('All');
  const [previewApp, setPreviewApp] = useState<AppProject | null>(null);
  const [modalMode, setModalMode] = useState<'preview' | 'share'>('preview');

  const getBadgeColor = (version: string) => {
    switch (version) {
      case 'Lite': return 'bg-purple-100 text-purple-700';
      case 'Pro': return 'bg-blue-100 text-blue-700';
      case 'SDK': return 'bg-emerald-100 text-emerald-700';
      default: return 'bg-slate-100 text-slate-700';
    }
  };


  
  // Data States
  const [agents, setAgents] = useState<AgentConfig[]>([]);
  const [avatars, setAvatars] = useState<Avatar[]>([]);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [refreshTrigger, setRefreshTrigger] = useState(0); 
  
  const [selectedAvatar, setSelectedAvatar] = useState<Avatar | null>(null);
  const [selectedVoice, setSelectedVoice] = useState<Voice | null>(null);

  // Filter States
  const [searchQuery, setSearchQuery] = useState('');
  const [activeFilters, setActiveFilters] = useState<Record<string, string>>({});

  // Audio Playback State
  const [playingId, setPlayingId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  // Live2D Ref
  const live2DRef = useRef<Live2DViewerRef>(null);

  // --- Modal & Clone States ---
  const [isCloneModalOpen, setIsCloneModalOpen] = useState(false);
  const [cloneName, setCloneName] = useState('');
  const [cloneLang, setCloneLang] = useState<'en' | 'zh'>('zh');
  const [cloneGender, setCloneGender] = useState('Female');
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [recordingTime, setRecordingTime] = useState(0);
  const [statusMsg, setStatusMsg] = useState('');

  // Recording Refs
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Load Agents
  useEffect(() => {
    const fetchAgents = async () => {
      try {
        const data = await api.getAgents();
        setAgents(data);
      } catch (error) {
        console.error("Failed to fetch agents:", error);
      }
    };
    if (activeTab === "agents") {
      fetchAgents();
    }
  }, [activeTab, refreshTrigger]);

  // Load Avatars with Filters
  useEffect(() => {
    const fetchAvatars = async () => {
      setIsLoading(true);
      try {
        const apiFilters = {
           type: activeFilters['Type'] || 'All', 
           style: activeFilters['Style'] || 'All',
           gender: activeFilters['Gender'] || 'All',
           search: searchQuery
        };
        const data = await api.getAvatars(apiFilters);
        setAvatars(data);
        if (data.length > 0) {
           if (!selectedAvatar || !data.find(a => a.id === selectedAvatar.id)) {
             setSelectedAvatar(data[0]);
           }
        } else {
           setSelectedAvatar(null);
        }
      } catch (error) {
        console.error("Failed to fetch avatars:", error);
      } finally {
        setIsLoading(false);
      }
    };

    if (activeTab === 'image' || activeTab === 'agents') {
        const timer = setTimeout(fetchAvatars, 300);
      
  const realApps: AppProject[] = agents.map(agent => {
    const avatar = avatars.find(a => a.id === agent.avatarId);
    return {
      id: agent.id,
      name: agent.name,
      description: agent.description,
      imageUrl: avatar?.imageUrl || "",
      type: avatar?.type === "live2d" ? "live2d" : "photo",
      modelUrl: avatar?.modelUrl,
      avatarId: agent.avatarId,
      voiceId: agent.voiceId,
      systemInstruction: agent.systemInstruction,
      greeting: agent.greeting,
      suggestedQuestions: agent.suggestedQuestions,
      linkedNanomateIds: agent.linkedNanomateIds,
      version: "Pro",
      agentId: agent.id,
      status: 'online',
      creatorName: agent.creatorName,
      updatedAt: agent.updatedAt || ""
    };
  });

  const filteredApps = realApps.filter(app => {
    if (appFilter !== "All" && app.type !== appFilter) return false;
    if (searchQuery && !app.name.toLowerCase().includes(searchQuery.toLowerCase())) return false;
    return true;
  });

  return () => clearTimeout(timer);
    }
  }, [activeTab, activeFilters, searchQuery, refreshTrigger]);

  // Load Voices with Filters
  useEffect(() => {
      const fetchVoices = async () => {
          setIsLoading(true);
          try {
              let langFilter = activeFilters['Language'];
              if (langFilter === 'langZh') langFilter = 'zh';
              else if (langFilter === 'langEn') langFilter = 'en';

              const apiFilters = {
                  language: langFilter, 
                  gender: activeFilters['Gender'] || 'All',
                  style: activeFilters['Style'] || 'All', 
                  search: searchQuery
              };
              const data = await api.getVoices(apiFilters); 
              setVoices(data);
              if (data.length > 0) {
                  if (!selectedVoice || !data.find(v => v.id === selectedVoice.id)) {
                    setSelectedVoice(data[0]);
                  }
              } else {
                  setSelectedVoice(null);
              }
          } catch (error) {
              console.error("Failed to fetch voices:", error);
          } finally {
              setIsLoading(false);
          }
      };

      if (activeTab === 'voice') {
          const timer = setTimeout(fetchVoices, 300);
        
  const realApps: AppProject[] = agents.map(agent => {
    const avatar = avatars.find(a => a.id === agent.avatarId);
    return {
      id: agent.id,
      name: agent.name,
      description: agent.description,
      imageUrl: avatar?.imageUrl || "",
      type: avatar?.type === "live2d" ? "live2d" : "photo",
      modelUrl: avatar?.modelUrl,
      avatarId: agent.avatarId,
      voiceId: agent.voiceId,
      systemInstruction: agent.systemInstruction,
      greeting: agent.greeting,
      suggestedQuestions: agent.suggestedQuestions,
      linkedNanomateIds: agent.linkedNanomateIds,
      version: "Pro",
      agentId: agent.id,
      status: 'online',
      creatorName: agent.creatorName,
      updatedAt: agent.updatedAt || ""
    };
  });

  const filteredApps = realApps.filter(app => {
    if (appFilter !== "All" && app.type !== appFilter) return false;
    if (searchQuery && !app.name.toLowerCase().includes(searchQuery.toLowerCase())) return false;
    return true;
  });

  return () => clearTimeout(timer);
      }
  }, [activeTab, activeFilters, searchQuery, refreshTrigger]);

  // Handle Filter Change
  const handleFilterChange = (category: string, value: string) => {
      setActiveFilters(prev => ({
          ...prev,
          [category]: value
      }));
  };

  const handlePlay = (voice: Voice, e: React.MouseEvent) => {
    e.stopPropagation();
    if (playingId === voice.id) {
      audioRef.current?.pause();
      setPlayingId(null);
    } else {
      if (audioRef.current) audioRef.current.pause();
      audioRef.current = new Audio(voice.previewUrl);
      audioRef.current.volume = 0.5;
      audioRef.current.onended = () => setPlayingId(null);
      audioRef.current.onerror = () => setTimeout(() => setPlayingId(null), 1000);
      audioRef.current.play().catch(() => setTimeout(() => setPlayingId(null), 1000));
      setPlayingId(voice.id);
    }
  };

  const handlePreviewAction = () => {
      if (activeTab === 'image' && selectedAvatar?.type === 'live2d') {
          // Trigger Live2D motion
          live2DRef.current?.motion('Tap');
      } else if (activeTab === 'voice' && selectedVoice) {
          // Play voice
          handlePlay(selectedVoice, { stopPropagation: () => {} } as React.MouseEvent);
      }
  };

  // --- Avatar Modal States ---
  const [isAvatarModalOpen, setIsAvatarModalOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [currentAvatarId, setCurrentAvatarId] = useState<string | null>(null);
  const [avatarForm, setAvatarForm] = useState<Omit<Avatar, 'id'>>({
      name: '',
      imageUrl: '',
      modelUrl: '',
      type: 'live2d',
      style: 'Realistic',
      tags: []
  });
  const [avatarGender, setAvatarGender] = useState('Female');

  // Handle Add Button
  const handleAdd = () => {
      if (activeTab === 'voice') {
          setCloneName(`New Voice ${new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}`);
          setStatusMsg('');
          setUploadProgress(0);
          setIsCloneModalOpen(true);
      } else {
          setEditMode(false);
          setCurrentAvatarId(null);
          setAvatarForm({
              name: '',
              imageUrl: '',
              modelUrl: '',
              type: 'live2d',
              style: 'Realistic',
              tags: ['New']
          });
          setAvatarGender('Female');
          setIsAvatarModalOpen(true);
      }
  };

  const handleEdit = (avatar: Avatar, e: React.MouseEvent) => {
      e.stopPropagation();
      setEditMode(true);
      setCurrentAvatarId(avatar.id);
      setAvatarForm({
          name: avatar.name,
          imageUrl: avatar.imageUrl,
          modelUrl: avatar.modelUrl || '',
          type: avatar.type,
          style: avatar.style,
          tags: avatar.tags
      });
      setAvatarGender(avatar.gender || 'Female');
      setIsAvatarModalOpen(true);
  };

  const handleDelete = async (avatar: Avatar, e: React.MouseEvent) => {
      e.stopPropagation();
      if (window.confirm(t('deleteAvatarConfirm'))) {
          try {
              await api.deleteAvatar(avatar.id);
              setRefreshTrigger(prev => prev + 1);
              if (selectedAvatar?.id === avatar.id) {
                  setSelectedAvatar(null);
              }
          } catch (error) {
              console.error("Failed to delete avatar", error);
              alert(t('deleteFailed'));
          }
      }
  };

  const handleDeleteAgent = async (agentId: string, e: React.MouseEvent) => {
      e.stopPropagation();
      if (window.confirm(t('deleteAgentConfirm'))) {
          try {
              await api.deleteAgent(agentId);
              setRefreshTrigger(prev => prev + 1);
          } catch (error) {
              console.error("Failed to delete agent", error);
              alert(t('deleteFailed'));
          }
      }
  };

  const closeAvatarModal = () => {
      setIsAvatarModalOpen(false);
  };

  const handleCreateAvatar = async () => {
      if (!avatarForm.name || !avatarForm.imageUrl) {
          alert(t('fillNameImage'));
          return;
      }
      if (avatarForm.type === 'live2d' && !avatarForm.modelUrl) {
          alert(t('fillModelUrl'));
          return;
      }

      setIsProcessing(true);
      try {
          if (editMode && currentAvatarId) {
              await api.updateAvatar(currentAvatarId, {
                  ...avatarForm,
                  gender: avatarGender as any
              });
          } else {
              await api.createAvatar({
                  ...avatarForm,
                  // @ts-ignore
                  gender: avatarGender
              });
          }
          setRefreshTrigger(prev => prev + 1);
          setIsAvatarModalOpen(false);
      } catch (error) {
          console.error("Failed to save avatar", error);
          alert(editMode ? t('updateFailed') : t('createFailed'));
      } finally {
          setIsProcessing(false);
      }
  };

  const closeCloneModal = () => {
      setIsCloneModalOpen(false);
      stopRecording();
  };

  // --- Clone Logic ---

  const processCloneTask = async (file: File) => {
      if (!cloneName.trim()) {
          setStatusMsg("Please enter a voice name");
          return;
      }
      setIsProcessing(true);
      setUploadProgress(0);
      setStatusMsg(t('cloning'));

      try {
          const task = await api.uploadCloneTask(file, {
              name: cloneName,
              gender: cloneGender,
              language: cloneLang
          });

          const pollInterval = setInterval(async () => {
              try {
                  const status = await api.getCloneTaskStatus(task.id);
                  setUploadProgress(status.progress);
                  
                  if (status.status === 'completed' && status.generatedVoice) {
                      clearInterval(pollInterval);
                      setStatusMsg(t('cloneSuccess'));
                      setSelectedVoice(status.generatedVoice);
                      setRefreshTrigger(prev => prev + 1);
                      
                      setTimeout(() => {
                          setIsProcessing(false);
                          closeCloneModal();
                      }, 1500);
                  } else if (status.status === 'failed') {
                      clearInterval(pollInterval);
                      setStatusMsg("Cloning Failed: " + status.errorMessage);
                      setTimeout(() => setIsProcessing(false), 2000);
                  }
              } catch (e) {
                  console.error("Polling error", e);
                  clearInterval(pollInterval);
                  setIsProcessing(false);
                  setStatusMsg("Network error");
              }
          }, 2000);

      } catch (error) {
          console.error("Clone upload failed", error);
          setStatusMsg("Upload failed");
          setIsProcessing(false);
      }
  };

  const startRecording = async () => {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorderRef.current = new MediaRecorder(stream);
        audioChunksRef.current = [];

        mediaRecorderRef.current.ondataavailable = (event) => {
            if (event.data.size > 0) {
                audioChunksRef.current.push(event.data);
            }
        };

        mediaRecorderRef.current.onstop = () => {
            const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/wav' });
            const audioFile = new File([audioBlob], "recorded_voice.wav", { type: 'audio/wav' });
            processCloneTask(audioFile);
            stream.getTracks().forEach(track => track.stop());
        };

        mediaRecorderRef.current.start();
        setIsRecording(true);
        setRecordingTime(0);
        
        recordingTimerRef.current = setInterval(() => {
            setRecordingTime(prev => prev + 1);
        }, 1000);

    } catch (error) {
        console.error("Error accessing microphone:", error);
        setStatusMsg("Microphone access denied");
    }
  };

  const stopRecording = () => {
      if (mediaRecorderRef.current && isRecording) {
          mediaRecorderRef.current.stop();
          setIsRecording(false);
          if (recordingTimerRef.current) {
              clearInterval(recordingTimerRef.current);
              recordingTimerRef.current = null;
          }
      }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
      if (e.target.files && e.target.files[0]) {
          processCloneTask(e.target.files[0]);
      }
  };

  const formatTime = (seconds: number) => {
      const mins = Math.floor(seconds / 60);
      const secs = seconds % 60;
      return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const FilterDropdown = ({ label, options }: { label: string, options: string[] }) => {
    const displayLabel = t(options[0]) || label; 
    const currentVal = activeFilters[label] || 'All';
    
  
  const realApps: AppProject[] = agents.map(agent => {
    const avatar = avatars.find(a => a.id === agent.avatarId);
    return {
      id: agent.id,
      name: agent.name,
      description: agent.description,
      imageUrl: avatar?.imageUrl || "",
      type: avatar?.type === "live2d" ? "live2d" : "photo",
      modelUrl: avatar?.modelUrl,
      avatarId: agent.avatarId,
      voiceId: agent.voiceId,
      systemInstruction: agent.systemInstruction,
      greeting: agent.greeting,
      suggestedQuestions: agent.suggestedQuestions,
      linkedNanomateIds: agent.linkedNanomateIds,
      version: "Pro",
      agentId: agent.id,
      status: 'online',
      creatorName: agent.creatorName,
      updatedAt: agent.updatedAt || ""
    };
  });

  const filteredApps = realApps.filter(app => {
    if (appFilter !== "All" && app.type !== appFilter) return false;
    if (searchQuery && !app.name.toLowerCase().includes(searchQuery.toLowerCase())) return false;
    return true;
  });

  return (
      <div className="relative group z-20">
        <button className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-lg transition-colors border ${currentVal !== 'All' ? 'bg-indigo-50 border-indigo-200 text-indigo-600 font-medium' : 'bg-white border-slate-200 text-slate-600 hover:text-indigo-600'}`}>
          <span>{displayLabel}: {t(currentVal) || currentVal}</span> 
          <ChevronDown size={12} />
        </button>
        <div className="absolute top-full left-0 mt-1 w-40 bg-white border border-slate-100 rounded-lg shadow-lg opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all p-1">
            <div 
                onClick={() => handleFilterChange(label, 'All')}
                className={`px-3 py-2 text-xs rounded-md cursor-pointer ${currentVal === 'All' ? 'bg-indigo-50 text-indigo-600' : 'text-slate-600 hover:bg-slate-50'}`}
            >
                {t('all')}
            </div>
            {options.slice(1).map(opt => (
                <div 
                    key={opt} 
                    onClick={() => handleFilterChange(label, opt)}
                    className={`px-3 py-2 text-xs rounded-md cursor-pointer ${currentVal === opt ? 'bg-indigo-50 text-indigo-600' : 'text-slate-600 hover:bg-slate-50'}`}
                >
                    {t(opt) || opt}
                </div>
            ))}
        </div>
      </div>
    );
  };


  const realApps: AppProject[] = agents.map(agent => {
    const avatar = avatars.find(a => a.id === agent.avatarId);
    return {
      id: agent.id,
      name: agent.name,
      description: agent.description,
      imageUrl: avatar?.imageUrl || "",
      type: avatar?.type === "live2d" ? "live2d" : "photo",
      modelUrl: avatar?.modelUrl,
      avatarId: agent.avatarId,
      voiceId: agent.voiceId,
      systemInstruction: agent.systemInstruction,
      greeting: agent.greeting,
      suggestedQuestions: agent.suggestedQuestions,
      linkedNanomateIds: agent.linkedNanomateIds,
      version: "Pro",
      agentId: agent.id,
      status: 'online',
      creatorName: agent.creatorName,
      updatedAt: agent.updatedAt || ""
    };
  });

  const filteredApps = realApps.filter(app => {
    if (appFilter !== "All" && app.type !== appFilter) return false;
    if (searchQuery && !app.name.toLowerCase().includes(searchQuery.toLowerCase())) return false;
    return true;
  });

  return (
    <div className="flex h-full bg-slate-50 relative">
      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        
        {/* Top Tabs */}
        <div className="px-4 md:px-8 pt-4 md:pt-6 pb-0 bg-white border-b border-slate-200 flex gap-4 md:gap-6 sticky top-0 z-10 overflow-x-auto scrollbar-hide shrink-0">
          <button 
            onClick={() => { setActiveTab('agents'); setSearchQuery(''); setActiveFilters({}); }}
            className={`pb-3 text-sm font-bold transition-colors border-b-2 px-1 md:px-2 whitespace-nowrap ${
                activeTab === 'agents' ? 'text-indigo-600 border-indigo-600' : 'text-slate-500 border-transparent hover:text-slate-700'
            }`}
          >
            {t('myAgents')}
          </button>
          <button 
            onClick={() => { setActiveTab('image'); setSearchQuery(''); setActiveFilters({}); }}
            className={`pb-3 text-sm font-bold transition-colors border-b-2 px-1 md:px-2 whitespace-nowrap ${
                activeTab === 'image' ? 'text-indigo-600 border-indigo-600' : 'text-slate-500 border-transparent hover:text-slate-700'
            }`}
          >
            {t('tabImage')}
          </button>
           <button 
            onClick={() => { setActiveTab('voice'); setSearchQuery(''); setActiveFilters({}); }}
            className={`pb-3 text-sm font-bold transition-colors border-b-2 px-1 md:px-2 whitespace-nowrap ${
                activeTab === 'voice' ? 'text-indigo-600 border-indigo-600' : 'text-slate-500 border-transparent hover:text-slate-700'
            }`}
          >
            {t('tabTimbre')}
          </button>
        </div>

        {/* Filters & Search Bar */}
        <div className="bg-white px-4 md:px-8 py-3 md:py-4 border-b border-slate-100 shadow-sm flex items-center justify-between flex-wrap gap-3 md:gap-4 min-h-[70px]">
           <div className="flex items-center gap-2 overflow-x-auto scrollbar-hide pb-1">
               {activeTab === 'agents' ? (
                   <div className="flex bg-slate-100 rounded-lg p-1">
                       {['All', 'live2d', 'photo'].map(f => (
                           <button 
                               key={f}
                               onClick={() => setAppFilter(f as any)}
                               className={`px-3 py-1 rounded-md text-xs font-medium transition-all ${
                                   appFilter === f 
                                   ? 'bg-white text-indigo-600 shadow-sm' 
                                   : 'text-slate-500 hover:text-slate-700'
                               }`}
                           >
                               {f === 'All' ? t('all') : (f === 'live2d' ? t('live2d') : t('photo'))}
                           </button>
                       ))}
                   </div>
               ) : activeTab === 'image' ? (
                   <>
                     <FilterDropdown label="Style" options={AVATAR_FILTERS.style} />
                     <FilterDropdown label="Gender" options={AVATAR_FILTERS.gender} />
                   </>
               ) : (
                   <>
                     <FilterDropdown label="Language" options={VOICE_FILTERS.language} />
                     <FilterDropdown label="Gender" options={['Gender', 'Male', 'Female']} />
                     <FilterDropdown label="Style" options={VOICE_FILTERS.style} />
                   </>
               )}
               
               {Object.keys(activeFilters).some(k => activeFilters[k] !== 'All') && (
                   <button 
                     onClick={() => setActiveFilters({})}
                     className="text-xs text-slate-400 hover:text-red-500 flex items-center gap-1 ml-2"
                   >
                       <X size={12} /> Clear
                   </button>
               )}
           </div>

           <div className="relative">
              <input 
                type="text" 
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder={activeTab === 'agents' ? t('searchAgents') : activeTab === 'image' ? t('searchAvatar') : t('searchVoice')}
                className="pl-9 pr-4 py-2 text-xs border border-slate-200 rounded-full focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 w-64 transition-all bg-slate-50"
              />
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" size={14} />
           </div>
        </div>

        {/* Content Grid */}
        <div className="flex-1 overflow-y-auto p-4 md:p-8 scrollbar-thin">
            {activeTab === 'agents' ? (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                    {filteredApps.map((app) => (
                        <div key={app.id} className="bg-white rounded-2xl overflow-hidden border border-slate-200 hover:border-indigo-300 hover:shadow-xl hover:-translate-y-1 transition-all group flex flex-col">
                            {/* Image Section */}
                            <div className="aspect-square bg-slate-100 relative overflow-hidden group-hover:shadow-inner">
                                <img
                                    src={app.imageUrl || undefined}
                                    alt={app.name}                                    className={`w-full h-full object-cover object-top transition-transform duration-700 group-hover:scale-110 ${app.type === 'live2d' ? 'object-contain scale-105' : ''}`} 
                                />
                                
                                {/* Live2D/Photo Badge */}
                                <div className="absolute top-3 left-3">
                                    <span className={`text-[10px] font-bold px-2 py-1 rounded-full backdrop-blur-md text-white border shadow-sm flex items-center gap-1 ${
                                        app.type === 'live2d' ? 'bg-pink-500/90 border-pink-400' : 'bg-slate-800/80 border-slate-600'
                                    }`}>
                                        {app.type === 'live2d' ? <Zap size={8} fill="currentColor"/> : <ImageIcon size={8} />}
                                        {app.type === 'live2d' ? t('live2d') : t('photo')}
                                    </span>
                                </div>

                                {/* Version Badge */}
                                <div className={`absolute top-3 right-3 px-2 py-1 rounded text-[10px] font-bold uppercase tracking-wide shadow-sm ${getBadgeColor(app.version)}`}>
                                    {app.version}
                                </div>
                                
                                {/* Overlay Actions (Visible on Hover) */}
                                <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center gap-3 backdrop-blur-[2px]">
                                    <button 
                                        onClick={(e) => {
                                            e.stopPropagation();
                                            navigate('/create', { state: { app } });
                                        }}
                                        className="w-10 h-10 rounded-full bg-white text-slate-700 flex items-center justify-center hover:scale-110 transition-transform shadow-lg"
                                        title={t('edit')}
                                    >
                                        <Pencil size={18} />
                                    </button>
                                    <button 
                                        onClick={() => { setModalMode('preview'); setPreviewApp(app); }}
                                        className="w-10 h-10 rounded-full bg-white text-indigo-600 flex items-center justify-center hover:scale-110 transition-transform shadow-lg"
                                        title={t('previewApp')}
                                    >
                                        <Play size={18} fill="currentColor" className="ml-0.5" />
                                    </button>
                                    <button 
                                        onClick={() => { setModalMode('share'); setPreviewApp(app); }} // Opens modal which has share inside
                                        className="w-10 h-10 rounded-full bg-white/20 backdrop-blur-md text-white border border-white/50 flex items-center justify-center hover:bg-white hover:text-slate-800 transition-colors shadow-lg"
                                        title={t('share')}
                                    >
                                        <Share2 size={18} />
                                    </button>
                                    <button 
                                        onClick={(e) => handleDeleteAgent(app.agentId!, e)}
                                        className="w-10 h-10 rounded-full bg-white/90 backdrop-blur shadow-sm text-red-500 flex items-center justify-center hover:bg-red-500 hover:text-white transition-all"
                                        title={t('delete')}
                                    >
                                        <Trash2 size={18} />
                                    </button>
                                </div>
                            </div>

                            {/* Content Section */}
                            <div className="p-5 flex-1 flex flex-col">
                                <div className="flex justify-between items-start mb-1">
                                    <h3 className="font-bold text-slate-900 truncate flex-1" title={app.name}>
                                        {app.name}
                                        {app.creatorName && <span className="font-normal text-[10px] text-slate-400 ml-1">by {app.creatorName}</span>}
                                    </h3>
                                </div>
                                <p className="text-xs text-slate-500 mb-4 line-clamp-2 h-8 leading-relaxed">{app.description}</p>
                                
                                <div className="mt-auto flex items-center justify-between text-xs text-slate-400 border-t border-slate-50 pt-3">
                                    <div className="flex items-center gap-1" title="Last Updated">
                                        <Clock size={12} />
                                        <span>{app.updatedAt ? new Date(app.updatedAt).toLocaleDateString() : 'N/A'}</span>
                                    </div>
                                    <div className="flex items-center gap-1" title="Total Views">
                                        <Eye size={12} />
                                        <span>{app.viewCount?.toLocaleString() || 0}</span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    ))}
                </div>
            ) : isLoading ? (
                <div className="flex items-center justify-center h-64 text-slate-400 gap-2">
                    <Loader2 className="animate-spin" size={24} />
                    <span>Loading resources...</span>
                </div>
            ) : activeTab === 'image' ? (
                <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-6">
                    {/* Add New Avatar Card */}
                    <div 
                        onClick={handleAdd}
                        className="bg-white rounded-xl overflow-hidden border border-dashed border-slate-300 flex flex-col items-center justify-center gap-2 cursor-pointer hover:border-indigo-400 hover:bg-indigo-50 transition-colors min-h-[260px]"
                    >
                        <div className="w-12 h-12 rounded-full bg-indigo-50 text-indigo-600 flex items-center justify-center group-hover:scale-110 transition-transform">
                            <Plus size={24} />
                        </div>
                        <span className="text-sm text-slate-600 font-medium">{t('addNew')}</span>
                    </div>

                    {avatars.map((avatar) => (
                        <div 
                            key={avatar.id} 
                            onClick={() => setSelectedAvatar(avatar)}
                            className={`group bg-white rounded-xl overflow-hidden border transition-all cursor-pointer hover:shadow-lg hover:-translate-y-1 ${
                                selectedAvatar?.id === avatar.id 
                                ? 'border-indigo-600 ring-2 ring-indigo-100 ring-offset-2' 
                                : 'border-slate-200 hover:border-indigo-200'
                            }`}
                        >
                            <div className="aspect-[3/4] relative bg-slate-100 overflow-hidden">
                                <img
                                    src={avatar.imageUrl || undefined}
                                    alt={avatar.name}                                    className={`w-full h-full object-cover object-top transition-transform duration-500 group-hover:scale-110 ${avatar.type === 'live2d' ? 'object-contain scale-105' : ''}`}
                                />
                                <div className="absolute top-2 left-2">
                                   <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full backdrop-blur-sm flex items-center gap-1 shadow-sm border ${
                                       avatar.type === 'live2d' 
                                       ? 'bg-pink-500/90 text-white border-pink-400' 
                                       : 'bg-slate-800/80 text-white border-slate-600'
                                   }`}>
                                       {avatar.type === 'live2d' ? <Zap size={8} fill="currentColor" /> : <ImageIcon size={8} />}
                                       {avatar.type === 'live2d' ? t('live2d') : t('photo')}
                                   </span>
                                </div>

                                {/* Hover Actions */}
                                <div className="absolute top-2 right-2 flex flex-col gap-2 opacity-0 group-hover:opacity-100 transition-opacity z-10">
                                     <button 
                                        onClick={(e) => handleEdit(avatar, e)}
                                        className="w-8 h-8 rounded-full bg-white/90 backdrop-blur shadow-sm text-slate-600 flex items-center justify-center hover:bg-indigo-600 hover:text-white transition-all"
                                     >
                                         <Edit2 size={14} />
                                     </button>
                                     <button 
                                        onClick={(e) => handleDelete(avatar, e)}
                                        className="w-8 h-8 rounded-full bg-white/90 backdrop-blur shadow-sm text-red-500 flex items-center justify-center hover:bg-red-500 hover:text-white transition-all"
                                     >
                                         <Trash2 size={14} />
                                     </button>
                                </div>
                            </div>
                            <div className="p-3">
                                <div className="flex items-center justify-between mb-2">
                                    <h4 className={`font-bold text-sm truncate ${selectedAvatar?.id === avatar.id ? 'text-indigo-600' : 'text-slate-700'}`}>
                                        {avatar.name}
                                    </h4>
                                </div>
                                <div className="flex gap-1 flex-wrap">
                                    {avatar.tags.slice(0, 3).map(tag => (
                                        <span key={tag} className="text-[10px] px-1.5 py-0.5 bg-slate-50 text-slate-500 rounded border border-slate-100">
                                            {t(tag) || tag}
                                        </span>
                                    ))}
                                </div>
                            </div>
                        </div>
                    ))}
                </div>
            ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
                     <div 
                        onClick={handleAdd}
                        className="bg-white p-4 rounded-xl border border-dashed border-slate-300 flex flex-col items-center justify-center gap-2 cursor-pointer hover:border-indigo-400 hover:bg-indigo-50 transition-colors h-36"
                     >
                        <div className="w-10 h-10 rounded-full bg-indigo-50 text-indigo-600 flex items-center justify-center">
                            <Plus size={20} />
                        </div>
                        <span className="text-sm text-slate-600 font-medium">{t('addNew')}</span>
                     </div>

                     {voices.map((voice) => (
                         <div 
                            key={voice.id}
                            onClick={() => setSelectedVoice(voice)}
                            className={`relative group bg-white p-4 rounded-xl border transition-all cursor-pointer hover:shadow-md flex flex-col gap-3 ${
                                selectedVoice?.id === voice.id 
                                ? 'border-indigo-600 ring-1 ring-indigo-600 bg-indigo-50/10' 
                                : 'border-slate-200 hover:border-indigo-200'
                            }`}
                        >
                             <div className="flex items-center gap-4">
                                 <div className="relative shrink-0">
                                    <div className="w-12 h-12 rounded-full overflow-hidden bg-slate-100 border border-slate-100">
                                        <img 
                                            src={`https://api.dicebear.com/7.x/avataaars/svg?seed=${voice.id}`} 
                                            alt={voice.name}
                                            className="w-full h-full object-cover" 
                                        />
                                    </div>
                                    <button 
                                        onClick={(e) => handlePlay(voice, e)}
                                        className={`absolute -bottom-1 -right-1 w-6 h-6 rounded-full flex items-center justify-center shadow-md hover:scale-110 transition-all z-10 ${
                                            playingId === voice.id ? 'bg-indigo-600 text-white' : 'bg-white text-indigo-600'
                                        }`}
                                    >
                                        {playingId === voice.id ? <Pause size={10} fill="currentColor" /> : <Play size={10} fill="currentColor" />}
                                    </button>
                                 </div>
                                 <div className="flex-1 min-w-0">
                                     <h4 className={`font-bold text-sm truncate ${selectedVoice?.id === voice.id ? 'text-indigo-600' : 'text-slate-800'}`}>
                                         {voice.name}
                                     </h4>
                                     <div className="flex items-center gap-2 text-xs text-slate-500 mt-1">
                                         <span className={`px-1.5 py-0.5 rounded-sm ${voice.language === 'zh' ? 'bg-red-100 text-red-700' : 'bg-blue-100 text-blue-700'}`}>
                                            {voice.language === 'zh' ? 'CN' : 'EN'}
                                         </span>
                                         <span className="truncate">{voice.gender}</span>
                                     </div>
                                 </div>
                                 {selectedVoice?.id === voice.id && (
                                    <div className="absolute top-3 right-3 text-indigo-600">
                                        <Check size={16} strokeWidth={3} />
                                    </div>
                                 )}
                             </div>
                             <div className="flex flex-wrap gap-1 pt-1 border-t border-slate-100/50">
                                 {voice.tags.slice(0, 3).map(tag => (
                                     <span key={tag} className="text-[10px] text-slate-400 bg-slate-50 px-1 rounded">
                                         {t(tag) || tag}
                                     </span>
                                 ))}
                             </div>
                         </div>
                     ))}
                </div>
            )}
        </div>
      </div>

      {/* Right Sidebar Preview */}
      {activeTab !== 'agents' && (
      <div className="hidden lg:flex w-[360px] bg-white border-l border-slate-200 flex-col shadow-xl z-20">
          <div className="h-14 border-b border-slate-100 flex items-center justify-center px-6 bg-white">
              <h3 className="font-bold text-slate-800 text-sm">
                  {activeTab === 'image' 
                    ? (selectedAvatar ? selectedAvatar.name : t('tabImage'))
                    : (selectedVoice ? selectedVoice.name : t('tabTimbre'))}
              </h3>
          </div>

          <div className="flex-1 relative bg-slate-50 flex items-center justify-center overflow-hidden">
                {/* Avatar Preview */}
                {selectedAvatar && activeTab === 'image' && (
                    <div className="w-full h-full flex items-end justify-center transition-all duration-500 relative">
                        {selectedAvatar.type === 'live2d' && selectedAvatar.modelUrl ? (
                             <Live2DViewer 
                                ref={live2DRef}
                                modelUrl={selectedAvatar.modelUrl} 
                                className="w-full h-full"
                             />
                        ) : (
                            <img
                                src={selectedAvatar.imageUrl || undefined}
                                alt="Preview"                                className="h-[85%] object-contain drop-shadow-2xl mb-4"
                            />
                        )}
                    </div>
                )}
                
                {/* Voice Preview Placeholder */}
                {activeTab === 'voice' && (
                    <div className="flex flex-col items-center justify-center text-slate-300 p-6 text-center">
                        <div className={`w-24 h-24 rounded-full flex items-center justify-center mb-6 transition-all ${playingId ? 'bg-indigo-100 text-indigo-600 scale-110' : 'bg-white text-slate-200 shadow-sm'}`}>
                             <Volume2 size={48} />
                        </div>
                        {selectedVoice ? (
                            <div className="space-y-2">
                                <h3 className="text-slate-700 font-bold text-lg">{selectedVoice.name}</h3>
                                <div className="flex justify-center gap-2">
                                    {selectedVoice.tags.map(tag => (
                                        <span key={tag} className="text-xs px-2 py-1 bg-white border border-slate-200 rounded-full text-slate-500">
                                            {t(tag) || tag}
                                        </span>
                                    ))}
                                </div>
                            </div>
                        ) : (
                            <p className="text-sm font-medium text-slate-400">Select a voice to preview</p>
                        )}
                    </div>
                )}
          </div>

          <div className="p-6 border-t border-slate-200 space-y-4 bg-white z-10">
                {activeTab === 'voice' && (
                     <div className="p-4 bg-slate-50 rounded-xl border border-slate-100 mb-2">
                         <div className="flex justify-between items-center mb-3">
                            <span className="text-xs font-bold text-slate-500 uppercase tracking-wider">{t('injectVoice')}</span>
                            <button className="text-indigo-600 hover:bg-indigo-50 p-1 rounded transition-colors"><Plus size={16} /></button>
                         </div>
                         <div className="text-center py-3 border border-dashed border-slate-300 rounded-lg text-xs text-slate-400">
                             {t('noVoiceInjected')}
                         </div>
                     </div>
                )}

                <button 
                    onClick={handlePreviewAction}
                    className="w-full py-3.5 bg-indigo-600 text-white rounded-xl font-bold shadow-lg shadow-indigo-200 hover:bg-indigo-700 hover:shadow-indigo-300 hover:-translate-y-0.5 transition-all active:translate-y-0 active:shadow-none flex items-center justify-center gap-2"
                >
                    <Play size={18} fill="currentColor" /> {t('startPreview')}
                </button>
          </div>
      </div>
      )}

      {/* --- Add Avatar Modal --- */}
      {isAvatarModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4 animate-fade-in">
           <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg overflow-hidden border border-slate-200">
               <div className="p-5 border-b border-slate-100 flex justify-between items-center bg-slate-50/50">
                   <h3 className="font-bold text-slate-800 text-lg">{editMode ? t('editAvatar') : t('addNewAvatar')}</h3>
                   <button onClick={closeAvatarModal} className="p-1 rounded hover:bg-slate-100 text-slate-500"><X size={20} /></button>
               </div>
               
               <div className="p-6 space-y-4">
                   {/* Type Toggle */}
                   <div className="flex bg-slate-100 p-1 rounded-xl">
                        {(['live2d', 'photo'] as const).map(type => (
                            <button 
                                key={type}
                                onClick={() => setAvatarForm(prev => ({ ...prev, type }))}
                                className={`flex-1 py-2 text-sm rounded-lg font-bold transition-all flex items-center justify-center gap-2 ${avatarForm.type === type ? 'bg-white shadow-sm text-indigo-600' : 'text-slate-500 hover:text-slate-700'}`}
                            >
                                {type === 'live2d' ? <Zap size={14} fill="currentColor" /> : <ImageIcon size={14} />}
                                {type === 'live2d' ? t('live2dModel') : t('staticPhoto')}
                            </button>
                        ))}
                   </div>

                   <div className="grid grid-cols-2 gap-4">
                        <div className="col-span-2">
                            <label className="block text-xs font-bold text-slate-600 mb-1">{t('avatarNameLabel')}</label>
                            <input 
                                type="text" 
                                value={avatarForm.name}
                                onChange={(e) => setAvatarForm(prev => ({ ...prev, name: e.target.value }))}
                                placeholder={t('avatarNamePlaceholder')}
                                className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
                            />
                        </div>

                        <div>
                            <label className="block text-xs font-bold text-slate-600 mb-1">{t('styleLabel')}</label>
                            <select 
                                value={avatarForm.style}
                                onChange={(e) => setAvatarForm(prev => ({ ...prev, style: e.target.value as any }))}
                                className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 outline-none bg-white"
                            >
                                {['Realistic', 'Anime', 'Business', 'Casual'].map(s => (
                                    <option key={s} value={s}>{t('filter' + s) || s}</option>
                                ))}
                            </select>
                        </div>

                        <div>
                            <label className="block text-xs font-bold text-slate-600 mb-1">{t('genderLabel')}</label>
                            <div className="flex bg-slate-100 p-1 rounded-lg">
                                {['Male', 'Female'].map(g => (
                                    <button 
                                        key={g}
                                        onClick={() => setAvatarGender(g)}
                                        className={`flex-1 py-1 text-xs rounded font-medium transition-colors ${avatarGender === g ? 'bg-white shadow text-indigo-600' : 'text-slate-500 hover:text-slate-700'}`}
                                    >
                                        {t(g) || g}
                                    </button>
                                ))}
                            </div>
                        </div>
                   </div>

                   <div>
                        <label className="block text-xs font-bold text-slate-600 mb-1">
                            {avatarForm.type === 'live2d' ? t('previewImageUrl') : t('photoImageUrl')}
                        </label>
                        <input 
                            type="text" 
                            value={avatarForm.imageUrl}
                            onChange={(e) => setAvatarForm(prev => ({ ...prev, imageUrl: e.target.value }))}
                            placeholder={t('imagePlaceholder')}
                            className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
                        />
                   </div>

                   {avatarForm.type === 'live2d' && (
                       <div>
                            <label className="block text-xs font-bold text-slate-600 mb-1 flex items-center justify-between">
                                <span>{t('modelUrlLabel')}</span>
                                <span className="text-[10px] text-indigo-500 font-normal">{t('nginxProxy')}</span>
                            </label>
                            <input 
                                type="text" 
                                value={avatarForm.modelUrl}
                                onChange={(e) => setAvatarForm(prev => ({ ...prev, modelUrl: e.target.value }))}
                                placeholder={t('modelUrlPlaceholder')}
                                className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
                            />
                            <p className="mt-1 text-[10px] text-slate-400">
                                {t('localPathTip')}
                            </p>
                       </div>
                   )}

                   <div className="pt-2">
                       <button 
                        onClick={handleCreateAvatar}
                        disabled={isProcessing}
                        className="w-full py-3 bg-indigo-600 text-white rounded-xl font-bold shadow-lg shadow-indigo-100 hover:bg-indigo-700 transition-all flex items-center justify-center gap-2 disabled:opacity-50"
                       >
                           {isProcessing ? <Loader2 size={18} className="animate-spin" /> : (editMode ? <Check size={18} /> : <Plus size={18} />)}
                           {editMode ? t('updateAvatarBtn') : t('createAvatarBtn')}
                       </button>
                   </div>
               </div>
           </div>
        </div>
      )}

      {/* --- Clone Voice Modal --- */}

      {isCloneModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4 animate-fade-in">
           <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg overflow-hidden border border-slate-200">
               <div className="p-5 border-b border-slate-100 flex justify-between items-center bg-slate-50/50">
                   <h3 className="font-bold text-slate-800 text-lg">{t('voiceCloning')}</h3>
                   <button onClick={closeCloneModal} className="p-1 rounded hover:bg-slate-100 text-slate-500"><X size={20} /></button>
               </div>
               
               <div className="p-6 space-y-6">
                   {isProcessing ? (
                       <div className="flex flex-col items-center justify-center py-10 space-y-4">
                           <div className="relative">
                               <Loader2 className="animate-spin text-indigo-600" size={48} />
                               <span className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 text-xs font-bold text-indigo-800">
                                   {uploadProgress}%
                               </span>
                           </div>
                           <div className="text-center">
                               <p className="text-lg text-indigo-900 font-bold animate-pulse">{statusMsg}</p>
                               <p className="text-sm text-indigo-500 mt-1">Analyze & Generate...</p>
                           </div>
                       </div>
                   ) : (
                       <>
                           <div className="space-y-4">
                               <div>
                                   <label className="block text-xs font-bold text-slate-600 mb-1">Name</label>
                                   <input 
                                      type="text" 
                                      value={cloneName}
                                      onChange={(e) => setCloneName(e.target.value)}
                                      className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
                                   />
                               </div>
                               <div className="grid grid-cols-2 gap-4">
                                  <div>
                                     <label className="block text-xs font-bold text-slate-600 mb-1 flex items-center gap-1"><Globe size={12}/> Language</label>
                                     <div className="flex bg-slate-100 p-1 rounded-lg">
                                        {(['zh', 'en'] as const).map(lang => (
                                            <button 
                                                key={lang}
                                                onClick={() => setCloneLang(lang)}
                                                className={`flex-1 py-1 text-xs rounded font-medium transition-colors ${cloneLang === lang ? 'bg-white shadow text-indigo-600' : 'text-slate-500 hover:text-slate-700'}`}
                                            >
                                                {lang === 'zh' ? '中文' : 'English'}
                                            </button>
                                        ))}
                                     </div>
                                  </div>
                                  <div>
                                     <label className="block text-xs font-bold text-slate-600 mb-1 flex items-center gap-1"><User size={12}/> Gender</label>
                                      <div className="flex bg-slate-100 p-1 rounded-lg">
                                        {['Male', 'Female'].map(g => (
                                            <button 
                                                key={g}
                                                onClick={() => setCloneGender(g)}
                                                className={`flex-1 py-1 text-xs rounded font-medium transition-colors ${cloneGender === g ? 'bg-white shadow text-indigo-600' : 'text-slate-500 hover:text-slate-700'}`}
                                            >
                                                {t(g) || g}
                                            </button>
                                        ))}
                                     </div>
                                  </div>
                               </div>
                           </div>

                           <div className="grid grid-cols-2 gap-4 pt-2">
                               <button 
                                    onClick={isRecording ? stopRecording : startRecording}
                                    className={`flex flex-col items-center justify-center gap-2 p-6 rounded-xl border-2 border-dashed transition-all group ${
                                        isRecording 
                                        ? 'bg-red-50 border-red-500' 
                                        : 'border-slate-200 hover:border-red-400 hover:bg-red-50'
                                    }`}
                                >
                                    <div className={`w-10 h-10 rounded-full flex items-center justify-center transition-colors ${
                                        isRecording ? 'bg-red-500 text-white' : 'bg-red-100 text-red-500 group-hover:bg-red-500 group-hover:text-white'
                                    }`}>
                                        {isRecording ? <StopCircle size={20} className="animate-pulse" /> : <Mic size={20} />}
                                    </div>
                                    <span className={`text-sm font-bold ${isRecording ? 'text-red-600' : 'text-slate-600 group-hover:text-red-600'}`}>
                                        {isRecording ? formatTime(recordingTime) : t('record')}
                                    </span>
                                </button>

                                <button className="flex flex-col items-center justify-center gap-2 p-6 rounded-xl border-2 border-dashed border-slate-200 hover:border-indigo-400 hover:bg-indigo-50 transition-all group relative">
                                    <input 
                                        type="file" 
                                        accept="audio/wav,audio/mp3" 
                                        className="absolute inset-0 opacity-0 cursor-pointer z-10"
                                        onChange={handleFileUpload} 
                                    />
                                    <div className="w-10 h-10 rounded-full bg-indigo-100 text-indigo-500 flex items-center justify-center group-hover:bg-indigo-500 group-hover:text-white">
                                        <Upload size={20} />
                                    </div>
                                    <span className="text-sm font-bold text-slate-600 group-hover:text-indigo-600">{t('upload')}</span>
                                </button>
                           </div>
                           
                           {statusMsg && !isProcessing && (
                               <div className="text-center text-xs font-medium text-red-500 bg-red-50 py-2 rounded">
                                   {statusMsg}
                               </div>
                           )}
                       </>
                   )}
               </div>
           </div>
        </div>
      )}

      {/* Preview Modal */}
      {previewApp && (
          <AppPreviewModal 
              app={previewApp} 
              onClose={() => setPreviewApp(null)}
              initialShowShare={modalMode === 'share'}
          />
      )}
    </div>
  );
};

export default HumansPage;