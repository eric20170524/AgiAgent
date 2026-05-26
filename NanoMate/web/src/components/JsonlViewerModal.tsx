import React, { useState, useEffect } from 'react';
import { X, Search, FileJson, User, Bot, Wrench, FileCode2 } from 'lucide-react';
import { getWorkspaceFile } from '../services/nanobotService';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface JsonlViewerModalProps {
  path: string;
  onClose: () => void;
}

interface LogEntry {
  _type?: string;
  role?: string;
  content?: string;
  timestamp?: string;
  tool_calls?: any[];
  tool_call_id?: string;
  name?: string;
  [key: string]: any;
}

export const JsonlViewerModal: React.FC<JsonlViewerModalProps> = ({ path, onClose }) => {
  const [entries, setEntries] = useState<LogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [searchTerm, setSearchTerm] = useState('');

  const filename = path.split(/[/\\]/).pop() || path;

  useEffect(() => {
    const fetchContent = async () => {
      setLoading(true);
      setError('');
      try {
        const res = await getWorkspaceFile(path);
        const lines = res.content.split('\n').filter((l: string) => l.trim() !== '');
        const parsed = lines.map((l: string) => {
          try {
            return JSON.parse(l);
          } catch (e) {
            return { _raw: l, role: 'unknown', content: 'Parse error: ' + l };
          }
        });
        setEntries(parsed);
      } catch (err: any) {
        setError(err.message || 'Failed to load file');
      } finally {
        setLoading(false);
      }
    };
    fetchContent();
  }, [path]);

  const filteredEntries = entries.filter((e) => {
    if (!searchTerm) return true;
    const str = JSON.stringify(e).toLowerCase();
    return str.includes(searchTerm.toLowerCase());
  });

  return (
    <div className="fixed inset-0 z-[100] bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-5xl h-[85vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-200">
        
        {/* Header */}
        <div className="flex-shrink-0 flex items-center justify-between p-4 border-b border-slate-200 bg-slate-50">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-100 flex items-center justify-center text-indigo-600">
              <FileJson size={20} />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-800">{filename}</h2>
              <p className="text-xs text-slate-500 max-w-[400px] truncate" title={path}>{path}</p>
            </div>
          </div>
          
          <div className="flex items-center gap-4">
            <div className="relative">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                placeholder="Search JSON..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-64 pl-9 pr-4 py-2 bg-white border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
              />
            </div>
            <button
              onClick={onClose}
              className="p-2 text-slate-400 hover:text-slate-600 hover:bg-slate-200 rounded-lg transition-colors"
            >
              <X size={20} />
            </button>
          </div>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-4 bg-slate-50 custom-scrollbar">
          {loading ? (
            <div className="h-full flex flex-col items-center justify-center text-slate-400">
              <div className="w-8 h-8 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin mb-4" />
              <p>Loading session history...</p>
            </div>
          ) : error ? (
            <div className="h-full flex flex-col items-center justify-center text-red-500">
              <p className="font-semibold">Error reading file</p>
              <p className="text-sm mt-2 max-w-md text-center">{error}</p>
            </div>
          ) : filteredEntries.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-slate-400">
              <FileCode2 size={48} className="mb-4 opacity-50" />
              <p>No content matched your search.</p>
            </div>
          ) : (
            <div className="space-y-4 max-w-4xl mx-auto">
              {filteredEntries.map((entry, idx) => {
                
                // Metadata block
                if (entry._type === 'metadata') {
                  return (
                    <div key={idx} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm mb-6 relative overflow-hidden">
                       <div className="absolute top-0 right-0 p-2 opacity-10"><FileJson size={40} /></div>
                       <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Session Metadata</div>
                       <div className="grid grid-cols-2 gap-4 text-sm">
                          <div><span className="text-slate-400">Key:</span> <span className="font-mono text-slate-700">{entry.key}</span></div>
                          <div><span className="text-slate-400">Created:</span> <span className="text-slate-700">{entry.created_at}</span></div>
                          <div><span className="text-slate-400">Updated:</span> <span className="text-slate-700">{entry.updated_at}</span></div>
                          <div><span className="text-slate-400">Consolidated:</span> <span className="text-indigo-600 font-semibold">{entry.last_consolidated}</span></div>
                       </div>
                    </div>
                  );
                }

                // Chat Messages
                const isUser = entry.role === 'user';
                const isTool = entry.role === 'tool';
                

                return (
                  <div key={idx} className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>
                    <div className="flex items-center gap-2 mb-1.5 px-1">
                      {isUser && <span className="text-xs text-slate-400">{entry.timestamp?.split('T')[1]?.split('.')[0]}</span>}
                      <span className={`text-[11px] font-semibold uppercase tracking-wider flex items-center gap-1 ${
                        isUser ? 'text-indigo-600' : isTool ? 'text-orange-600' : 'text-emerald-600'
                      }`}>
                        {isUser ? <User size={12} /> : isTool ? <Wrench size={12} /> : <Bot size={12} />}
                        {entry.role} {isTool && entry.name ? `(${entry.name})` : ''}
                      </span>
                      {!isUser && <span className="text-xs text-slate-400">{entry.timestamp?.split('T')[1]?.split('.')[0]}</span>}
                    </div>

                    <div className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm shadow-sm ${
                      isUser ? 'bg-indigo-600 text-white rounded-tr-sm' :
                      isTool ? 'bg-orange-50 border border-orange-100 text-slate-800 font-mono text-[13px] rounded-tl-sm overflow-x-auto custom-scrollbar' :
                      'bg-white border border-slate-200 text-slate-800 rounded-tl-sm'
                    }`}>
                      
                      {entry.content && !isTool && (
                         <div className="prose prose-sm max-w-none prose-p:leading-relaxed prose-pre:bg-slate-800 prose-pre:text-slate-100">
                           <ReactMarkdown remarkPlugins={[remarkGfm]}>{entry.content}</ReactMarkdown>
                         </div>
                      )}
                      
                      {entry.content && isTool && (
                         <pre className="whitespace-pre-wrap break-words">{entry.content}</pre>
                      )}

                      {entry.tool_calls && entry.tool_calls.map((tc: any, i: number) => (
                        <div key={i} className="mt-3 p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs font-mono">
                          <div className="text-indigo-600 font-semibold mb-1">▶ Tool Call: {tc.function?.name}</div>
                          <pre className="text-slate-600 whitespace-pre-wrap break-words">{tc.function?.arguments}</pre>
                        </div>
                      ))}

                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
