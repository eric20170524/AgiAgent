import React, { useState, useRef, useEffect } from 'react';
import { X, Send, Sparkles, Mic, Share2, Smartphone, Monitor, Check, Copy, ExternalLink, StopCircle, Loader2 } from 'lucide-react';
import { AppProject, ChatMessage, Voice } from '../types';
import { VOICES } from '../constants';
import { api } from '../services/api';
import Live2DViewer, { Live2DViewerRef } from './Live2DViewer';
import { useAgentSocket } from '../hooks/useAgentSocket';

interface AppPreviewModalProps {
  app: AppProject;
  onClose: () => void;
  initialShowShare?: boolean;
}

// ASR Configuration
const ASR_WS_URL = 'ws://localhost:8000/ws/audio';
const SAMPLE_RATE = 16000; // Target sample rate for ASR
const SILENCE_THRESHOLD = 0.01; // RMS threshold for silence
const SILENCE_DURATION = 1500; // ms to wait before finalize

const AppPreviewModal: React.FC<AppPreviewModalProps> = ({ app, onClose, initialShowShare = false }) => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(true);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  
  const [deviceMode, setDeviceMode] = useState<'desktop' | 'mobile'>('desktop');
  const [showShare, setShowShare] = useState(initialShowShare);
  const [copied, setCopied] = useState(false);

  // Recording State
  const [isRecording, setIsRecording] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false); // WS connecting state

  // Find associated voice for preview to detect language preference
  const voice = VOICES.find(v => v.id === app.voiceId) || VOICES[0];

  const handleAgentMessage = React.useCallback((response: any) => {
    let responseText = '';
    let responseAudio = response.audio;

    if (response.text && !response.event) { // Ignore raw events if they duplicate
      responseText = response.text;
    } else if ((response.event === 'avatarResponse' || response.event === 'avatar_response') && response.payload?.textReply) {
      responseText = response.payload.textReply;
      responseAudio = response.payload?.audioStreamUrl || response.audio;
    }

    if (responseText) {
      setMessages(prev => [...prev, { role: 'model', content: responseText, metadata: response.metadata }]);
      setIsTyping(false);
      if (app.type === 'live2d' && live2dRef.current) {
        if (responseAudio) {
            live2dRef.current.playAudio(responseAudio);
        } else {
            live2dRef.current.speak(responseText, voice?.language || 'zh');
        }
      }
    }
  }, [app.type, voice?.language]);

  const { connect, disconnect, sendMessage, isConnected } = useAgentSocket(handleAgentMessage);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const live2dRef = useRef<Live2DViewerRef>(null);

  // Audio & WS Refs
  const socketRef = useRef<WebSocket | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const silenceStartRef = useRef<number | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;
    if (app.id) {
      connect(app.id);
      api.getLatestSession(app.id).then(sessionData => {
        if (!active) return;
        if (sessionData && sessionData.id) {
          setSessionId(sessionData.id);
          api.getChatMessages(sessionData.id, 20, 0).then(history => {
            if (!active) return;
            if (history.length > 0) {
              setMessages(history.map(m => ({ 
                role: m.role === 'user' ? 'user' : 'model', 
                content: m.content 
              })));
              setOffset(history.length);
              setHasMore(history.length === 20);
            } else {
              setMessages([{ role: 'model', content: `Hello! I am ${app.name}. How can I help you?` }]);
              setHasMore(false);
            }
          });
        }
      }).catch(err => {
        console.error("Failed to load session history", err);
        if (active) setMessages([{ role: 'model', content: `Hello! I am ${app.name}. How can I help you?` }]);
      });
    } else {
      setMessages([{ role: 'model', content: `Hello! I am ${app.name}. How can I help you?` }]);
    }

    return () => {
      active = false;
      disconnect();
      stopRecording();
    };
  }, [app, connect, disconnect]);

  const prevLastMessageRef = useRef<string | null>(null);

  useEffect(() => {
    const lastMsg = messages[messages.length - 1];
    const lastMsgContent = lastMsg ? lastMsg.content : null;
    if (lastMsgContent !== prevLastMessageRef.current || isTyping) {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
      prevLastMessageRef.current = lastMsgContent;
    }
  }, [messages, isTyping]);

  const handleScroll = async (e: React.UIEvent<HTMLDivElement>) => {
    if (!sessionId || isLoadingHistory || !hasMore) return;
    const { scrollTop, scrollHeight } = e.currentTarget;
    if (scrollTop === 0) {
      setIsLoadingHistory(true);
      try {
        const moreMessages = await api.getChatMessages(sessionId, 20, offset);
        if (moreMessages.length > 0) {
          setMessages(prev => [
            ...moreMessages.map(m => ({ 
              id: m.id || String(Date.now()),
              sessionId: m.sessionId || '',
              role: m.role === 'user' ? 'user' : 'model', 
              content: m.content || m.text || '',
              isLeaveMessage: m.isLeaveMessage || false,
              metadata: m.metadata || {},
              createdAt: m.createdAt || new Date().toISOString()
            }) as unknown as ChatMessage), 
            ...prev
          ]);
          setOffset(prev => prev + moreMessages.length);
          setHasMore(moreMessages.length === 20);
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

  const handleSend = async (overrideText?: string) => {
    const textToSend = overrideText || input;
    if (!textToSend.trim()) return;

    if (!isConnected) {
      alert('连接已断开，请刷新页面重试 / Connection lost, please refresh the page.');
      return;
    }

    if (live2dRef.current?.resumeAudio) {
      live2dRef.current.resumeAudio();
    }

    setInput('');
    setMessages(prev => [...prev, { role: 'user', content: textToSend }]);    setIsTyping(true);
    sendMessage(textToSend, [], sessionId || undefined);
  };

  const handleCopyLink = () => {
      const url = app.shareUrl || `${window.location.origin}/#/card/${app.agentId || app.id}`;
      navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
  };

  // --- ASR Logic ---

  const downsampleBuffer = (buffer: Float32Array, inputRate: number, outputRate: number) => {
      if (outputRate === inputRate) return buffer;
      const ratio = inputRate / outputRate;
      const newLength = Math.round(buffer.length / ratio);
      const result = new Float32Array(newLength);
      let offsetResult = 0;
      let offsetBuffer = 0;
      
      while (offsetResult < result.length) {
          const nextOffsetBuffer = Math.round((offsetResult + 1) * ratio);
          let accum = 0, count = 0;
          for (let i = offsetBuffer; i < nextOffsetBuffer && i < buffer.length; i++) {
              accum += buffer[i];
              count++;
          }
          result[offsetResult] = count > 0 ? accum / count : 0;
          offsetResult++;
          offsetBuffer = nextOffsetBuffer;
      }
      return result;
  };

  const startRecording = async () => {
    if (isRecording) return;
    setIsConnecting(true);

    try {
        // 1. Initialize WebSocket
        const socket = new WebSocket(ASR_WS_URL);
        socketRef.current = socket;

        socket.onopen = async () => {
            console.log("[ASR] Connected");
            setIsConnecting(false);
            setIsRecording(true);
            await initAudio();
        };

        socket.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                if (data.status === 'success' && data.text) {
                    // Interim result
                    setInput(prev => {
                       // Simple heuristic to append or replace based on update speed
                       // For this demo, we just show what server sends as current buffer
                       return data.text;
                    });
                } else if (data.status === 'final_success' && data.text) {
                    // Final result
                    console.log("[ASR] Final:", data.text);
                    stopRecording();
                    handleSend(data.text);
                }
            } catch (e) {
                console.error("[ASR] Msg Error", e);
            }
        };

        socket.onerror = (e) => {
            console.error("[ASR] WebSocket Error", e);
            stopRecording();
        };

        socket.onclose = () => {
            console.log("[ASR] Disconnected");
            stopRecording();
        };

    } catch (err) {
        console.error("Failed to start recording:", err);
        setIsConnecting(false);
    }
  };

  const initAudio = async () => {
      try {
          const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
          streamRef.current = stream;

          const AudioContextClass = window.AudioContext || (window as any).webkitAudioContext;
          const context = new AudioContextClass();
          audioContextRef.current = context;
          const source = context.createMediaStreamSource(stream);
          
          // Use ScriptProcessor for raw audio access (worklet is better but requires external file)
          const processor = context.createScriptProcessor(4096, 1, 1);
          processorRef.current = processor;

          processor.onaudioprocess = (e) => {
              if (!socketRef.current || socketRef.current.readyState !== WebSocket.OPEN) return;

              const inputData = e.inputBuffer.getChannelData(0);
              
              // 1. VAD (Silence Detection)
              let sum = 0;
              for (let i = 0; i < inputData.length; i++) {
                  sum += inputData[i] * inputData[i];
              }
              const rms = Math.sqrt(sum / inputData.length);
              
              if (rms < SILENCE_THRESHOLD) {
                  if (silenceStartRef.current === null) {
                      silenceStartRef.current = Date.now();
                  } else if (Date.now() - silenceStartRef.current > SILENCE_DURATION) {
                      // Silence detected for too long -> Finalize
                      console.log("[ASR] Silence detected, finalizing...");
                      socketRef.current.send(JSON.stringify({ control: "finalize" }));
                      silenceStartRef.current = null; // Reset to avoid double send
                  }
              } else {
                  silenceStartRef.current = null;
              }

              // 2. Downsample & Convert
              const downsampled = downsampleBuffer(inputData, context.sampleRate, SAMPLE_RATE);
              const pcmData = new Int16Array(downsampled.length);
              for (let i = 0; i < downsampled.length; i++) {
                  // float to int16
                  pcmData[i] = Math.max(-1, Math.min(1, downsampled[i])) * 0x7FFF;
              }

              // 3. Send
              socketRef.current.send(pcmData.buffer);
          };

          source.connect(processor);
          processor.connect(context.destination); // Start processing
      } catch (e) {
          console.error("[ASR] Audio Init Error", e);
          stopRecording();
      }
  };

  const stopRecording = () => {
      setIsRecording(false);
      setIsConnecting(false);
      silenceStartRef.current = null;

      if (socketRef.current) {
          // If we are manually stopping, let's try to finalize first if open
          if (socketRef.current.readyState === WebSocket.OPEN) {
             socketRef.current.send(JSON.stringify({ control: "finalize" }));
             // Allow a brief moment for final result before closing? 
             // Ideally server sends final result immediately. 
             // We close socket after a short delay or let server close.
             // For safety here:
             setTimeout(() => socketRef.current?.close(), 500);
          } else {
             socketRef.current.close();
          }
          socketRef.current = null;
      }

      if (processorRef.current) {
          processorRef.current.disconnect();
          processorRef.current = null;
      }
      if (streamRef.current) {
          streamRef.current.getTracks().forEach(track => track.stop());
          streamRef.current = null;
      }
      if (audioContextRef.current) {
          audioContextRef.current.close();
          audioContextRef.current = null;
      }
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

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/80 backdrop-blur-sm animate-fade-in">
      <div className={`bg-slate-50 relative flex flex-col shadow-2xl transition-all duration-300 overflow-hidden ${
          deviceMode === 'mobile' 
          ? 'w-[375px] h-[700px] rounded-[3rem] border-[8px] border-slate-800' 
          : 'w-[90vw] max-w-5xl h-[85vh] rounded-2xl border border-slate-600'
      }`}>
        
        {/* Header */}
        <div className={`flex items-center justify-between px-6 py-4 bg-white border-b border-slate-200 z-10 ${deviceMode === 'mobile' ? 'pt-12' : ''}`}>
            <div className="flex items-center gap-3">
                <div className={`w-10 h-10 rounded-full overflow-hidden border border-slate-200 ${app.type === 'live2d' ? 'bg-indigo-50' : 'bg-slate-100'}`}>
                    <img src={app.imageUrl} className="w-full h-full object-cover" alt="icon" />
                </div>
                <div>
                    <h3 className="font-bold text-slate-800 leading-tight">
                        {app.name} 
                        {app.creatorName && <span className="text-xs text-slate-400 font-normal ml-2">by {app.creatorName}</span>}
                    </h3>
                    <div className="flex items-center gap-1.5">
                        <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                        <span className="text-xs text-slate-500">Online</span>
                    </div>
                </div>
            </div>
            <div className="flex items-center gap-2">
                 {/* Device Toggles */}
                 <div className="bg-slate-100 rounded-lg p-1 flex mr-2">
                     <button 
                        onClick={() => setDeviceMode('desktop')}
                        className={`p-1.5 rounded ${deviceMode === 'desktop' ? 'bg-white shadow text-indigo-600' : 'text-slate-400'}`}
                     >
                        <Monitor size={16} />
                     </button>
                     <button 
                        onClick={() => setDeviceMode('mobile')}
                        className={`p-1.5 rounded ${deviceMode === 'mobile' ? 'bg-white shadow text-indigo-600' : 'text-slate-400'}`}
                     >
                        <Smartphone size={16} />
                     </button>
                 </div>
                 
                 <button 
                    onClick={() => setShowShare(true)}
                    className="p-2 hover:bg-slate-100 rounded-full text-slate-600 transition-colors"
                 >
                    <Share2 size={20} />
                 </button>
                 <button onClick={onClose} className="p-2 hover:bg-red-50 hover:text-red-500 rounded-full text-slate-400 transition-colors">
                    <X size={24} />
                 </button>
            </div>
        </div>

        {/* Main Content */}
        <div className={`flex-1 flex relative overflow-hidden ${deviceMode === 'mobile' ? 'flex-col' : 'flex-row'}`}>
            
            {/* Visual Area (Avatar) */}
            <div className={`relative bg-gradient-to-b from-indigo-50 to-white overflow-hidden flex items-center justify-center ${
                deviceMode === 'mobile' ? 'h-1/2 w-full border-b border-slate-100' : 'flex-1 h-full'
            }`}>
                 {app.type === 'live2d' && app.modelUrl ? (
                     <Live2DViewer 
                        ref={live2dRef}
                        modelUrl={app.modelUrl} 
                        className="w-full h-full"
                     />
                 ) : (
                     <div className={`relative w-full h-full flex items-end justify-center ${isTyping ? 'animate-pulse' : ''}`}>
                         <img src={app.imageUrl} className="h-[90%] object-contain drop-shadow-xl" alt={app.name} />
                         {isTyping && (
                             <div className="absolute inset-0 bg-white/20 animate-pulse mix-blend-overlay"></div>
                         )}
                     </div>
                 )}

                 {/* Type Badge */}
                 <div className="absolute top-4 left-4 px-2 py-1 bg-black/20 backdrop-blur-md rounded text-white text-[10px] font-bold uppercase tracking-wide">
                     {app.type} Mode
                 </div>
                 
                 {/* Recording Indicator */}
                 {(isRecording || isConnecting) && (
                    <div className="absolute bottom-6 left-1/2 -translate-x-1/2 flex items-center gap-2 bg-slate-900/80 text-white px-4 py-2 rounded-full backdrop-blur-md animate-in fade-in slide-in-from-bottom-4">
                        {isConnecting ? (
                            <>
                               <Loader2 size={16} className="animate-spin text-indigo-400" />
                               <span className="text-xs font-bold">Connecting...</span>
                            </>
                        ) : (
                            <>
                               <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-pulse"></span>
                               <span className="text-xs font-bold">Listening...</span>
                               <div className="flex gap-0.5 items-end h-3 ml-2">
                                   <div className="w-1 bg-white/50 animate-bounce h-2"></div>
                                   <div className="w-1 bg-white/50 animate-bounce delay-100 h-3"></div>
                                   <div className="w-1 bg-white/50 animate-bounce delay-75 h-1.5"></div>
                               </div>
                            </>
                        )}
                    </div>
                 )}
            </div>

            {/* Chat Area */}
            <div className={`flex flex-col bg-white ${
                deviceMode === 'mobile' ? 'h-1/2 w-full' : 'w-[400px] border-l border-slate-200 shadow-lg z-10'
            }`}>
                 {/* Messages */}
                 <div ref={messagesContainerRef} onScroll={handleScroll} className="flex-1 overflow-y-auto p-4 space-y-4 bg-slate-50">
                     {isLoadingHistory && (
                       <div className="text-center py-2"><span className="text-xs text-slate-400">Loading history...</span></div>
                     )}
                     {messages.map((msg, idx) => (
                         <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                             <div className={`max-w-[85%] p-3 rounded-2xl text-sm shadow-sm ${
                                 msg.role === 'user' 
                                 ? 'bg-indigo-600 text-white rounded-tr-none' 
                                 : 'bg-white text-slate-700 border border-slate-100 rounded-tl-none'
                             }`}>
                                 <div className="whitespace-pre-wrap">{msg.content}</div>
                                 
                                 {msg.metadata?.actionRequired && msg.metadata?.options?.includes('approve') && (
                                   <div className="mt-3 flex flex-row gap-2 border-t border-slate-100 pt-3">
                                     <button
                                       onClick={() => {
                                         setMessages(prev => [...prev, { role: 'user', content: 'Approve' }]);
                                         sendMessage('Approve', [], sessionId || undefined);
                                       }}
                                       className="flex-1 bg-green-50 hover:bg-green-100 text-green-600 font-medium py-1.5 px-3 rounded text-xs transition-colors border border-green-200 flex items-center justify-center gap-1"
                                     >
                                       ✅ Approve
                                     </button>
                                     <button
                                       onClick={() => {
                                         setMessages(prev => [...prev, { role: 'user', content: 'Reject' }]);
                                         sendMessage('Reject', [], sessionId || undefined);
                                       }}
                                       className="flex-1 bg-red-50 hover:bg-red-100 text-red-600 font-medium py-1.5 px-3 rounded text-xs transition-colors border border-red-200 flex items-center justify-center gap-1"
                                     >
                                       ❌ Reject
                                     </button>
                                   </div>
                                 )}
                             </div>
                         </div>
                     ))}
                     {isTyping && (
                         <div className="flex justify-start">
                            <div className="bg-white border border-slate-100 p-3 rounded-2xl rounded-tl-none flex gap-1">
                                <span className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-bounce"></span>
                                <span className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-bounce delay-100"></span>
                                <span className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-bounce delay-200"></span>
                            </div>
                         </div>
                     )}
                     <div ref={messagesEndRef} />
                 </div>

                 {/* Input */}
                 <div className="p-4 bg-white border-t border-slate-100">
                     <div className="relative flex items-center">
                         <textarea
                            ref={inputRef as any}
                            rows={Math.min(3, input.split('\n').length)}
                            value={input}
                            onChange={(e) => setInput(e.target.value)}
                            onKeyDown={handleKeyDown}
                            placeholder={`Chat with ${app.name}...`}
                            disabled={isRecording}
                            className={`w-full bg-slate-100 border-0 rounded-2xl pl-4 pr-12 py-3 text-sm focus:ring-2 focus:ring-indigo-500 outline-none transition-all resize-none scrollbar-none ${isRecording ? 'pl-10 text-slate-500 italic' : ''}`}
                         />
                         
                         {/* Mic Icon overlay on input when recording */}
                         {isRecording && (
                             <div className="absolute left-3 text-red-500 animate-pulse">
                                 <Mic size={16} fill="currentColor" />
                             </div>
                         )}

                         <button 
                             className={`absolute right-2 p-2 rounded-full text-white transition-all shadow-md flex items-center justify-center w-8 h-8 ${
                                 isRecording 
                                 ? 'bg-red-500 hover:bg-red-600 hover:scale-110' 
                                 : 'bg-indigo-600 hover:bg-indigo-700'
                             }`} 
                             onClick={isRecording ? stopRecording : (input ? () => handleSend() : startRecording)}
                         >
                             {isRecording ? <StopCircle size={16} /> : (input ? <Send size={16} /> : <Mic size={16} />)}
                         </button>
                     </div>
                     <div className="mt-2 text-center">
                         <p className="text-[10px] text-slate-400 flex items-center justify-center gap-1">
                             <Sparkles size={10} /> Powered by Gemini 2.5 Flash
                         </p>
                     </div>
                 </div>
            </div>
        </div>
        
        {/* Share Modal Overlay */}
        {showShare && (
            <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm animate-fade-in px-4">
                <div className="bg-white rounded-2xl w-full max-w-sm p-6 shadow-2xl transform transition-all scale-100">
                    <div className="flex justify-between items-center mb-4">
                        <h3 className="font-bold text-slate-800">Share App</h3>
                        <button onClick={() => setShowShare(false)} className="text-slate-400 hover:text-slate-600"><X size={20}/></button>
                    </div>
                    
                    {/* QR Code Placeholder */}
                    <div className="bg-slate-900 rounded-xl p-6 mb-6 flex flex-col items-center justify-center text-white relative overflow-hidden group">
                         <div className="absolute inset-0 bg-gradient-to-br from-indigo-500 to-purple-600 opacity-20"></div>
                         <div className="w-48 h-48 bg-white p-2 rounded-lg mb-2">
                             <img src={`https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=${encodeURIComponent(app.shareUrl || `${window.location.origin}/#/card/${app.agentId || app.id}`)}`} alt="QR Code" className="w-full h-full" />
                         </div>
                         <p className="text-xs opacity-80">Scan to chat on mobile</p>
                    </div>

                    <div className="space-y-3">
                         <label className="text-xs font-bold text-slate-500 uppercase">Public Link</label>
                         <div className="flex gap-2">
                             <input 
                                type="text" 
                                readOnly 
                                value={app.shareUrl || `${window.location.origin}/#/card/${app.agentId || app.id}`}
                                className="flex-1 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs text-slate-600"
                             />
                             <button 
                                onClick={handleCopyLink}
                                className={`px-3 py-2 rounded-lg border transition-colors flex items-center justify-center ${
                                    copied ? 'bg-emerald-50 border-emerald-200 text-emerald-600' : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                                }`}
                             >
                                 {copied ? <Check size={16} /> : <Copy size={16} />}
                             </button>
                         </div>
                         <button 
                             onClick={() => window.open(app.shareUrl || `${window.location.origin}/#/card/${app.agentId || app.id}`, '_blank')}
                             className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-bold flex items-center justify-center gap-2 transition-colors"
                         >
                             <ExternalLink size={16} /> Open in New Tab
                         </button>
                    </div>
                </div>
            </div>
        )}

      </div>
    </div>
  );
};

export default AppPreviewModal;