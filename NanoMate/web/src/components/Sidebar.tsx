import React, { useState, useEffect } from 'react';
import { History, MessageSquare, Terminal, Bot, LayoutDashboard, Hexagon, User, Languages, Scale } from 'lucide-react';
import { useI18n } from '../i18n';
import { getSessions } from '../services/nanobotService';

interface SidebarProps {
  activePage: string;
  setActivePage: (page: 'chat' | 'dashboard' | 'tribunal') => void;
}

const LanguageSwitcher: React.FC = () => {
  const { locale, setLocale } = useI18n();

  return (
    <div className="relative group">
      <button className="flex items-center justify-center p-2 text-slate-400 hover:text-slate-600 rounded-lg hover:bg-slate-100 transition-colors">
        <Languages size={18} />
      </button>
      <div className="absolute bottom-full left-0 mb-1 py-1 bg-white rounded-lg shadow-lg border border-slate-200 opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all whitespace-nowrap">
        <button
          onClick={() => setLocale('zh')}
          className={`block w-full px-4 py-2 text-left text-sm hover:bg-slate-50 ${locale === 'zh' ? 'text-indigo-600 font-medium' : 'text-slate-600'}`}
        >
          涓枃
        </button>
        <button
          onClick={() => setLocale('en')}
          className={`block w-full px-4 py-2 text-left text-sm hover:bg-slate-50 ${locale === 'en' ? 'text-indigo-600 font-medium' : 'text-slate-600'}`}
        >
          English
        </button>
      </div>
    </div>
  );
};

export const Sidebar: React.FC<SidebarProps> = ({ activePage, setActivePage }) => {

  const { t } = useI18n();
  const [sessions, setSessions] = useState<any[]>([]);

  useEffect(() => {
    const fetchSessions = async () => {
      try {
        const res = await getSessions();
        setSessions(res.sessions || []);
      } catch (err) {
        console.error('Failed to fetch sessions', err);
      }
    };
    fetchSessions();
  }, []);
  const handleOpenSession = (path: string) => {
    if (path.endsWith('.jsonl')) {
      window.dispatchEvent(new CustomEvent('open-jsonl', { detail: { path } }));
      return;
    }
    const win = window as any;
    if (win.pywebview && win.pywebview.api && win.pywebview.api.open_workspace_file) {
      win.pywebview.api.open_workspace_file(path).catch(console.error);
    } else {
      alert(`Cannot open file: ${path}`);
    }
  };

  return (
    <div className="w-64 bg-slate-50 border-r border-slate-200 flex flex-col h-full flex-shrink-0 relative z-20 shadow-[1px_0_15px_-3px_rgba(0,0,0,0.05)]">
      {/* Top Header */}
      <div className="p-4 flex items-center gap-2">
        <div className="w-8 h-8 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-lg flex items-center justify-center text-white">
          <Hexagon size={20} fill="currentColor" />
        </div>
        <span className="text-lg font-bold text-slate-800">NanoMate</span>
      </div>

      {/* Navigation (Chat / Dashboard) */}
      <div className="px-3 mt-6 space-y-1">
        <button
          onClick={() => setActivePage('chat')}
          className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${
            activePage === 'chat'
              ? 'bg-indigo-50 text-indigo-700 shadow-sm border border-indigo-100/50'
              : 'text-slate-600 hover:bg-slate-100 border border-transparent'
          }`}
        >
          <Bot size={18} className={activePage === 'chat' ? 'text-indigo-600' : 'text-slate-400'} />
          <span>{t('app.chat')}</span>
        </button>
        <button
          onClick={() => setActivePage('dashboard')}
          className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${
            activePage === 'dashboard'
              ? 'bg-indigo-50 text-indigo-700 shadow-sm border border-indigo-100/50'
              : 'text-slate-600 hover:bg-slate-100 border border-transparent'
          }`}
        >
          <LayoutDashboard size={18} className={activePage === 'dashboard' ? 'text-indigo-600' : 'text-slate-400'} />
          <span>{t('app.dashboard')}</span>
        </button>
        <button
          data-testid="tribunal-nav-btn"
          onClick={() => setActivePage('tribunal')}
          className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${
            activePage === 'tribunal'
              ? 'bg-indigo-50 text-indigo-700 shadow-sm border border-indigo-100/50'
              : 'text-slate-600 hover:bg-slate-100 border border-transparent'
          }`}
        >
          <Scale size={18} className={activePage === 'tribunal' ? 'text-indigo-600' : 'text-slate-400'} />
          <span>{t('app.tribunal')}</span>
        </button>
      </div>


      {/* History List */}
      <div className="flex-1 overflow-y-auto px-3 mt-6 mb-2 custom-scrollbar">
        <h3 className="px-2 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-2 flex items-center gap-1.5">
          <History size={12} />
          {t('sidebar.history')}
        </h3>
        <div className="space-y-1">
          {sessions.length === 0 ? (
            <div className="text-xs text-slate-400 px-2 py-4 text-center">
              No recent sessions
            </div>
          ) : (
            sessions.map((session, idx) => {
              const parts = session.key.split(':');
              const channel = parts[0];
              const name = parts.slice(1).join(':') || channel;
              
              const isCli = channel === 'cli' || channel === 'unified';
              const Icon = isCli ? Terminal : MessageSquare;
              const bgColor = isCli ? 'bg-slate-100 text-slate-500' : 'bg-indigo-50 text-indigo-500';
              
              const date = new Date(session.updated_at);
              const timeStr = date.toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
              const dateStr = date.toLocaleDateString([], {month: 'short', day: 'numeric'});

              return (
                <button 
                  key={session.key + idx}
                  onClick={() => handleOpenSession(session.path)}
                  className="w-full flex flex-col items-start px-2 py-2 text-sm text-slate-600 hover:bg-white hover:shadow-sm border border-transparent hover:border-slate-200/60 rounded-xl transition-all group"
                  title={`Open: ${session.key}`}
                >
                  <div className="flex items-center gap-2 w-full mb-1">
                    <span className={`p-1 rounded-md ${bgColor}`}>
                      <Icon size={12} />
                    </span>
                    <span className="font-medium text-slate-700 truncate text-xs flex-1 text-left">
                      {name}
                    </span>
                  </div>
                  <div className="flex items-center justify-between w-full pl-7">
                     <span className="text-[10px] text-slate-400 truncate max-w-[80px]">{channel}</span>
                     <span className="text-[10px] text-slate-400 group-hover:text-indigo-400 transition-colors">{dateStr} {timeStr}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* Footer (Profile & Settings) */}
      <div className="p-4 border-t border-slate-200 bg-slate-50 mt-auto">
        <div className="flex items-center gap-2">
          <div className="w-9 h-9 rounded-full bg-slate-200 border-2 border-white shadow-sm flex items-center justify-center text-slate-500">
            <User size={18} />
          </div>
          <div className="flex-1 min-w-0 pr-2">
            <p className="text-sm font-semibold text-slate-700 truncate">NanoMate</p>
          </div>
          <LanguageSwitcher />
        </div>
      </div>
    </div>
  );
};
