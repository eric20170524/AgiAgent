import React, { useState, useRef, useEffect } from 'react';
import { AgentConfig, Voice } from '../../types';
import { api, VoiceCloneTask } from '../../services/api';
import { Play, Pause, Check, Mic, Upload, Loader2, Globe, User, StopCircle, FileAudio } from 'lucide-react';
import { useLanguage } from '../../contexts/LanguageContext';

interface Props {
  config: AgentConfig;
  updateConfig: (key: keyof AgentConfig, value: any) => void;
}

const VoiceTab: React.FC<Props> = ({ config, updateConfig }) => {
  const { t } = useLanguage();
  
  // Filters
  const [selectedLang, setSelectedLang] = useState<'en' | 'zh'>('zh');
  const [selectedGender, setSelectedGender] = useState<string>('All');
  
  // Playback State
  const [playingId, setPlayingId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  
  // Data State
  const [voices, setVoices] = useState<Voice[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  
  // Cloning State
  const [isCloningOpen, setIsCloningOpen] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [cloneStatusMessage, setCloneStatusMessage] = useState('');
  
  // Recording Refs
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const [recordingTime, setRecordingTime] = useState(0);
  // Fix: Use ReturnType<typeof setInterval> to be environment agnostic or fallback to any/number
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Fetch voices when filters change
  useEffect(() => {
    const fetchVoices = async () => {
        setIsLoading(true);
        try {
            const data = await api.getVoices({
              language: selectedLang,
              gender: selectedGender
            });
            setVoices(data);
        } catch (error) {
            console.error("Failed to fetch voices from API", error);
        } finally {
            setIsLoading(false);
        }
    };
    fetchVoices();
  }, [selectedLang, selectedGender]);

  // Handle Audio Preview
  const togglePlay = (voice: Voice, e: React.MouseEvent) => {
    e.stopPropagation(); // Prevent selecting the voice when clicking play

    if (playingId === voice.id) {
      audioRef.current?.pause();
      setPlayingId(null);
    } else {
      if (audioRef.current) {
        audioRef.current.pause();
      }
      audioRef.current = new Audio(voice.previewUrl);
      audioRef.current.volume = 0.5;
      audioRef.current.onended = () => setPlayingId(null);
      
      // Handle mock error nicely
      audioRef.current.onerror = () => {
        console.warn("Audio playback failed. Simulating playback UI.");
        setTimeout(() => setPlayingId(null), 3000);
      };

      audioRef.current.play().catch(() => {
         setTimeout(() => setPlayingId(null), 3000);
      });
      
      setPlayingId(voice.id);
    }
  };

  /**
   * 处理克隆逻辑：上传音频文件 -> 轮询任务状态 -> 完成
   */
  const processCloneTask = async (file: File) => {
      setIsProcessing(true);
      setUploadProgress(0);
      setCloneStatusMessage(t('cloning'));

      try {
          // 1. 提交任务
          const task = await api.uploadCloneTask(file, {
              name: `${t('customVoice')} ${new Date().toLocaleTimeString()}`,
              gender: 'Female', // 默认或从 UI 获取
              language: selectedLang
          });

          // 2. 轮询状态
          const pollInterval = setInterval(async () => {
              try {
                  const status = await api.getCloneTaskStatus(task.id);
                  setUploadProgress(status.progress);
                  
                  if (status.status === 'completed' && status.generatedVoice) {
                      clearInterval(pollInterval);
                      // 添加新音色到列表
                      setVoices(prev => [status.generatedVoice!, ...prev]);
                      updateConfig('voiceId', status.generatedVoice!.id);
                      
                      // 重置 UI
                      setCloneStatusMessage(t('cloneSuccess'));
                      setTimeout(() => {
                          setIsProcessing(false);
                          setIsCloningOpen(false);
                          setUploadProgress(0);
                      }, 1500);
                  } else if (status.status === 'failed') {
                      clearInterval(pollInterval);
                      setCloneStatusMessage("Cloning Failed: " + status.errorMessage);
                      setTimeout(() => setIsProcessing(false), 2000);
                  }
              } catch (e) {
                  console.error("Polling error", e);
                  clearInterval(pollInterval);
                  setIsProcessing(false);
              }
          }, 2000); // Changed from 1000ms to 2000ms

      } catch (error) {
          console.error("Clone upload failed", error);
          setCloneStatusMessage("Upload failed");
          setIsProcessing(false);
      }
  };

  // Start Recording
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
            
            // Clean up tracks
            stream.getTracks().forEach(track => track.stop());
        };

        mediaRecorderRef.current.start();
        setIsRecording(true);
        setRecordingTime(0);
        
        // Update timer
        recordingTimerRef.current = setInterval(() => {
            setRecordingTime(prev => prev + 1);
        }, 1000);

    } catch (error) {
        console.error("Error accessing microphone:", error);
        alert("Could not access microphone. Please ensure permissions are granted.");
    }
  };

  // Stop Recording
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

  // Handle File Upload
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

  return (
    <div className="space-y-6 animate-fade-in pb-10">
      <div>
        <h2 className="text-lg font-bold text-slate-800 mb-1">{t('voiceTitle')}</h2>
        <p className="text-sm text-slate-500 mb-6">{t('voiceDesc')}</p>
      </div>

      {/* Filters Section */}
      <div className="flex flex-col gap-3 bg-white p-3 md:p-4 rounded-xl border border-slate-200 shadow-sm">
          {/* Language Selector */}
          <div className="flex items-center justify-between border-b border-slate-100 pb-3 gap-2">
              <div className="flex items-center gap-1.5 md:gap-2 text-slate-600 shrink-0">
                  <Globe size={16} className="md:w-[18px] md:h-[18px]" />
                  <span className="text-xs md:text-sm font-medium">{t('voiceLanguage')}</span>
              </div>
              <div className="flex gap-1 bg-slate-100 p-1 rounded-lg overflow-x-auto scrollbar-hide">
                  {(['zh', 'en'] as const).map(lang => (
                      <button 
                        key={lang}
                        onClick={() => setSelectedLang(lang)}
                        className={`px-3 md:px-4 py-1 rounded-md text-[10px] md:text-xs font-bold transition-all shrink-0 ${
                            selectedLang === lang 
                            ? 'bg-white text-indigo-600 shadow-sm' 
                            : 'text-slate-500 hover:text-slate-700'
                        }`}
                      >
                          {t(lang === 'zh' ? 'langZh' : 'langEn')}
                      </button>
                  ))}
              </div>
          </div>

          {/* Gender Selector */}
          <div className="flex items-center justify-between pt-1 gap-2">
              <div className="flex items-center gap-1.5 md:gap-2 text-slate-600 shrink-0">
                  <User size={16} className="md:w-[18px] md:h-[18px]" />
                  <span className="text-xs md:text-sm font-medium">{t('filterGender')}</span>
              </div>
              <div className="flex gap-1.5 md:gap-2 overflow-x-auto scrollbar-hide pb-1">
                  {['All', 'Male', 'Female'].map(gender => (
                      <button
                        key={gender}
                        onClick={() => setSelectedGender(gender)}
                        className={`px-2.5 md:px-3 py-1 rounded-full text-[10px] md:text-xs font-medium border transition-colors shrink-0 ${
                            selectedGender === gender
                            ? 'bg-indigo-50 border-indigo-200 text-indigo-700'
                            : 'bg-white border-slate-200 text-slate-500 hover:border-slate-300'
                        }`}
                      >
                          {gender === 'All' ? t('all') : t(gender.toLowerCase()) || gender}
                      </button>
                  ))}
              </div>
          </div>
      </div>

      {/* Voice Cloning Section */}
      <div className="bg-gradient-to-br from-purple-50 to-indigo-50 rounded-xl border border-indigo-100 p-5">
          <div className="flex justify-between items-start">
              <div>
                  <h3 className="font-bold text-indigo-900 mb-1">{t('voiceCloning')}</h3>
                  <p className="text-xs text-indigo-600/80 max-w-md">{t('voiceCloningDesc')}</p>
              </div>
              {!isCloningOpen && (
                  <button 
                    onClick={() => setIsCloningOpen(true)}
                    className="px-4 py-2 bg-white text-indigo-600 rounded-lg text-xs font-bold shadow-sm border border-indigo-100 hover:bg-indigo-50 transition-colors"
                  >
                      + {t('cloneVoice')}
                  </button>
              )}
          </div>

          {isCloningOpen && (
            <div className="mt-4 bg-white rounded-lg p-4 border border-indigo-100 animate-fade-in">
                {isProcessing ? (
                    <div className="flex flex-col items-center justify-center py-6 space-y-4">
                        <div className="relative">
                           <Loader2 className="animate-spin text-indigo-600" size={40} />
                           <span className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 text-[10px] font-bold text-indigo-800">
                               {uploadProgress}%
                           </span>
                        </div>
                        <div className="text-center">
                           <p className="text-sm text-indigo-900 font-bold animate-pulse">{cloneStatusMessage}</p>
                           <p className="text-xs text-indigo-500 mt-1">Processing audio model...</p>
                        </div>
                    </div>
                ) : (
                    <div className="grid grid-cols-2 gap-4">
                        {/* Recording Button */}
                        <button 
                            onClick={isRecording ? stopRecording : startRecording}
                            className={`flex flex-col items-center justify-center gap-2 p-6 rounded-lg border-2 border-dashed transition-colors group ${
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
                            <span className={`text-sm font-medium ${isRecording ? 'text-red-600 font-mono' : 'text-slate-600 group-hover:text-red-600'}`}>
                                {isRecording ? formatTime(recordingTime) : t('record')}
                            </span>
                        </button>

                        {/* Upload Button */}
                        <button className="flex flex-col items-center justify-center gap-2 p-6 rounded-lg border-2 border-dashed border-slate-200 hover:border-indigo-400 hover:bg-indigo-50 transition-colors group relative overflow-hidden">
                            <input 
                                type="file" 
                                accept="audio/wav,audio/mp3,audio/m4a" 
                                className="absolute inset-0 opacity-0 cursor-pointer z-10"
                                onChange={handleFileUpload} 
                            />
                            <div className="w-10 h-10 rounded-full bg-indigo-100 text-indigo-500 flex items-center justify-center group-hover:bg-indigo-500 group-hover:text-white transition-colors">
                                <Upload size={20} />
                            </div>
                            <span className="text-sm font-medium text-slate-600 group-hover:text-indigo-600">{t('upload')}</span>
                            <span className="text-[10px] text-slate-400">.wav, .mp3</span>
                        </button>
                    </div>
                )}
                {isCloningOpen && !isProcessing && !isRecording && (
                     <button onClick={() => setIsCloningOpen(false)} className="mt-4 w-full py-2 text-xs text-slate-400 hover:text-slate-600">
                        Cancel
                     </button>
                )}
            </div>
          )}
      </div>

      {/* Voice List */}
      <div className="space-y-3">
          {isLoading && (
             <div className="text-center py-8 text-slate-400 text-sm flex justify-center gap-2">
                  <Loader2 className="animate-spin" size={16} /> Loading voices...
             </div>
          )}

          {!isLoading && voices.length === 0 && (
              <div className="text-center py-8 text-slate-400 text-sm">
                  No voices found matching these filters.
              </div>
          )}

          {voices.map(voice => (
              <div 
                key={voice.id}
                onClick={() => updateConfig('voiceId', voice.id)}
                className={`flex items-center justify-between p-4 rounded-xl border cursor-pointer transition-all group ${
                    config.voiceId === voice.id
                    ? 'border-indigo-600 bg-indigo-50/50'
                    : 'border-slate-200 hover:border-indigo-300 hover:bg-slate-50'
                }`}
              >
                  <div className="flex items-center gap-4">
                      <button 
                        onClick={(e) => togglePlay(voice, e)}
                        className={`w-10 h-10 rounded-full border flex items-center justify-center transition-all shadow-sm ${
                            playingId === voice.id 
                            ? 'bg-indigo-600 border-indigo-600 text-white'
                            : 'bg-white border-slate-200 text-indigo-600 hover:bg-indigo-600 hover:text-white hover:border-indigo-600'
                        }`}
                      >
                          {playingId === voice.id ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}
                      </button>
                      <div>
                          <h4 className={`font-semibold text-sm flex items-center gap-2 ${config.voiceId === voice.id ? 'text-indigo-900' : 'text-slate-700'}`}>
                              {voice.name}
                              {/* 简单判断是否为克隆音色（这里通过ID前缀，实际应由后端返回属性） */}
                              {(voice.id.startsWith('cloned') || voice.tags.includes('Cloned')) && (
                                  <span className="text-[10px] bg-indigo-100 text-indigo-600 px-1.5 py-0.5 rounded-full flex items-center gap-0.5">
                                      <FileAudio size={8} /> Cloned
                                  </span>
                              )}
                          </h4>
                          <div className="flex items-center gap-2 mt-1">
                              <span className="text-xs text-slate-500">{voice.gender}</span>
                              <span className="w-1 h-1 rounded-full bg-slate-300"></span>
                              <div className="flex gap-1">
                                  {voice.tags.map(tag => (
                                      <span key={tag} className="text-[10px] px-1.5 py-0.5 bg-slate-100 text-slate-500 rounded">
                                          {tag}
                                      </span>
                                  ))}
                              </div>
                          </div>
                      </div>
                  </div>
                  
                  {config.voiceId === voice.id && (
                      <div className="text-indigo-600 animate-scale-in">
                          <Check size={20} />
                      </div>
                  )}
              </div>
          ))}
      </div>
      
      {/* Speech Settings */}
      <div className="mt-8 p-4 bg-slate-50 border border-slate-200 rounded-lg">
          <h4 className="text-sm font-bold text-slate-700 mb-2">{t('speechSettings')}</h4>
          <div className="space-y-4">
              <div>
                  <div className="flex justify-between text-xs mb-1 text-slate-500">
                      <span>{t('speed')}</span>
                      <span>1.0x</span>
                  </div>
                  <input type="range" min="0.5" max="2" step="0.1" defaultValue="1" className="w-full accent-indigo-600 h-1 bg-slate-200 rounded-lg appearance-none cursor-pointer" />
              </div>
               <div>
                  <div className="flex justify-between text-xs mb-1 text-slate-500">
                      <span>{t('pitch')}</span>
                      <span>Normal</span>
                  </div>
                  <input type="range" min="-5" max="5" step="1" defaultValue="0" className="w-full accent-indigo-600 h-1 bg-slate-200 rounded-lg appearance-none cursor-pointer" />
              </div>
          </div>
      </div>
    </div>
  );
};

export default VoiceTab;