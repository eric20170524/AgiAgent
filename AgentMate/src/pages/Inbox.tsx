import React, { useState, useEffect, useRef } from 'react';
import { Search, MessageSquare, User, Clock, Filter, Mail, AlertCircle, Loader2, CheckCircle, Send, Bot, ChevronLeft } from 'lucide-react';
import { useLanguage } from '../contexts/LanguageContext';
import { api } from '../services/api';

const Inbox: React.FC = () => {
  const { t } = useLanguage();
  const [sessions, setSessions] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [agentFilter, setAgentFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('needs_attention'); // 'needs_attention' | 'all'
  const [agents, setAgents] = useState<any[]>([]);
  
  const [replyText, setReplyText] = useState('');
  const [sendingReply, setSendingReply] = useState(false);
  const [resolving, setResolving] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [inboxSessions, myAgents] = await Promise.all([
        api.getInbox(statusFilter === 'all' ? 'all' : 'needs_attention'),
        api.getAgents()
      ]);
      setSessions(inboxSessions);
      setAgents(myAgents);
    } catch (err) {
      console.error("Failed to fetch inbox data", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [statusFilter]);

  useEffect(() => {
    if (selectedSessionId) {
      const fetchMessages = async () => {
        setLoadingMessages(true);
        try {
          const data = await api.getChatMessages(selectedSessionId, 100);
          setMessages(data);
        } catch (err) {
          console.error("Failed to fetch messages", err);
        } finally {
          setLoadingMessages(false);
        }
      };
      fetchMessages();
    } else {
      setMessages([]);
    }
  }, [selectedSessionId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleResolve = async () => {
    if (!selectedSessionId) return;
    setResolving(true);
    try {
      await api.resolveSession(selectedSessionId);
      // Refresh list
      await fetchData();
      setSelectedSessionId(null);
    } catch (err) {
      console.error(err);
    } finally {
      setResolving(false);
    }
  };

  const handleReply = async () => {
    if (!selectedSessionId || !replyText.trim()) return;
    setSendingReply(true);
    try {
      const res = await api.replySession(selectedSessionId, replyText);
      setMessages(prev => [...prev, res.chatMessage]);
      setReplyText('');
      // Update local session state
      setSessions(prev => prev.map(s => s.id === selectedSessionId ? { ...s, humanTakeover: true, status: 'active' } : s));
    } catch (err) {
      console.error(err);
    } finally {
      setSendingReply(false);
    }
  };

  const filteredSessions = sessions.filter(s => {
    const matchesSearch = s.visitor.name.toLowerCase().includes(searchQuery.toLowerCase()) || 
                          s.agentName.toLowerCase().includes(searchQuery.toLowerCase()) ||
                          (s.lastMessage && s.lastMessage.toLowerCase().includes(searchQuery.toLowerCase()));
    const matchesAgent = agentFilter === 'All' || s.agentId === agentFilter;
    return matchesSearch && matchesAgent;
  });

  const selectedSession = sessions.find(s => s.id === selectedSessionId);

  // Group by date
  const groupedSessions = filteredSessions.reduce((acc, session) => {
    const date = new Date(session.updatedAt).toLocaleDateString([], {month: 'short', day: 'numeric'});
    if (!acc[date]) acc[date] = [];
    acc[date].push(session);
    return acc;
  }, {} as Record<string, any[]>);

  return (
    <div className="flex h-full bg-white overflow-hidden absolute inset-0 md:relative">
      {/* Session List */}
      <div className={`${selectedSessionId ? 'hidden md:flex' : 'flex'} w-full md:w-80 border-r border-slate-200 flex-col bg-slate-50/30`}>
        <div className="p-4 border-b border-slate-200 bg-white">
          <div className="flex justify-between items-center mb-4">
            <h2 className="text-lg font-bold text-slate-800">{t('inbox')}</h2>
            <div className="flex bg-slate-100 p-1 rounded-lg">
              <button 
                onClick={() => setStatusFilter('needs_attention')}
                className={`px-3 py-1 text-xs font-medium rounded-md transition-all ${statusFilter === 'needs_attention' ? 'bg-white shadow-sm text-indigo-600' : 'text-slate-500 hover:text-slate-700'}`}
              >
                {t('needsAction')}
              </button>
              <button 
                onClick={() => setStatusFilter('all')}
                className={`px-3 py-1 text-xs font-medium rounded-md transition-all ${statusFilter === 'all' ? 'bg-white shadow-sm text-indigo-600' : 'text-slate-500 hover:text-slate-700'}`}
              >
                {t('all')}
              </button>
            </div>
          </div>
          
          <div className="relative mb-3">
            <input 
              type="text"
              placeholder={t('search')}
              className="w-full pl-9 pr-4 py-2 bg-slate-100 border-none rounded-xl text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" size={16} />
          </div>

          <div className="flex items-center gap-2 overflow-x-auto pb-1 scrollbar-none">
            <button 
              onClick={() => setAgentFilter('All')}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
                agentFilter === 'All' ? 'bg-indigo-600 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:border-indigo-300'
              }`}
            >
              {t('allAgents')}
            </button>
            {agents.map(agent => (
              <button 
                key={agent.id}
                onClick={() => setAgentFilter(agent.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
                  agentFilter === agent.id ? 'bg-indigo-600 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:border-indigo-300'
                }`}
              >
                {agent.name}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto">
          {loading ? (
            <div className="flex items-center justify-center h-32">
              <Loader2 className="animate-spin text-indigo-600" size={24} />
            </div>
          ) : filteredSessions.length === 0 ? (
            <div className="p-8 text-center text-slate-400">
              <MessageSquare size={32} className="mx-auto mb-2 opacity-20" />
              <p className="text-sm">{t('noMessages')}</p>
            </div>
          ) : (
            Object.entries(groupedSessions).map(([date, dateSessions]) => (
              <div key={date}>
                <div className="px-4 py-2 bg-slate-100/50 text-[10px] font-bold text-slate-500 uppercase tracking-wider sticky top-0 z-10 backdrop-blur-sm">
                  {date}
                </div>
                {(dateSessions as any[]).map((session: any) => (
                  <div 
                    key={session.id}
                    onClick={() => setSelectedSessionId(session.id)}
                    className={`p-4 border-b border-slate-100 cursor-pointer transition-all hover:bg-white relative ${
                      selectedSessionId === session.id ? 'bg-indigo-50/50' : ''
                    }`}
                  >
                    <div className="flex justify-between items-start mb-1">
                      <span className={`text-sm font-bold truncate pr-2 ${selectedSessionId === session.id ? 'text-indigo-600' : 'text-slate-800'}`}>
                        {session.visitor.name}
                      </span>
                      <span className="text-[10px] text-slate-400 whitespace-nowrap">
                        {new Date(session.updatedAt).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}
                      </span>
                    </div>
                    
                    <div className="flex flex-wrap items-center gap-1.5 mb-2">
                       <span className="text-[9px] font-bold text-slate-600 uppercase tracking-wider bg-slate-100 px-1.5 py-0.5 rounded flex items-center gap-1">
                          <User size={10} /> {session.agentName}
                       </span>
                       {session.status === 'needs_attention' && session.attentionReason === 'leave_message' && (
                         <span className="text-[9px] font-bold text-red-600 uppercase tracking-wider bg-red-50 px-1.5 py-0.5 rounded border border-red-100">
                            {t('hasLeaveMessage')}
                         </span>
                       )}
                       {session.status === 'needs_attention' && session.attentionReason === 'ai_escalation' && (
                         <span className="text-[9px] font-bold text-amber-600 uppercase tracking-wider bg-amber-50 px-1.5 py-0.5 rounded border border-amber-100">
                            {t('needsReview')}
                         </span>
                       )}
                       {session.humanTakeover && (
                         <span className="text-[9px] font-bold text-indigo-600 uppercase tracking-wider bg-indigo-50 px-1.5 py-0.5 rounded border border-indigo-100">
                            {t('takeOver')}
                         </span>
                       )}
                       {session.status === 'resolved' && (
                         <span className="text-[9px] font-bold text-emerald-600 uppercase tracking-wider bg-emerald-50 px-1.5 py-0.5 rounded border border-emerald-100">
                            {t('resolved')}
                         </span>
                       )}
                    </div>

                    <p className="text-xs text-slate-500 line-clamp-2 leading-relaxed">
                      {session.lastMessage || "No content"}
                    </p>

                    {session.status === 'needs_attention' && (
                      <div className="absolute top-4 right-4 translate-x-1/2 -translate-y-1/2">
                        <span className="flex h-2 w-2">
                          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75"></span>
                          <span className="relative inline-flex rounded-full h-2 w-2 bg-red-500"></span>
                        </span>
                      </div>
                    )}
                    
                    {selectedSessionId === session.id && (
                      <div className="absolute left-0 top-0 bottom-0 w-1 bg-indigo-600" />
                    )}
                  </div>
                ))}
              </div>
            ))
          )}
        </div>
      </div>

      {/* Chat History Container */}
      <div className={`${!selectedSessionId ? 'hidden md:flex' : 'flex'} flex-1 flex-col bg-white w-full h-full`}>
        {selectedSessionId ? (
          <>
            <div className="p-3 md:p-4 border-b border-slate-100 flex justify-between items-center bg-white/80 backdrop-blur-md sticky top-0 z-10 shrink-0">
              <div className="flex items-center gap-2 md:gap-3 min-w-0">
                <button 
                  onClick={() => setSelectedSessionId(null)}
                  className="md:hidden p-1.5 -ml-1 text-slate-500 hover:bg-slate-100 rounded-lg shrink-0"
                >
                  <ChevronLeft size={24} />
                </button>
                <div className="w-8 h-8 md:w-10 md:h-10 rounded-full bg-indigo-50 flex items-center justify-center text-indigo-600 shrink-0">
                  <User size={18} className="md:w-5 md:h-5" />
                </div>
                <div className="min-w-0">
                  <h3 className="font-bold text-slate-800 text-sm md:text-base truncate">{selectedSession?.visitor.name}</h3>
                  <div className="flex items-center gap-1.5 md:gap-2 text-[10px] md:text-xs text-slate-400">
                    <span className="bg-slate-100 px-1 md:px-1.5 py-0.5 rounded uppercase font-bold tracking-widest truncate max-w-[80px] md:max-w-none">{selectedSession?.agentName}</span>
                    <span className="shrink-0">•</span>
                    <Clock size={10} className="shrink-0 md:w-3 md:h-3" />
                    <span className="truncate">{new Date(selectedSession?.updatedAt).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})}</span>
                  </div>
                </div>
              </div>
              
              <div className="flex items-center gap-2 md:gap-3 shrink-0 ml-2">
                 {selectedSession?.status === 'needs_attention' && (
                   <button 
                     onClick={handleResolve}
                     disabled={resolving}
                     className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-50 text-emerald-600 hover:bg-emerald-100 rounded-lg text-sm font-medium transition-colors disabled:opacity-50"
                   >
                     {resolving ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle size={16} />}
                     {t('markAsResolved')}
                   </button>
                 )}
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-6 bg-slate-50/50">
              {loadingMessages ? (
                <div className="flex items-center justify-center h-full">
                  <Loader2 className="animate-spin text-indigo-600" size={32} />
                </div>
              ) : messages.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-full text-slate-400">
                  <AlertCircle size={48} className="mb-4 opacity-10" />
                  <p>No message history found</p>
                </div>
              ) : (
                messages.map((msg, idx) => (
                  <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-start' : 'justify-end'}`}>
                    <div className={`max-w-[75%] group relative`}>
                      <div className={`p-4 rounded-2xl text-sm shadow-sm border ${
                        msg.role === 'user' 
                          ? 'bg-white border-slate-200 text-slate-800 rounded-tl-none' 
                          : 'bg-indigo-600 border-indigo-500 text-white rounded-tr-none'
                      }`}>
                        {msg.isLeaveMessage && (
                          <div className="flex items-center gap-1.5 mb-2 pb-2 border-b border-indigo-400/30 text-indigo-100 text-[10px] font-bold uppercase tracking-wider">
                            <AlertCircle size={12} />
                            {t('hasLeaveMessage')}
                          </div>
                        )}
                        <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                      </div>
                      <div className={`mt-1 text-[10px] text-slate-400 flex items-center gap-2 ${msg.role === 'user' ? 'justify-start' : 'justify-end'}`}>
                         <span>{new Date(msg.createdAt).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}</span>
                         {msg.role !== 'user' && (
                            <span className="flex items-center gap-1">
                                <Bot size={10} /> AI
                            </span>
                         )}
                      </div>
                    </div>
                  </div>
                ))
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Human Takeover Input Area */}
            <div className="p-4 bg-white border-t border-slate-200">
               {!selectedSession?.humanTakeover && selectedSession?.status !== 'resolved' && (
                 <div className="mb-3 text-xs text-slate-500 flex items-center gap-2 justify-center bg-slate-50 py-2 rounded-lg border border-slate-100">
                    <Bot size={14} className="text-indigo-400" />
                    {t('aiTakingOver')}
                 </div>
               )}
               <div className="flex gap-2 items-end">
                 <textarea
                   value={replyText}
                   onChange={(e) => setReplyText(e.target.value)}
                   onKeyDown={(e) => {
                     if (e.key === 'Enter' && !e.shiftKey) {
                       e.preventDefault();
                       handleReply();
                     }
                   }}
                   placeholder={t('humanReply')}
                   className="flex-1 max-h-32 min-h-[44px] p-3 bg-slate-100 border-transparent focus:border-indigo-500 focus:bg-white focus:ring-0 rounded-xl resize-none text-sm transition-colors"
                   rows={1}
                 />
                 <button
                   onClick={handleReply}
                   disabled={!replyText.trim() || sendingReply}
                   className="p-3 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 disabled:opacity-50 disabled:hover:bg-indigo-600 transition-colors flex items-center justify-center"
                 >
                   {sendingReply ? <Loader2 size={20} className="animate-spin" /> : <Send size={20} />}
                 </button>
               </div>
            </div>
          </>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-slate-400 p-8">
            <div className="w-20 h-20 bg-slate-50 rounded-3xl flex items-center justify-center mb-6 border border-slate-100 shadow-inner">
               <Mail size={40} className="text-slate-200" />
            </div>
            <h3 className="text-lg font-bold text-slate-600 mb-2">{t('inbox')}</h3>
            <p className="text-sm max-w-xs text-center leading-relaxed">
              {t('selectConversation')}
            </p>
          </div>
        )}
      </div>
    </div>
  );
};

export default Inbox;