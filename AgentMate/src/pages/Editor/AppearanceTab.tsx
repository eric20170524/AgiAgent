import React, { useState, useEffect } from 'react';
import { AgentConfig, Avatar } from '../../types';
import { api } from '../../services/api';
import { Check, Image as ImageIcon, Zap, Loader2, Filter, Plus } from 'lucide-react';
import { useLanguage } from '../../contexts/LanguageContext';

interface Props {
  config: AgentConfig;
  updateConfig: (key: keyof AgentConfig, value: any) => void;
}

const AppearanceTab: React.FC<Props> = ({ config, updateConfig }) => {
  const { t } = useLanguage();
  
  // Filter States
  const [filterType, setFilterType] = useState<'All' | 'live2d' | 'photo'>('All');
  const [filterStyle, setFilterStyle] = useState<string>('All');
  
  // Data States
  const [avatars, setAvatars] = useState<Avatar[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  // Fetch Data when filters change
  useEffect(() => {
    const fetchData = async () => {
      setIsLoading(true);
      try {
        // Updated to use object based filters
        const data = await api.getAvatars({
            type: filterType,
            style: filterStyle
        });
        setAvatars(data);
      } catch (error) {
        console.error("Failed to fetch avatars:", error);
      } finally {
        setIsLoading(false);
      }
    };

    // Debounce slightly to prevent flicker on rapid clicks
    const timer = setTimeout(fetchData, 200);
    return () => clearTimeout(timer);
  }, [filterType, filterStyle]);

  const filterMap: Record<string, string> = {
      'All': t('filterAll'),
      'live2d': t('filterLive2D'),
      'photo': t('filterPhoto'),
      'Realistic': t('filterRealistic'),
      'Anime': t('filterAnime'),
      'Business': t('filterBusiness'),
      'Casual': t('filterCasual')
  };

  // Available Style Tags
  const styleTags = ['All', 'Realistic', 'Anime', 'Business', 'Casual'];

  return (
    <div className="space-y-6 animate-fade-in h-full flex flex-col">
       <div className="flex justify-between items-start">
        <div>
            <h2 className="text-lg font-bold text-slate-800 mb-1">{t('avatarTitle')}</h2>
            <p className="text-sm text-slate-500 mb-6">{t('avatarDesc')}</p>
        </div>
        <a 
            href="#/avatars" 
            className="mt-1 px-3 py-1.5 bg-indigo-50 text-indigo-600 rounded-lg text-xs font-bold hover:bg-indigo-100 transition-colors flex items-center gap-1 border border-indigo-100 shadow-sm"
        >
            <Plus size={14} /> {t('addNew')}
        </a>
      </div>

      {/* Type Filters (Primary) */}
      <div className="flex gap-2 mb-2 overflow-x-auto scrollbar-hide pb-2">
          {['All', 'live2d', 'photo'].map((type) => (
             <button 
                key={type}
                onClick={() => {
                    setFilterType(type as any);
                    setFilterStyle('All'); // Reset style when switching type for better UX
                }}
                className={`px-3 md:px-4 py-1.5 md:py-2 rounded-lg text-xs md:text-sm font-medium transition-colors flex items-center gap-2 border shrink-0 ${
                    filterType === type 
                    ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm' 
                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                }`}
             >
                {type === 'live2d' && <Zap size={14} fill="currentColor" className="hidden sm:block" />}
                {type === 'photo' && <ImageIcon size={14} className="hidden sm:block" />}
                {filterMap[type]}
             </button>
          ))}
      </div>

      {/* Style Tags (Secondary Filters) */}
      <div className="flex items-center gap-3 pb-2 border-b border-slate-100">
        <div className="text-xs font-semibold text-slate-400 flex items-center gap-1">
            <Filter size={12} />
            {t('filterStyle')}:
        </div>
        <div className="flex gap-2 overflow-x-auto scrollbar-hide">
            {styleTags.map((tag) => (
                <button
                    key={tag}
                    onClick={() => setFilterStyle(tag)}
                    className={`px-3 py-1 rounded-full text-xs font-medium transition-all border whitespace-nowrap ${
                        filterStyle === tag
                        ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                        : 'bg-white text-slate-500 border-slate-100 hover:border-indigo-100 hover:text-indigo-600'
                    }`}
                >
                    {filterMap[tag] || tag}
                </button>
            ))}
        </div>
      </div>

      {/* Avatar Grid */}
      <div className="flex-1 overflow-y-auto pr-2 scrollbar-thin">
         {isLoading ? (
             <div className="flex items-center justify-center h-40 gap-2 text-slate-400">
                 <Loader2 className="animate-spin" size={24} />
                 <span>Loading avatars...</span>
             </div>
         ) : avatars.length === 0 ? (
             <div className="flex flex-col items-center justify-center h-40 text-slate-400">
                 <ImageIcon size={32} className="mb-2 opacity-20" />
                 <p className="text-sm">No avatars found matching these filters.</p>
             </div>
         ) : (
             <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3 md:gap-4 pb-4">
                 {avatars.map((avatar) => (
                     <div 
                        key={avatar.id}
                        onClick={() => updateConfig('avatarId', avatar.id)}
                        className={`relative group rounded-xl overflow-hidden border-2 cursor-pointer transition-all ${
                            config.avatarId === avatar.id 
                            ? 'border-indigo-600 ring-2 ring-indigo-100 ring-offset-2' 
                            : 'border-transparent hover:border-indigo-200'
                        }`}
                     >
                         <div className="aspect-[3/4] bg-slate-200 relative overflow-hidden">
                             <img 
                                src={avatar.imageUrl} 
                                alt={avatar.name} 
                                className={`w-full h-full object-cover transition-transform duration-500 group-hover:scale-110 ${avatar.type === 'live2d' ? 'object-contain scale-105' : ''}`} 
                             />
                             
                             {/* Type Badge */}
                             <div className="absolute top-2 left-2">
                                <span className={`text-[10px] font-bold px-2 py-1 rounded-full border shadow-sm flex items-center gap-1 ${
                                    avatar.type === 'live2d' 
                                    ? 'bg-pink-500 text-white border-pink-400' 
                                    : 'bg-slate-800 text-white border-slate-700'
                                }`}>
                                     {avatar.type === 'live2d' ? <Zap size={8} fill="currentColor" /> : <ImageIcon size={8} />}
                                     {avatar.type === 'live2d' ? 'Live2D' : 'Photo'}
                                </span>
                             </div>

                             {/* Gradient Overlay */}
                             <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent opacity-70 group-hover:opacity-90 transition-opacity" />
                             
                             {/* Selected Indicator */}
                             {config.avatarId === avatar.id && (
                                 <div className="absolute top-2 right-2 w-6 h-6 bg-indigo-600 rounded-full flex items-center justify-center text-white z-10 shadow-lg">
                                     <Check size={14} strokeWidth={3} />
                                 </div>
                             )}

                             <div className="absolute bottom-0 left-0 w-full p-3">
                                 <p className="text-white font-bold text-sm truncate">{avatar.name}</p>
                                 <div className="flex gap-1 mt-1 flex-wrap">
                                    {avatar.tags.slice(0, 2).map(tag => (
                                        <span key={tag} className="text-[10px] bg-white/20 text-white px-1.5 py-0.5 rounded backdrop-blur-sm">
                                            {tag}
                                        </span>
                                    ))}
                                 </div>
                             </div>
                         </div>
                     </div>
                 ))}
             </div>
         )}
      </div>
    </div>
  );
};

export default AppearanceTab;