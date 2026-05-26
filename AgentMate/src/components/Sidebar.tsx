import React, { useEffect, useState } from 'react';
import { LayoutDashboard, Users, Box, FileText, Settings, PlusCircle, Hexagon, Globe, LayoutGrid, Cpu, LogOut, MessageSquare } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import { useLanguage } from '../contexts/LanguageContext';
import { api } from '../services/api';

interface SidebarProps {
  isOpen?: boolean;
  onClose?: () => void;
}

const Sidebar: React.FC<SidebarProps> = ({ isOpen, onClose }) => {
  const location = useLocation();
  const { t, language, setLanguage } = useLanguage();
  const [user, setUser] = useState<any>(null);

  useEffect(() => {
    const fetchUser = async () => {
      try {
        const me = await api.getMe();
        setUser(me);
      } catch (err) {
        console.error('Failed to fetch user in sidebar', err);
      }
    };
    fetchUser();
  }, [location.pathname]); // Re-fetch on route change to handle login

  // Close sidebar on route change (mobile only)
  useEffect(() => {
    if (onClose) onClose();
  }, [location.pathname]);

  const isActive = (path: string) => location.pathname === path;

  const NavItem = ({ to, icon: Icon, label }: { to: string; icon: any; label: string }) => (
    <Link
      to={to}
      className={`flex items-center gap-3 px-4 py-3 rounded-lg transition-colors mb-1 ${
        isActive(to)
          ? 'bg-indigo-50 text-indigo-600 font-medium'
          : 'text-slate-500 hover:bg-slate-100 hover:text-slate-700'
      }`}
    >
      <Icon size={20} />
      <span>{label}</span>
    </Link>
  );

  const toggleLanguage = () => {
    setLanguage(language === 'en' ? 'zh' : 'en');
  };

  const handleLogout = () => {
    if (window.confirm(t('logout') + '?')) {
      api.logout();
    }
  };

  return (
    <>
      {/* Mobile Backdrop */}
      {isOpen && (
        <div 
          className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-[40] md:hidden transition-opacity duration-300"
          onClick={onClose}
        />
      )}

      {/* Sidebar Container */}
      <div className={`
        fixed md:sticky top-0 left-0 h-screen bg-white border-r border-slate-200 flex flex-col z-[50]
        transition-transform duration-300 ease-in-out w-64
        ${isOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'}
      `}>
        <div className="p-6 flex items-center gap-2 border-b border-slate-100 justify-between">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-lg flex items-center justify-center text-white">
              <Hexagon size={20} fill="currentColor" />
            </div>
            <span className="text-xl font-bold text-slate-800 tracking-tight">{t('appName')}</span>
          </div>
          {/* Mobile Close Button */}
          <button onClick={onClose} className="md:hidden p-2 text-slate-400 hover:text-slate-600">
            <LogOut size={20} className="rotate-180" />
          </button>
        </div>

      <div className="p-4 flex-1 overflow-y-auto">
        <div className="mb-6">
          <Link to="/create" className="flex items-center justify-center gap-2 w-full bg-indigo-600 hover:bg-indigo-700 text-white py-3 rounded-xl font-medium shadow-lg shadow-indigo-200 transition-all active:scale-95">
            <PlusCircle size={20} />
            <span>{t('createAgent')}</span>
          </Link>
        </div>

        <div className="space-y-1">
          <p className="px-4 text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2 mt-4">{t('platform')}</p>
          <NavItem to="/" icon={LayoutDashboard} label={t('dashboard')} />
          <NavItem to="/inbox" icon={MessageSquare} label={t('inbox')} />
          <NavItem to="/avatars" icon={Users} label={t('humans')} />
          {/* <NavItem to="/tools" icon={Box} label="Toolbox" /> */}

          <p className="px-4 text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2 mt-8">{t('management')}</p>
          <NavItem to="/nanomates" icon={Cpu} label={t('nanomatesTitle')} />
          <NavItem to="/settings" icon={Settings} label={t('settings')} />
        </div>
      </div>

      <div className="p-4 border-t border-slate-100">
        <button 
          onClick={toggleLanguage}
          className="flex items-center justify-center gap-2 w-full py-2 mb-4 text-sm text-slate-500 bg-slate-50 hover:bg-slate-100 rounded-lg transition-colors border border-slate-200"
        >
          <Globe size={16} />
          <span>{language === 'en' ? 'English / 中文' : '中文 / English'}</span>
        </button>

        <div className="flex items-center gap-3 p-2 rounded-lg hover:bg-slate-50 relative group transition-all">
          <div className="w-9 h-9 rounded-full bg-indigo-100 flex items-center justify-center text-indigo-600 font-bold overflow-hidden shadow-inner">
            {user?.fullName ? user.fullName.charAt(0).toUpperCase() : 'U'}
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-bold text-slate-900 truncate">{user?.fullName || 'User'}</p>
            <p className="text-[10px] text-slate-500 truncate uppercase tracking-widest font-bold opacity-70">{user?.role || 'Member'}</p>
          </div>
          <button 
            onClick={handleLogout}
            className="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-all"
            title={t('logout')}
          >
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </div>
    </>
  );
};

export default Sidebar;