import React, { useEffect, useRef, useState, useCallback } from 'react';
import { useParams } from 'react-router-dom';
import Live2DViewer, { Live2DViewerRef } from '../components/Live2DViewer';
import { useAgentSocket } from '../hooks/useAgentSocket';
import { Send, Terminal, AlertTriangle, MessageCircle, Heart, Loader2, Mic, MicOff } from 'lucide-react';
import { api } from '../services/api';
import { AgentConfig } from '../types';
import { useLanguage } from '../contexts/LanguageContext';

const VisitorCard: React.FC = () => {
  const { agentId } = useParams<{ agentId: string }>();
  const [agent, setAgent] = useState<AgentConfig | null>(null);
  const [avatar, setAvatar] = useState<any | null>(null);
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<{ role: 'user' | 'assistant', content: string, metadata?: any }[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(true);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const [showLeaveMessageModal, setShowLeaveMessageModal] = useState(false);
  const [leaveMessageInput, setLeaveMessageInput] = useState('');
  const viewerRef = useRef<Live2DViewerRef>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const { t, language } = useLanguage();

  // Voice Input states
  const [isListening, setIsListening] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState('');
  const recognitionRef = useRef<any>(null);

  // Voice interaction refs
  const shouldListenRef = useRef(false);
  const silenceTimerRef = useRef<NodeJS.Timeout | null>(null);
  const currentInputRef = useRef(input);
  
  // Keep current input ref updated
  useEffect(() => {
    currentInputRef.current = input;
  }, [input]);

  // Layout states
  const [chatWidth, setChatWidth] = useState(500); // Increased default width
  const [chatHeight, setChatHeight] = useState(window.innerHeight * 0.5); // Default mobile height (50%)
  const [windowWidth, setWindowWidth] = useState(window.innerWidth);
  const isDragging = useRef(false);
  const dragType = useRef<'horizontal' | 'vertical'>('horizontal');

  const [progressLogs, setProgressLogs] = useState<string[]>([]);

  const { 
    connect, 
    disconnect, 
    sendVisitorInput, 
    isConnected, 
    status, 
    text, 
    audio, 
    emotion,
    rawEvent
  } = useAgentSocket();

  // Create a stable send function that can be called from the silence timer
  const currentStatusRef = useRef(status);
  useEffect(() => {
    currentStatusRef.current = status;
  }, [status]);

  const autoSendRef = useRef<() => void>(undefined);
  useEffect(() => {
    autoSendRef.current = () => {
      const textToSend = currentInputRef.current.trim();
      if (!textToSend || currentStatusRef.current === 'thinking' || !isConnected) return;
      
      // Stop listening to prevent TTS echo
      shouldListenRef.current = false;
      if (recognitionRef.current) {
        recognitionRef.current.stop();
      }
      setIsListening(false);
      setInterimTranscript('');
      
      if (viewerRef.current?.resumeAudio) {
        viewerRef.current.resumeAudio();
      }

      setProgressLogs([]);
      setMessages(prev => [...prev, { role: 'user', content: textToSend }]);
      sendVisitorInput(textToSend, undefined, sessionId || undefined);
      setInput('');
    };
  }, [isConnected, sendVisitorInput, sessionId]);

  useEffect(() => {
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (SpeechRecognition) {
      const recognition = new SpeechRecognition();
      
      // Safari requires continuous=false to work reliably without not-allowed errors
      const isSafari = /^((?!chrome|android).)*safari/i.test(navigator.userAgent);
      recognition.continuous = !isSafari;
      
      recognition.interimResults = true;
      recognition.lang = language === 'zh' ? 'zh-CN' : 'en-US';

      recognition.onresult = (event: any) => {
        let final = '';
        let interim = '';
        for (let i = event.resultIndex; i < event.results.length; ++i) {
          if (event.results[i].isFinal) {
            final += event.results[i][0].transcript;
          } else {
            interim += event.results[i][0].transcript;
          }
        }
        if (final) {
          setInput(prev => {
            const sep = prev && !prev.endsWith(' ') && !final.startsWith(' ') ? ' ' : '';
            return prev + sep + final;
          });
        }
        setInterimTranscript(interim);

        // Reset silence timer
        if (silenceTimerRef.current) {
          clearTimeout(silenceTimerRef.current);
        }
        
        // Auto-send after 2 seconds of silence
        silenceTimerRef.current = setTimeout(() => {
          if (autoSendRef.current && currentInputRef.current.trim()) {
            autoSendRef.current();
          }
        }, 2000);
      };

      recognition.onerror = (event: any) => {
        console.error("Speech recognition error", event.error);
        if (event.error === 'network') {
          shouldListenRef.current = false;
          alert(t('voiceNetworkError') || 'Network error: Speech service is unreachable. (If you are using Chrome in China, you may need a proxy)');
        } else if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
          shouldListenRef.current = false;
          alert(t('voiceNotAllowedError') || 'Microphone access denied or system dictation is disabled.');
        }

        if (event.error !== 'no-speech') {
          if (!shouldListenRef.current) {
            setIsListening(false);
          }
        }
      };

      recognition.onend = () => {
        // If engine stops but user wants to continue listening (continuous mode fallback)
        if (shouldListenRef.current) {
          try {
            recognition.start();
          } catch (e) {
            // Ignore if already started
            console.warn("Auto-restart failed", e);
          }
        } else {
          // Intentional stop
          setIsListening(false);
          setInterimTranscript('');
        }
      };

      recognitionRef.current = recognition;
    }
    
    return () => {
      shouldListenRef.current = false;
      if (silenceTimerRef.current) {
        clearTimeout(silenceTimerRef.current);
      }
      if (recognitionRef.current) {
        recognitionRef.current.stop();
      }
    };
  }, [language, t]);

  const toggleListening = () => {
    if (!recognitionRef.current) {
      alert(t('voiceNotSupported'));
      return;
    }
    
    if (isListening) {
      shouldListenRef.current = false;
      if (silenceTimerRef.current) {
        clearTimeout(silenceTimerRef.current);
      }
      recognitionRef.current.stop();
      setIsListening(false);
      setInterimTranscript('');
    } else {
      shouldListenRef.current = true;
      try {
        recognitionRef.current.start();
        setIsListening(true);
      } catch (err) {
        console.error("Failed to start recognition:", err);
      }
    }
  };

  useEffect(() => {
    const handleResize = () => {
      setWindowWidth(window.innerWidth);
      // Clamp chatWidth and chatHeight to prevent overflow on resize/keyboard pop
      setChatWidth(prev => Math.min(prev, window.innerWidth * 0.8));
      const maxMobileHeight = window.innerHeight * 0.85; // leave at least 15% for avatar/header
      setChatHeight(prev => Math.min(prev, maxMobileHeight));
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  const handleMove = useCallback((clientX: number, clientY: number) => {
    if (!isDragging.current) return;
    
    if (dragType.current === 'horizontal') {
      const newWidth = window.innerWidth - clientX;
      // Limits: min 300px, max 80% of window width
      if (newWidth > 300 && newWidth < window.innerWidth * 0.8) {
        setChatWidth(newWidth);
      }
    } else {
      const newHeight = window.innerHeight - clientY;
      // Limits: min 200px, max 85% of window height
      const maxMobileHeight = window.innerHeight * 0.85;
      if (newHeight > 200 && newHeight < maxMobileHeight) {
        setChatHeight(newHeight);
      }
    }
  }, []);

  const handleMouseMove = useCallback((e: MouseEvent) => {
    handleMove(e.clientX, e.clientY);
  }, [handleMove]);

  const handleTouchMove = useCallback((e: TouchEvent) => {
    if (isDragging.current) {
      if (e.cancelable) e.preventDefault(); // Prevent scrolling while dragging
      if (e.touches.length > 0) {
        handleMove(e.touches[0].clientX, e.touches[0].clientY);
      }
    }
  }, [handleMove]);

  const handleEnd = useCallback(() => {
    if (isDragging.current) {
      isDragging.current = false;
      document.body.style.cursor = 'default';
      document.body.style.userSelect = 'auto';
    }
  }, []);

  useEffect(() => {
    document.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseup', handleEnd);
    document.addEventListener('touchmove', handleTouchMove, { passive: false });
    document.addEventListener('touchend', handleEnd);
    return () => {
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseup', handleEnd);
      document.removeEventListener('touchmove', handleTouchMove);
      document.removeEventListener('touchend', handleEnd);
    };
  }, [handleMouseMove, handleTouchMove, handleEnd]);

  const handleStartDrag = (type: 'horizontal' | 'vertical') => {
    isDragging.current = true;
    dragType.current = type;
    document.body.style.cursor = type === 'horizontal' ? 'col-resize' : 'row-resize';
    document.body.style.userSelect = 'none';
  };
  

  useEffect(() => {
    if (agentId) {
      const loadData = async () => {
        try {
          const agentData = await api.getAgent(agentId);
          setAgent(agentData);
          
          if (agentData.avatarId) {
            const avatars = await api.getAvatars();
            const foundAvatar = avatars.find(a => a.id === agentData.avatarId);
            setAvatar(foundAvatar);
          }

          const sessionData = await api.getLatestSession(agentId);
          if (sessionData && sessionData.id) {
            setSessionId(sessionData.id);
            const history = await api.getChatMessages(sessionData.id, 20, 0);
            if (history.length > 0) {
              setMessages(history.map(m => ({ role: m.role, content: m.content })));
              setOffset(history.length);
              setHasMore(history.length === 20);
            } else {
              setHasMore(false);
            }
          }
        } catch (err) {
          console.error("Failed to load visitor card data", err);
        }
      };
      
      loadData();
      connect(agentId);
    }
    return () => disconnect();
  }, [agentId, connect, disconnect]);

  useEffect(() => {
    if (text && status !== 'idle') {
      setMessages(prev => [...prev.filter(m => m.content !== text), { role: 'assistant', content: text, metadata: rawEvent?.data?.metadata }]);
      if (viewerRef.current) {
        if (audio) {
          viewerRef.current.playAudio(audio);
        } else {
          viewerRef.current.speak(text);
        }
        if (emotion) {
          viewerRef.current.expression(emotion);
        }
      }
    }
  }, [text, audio, emotion, status]);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  const prevLastMessageRef = useRef<string | null>(null);

  useEffect(() => {
    const lastMsg = messages[messages.length - 1];
    const lastMsgContent = lastMsg ? lastMsg.content : null;
    if (lastMsgContent !== prevLastMessageRef.current || status !== 'idle') {
      scrollToBottom();
      prevLastMessageRef.current = lastMsgContent;
    }
  }, [messages, status]);

  const handleScroll = async (e: React.UIEvent<HTMLDivElement>) => {
    if (!sessionId || isLoadingHistory || !hasMore) return;
    const { scrollTop, scrollHeight } = e.currentTarget;
    if (scrollTop === 0) {
      setIsLoadingHistory(true);
      try {
        const moreMessages = await api.getChatMessages(sessionId, 20, offset);
        if (moreMessages.length > 0) {
          setMessages(prev => [...moreMessages.map(m => ({ role: m.role, content: m.content, metadata: m.metadata })), ...prev]);
          setOffset(prev => prev + moreMessages.length);
          setHasMore(moreMessages.length === 20);
          // Restore scroll position to prevent jumping
          setTimeout(() => {
            if (messagesContainerRef.current) {
              messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight - scrollHeight;
            }
          }, 0);
        } else {
          setHasMore(false);
        }
      } catch (err) {
        console.error("Failed to load more messages", err);
      } finally {
        setIsLoadingHistory(false);
      }
    }
  };

  const handleSend = () => {
    if (!input.trim()) return;
    if (!isConnected) {
      alert(t('wsDisconnectedAlert'));
      return;
    }

    if (isListening && recognitionRef.current) {
      shouldListenRef.current = false;
      if (silenceTimerRef.current) {
        clearTimeout(silenceTimerRef.current);
      }
      recognitionRef.current.stop();
      setIsListening(false);
      setInterimTranscript('');
    }

    if (viewerRef.current?.resumeAudio) {
      viewerRef.current.resumeAudio();
    }

    setProgressLogs([]);
    setMessages(prev => [...prev, { role: 'user', content: input }]);
    sendVisitorInput(input, undefined, sessionId || undefined);
    setInput('');
  };

  const triggerIntent = (intent: string, label: string) => {
    if (!isConnected) {
      alert(t('wsDisconnectedAlert'));
      return;
    }
    
    if (intent === 'leave_message') {
      setShowLeaveMessageModal(true);
      return;
    }
  };

  const handleLeaveMessageSubmit = () => {
    if (!leaveMessageInput.trim()) return;
    if (!isConnected) {
      alert(t('wsDisconnectedAlert'));
      return;
    }

    if (isListening && recognitionRef.current) {
      shouldListenRef.current = false;
      if (silenceTimerRef.current) {
        clearTimeout(silenceTimerRef.current);
      }
      recognitionRef.current.stop();
      setIsListening(false);
      setInterimTranscript('');
    }

    if (viewerRef.current?.resumeAudio) {
      viewerRef.current.resumeAudio();
    }

    const messageContent = leaveMessageInput.trim();
    setProgressLogs([]);
    setMessages(prev => [...prev, { role: 'user', content: `[${t('vcLeaveMessageTitle')}]: ${messageContent}` }]);
    sendVisitorInput(`[Visitor Left Message]: ${messageContent}`, undefined, sessionId || undefined); // Removed 'leave_message' intent to let LLM handle it naturally
    setLeaveMessageInput('');
    setShowLeaveMessageModal(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      if (e.metaKey || e.ctrlKey) {
        e.preventDefault();
        handleSend();
        return;
      }
      if (input.endsWith('\n')) {
        e.preventDefault();
        handleSend();
        return;
      }
    }
  };

  if (!agent) {
    return (
      <div className="flex items-center justify-center h-screen bg-slate-900 text-white">
        <Loader2 className="animate-spin mr-2" /> {t('vcLoading')}
      </div>
    );
  }

  // Find model URL or image URL
  const modelUrl = avatar?.modelUrl;
  const imageUrl = avatar?.imageUrl;

  return (
    <div className="flex flex-col h-screen bg-slate-900 text-slate-100 overflow-hidden relative">
      {/* 3D Background / Ambient Glow */}
      <div className="absolute inset-0 z-0 bg-gradient-to-b from-indigo-900/30 to-slate-900/90 pointer-events-none" />
      
      {/* Header */}
      <div className="z-10 p-6 flex justify-between items-center bg-slate-900/50 backdrop-blur-md border-b border-slate-700/50">
        <div className="min-w-0 flex-1 pr-4">
          <h1 className="text-2xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-indigo-400 to-purple-400 truncate">
            {t('vcTitle').replace('{name}', agent.name)}
          </h1>
          <p className="text-sm text-slate-400 truncate">{t('vcSubtitle')}</p>
        </div>
        <div className="flex items-center space-x-2 flex-shrink-0">
           <div className={`w-3 h-3 rounded-full ${isConnected ? 'bg-green-500' : 'bg-red-500'} shadow-[0_0_10px_currentColor]`} />
           <span className="text-xs text-slate-400">{isConnected ? t('vcConnected') : t('vcDisconnected')}</span>
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col lg:flex-row z-10 overflow-hidden">
        
        {/* Avatar View */}
        <div className="flex-1 relative min-w-0 min-h-0 bg-slate-900/50 flex items-center justify-center overflow-hidden">
          <div className="absolute inset-0 flex items-center justify-center">
            {avatar?.type === 'live2d' ? (
              <Live2DViewer ref={viewerRef} modelUrl={modelUrl} className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-full flex items-center justify-center p-8">
                <img 
                  src={imageUrl} 
                  alt={agent.name} 
                  className="max-w-full max-h-full object-contain rounded-2xl shadow-2xl shadow-indigo-500/20"
                />
              </div>
            )}
          </div>
          
          {/* Status Overlay */}
          {status !== 'idle' && (
            <div className="absolute top-4 left-4 bg-slate-800/80 backdrop-blur text-xs px-3 py-1.5 rounded-full border border-slate-600 flex items-center shadow-lg">
              {status === 'thinking' && <Loader2 className="animate-spin mr-2 h-3 w-3 text-indigo-400" />}
              {status === 'speaking' && <MessageCircle className="mr-2 h-3 w-3 text-green-400" />}
              {status === 'error' && <AlertTriangle className="mr-2 h-3 w-3 text-red-400" />}
              <span className="capitalize">{status}</span>
            </div>
          )}
        </div>

        {/* Resizer Handle (Desktop Only) */}
        {windowWidth >= 1024 && (
          <div 
            className="w-1.5 cursor-col-resize hover:bg-indigo-500/50 bg-slate-800 border-x border-slate-700/50 transition-colors z-20 flex flex-col items-center justify-center shrink-0 touch-none"
            onMouseDown={() => handleStartDrag('horizontal')}
          >
            <div className="w-0.5 h-12 bg-slate-500/30 rounded-full" />
          </div>
        )}

        {/* Resizer Handle (Mobile Only) */}
        {windowWidth < 1024 && (
          <div 
            className="h-6 cursor-row-resize hover:bg-indigo-500/30 bg-slate-800 border-y border-slate-700/50 transition-colors z-20 flex items-center justify-center shrink-0 touch-none"
            onTouchStart={() => handleStartDrag('vertical')}
            onMouseDown={() => handleStartDrag('vertical')}
          >
            <div className="w-12 h-1 bg-slate-500/50 rounded-full" />
          </div>
        )}

        {/* Interaction Panel */}
        <div 
          className="w-full lg:w-auto flex flex-col bg-slate-800/50 backdrop-blur-xl border-slate-700/50 shrink-0"
          style={{ 
            width: windowWidth >= 1024 ? `${chatWidth}px` : '100%',
            height: windowWidth < 1024 ? `${chatHeight}px` : 'auto'
          }}
        >
          
          {/* Chat History */}
          <div ref={messagesContainerRef} onScroll={handleScroll} className="flex-1 overflow-y-auto p-4 space-y-4">
            {isLoadingHistory && (
              <div className="text-center py-2"><span className="text-xs text-slate-400">Loading history...</span></div>
            )}
            {messages.length === 0 && !isLoadingHistory && (
               <div className="h-full flex flex-col items-center justify-center text-slate-500">
                  <Heart className="mb-2 opacity-50" size={32} />
                  <p>{t('vcGreeting')}</p>
               </div>
            )}
            {messages.map((msg, i) => (
              <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-[85%] rounded-2xl px-4 py-2 text-sm ${
                  msg.role === 'user' 
                    ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/20 rounded-tr-sm' 
                    : 'bg-slate-700/80 text-slate-200 shadow-md rounded-tl-sm border border-slate-600/50'
                }`}>
                  <div className="whitespace-pre-wrap">{msg.content}</div>
                  
                  {msg.metadata?.actionRequired && msg.metadata?.options?.includes('approve') && (
                    <div className="mt-3 flex flex-row gap-2 border-t border-slate-600/50 pt-3">
                      <button
                        onClick={() => {
                          setMessages(prev => [...prev, { role: 'user', content: 'Approve' }]);
                          sendVisitorInput('Approve', undefined, sessionId || undefined);
                        }}
                        className="flex-1 bg-green-600/20 hover:bg-green-600/30 text-green-400 font-medium py-1.5 px-3 rounded text-xs transition-colors border border-green-500/30 flex items-center justify-center gap-1"
                      >
                        ✅ {t('authApprove')}
                      </button>
                      <button
                        onClick={() => {
                          setMessages(prev => [...prev, { role: 'user', content: 'Reject' }]);
                          sendVisitorInput('Reject', undefined, sessionId || undefined);
                        }}
                        className="flex-1 bg-red-600/20 hover:bg-red-600/30 text-red-400 font-medium py-1.5 px-3 rounded text-xs transition-colors border border-red-500/30 flex items-center justify-center gap-1"
                      >
                        ❌ {t('authReject')}
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
            {status === 'thinking' && progressLogs.length === 0 && (
              <div className="flex justify-start">
                <div className="bg-slate-700/80 rounded-2xl px-4 py-2 rounded-tl-sm flex space-x-2 border border-slate-600/50">
                  <div className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce" />
                  <div className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce delay-100" />
                  <div className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce delay-200" />
                </div>
              </div>
            )}
            
            {/* Terminal Progress Log overlay inside chat */}
            {progressLogs.length > 0 && (
               <div className="flex justify-start mb-4 w-full">
                  <div className="bg-black/90 rounded-xl p-4 w-full max-w-[95%] border border-indigo-500/30 font-mono text-xs text-green-400 overflow-y-auto max-h-64 shadow-2xl shadow-indigo-500/10">
                     <div className="flex items-center text-indigo-400/80 mb-3 border-b border-indigo-500/20 pb-2">
                       <Terminal size={14} className="mr-2" />
                       <span>NanoMate Edge Execution Log</span>
                       {status === 'thinking' && <Loader2 size={12} className="ml-auto animate-spin" />}
                     </div>
                     <div className="space-y-1 scrollbar-thin scrollbar-thumb-indigo-500/50 pr-2">
                        {progressLogs.map((log, idx) => (
                          <div key={idx} className="break-words whitespace-pre-wrap">{'> '}{log}</div>
                        ))}
                     </div>
                  </div>
               </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Controls */}
          <div className="p-4 border-t border-slate-700/50 bg-slate-900/80">
            {/* Ice Breaker Actions */}
            <div className="flex gap-2 mb-4 overflow-x-auto pb-2 scrollbar-hide">
              <button 
                onClick={() => triggerIntent('leave_message', t('vcActionLeaveMessage'))}
                className="flex-shrink-0 flex items-center px-3 py-1.5 bg-indigo-500/10 hover:bg-indigo-500/20 border border-indigo-500/30 text-indigo-300 rounded-full text-xs transition-colors"
              >
                <MessageCircle size={14} className="mr-1" />
                {t('vcActionLeaveMessage')}
              </button>
            </div>

            {/* Input Form */}
            <div className="relative flex items-end gap-2 w-full">
              {/* Interim Transcript Overlay */}
              {interimTranscript && (
                <div className="absolute bottom-full left-12 mb-2 bg-indigo-900/90 text-indigo-200 text-sm px-3 py-2 rounded-xl backdrop-blur-md border border-indigo-500/50 shadow-lg whitespace-normal break-words max-w-[80%] z-20 animate-pulse">
                  {interimTranscript}
                </div>
              )}
              
              <button
                onClick={toggleListening}
                className={`p-3 shrink-0 rounded-xl transition-all shadow-lg border ${
                  isListening 
                    ? 'bg-red-500/20 text-red-500 border-red-500/50 shadow-red-500/20' 
                    : 'bg-slate-800 hover:bg-slate-700 text-slate-400 border-slate-600'
                }`}
                title={isListening ? t('stopVoice') : t('startVoice')}
              >
                {isListening ? <Mic size={20} className="animate-pulse" /> : <MicOff size={20} />}
              </button>

              <textarea 
                rows={Math.min(3, input.split('\n').length)}
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={isListening ? t('listeningPlaceholder') : t('vcPlaceholder')}
                className={`flex-1 border text-slate-200 rounded-xl px-4 py-3 focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-none scrollbar-none transition-colors ${
                  isListening ? 'bg-slate-800/50 border-indigo-500/50' : 'bg-slate-800 border-slate-600'
                }`}
              />
              <button 
                onClick={handleSend}
                disabled={!input.trim() || status === 'thinking'}
                className="p-3 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white rounded-xl transition-all shadow-lg shadow-indigo-600/20"
              >
                <Send size={20} />
              </button>
            </div>
          </div>

        </div>
      </div>

      {/* Leave Message Modal */}
      {showLeaveMessageModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <div className="bg-slate-800 border border-slate-700 rounded-2xl p-6 w-full max-w-md shadow-2xl">
            <h3 className="text-xl font-bold mb-4 flex items-center gap-2">
              <MessageCircle className="text-indigo-400" />
              {t('vcLeaveMessageTitle')}
            </h3>
            <textarea
              className="w-full h-32 bg-slate-900 border border-slate-700 rounded-xl p-3 text-slate-200 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 mb-4 resize-none"
              placeholder={t('vcLeaveMessagePlaceholder')}
              value={leaveMessageInput}
              onChange={(e) => setLeaveMessageInput(e.target.value)}
              autoFocus
            />
            <div className="flex justify-end gap-3">
              <button
                className="px-4 py-2 rounded-lg text-slate-300 hover:bg-slate-700 transition-colors"
                onClick={() => {
                  setShowLeaveMessageModal(false);
                  setLeaveMessageInput('');
                }}
              >
                {t('vcCancel')}
              </button>
              <button
                className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg transition-colors flex items-center gap-2 disabled:opacity-50"
                onClick={handleLeaveMessageSubmit}
                disabled={!leaveMessageInput.trim()}
              >
                <Send size={16} />
                {t('vcSubmit')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default VisitorCard;