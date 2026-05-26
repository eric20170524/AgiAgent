import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { Loader2, MessageSquare, AlertCircle, RefreshCw, X, ChevronRight } from 'lucide-react';
import { useLanguage } from '../contexts/LanguageContext';

export const AuditTab: React.FC<{ users: any[] }> = ({ users }) => {
  const { t } = useLanguage();
  const [selectedUser, setSelectedUser] = useState<string>('all');
  const [sessions, setSessions] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(true);
  const limit = 20;

  // Selected session for viewing messages
  const [selectedSession, setSelectedSession] = useState<any>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [msgLoading, setMsgLoading] = useState(false);

  useEffect(() => {
    fetchSessions(0, true);
  }, [selectedUser]);

  const fetchSessions = async (newOffset: number, reset: boolean = false) => {
    setLoading(true);
    try {
      const uId = selectedUser === 'all' ? undefined : selectedUser;
      const data = await api.getAuditSessions(uId, limit, newOffset);
      if (reset) {
        setSessions(data);
      } else {
        setSessions(prev => [...prev, ...data]);
      }
      setHasMore(data.length === limit);
      setOffset(newOffset);
    } catch (error) {
      console.error('Error fetching audit sessions', error);
    } finally {
      setLoading(false);
    }
  };

  const loadMore = () => {
    fetchSessions(offset + limit, false);
  };

  const viewMessages = async (session: any) => {
    setSelectedSession(session);
    setMsgLoading(true);
    try {
      const data = await api.getChatMessages(session.id, 100, 0);
      setMessages(data);
    } catch (err) {
      console.error('Failed to load messages', err);
    } finally {
      setMsgLoading(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
      <div className="p-6 border-b border-slate-100 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-800 flex items-center gap-2">
            <MessageSquare size={24} className="text-indigo-600" />
            {t('chatAudit')}
          </h2>
          <p className="text-sm text-slate-500 mt-1">{t('auditDesc')}</p>
        </div>
        <div className="flex items-center gap-3">
          <select 
            className="border-slate-200 border rounded-lg px-3 py-2 text-sm text-slate-700 outline-none focus:ring-2 focus:ring-indigo-500"
            value={selectedUser}
            onChange={(e) => setSelectedUser(e.target.value)}
          >
            <option value="all">{t('allUsers')}</option>
            {users.map(u => (
              <option key={u.id} value={u.id}>
                {u.fullName || u.email || u.id} ({u.role})
              </option>
            ))}
          </select>
          <button 
            onClick={() => fetchSessions(0, true)} 
            className="p-2 text-slate-400 hover:text-indigo-600 transition-colors"
          >
            <RefreshCw size={18} className={loading && offset === 0 ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      <div className="p-6">
        {selectedSession ? (
          <div className="border border-slate-200 rounded-xl overflow-hidden flex flex-col h-[500px]">
            <div className="bg-slate-50 px-4 py-3 flex justify-between items-center border-b border-slate-200">
              <span className="font-semibold text-slate-700 text-sm">Session: {selectedSession.title}</span>
              <button 
                onClick={() => setSelectedSession(null)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X size={20} />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-slate-50/50">
              {msgLoading ? (
                <div className="flex justify-center py-10"><Loader2 className="animate-spin text-indigo-500" /></div>
              ) : messages.length === 0 ? (
                <p className="text-center text-slate-500 mt-10">No messages found.</p>
              ) : (
                messages.map(msg => (
                  <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                    <div className={`max-w-[80%] rounded-2xl px-4 py-2 text-sm ${msg.role === 'user' ? 'bg-indigo-600 text-white rounded-tr-none' : msg.role === 'system' ? 'bg-slate-200 text-slate-700 w-full text-center text-xs opacity-70 rounded-full' : 'bg-white border border-slate-200 text-slate-800 rounded-tl-none shadow-sm'}`}>
                      {msg.role === 'system' ? <AlertCircle size={12} className="inline mr-1" /> : null}
                      <span className="whitespace-pre-wrap">{msg.content}</span>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {sessions.map(s => {
              const u = users.find(u => u.id === s.userId);
              return (
                <div key={s.id} className="flex items-center justify-between p-4 border border-slate-100 bg-slate-50 rounded-xl hover:bg-slate-100 transition-colors cursor-pointer" onClick={() => viewMessages(s)}>
                  <div>
                    <h3 className="font-semibold text-slate-800 text-sm">{s.title || 'Untitled Session'}</h3>
                    <div className="flex items-center gap-2 mt-1 text-xs text-slate-500">
                      <span>User: {u ? (u.fullName || u.email) : s.userId}</span>
                      <span>•</span>
                      <span>Agent ID: {s.agentId}</span>
                      <span>•</span>
                      <span>{new Date(s.updatedAt).toLocaleString()}</span>
                    </div>
                  </div>
                  <ChevronRight size={18} className="text-slate-400" />
                </div>
              );
            })}
            
            {loading && offset > 0 && <div className="text-center py-4 text-indigo-500"><Loader2 className="animate-spin inline" /></div>}
            
            {!loading && hasMore && sessions.length > 0 && (
              <button 
                onClick={loadMore}
                className="w-full py-3 text-sm font-medium text-indigo-600 bg-indigo-50 hover:bg-indigo-100 rounded-xl transition-colors"
              >
                Load More
              </button>
            )}
            
            {!loading && sessions.length === 0 && (
              <p className="text-center py-10 text-slate-500">No sessions found.</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
