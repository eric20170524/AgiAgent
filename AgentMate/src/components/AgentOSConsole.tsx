import React, { useState, useEffect, useRef } from 'react';
import { Terminal, X, ChevronRight, Activity, Cpu } from 'lucide-react';
import { useAgentSocket } from '../hooks/useAgentSocket';
import { api } from '../services/api';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism';

const STORAGE_KEY_MESSAGES = 'agentOS_console_messages';
const STORAGE_KEY_COMMANDS = 'agentOS_console_commands';
const MAX_HISTORY = 100;

const AgentOSConsole: React.FC = () => {
  const [isAdmin, setIsAdmin] = useState<boolean>(false);
  const [isOpen, setIsOpen] = useState<boolean>(false);
  const [input, setInput] = useState<string>('');
  const [messages, setMessages] = useState<{ role: 'user' | 'assistant' | 'system', content: string, metadata?: any }[]>([]);
  
  // Command History State
  const [commandHistory, setCommandHistory] = useState<string[]>([]);
  const [historyIndex, setHistoryIndex] = useState<number>(-1);
  const [isAudioMuted, setIsAudioMuted] = useState<boolean>(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  
  // Hardcoded Kernel Agent ID matching backend
  const KERNEL_ID = "system_os_core";
  const { connect, disconnect, sendVisitorInput, isConnected, status, text, audio } = useAgentSocket();

  const audioContextRef = useRef<AudioContext | null>(null);

  // 1. Check permissions & Load initial state
  useEffect(() => {
    const checkRole = async () => {
      try {
        const user = await api.getMe();
        if (user && user.role === 'admin') {
          setIsAdmin(true);
        }
      } catch (e) {
        console.error("Failed to fetch user role for Agent OS Console");
      }
    };
    checkRole();

    // Load persisted logs and history
    try {
      const savedMessages = localStorage.getItem(STORAGE_KEY_MESSAGES);
      if (savedMessages) {
        setMessages(JSON.parse(savedMessages));
      } else {
        setMessages([{ role: 'system', content: 'AgentMate OS [Version 1.0.0]\n(c) AgentMate Corporation. All rights reserved.\n\n> KERNEL INITIALIZED.\n> AWAITING DIRECTIVES...' }]);
      }

      const savedCommands = localStorage.getItem(STORAGE_KEY_COMMANDS);
      if (savedCommands) {
        setCommandHistory(JSON.parse(savedCommands));
      }
    } catch (e) {
      console.warn("Failed to load console history from localStorage.");
    }
  }, []);

  // Persist messages to LocalStorage
  useEffect(() => {
    if (messages.length > 0) {
      // Keep only the last MAX_HISTORY messages
      const msgsToSave = messages.slice(-MAX_HISTORY);
      localStorage.setItem(STORAGE_KEY_MESSAGES, JSON.stringify(msgsToSave));
    }
  }, [messages]);

  // Persist command history to LocalStorage
  useEffect(() => {
    if (commandHistory.length > 0) {
      const cmdsToSave = commandHistory.slice(-50); // Keep last 50 commands
      localStorage.setItem(STORAGE_KEY_COMMANDS, JSON.stringify(cmdsToSave));
    }
  }, [commandHistory]);

  // 2. Manage WebSocket Connection
  useEffect(() => {
    if (isOpen && isAdmin) {
      connect(KERNEL_ID);
    }
    return () => {
      if (!isOpen) {
        disconnect();
      }
    };
  }, [isOpen, isAdmin, connect, disconnect]);

  // 3. Listen to incoming responses (Execution Layer -> Perception)
  useEffect(() => {
    if (text && status !== 'idle') {
      setMessages(prev => {
        const lastMsg = prev[prev.length - 1];
        if (lastMsg && lastMsg.role === 'assistant' && lastMsg.content === text) return prev;
        
        const filtered = prev.filter(m => m.content !== '> OS is computing...');
        return [...filtered, { role: 'assistant', content: text }];
      });
    }
  }, [text, status]);

  // 4. Play Audio when received
  useEffect(() => {
    if (audio && status !== 'idle' && !isAudioMuted) {
        const play = async () => {
            try {
                if (!audioContextRef.current) {
                    audioContextRef.current = new (window.AudioContext || (window as any).webkitAudioContext)();
                }
                const ctx = audioContextRef.current;
                if (ctx.state === 'suspended') {
                    await ctx.resume();
                }
                
                const audioData = Uint8Array.from(atob(audio), c => c.charCodeAt(0));
                const buffer = await ctx.decodeAudioData(audioData.buffer);
                const source = ctx.createBufferSource();
                source.buffer = buffer;
                source.connect(ctx.destination);
                source.start(0);
            } catch (e) {
                console.error("[AgentOS] Failed to play kernel audio", e);
            }
        };
        play();
    }
  }, [audio, status, isAudioMuted]);

  // Auto scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, status]);

  // Local Command Dispatcher
  const handleLocalCommand = (cmd: string) => {
    const parts = cmd.trim().split(/\s+/);
    const command = parts[0].toLowerCase();
    
    setMessages(prev => [...prev, { role: 'user', content: cmd }]);

    switch (command) {
      case '/help':
        setMessages(prev => [...prev, { role: 'system', content: `[AVAILABLE LOCAL COMMANDS]
  /help       - Show this help message
  /clear      - Clear the console screen
  /status     - Show current OS connection status
  /mute       - Disable OS voice output
  /unmute     - Enable OS voice output
  /disconnect - Force close the kernel connection
  /connect    - Re-establish kernel connection

> Any other input will be routed directly to the OS Kernel (LLM).` }]);
        break;
      case '/clear':
        setMessages([{ role: 'system', content: '> SCREEN CLEARED.' }]);
        localStorage.removeItem(STORAGE_KEY_MESSAGES);
        break;
      case '/status':
        setMessages(prev => [...prev, { role: 'system', content: `[OS STATUS REPORT]
  Connection: ${isConnected ? 'ONLINE' : 'OFFLINE'}
  Kernel ID: ${KERNEL_ID}
  Audio Out: ${isAudioMuted ? 'MUTED' : 'ACTIVE'}
  History Size: ${messages.length} lines` }]);
        break;
      case '/mute':
        setIsAudioMuted(true);
        setMessages(prev => [...prev, { role: 'system', content: '> AUDIO OUTPUT: DISABLED' }]);
        break;
      case '/unmute':
        setIsAudioMuted(false);
        setMessages(prev => [...prev, { role: 'system', content: '> AUDIO OUTPUT: ENABLED' }]);
        break;
      case '/disconnect':
        disconnect();
        setMessages(prev => [...prev, { role: 'system', content: '> CONNECTION SEVERED MANUALLY.' }]);
        break;
      case '/connect':
        connect(KERNEL_ID);
        setMessages(prev => [...prev, { role: 'system', content: '> INITIATING CONNECTION...' }]);
        break;
      default:
        setMessages(prev => [...prev, { role: 'system', content: `> ERROR: Unknown local command: ${command}` }]);
    }
  };

  const handleSend = () => {
    const trimmedInput = input.trim();
    if (!trimmedInput) return;

    // Save to command history
    setCommandHistory(prev => {
      // Don't save duplicate consecutive commands
      if (prev.length > 0 && prev[prev.length - 1] === trimmedInput) return prev;
      return [...prev, trimmedInput];
    });
    setHistoryIndex(-1); // Reset history navigation pointer

    // Intercept local commands
    if (trimmedInput.startsWith('/')) {
      handleLocalCommand(trimmedInput);
      setInput('');
      return;
    }

    if (!isConnected) {
        setMessages(prev => [...prev, { role: 'system', content: '> ERROR: NO CONNECTION TO KERNEL. Use /connect to retry.' }]);
        setInput('');
        return;
    }

    // Resume audio context on user interaction
    if (audioContextRef.current && audioContextRef.current.state === 'suspended') {
        audioContextRef.current.resume();
    }
    
    setMessages(prev => [...prev, { role: 'user', content: trimmedInput }]);
    sendVisitorInput(trimmedInput);
    setInput('');
    
    // Add optimistic thinking
    setMessages(prev => [...prev, { role: 'system', content: '> OS is computing...' }]);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      // Best practice: Cmd/Ctrl + Enter always sends
      if (e.metaKey || e.ctrlKey) {
        e.preventDefault();
        handleSend();
        return;
      }

      // "Double Enter" Logic: 
      // If we are on an empty line (input ends with \n) and press Enter, send it.
      // Or if the input is empty, just let it be.
      if (input.endsWith('\n')) {
        e.preventDefault();
        handleSend();
        return;
      }
      
      // Otherwise, single Enter in textarea just adds a newline (default behavior)
      // but since we want to be explicit and maybe support single-line input send 
      // if the user prefers, but they asked for double enter.
    } else if (e.key === 'ArrowUp') {
      // Only navigate history if cursor is at the start (or it's a single line)
      const target = e.target as HTMLTextAreaElement;
      if (target.selectionStart === 0) {
        e.preventDefault();
        if (commandHistory.length > 0) {
          const nextIndex = historyIndex === -1 ? commandHistory.length - 1 : Math.max(0, historyIndex - 1);
          setHistoryIndex(nextIndex);
          setInput(commandHistory[nextIndex]);
        }
      }
    } else if (e.key === 'ArrowDown') {
      // Only navigate history if cursor is at the end
      const target = e.target as HTMLTextAreaElement;
      if (target.selectionStart === input.length) {
        e.preventDefault();
        if (historyIndex !== -1) {
          const nextIndex = historyIndex + 1;
          if (nextIndex >= commandHistory.length) {
            setHistoryIndex(-1);
            setInput(''); // Clear input if we pass the latest command
          } else {
            setHistoryIndex(nextIndex);
            setInput(commandHistory[nextIndex]);
          }
        }
      }
    }
  };

  if (!isAdmin) return null;

  return (
    <>
      <div className="fixed bottom-6 right-6 z-[999]">
        <button
          onClick={() => setIsOpen(true)}
          className={`flex items-center justify-center p-4 rounded-full shadow-2xl transition-all duration-300 backdrop-blur-md border 
            ${isConnected 
              ? 'bg-emerald-900/80 border-emerald-400/50 text-emerald-400 hover:bg-emerald-800' 
              : 'bg-slate-900/80 border-slate-700 text-slate-400 hover:bg-slate-800'}`}
          title="Agent OS Kernel Console"
        >
          {isConnected ? <Activity size={24} className="animate-pulse" /> : <Terminal size={24} />}
        </button>
      </div>

      <div 
        className={`fixed top-0 right-0 h-full w-full md:w-[600px] z-[1000] transform transition-transform duration-500 ease-in-out
          bg-slate-950/95 backdrop-blur-xl border-l border-emerald-900/30 shadow-[0_0_50px_rgba(4,120,87,0.2)] font-mono flex flex-col
          ${isOpen ? 'translate-x-0' : 'translate-x-full'}`}
      >
        <div className="flex items-center justify-between p-4 border-b border-emerald-900/50 bg-slate-900/50 shrink-0">
          <div className="flex items-center gap-3">
            <Cpu className="text-emerald-400" size={20} />
            <div>
              <h2 className="text-emerald-400 font-bold tracking-widest text-sm uppercase">Agent OS Console</h2>
              <div className="flex items-center gap-2 mt-1">
                <div className={`w-2 h-2 rounded-full ${isConnected ? 'bg-emerald-500 animate-pulse' : 'bg-red-500'}`} />
                <span className="text-[10px] text-slate-500 uppercase tracking-widest">
                  {isConnected ? 'Link Established' : 'Connecting to Core...'}
                </span>
                {isAudioMuted && <span className="text-[10px] text-slate-500 bg-slate-800 px-1 rounded ml-1">MUTED</span>}
              </div>
            </div>
          </div>
          <button 
            onClick={() => setIsOpen(false)}
            className="p-2 text-slate-400 hover:text-emerald-400 hover:bg-emerald-900/20 rounded-lg transition-colors"
          >
            <ChevronRight size={20} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-4 scrollbar-thin scrollbar-thumb-emerald-900 scrollbar-track-transparent">
          {messages.map((msg, idx) => (
            <div key={idx} className="text-sm">
              {msg.role === 'system' && (
                <div className="text-slate-500 whitespace-pre-line">{msg.content}</div>
              )}
              {msg.role === 'user' && (
                <div className="flex items-start gap-2">
                  <span className="text-emerald-500 mt-1 shrink-0">root@agent-os:~$</span>
                  <span className="text-slate-300 whitespace-pre-line flex-1 mt-1 break-all">{msg.content}</span>
                </div>
              )}
              {msg.role === 'assistant' && (
                <div className="mt-2 text-emerald-400/90 pl-4 border-l-2 border-emerald-900/50 break-words w-full overflow-hidden">
                  <ReactMarkdown
                     remarkPlugins={[remarkGfm]}
                     components={{
                       code({node, inline, className, children, ...props}: any) {
                         const match = /language-(\w+)/.exec(className || '');
                         return !inline && match ? (
                           <SyntaxHighlighter
                             {...props}
                             children={String(children).replace(/\n$/, '')}
                             style={vscDarkPlus as any}
                             language={match[1]}
                             PreTag="div"
                             className="rounded-md border border-emerald-900/30 my-2 text-xs"
                             customStyle={{ backgroundColor: 'rgba(2, 6, 23, 0.5)', padding: '1rem', margin: '0.5rem 0' }}
                           />
                         ) : (
                           <code {...props} className="bg-emerald-900/30 text-emerald-300 px-1.5 py-0.5 rounded text-xs font-mono border border-emerald-900/50">
                             {children}
                           </code>
                         )
                       },
                       table({node, ...props}) {
                         return <div className="overflow-x-auto my-2"><table {...props} className="min-w-full divide-y divide-emerald-900/30 border border-emerald-900/30" /></div>
                       },
                       th({node, ...props}) {
                         return <th {...props} className="px-3 py-2 bg-emerald-900/20 text-left text-xs font-medium text-emerald-300 uppercase tracking-wider" />
                       },
                       td({node, ...props}) {
                         return <td {...props} className="px-3 py-2 whitespace-nowrap text-sm text-emerald-400/80 border-t border-emerald-900/30" />
                       },
                       p({node, ...props}) {
                           return <p {...props} className="mb-2 last:mb-0 leading-relaxed" />
                       },
                       a({node, ...props}) {
                           return <a {...props} className="text-indigo-400 hover:text-indigo-300 underline underline-offset-2" target="_blank" rel="noopener noreferrer" />
                       },
                       ul({node, ...props}) {
                           return <ul {...props} className="list-disc list-inside mb-2 space-y-1" />
                       },
                       ol({node, ...props}) {
                           return <ol {...props} className="list-decimal list-inside mb-2 space-y-1" />
                       }
                     }}
                  >
                    {msg.content}
                  </ReactMarkdown>

                  {msg.metadata?.actionRequired && msg.metadata?.options?.includes('approve') && (
                    <div className="mt-3 flex flex-row gap-2 border-t border-emerald-900/50 pt-3">
                      <button
                        onClick={() => {
                          setMessages(prev => [...prev, { role: 'user', content: 'Approve' }]);
                          sendVisitorInput('Approve');
                        }}
                        className="flex-1 bg-green-900/20 hover:bg-green-900/40 text-green-400 font-mono py-1.5 px-3 rounded text-xs transition-colors border border-green-500/30 flex items-center justify-center gap-1"
                      >
                        [APPROVE]
                      </button>
                      <button
                        onClick={() => {
                          setMessages(prev => [...prev, { role: 'user', content: 'Reject' }]);
                          sendVisitorInput('Reject');
                        }}
                        className="flex-1 bg-red-900/20 hover:bg-red-900/40 text-red-400 font-mono py-1.5 px-3 rounded text-xs transition-colors border border-red-500/30 flex items-center justify-center gap-1"
                      >
                        [REJECT]
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
          {status === 'thinking' && (
             <div className="text-emerald-400/50 animate-pulse mt-2 pl-4 border-l-2 border-emerald-900/50">_</div>
          )}
          <div ref={messagesEndRef} />
        </div>

        <div className="p-4 bg-slate-950 border-t border-emerald-900/30 shrink-0">
          <div className="flex items-start gap-2 relative">
            <span className="absolute left-4 top-3.5 text-emerald-500 font-bold select-none">{'>'}</span>
            <textarea
              rows={Math.min(5, input.split('\n').length)}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={(!isConnected && !input.startsWith('/')) || status === 'thinking'}
              placeholder="Enter system directive or /help..."
              className="w-full bg-slate-900/50 border border-emerald-900/50 rounded-lg py-3 pl-8 pr-4 text-emerald-400 
                placeholder:text-emerald-900/50 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500/50
                disabled:opacity-50 transition-all font-mono text-sm resize-none scrollbar-none"
              autoFocus
            />
          </div>
          <div className="mt-2 text-center text-[10px] text-slate-600 uppercase tracking-widest flex justify-between px-2">
            <span>Powered by Layered Architecture</span>
            <span>Local cmds: /help (Cmd+Enter to send)</span>
          </div>
        </div>      </div>
      
      {isOpen && (
        <div 
          className="fixed inset-0 bg-slate-950/50 backdrop-blur-sm z-[998] md:hidden transition-opacity"
          onClick={() => setIsOpen(false)}
        />
      )}
    </>
  );
};

export default AgentOSConsole;