import React, { useState, useEffect } from 'react';
import { Search, MessageSquare, Star, Compass, ArrowRight, Clock, Zap, Image as ImageIcon, RefreshCw } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useLanguage } from '../contexts/LanguageContext';
import { api } from '../services/api';
import { AgentConfig } from '../types';

const Dashboard: React.FC = () => {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const [recentAgents, setRecentAgents] = useState<any[]>([]);
  const [starredAgents, setStarredAgents] = useState<AgentConfig[]>([]);
  const [discoverAgents, setDiscoverAgents] = useState<AgentConfig[]>([]);
  const [avatars, setAvatars] = useState<any[]>([]);
  const [currentUser, setCurrentUser] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isDiscoverLoading, setIsDiscoverLoading] = useState(false);
  const [refreshTrigger, setRefreshTrigger] = useState(0);

  useEffect(() => {
    const fetchDashboardData = async () => {
      setIsLoading(true);
      try {
        const [recent, starred, discover, allAvatars, me] = await Promise.all([
          api.getRecentAgents(),
          api.getStarredAgents(),
          api.getDiscoverAgents(5),
          api.getAvatars(),
          api.getMe()
        ]);
        setRecentAgents(recent.slice(0, 5));
        setStarredAgents(starred);
        setDiscoverAgents(discover);
        setAvatars(allAvatars);
        setCurrentUser(me);
      } catch (error) {
        console.error("Failed to fetch dashboard data:", error);
      } finally {
        setIsLoading(false);
      }
    };

    fetchDashboardData();
  }, [refreshTrigger]);

  const handleRefreshDiscover = async () => {
    setIsDiscoverLoading(true);
    try {
      const discover = await api.getDiscoverAgents(5);
      setDiscoverAgents(discover);
    } catch (error) {
      console.error("Failed to refresh discover agents:", error);
    } finally {
      setIsDiscoverLoading(false);
    }
  };

  const getAvatarImage = (avatarId: string) => {
    const avatar = avatars.find(a => a.id === avatarId);
    return avatar?.imageUrl || `https://api.dicebear.com/7.x/avataaars/svg?seed=${avatarId}`;
  };

  const formatDate = (dateStr: string) => {
    if (!dateStr) return 'N/A';
    const date = new Date(dateStr);
    if (isNaN(date.getTime())) return 'N/A';
    return date.toLocaleDateString() + ' ' + date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  };

  const handleStar = async (agentId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
        await api.starAgent(agentId);
        setRefreshTrigger(prev => prev + 1);
    } catch (error) {
        console.error("Failed to star agent:", error);
    }
  };

  const handleUnstar = async (agentId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
        await api.unstarAgent(agentId);
        setRefreshTrigger(prev => prev + 1);
    } catch (error) {
        console.error("Failed to unstar agent:", error);
    }
  };

  const isStarred = (agentId: string) => {
    return starredAgents.some(a => a.id === agentId);
  };

  return (
    <div className="p-4 md:p-8 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex justify-between items-end mb-8">
        <div className="hidden md:block">
          <h1 className="text-2xl font-bold text-slate-900 mb-2">
            {t('welcomeBack', { name: currentUser?.fullName || 'User' })}
          </h1>
          <p className="text-slate-500">{t('subtitle')}</p>
        </div>
        <div className="relative w-full md:w-auto">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
          <input 
            type="text" 
            placeholder={t('search')}
            className="pl-10 pr-4 py-2 rounded-full border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500 w-full md:w-64 text-sm"
          />
        </div>
      </div>

      {/* Recent Chats / Interactions */}
      <div className="mb-10">
        <h3 className="text-xl font-bold text-slate-800 mb-6 flex items-center gap-2">
          <MessageSquare className="text-indigo-500" /> {t('recentChats')}
        </h3>
        
        {isLoading ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-400 flex justify-center items-center gap-2">
            <Clock className="animate-spin" size={20} /> Loading...
          </div>
        ) : recentAgents.length > 0 ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
             {recentAgents.map(item => {
                 const agent = item.agent;
                 const starred = isStarred(agent.id);
                 return (
                 <div key={agent.id} onClick={() => window.open(`/#/card/${agent.id}`, '_blank')} className="bg-white p-5 rounded-xl border border-slate-200 hover:border-indigo-300 hover:shadow-md transition-all cursor-pointer group relative">
                    <div className="flex justify-between items-start mb-3">
                      <div className="flex items-center gap-3 w-full pr-8">
                          <div className="w-10 h-10 rounded-full bg-indigo-50 flex items-center justify-center shrink-0 border border-slate-100 overflow-hidden">
                               <img src={getAvatarImage(agent.avatarId)} alt="Avatar" className="w-full h-full object-cover object-top" />
                          </div>
                          <div className="flex-1 min-w-0">
                              <h4 className="font-bold text-slate-800 group-hover:text-indigo-600 transition-colors truncate flex items-center gap-2">
                                  {agent.name}
                                  {item.isOwner && (
                                    <span className="bg-indigo-100 text-indigo-600 text-[9px] px-1.5 py-0.5 rounded-full font-bold uppercase tracking-wider shrink-0">
                                      {t('myAgentBadge')}
                                    </span>
                                  )}
                                  {agent.creatorName && !item.isOwner && <span className="font-normal text-xs text-slate-400 ml-1">by {agent.creatorName}</span>}
                              </h4>
                              <span className="text-[10px] text-slate-400 whitespace-nowrap">{formatDate(item.updatedAt)}</span>
                          </div>
                      </div>
                    </div>
                    <div className="flex justify-between items-center text-xs text-slate-500 bg-slate-50 p-3 rounded-lg border border-slate-100">
                      <span className="truncate flex-1" title={item.lastMessage}>{item.lastMessage || 'No message history'}</span>
                    </div>

                    <button 
                        onClick={(e) => starred ? handleUnstar(agent.id, e) : handleStar(agent.id, e)}
                        className={`absolute top-4 right-4 p-1.5 rounded-full transition-all ${starred ? 'text-yellow-500 hover:bg-yellow-50' : 'text-slate-300 hover:text-yellow-500 hover:bg-yellow-50 opacity-0 group-hover:opacity-100'}`}
                    >
                        <Star size={18} fill={starred ? 'currentColor' : 'none'} />
                    </button>
                 </div>
                 );
             })}
          </div>
        ) : (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-500 shadow-sm flex flex-col items-center justify-center">
            <p className="mb-4">{t('noRecentChats')}</p>
            <button 
              onClick={() => navigate('/avatars')}
              className="inline-flex items-center gap-2 bg-indigo-600 text-white px-6 py-2 rounded-lg font-semibold hover:bg-indigo-700 transition-colors"
            >
              {t('goToMyAgents')} <ArrowRight size={18} />
            </button>
          </div>
        )}
      </div>

      {/* Starred / Friend Agents */}
      <div className="mb-10">
        <h3 className="text-xl font-bold text-slate-800 mb-6 flex items-center gap-2">
          <Star className="text-yellow-500" fill="currentColor" /> {t('starredAgents')}
        </h3>
        
        {isLoading ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-400 flex justify-center items-center gap-2">
            <Clock className="animate-spin" size={20} /> Loading...
          </div>
        ) : starredAgents.length > 0 ? (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-6">
              {starredAgents.map(agent => {
                  const avatar = avatars.find(a => a.id === agent.avatarId);
                  const isLive2d = avatar?.type === 'live2d';
                  return (
                  <div key={agent.id} onClick={() => window.open(`/#/card/${agent.id}`, '_blank')} className="bg-white rounded-2xl overflow-hidden border border-slate-200 hover:border-yellow-300 hover:shadow-xl hover:-translate-y-1 transition-all cursor-pointer group flex flex-col relative">
                      <div className="aspect-square bg-slate-100 relative overflow-hidden group-hover:shadow-inner">
                          <img 
                              src={getAvatarImage(agent.avatarId)} 
                              alt="Avatar" 
                              className={`w-full h-full object-cover object-top transition-transform duration-700 group-hover:scale-110 ${isLive2d ? 'object-contain scale-105' : ''}`} 
                          />
                          {/* Live2D/Photo Badge */}
                          <div className="absolute top-3 left-3">
                              <span className={`text-[10px] font-bold px-2 py-1 rounded-full backdrop-blur-md text-white border shadow-sm flex items-center gap-1 ${
                                  isLive2d ? 'bg-pink-500/90 border-pink-400' : 'bg-slate-800/80 border-slate-600'
                              }`}>
                                  {isLive2d ? <Zap size={8} fill="currentColor"/> : <ImageIcon size={8} />}
                                  {isLive2d ? t('live2d') : t('photo')}
                              </span>
                          </div>
                          
                          {/* Hover Actions */}
                          <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center gap-3 backdrop-blur-[2px]">
                              <button 
                                  onClick={(e) => handleUnstar(agent.id, e)}
                                  className="w-10 h-10 rounded-full bg-white/90 backdrop-blur shadow-sm text-yellow-500 flex items-center justify-center hover:bg-yellow-50 hover:text-yellow-600 transition-all"
                                  title="Unstar"
                              >
                                  <Star size={18} fill="currentColor" />
                              </button>
                          </div>
                      </div>
                      <div className="p-4 flex flex-col flex-1">
                          <h4 className="font-bold text-slate-800 text-sm mb-1 truncate w-full">
                              {agent.name}
                              {agent.creatorName && <span className="font-normal text-[10px] text-slate-400 ml-1">by {agent.creatorName}</span>}
                          </h4>
                          <p className="text-xs text-slate-500 line-clamp-2 leading-relaxed">{agent.description || 'No description'}</p>
                      </div>
                  </div>
              )})}
          </div>
        ) : (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-500 shadow-sm">
            <p>{t('noStarredAgents')}</p>
          </div>
        )}
      </div>

      {/* Discover / Explore */}
      <div>
        <div className="flex justify-between items-center mb-6">
          <h3 className="text-xl font-bold text-slate-800 flex items-center gap-2">
            <Compass className="text-emerald-500" /> {t('discover')}
          </h3>
          <button 
            onClick={handleRefreshDiscover} 
            disabled={isDiscoverLoading || isLoading}
            className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-slate-500 hover:text-indigo-600 bg-white border border-slate-200 hover:border-indigo-200 rounded-lg shadow-sm transition-all disabled:opacity-50"
          >
            <RefreshCw size={14} className={isDiscoverLoading ? 'animate-spin' : ''} /> 
            {t('refresh')}
          </button>
        </div>

        {isLoading || isDiscoverLoading ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-400 flex justify-center items-center gap-2">
            <Clock className="animate-spin" size={20} /> Loading...
          </div>
        ) : discoverAgents.length > 0 ? (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-6">
            {discoverAgents.map(agent => {
                  const avatar = avatars.find(a => a.id === agent.avatarId);
                  const isLive2d = avatar?.type === 'live2d';
                  const starred = isStarred(agent.id);
                  return (
                  <div key={agent.id} onClick={() => window.open(`/#/card/${agent.id}`, '_blank')} className="bg-white rounded-2xl overflow-hidden border border-slate-200 hover:border-emerald-300 hover:shadow-xl hover:-translate-y-1 transition-all cursor-pointer group flex flex-col relative">
                      <div className="aspect-square bg-slate-100 relative overflow-hidden group-hover:shadow-inner">
                          <img 
                              src={getAvatarImage(agent.avatarId)} 
                              alt="Avatar" 
                              className={`w-full h-full object-cover object-top transition-transform duration-700 group-hover:scale-110 ${isLive2d ? 'object-contain scale-105' : ''}`} 
                          />
                          {/* Live2D/Photo Badge */}
                          <div className="absolute top-3 left-3">
                              <span className={`text-[10px] font-bold px-2 py-1 rounded-full backdrop-blur-md text-white border shadow-sm flex items-center gap-1 ${
                                  isLive2d ? 'bg-pink-500/90 border-pink-400' : 'bg-slate-800/80 border-slate-600'
                              }`}>
                                  {isLive2d ? <Zap size={8} fill="currentColor"/> : <ImageIcon size={8} />}
                                  {isLive2d ? t('live2d') : t('photo')}
                              </span>
                          </div>
                          
                          {/* Hover Actions */}
                          <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center gap-3 backdrop-blur-[2px]">
                              <button 
                                  onClick={(e) => starred ? handleUnstar(agent.id, e) : handleStar(agent.id, e)}
                                  className={`w-10 h-10 rounded-full bg-white/90 backdrop-blur shadow-sm flex items-center justify-center transition-all ${starred ? 'text-yellow-500 hover:bg-yellow-50' : 'text-slate-400 hover:text-yellow-500 hover:bg-yellow-50'}`}
                                  title="Star"
                              >
                                  <Star size={18} fill={starred ? 'currentColor' : 'none'} />
                              </button>
                          </div>
                      </div>
                      <div className="p-4 flex flex-col flex-1">
                          <h4 className="font-bold text-slate-800 text-sm mb-1 truncate w-full flex items-center justify-between">
                              <span className="truncate">{agent.name}</span>
                          </h4>
                          <span className="font-normal text-[10px] text-slate-400 mb-2">by {agent.creatorName || 'System'}</span>
                          <p className="text-xs text-slate-500 line-clamp-2 leading-relaxed">{agent.description || 'No description'}</p>
                      </div>
                  </div>
              )})}
          </div>
        ) : (
          <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-500 shadow-sm flex flex-col items-center justify-center">
            <Compass className="text-slate-300 mb-3" size={32} />
            <p>{t('discoverDesc')}</p>
          </div>
        )}
      </div>
    </div>
  );
};

export default Dashboard;
