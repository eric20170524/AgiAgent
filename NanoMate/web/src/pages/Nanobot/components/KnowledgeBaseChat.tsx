import React, { useState } from 'react';
import { useI18n } from '../../../i18n';
import { Send, Search, Database, Stethoscope, ShieldAlert, Copy, Check, Play, Square, Activity, Loader2 } from 'lucide-react';
import axios from 'axios';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  evidence?: any[];
  nlu?: any;
}

interface ChatProps {
    isServiceRunning: boolean;
    isServiceLoading: boolean;
    dynamicPort: number;
    handleStartService: () => void;
    handleStopService: () => void;
}

const KnowledgeBaseChat: React.FC<ChatProps> = ({ 
    isServiceRunning, 
    isServiceLoading, 
    dynamicPort,
    handleStartService,
    handleStopService
}) => {  const { t } = useI18n();
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<Message[]>([{
    role: 'assistant',
    content: '你好！我是基于本地 Kùzu 图数据库与 LLM 增 强的本草医疗知识库。请问有什么健康科普问题可以帮到您？( 例如: "感冒吃什么药")'
  }]);
  const [isLoading, setIsLoading] = useState(false);
  const [activeNlu, setActiveNlu] = useState<any>(null);
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);
  const [lastRewrittenQuery, setLastRewrittenQuery] = useState<string | null>(null);

  // We should proxy through NanoMate's main API router, not the dynamic bencao-graph port.
  // In dev/prod, NanoMate API is available under /api relative path (via Vite proxy or pywebview static server).
  const getNanomateApiUrl = () => {
      // In pywebview, window.location.origin is the main FastAPI port.
      // In dev, Vite proxies /api to port 18000.
      return `${window.location.origin}/api/v1/nanobot`;
  };

  const handleSend = async () => {
    if (!input.trim() || isLoading) return;
    const userMsg = input;
    setInput('');
    const newMessages = [...messages, { role: 'user' as const, content: userMsg }];
    setMessages(newMessages);
    setIsLoading(true);
    setLastRewrittenQuery(null);

    try {
      // Build history for backend (excluding the initial greeting to save tokens)
      const historyToSend = newMessages
        .filter((m, idx) => !(idx === 0 && m.role === 'assistant' && m.content.includes('你好！我是'))) // Exclude greeting
        .slice(-7) // Keep the last 6 messages + current user question
        .slice(0, -1) // Remove the current question from history array as it's sent in 'question'
        .map(m => ({ role: m.role, content: m.content }));

      const res = await axios.post(`${getNanomateApiUrl()}/knowledge/chat`, {
        question: userMsg,
        history: historyToSend,
        mode: 'auto',
        top_k: 20,
        return_evidence: true,
        bencao_port: dynamicPort
      });
      const data = res.data;
      setMessages(prev => [...prev, { role: 'assistant', content: data.answer, evidence: data.evidence, nlu: data.nlu }]);
      setActiveNlu(data.nlu);
      if (data.rewritten_query && data.rewritten_query !== userMsg) {
          setLastRewrittenQuery(data.rewritten_query);
      }
    } catch (err: any) {
      console.error(err);
      setMessages(prev => [...prev, { role: 'assistant', content: `查询失败: ${err.message || '服务未启动或连接错误'}` }]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleCopy = (text: string, idx: number) => {
    navigator.clipboard.writeText(text);
    setCopiedIndex(idx);
    setTimeout(() => setCopiedIndex(null), 2000);
  };

  const handleNewChat = () => {
    setMessages([{
      role: 'assistant',
      content: '你好！我是基于本地 Kùzu 图数据库与 LLM 增强的本草医疗知识库。请问有什么健康科普问题可以帮到您？( 例如: "感冒吃什么药")'
    }]);
    setActiveNlu(null);
    setInput('');
  };

  return (
    <div className="flex h-full w-full relative">
      <div className="flex-1 flex flex-col min-w-0 border-r border-slate-200">
        <div className="p-4 border-b border-slate-200 bg-white shadow-sm z-10 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Database className="text-emerald-600" size={24} />
            <h2 className="text-lg font-semibold text-slate-800">{t('app.knowledgeBase')} (Graph-RAG)</h2>
            <button
              onClick={handleNewChat}
              className="ml-2 flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-emerald-600 transition-colors text-xs font-medium shadow-sm"
              title="开启新会话，清空上下文记忆"
            >
              <Search size={14} />
              新会话
            </button>
          </div>
          <div className="flex items-center gap-2 text-sm border border-slate-200 rounded-lg p-1 bg-slate-50">
            <div className="flex items-center gap-1.5 px-2">
              {isServiceLoading ? (
                 <div className="animate-pulse h-2 w-2 rounded-full bg-slate-400"></div>
              ) : (
                 <div className={`h-2 w-2 rounded-full ${isServiceRunning ? 'bg-emerald-500' : 'bg-rose-500'}`}></div>
              )}
              <span className={`text-xs font-medium ${isServiceRunning ? 'text-emerald-700' : 'text-slate-500'}`}>
                {isServiceRunning ? '服务运行中' : '服务已停止'}
              </span>
            </div>
            <div className="w-px h-4 bg-slate-300 mx-1"></div>
            {!isServiceRunning ? (
              <button
                onClick={handleStartService}
                disabled={isServiceLoading}
                aria-busy={isServiceLoading}
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded bg-emerald-100 hover:bg-emerald-200 text-emerald-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isServiceLoading ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <Play size={14} fill="currentColor" />
                )}
                <span className="font-medium text-xs">{isServiceLoading ? '启动中...' : '启动服务'}</span>
              </button>
            ) : (
              <button
                onClick={handleStopService}
                disabled={isServiceLoading}
                aria-busy={isServiceLoading}
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded hover:bg-rose-100 text-slate-600 hover:text-rose-600 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isServiceLoading ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <Square size={14} fill="currentColor" />
                )}
                <span className="font-medium text-xs">{isServiceLoading ? '停止中...' : '停止'}</span>
              </button>
            )}
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-6 space-y-6 bg-slate-50 custom-scrollbar">
          {!isServiceRunning && !isServiceLoading && messages.length <= 1 && (
            <div className="flex justify-center mt-10">
               <div className="bg-amber-50 border border-amber-200 text-amber-700 px-4 py-3 rounded-lg flex items-center gap-3 max-w-md shadow-sm">
                  <Activity size={20} className="flex-shrink-0" />
                  <p className="text-sm">本地医疗图谱服务尚未启动。请点击右上方按钮启动服务以使用问答功能。</p>
               </div>
            </div>
          )}
          {messages.map((msg, idx) => (
            <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-[80%] rounded-2xl p-4 shadow-sm group ${msg.role === 'user' ? 'bg-indigo-600 text-white' : 'bg-white border border-slate-200 text-slate-700 relative'}`}>
                {msg.role === 'assistant' && (
                  <button onClick={() => handleCopy(msg.content, idx)} className="absolute top-3 right-3 p-1.5 text-slate-400 hover:text-slate-600 bg-white hover:bg-slate-100 rounded-md transition-all opacity-0 group-hover:opacity-100 border border-transparent hover:border-slate-200" title="复制回复">
                    {copiedIndex === idx ? <Check size={14} className="text-emerald-500" /> : <Copy size={14} />}
                  </button>
                )}
                {msg.role === 'assistant' && (
                  <div className="flex items-center gap-2 mb-2 pb-2 border-b border-slate-100 pr-8">
                    <Stethoscope size={16} className="text-emerald-500" />
                    <span className="font-semibold text-sm text-slate-800">BenCao-Graph</span>
                  </div>
                )}
                <div className="whitespace-pre-wrap leading-relaxed text-sm">{msg.content}</div>
                
                {idx === messages.length - 1 && lastRewrittenQuery && msg.role === 'assistant' && (
                  <div className="mt-2 pt-2 border-t border-slate-100/50 text-[12px] text-indigo-400 flex items-center gap-1 font-medium">
                     <Activity size={12} className="text-indigo-400"/>
                     <span>智能补全: "{lastRewrittenQuery}"</span>
                  </div>
                )}

                {msg.role === 'assistant' && msg.nlu && msg.nlu.intent && (
                  <div className="mt-3 pt-2 border-t border-slate-100/50 text-[11px] text-slate-400 flex items-center gap-2">
                    <span className="px-2 py-0.5 bg-slate-100 rounded-md">意图: {msg.nlu.intent.name} ({(msg.nlu.intent.confidence * 100).toFixed(1)}%)</span>
                  </div>
                )}
              </div>
            </div>
          ))}
          {isLoading && (
            <div className="flex justify-start">
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm text-slate-500 flex items-center gap-2">
                <div className="animate-spin h-4 w-4 border-2 border-emerald-500 border-t-transparent rounded-full"></div>
                检索图谱与思考中...
              </div>
            </div>
          )}
        </div>
        <div className="p-4 bg-white border-t border-slate-200">
          <div className="max-w-4xl mx-auto relative flex items-center">
             <input 
               type="text" 
               value={input} 
               onChange={e => setInput(e.target.value)} 
               onKeyDown={e => {
                 if (e.key === 'Enter') {
                   handleSend();
                 }
               }} 
               placeholder={!isServiceRunning ? "服务未启动，无法提问" : "输入医疗咨询问题..."} 
               className="w-full pl-4 pr-12 py-3 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 transition-all text-sm disabled:opacity-60 disabled:cursor-not-allowed" 
               disabled={isLoading || !isServiceRunning} 
             />
            <button onClick={handleSend} disabled={!input.trim() || isLoading || !isServiceRunning} className="absolute right-2 p-2 bg-emerald-500 text-white rounded-lg hover:bg-emerald-600 disabled:opacity-50 transition-colors"><Send size={16} /></button>
          </div>
        </div>
      </div>
      <div className="w-80 bg-slate-50 flex flex-col h-full flex-shrink-0">
        <div className="p-4 border-b border-slate-200 bg-white">
          <h3 className="font-semibold text-slate-700 flex items-center gap-2"><Search size={16} className="text-slate-400" /> NLU 实时结构提取</h3>
        </div>
        <div className="flex-1 overflow-y-auto p-4 custom-scrollbar">
          {!activeNlu ? (
             <div className="text-sm text-slate-400 text-center mt-10">发起提问后，将在此展示图谱实体与意图分析结果</div>
          ) : (
            <div className="space-y-6">
              <div>
                <h4 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">识别实体 (Entities)</h4>
                {activeNlu.entities && activeNlu.entities.length > 0 ? (
                  <div className="space-y-2">
                    {activeNlu.entities.map((ent: any, i: number) => (
                      <div key={i} className="bg-white p-3 rounded-lg border border-slate-200 shadow-sm">
                        <div className="flex justify-between items-center mb-1">
                           <span className="font-semibold text-slate-800">{ent.name}</span>
                           <span className="text-[10px] px-2 py-0.5 bg-blue-50 text-blue-600 rounded-full border border-blue-100">{ent.type}</span>
                        </div>
                        <div className="text-xs text-slate-500 font-mono mt-2 flex justify-between">
                           <span>ID: {ent.id?.split('_')[1] || ent.id || 'N/A'}</span>
                           <span className={ent.confidence > 0.8 ? 'text-emerald-500' : 'text-amber-500'}>Score: {ent.confidence?.toFixed(2)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-xs text-slate-400">未提取到有效医疗实体</div>
                )}
              </div>
              <div className="bg-amber-50 border border-amber-200 rounded-lg p-3">
                 <div className="flex items-start gap-2 text-amber-800">
                    <ShieldAlert size={16} className="mt-0.5 flex-shrink-0" />
                    <p className="text-xs leading-relaxed">免责声明：本系统由本地图数据库驱动，生成内容仅供技术研究与健康科普参考，绝不能替代执业医师的专业诊断。</p>
                 </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default KnowledgeBaseChat;
