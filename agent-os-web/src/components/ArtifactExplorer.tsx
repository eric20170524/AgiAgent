import React, { useState, useEffect } from 'react';
import { FileText, Download, GitCommit, FileCode, RefreshCw } from 'lucide-react';

interface Artifact {
  id: string;
  task_id: string;
  worker_id: string;
  type: 'code_patch' | 'run_log' | 'benchmark' | 'file';
  path: string;
  checksum: string;
  created_at: number;
}

interface ArtifactExplorerProps {
  taskId?: string;
  refreshTrigger: number;
  lang?: 'zh' | 'en';
}

const translations = {
  zh: {
    assets: '生成的资产',
    noArtifacts: '暂无已注册的资产。',
    download: '下载',
    selectPrompt: '从侧边栏选择资产以查看',
    failedToRead: '读取文件失败：',
  },
  en: {
    assets: 'Generated Assets',
    noArtifacts: 'No artifacts registered yet.',
    download: 'Download',
    selectPrompt: 'Select an asset from the sidebar to inspect',
    failedToRead: 'Failed to read file: ',
  }
};

export const ArtifactExplorer: React.FC<ArtifactExplorerProps> = ({ taskId, refreshTrigger, lang = 'zh' }) => {
  const t = translations[lang];
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [selectedArtifact, setSelectedArtifact] = useState<Artifact | null>(null);
  const [content, setContent] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string>('');

  useEffect(() => {
    fetchArtifacts();
  }, [taskId, refreshTrigger]);

  useEffect(() => {
    if (selectedArtifact) {
      fetchContent(selectedArtifact.path);
    } else {
      setContent('');
    }
  }, [selectedArtifact]);

  const fetchArtifacts = async () => {
    try {
      const url = taskId 
        ? `http://localhost:18080/api/artifacts?task_id=${encodeURIComponent(taskId)}`
        : 'http://localhost:18080/api/artifacts';
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        setArtifacts(data);
        // Auto-select first if none selected
        if (data.length > 0 && !selectedArtifact) {
          setSelectedArtifact(data[0]);
        }
      }
    } catch (e) {
      console.error("Failed to fetch artifacts", e);
    }
  };

  const fetchContent = async (path: string) => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`http://localhost:18080/api/artifacts/content?path=${encodeURIComponent(path)}`);
      if (res.ok) {
        const text = await res.text();
        setContent(text);
      } else {
        setError(`${t.failedToRead}${res.statusText}`);
      }
    } catch (e) {
      setError(`${t.failedToRead}${e}`);
    } finally {
      setLoading(false);
    }
  };

  const getArtifactIcon = (type: string) => {
    switch (type) {
      case 'code_patch':
        return <GitCommit className="w-4 h-4 text-purple-400" />;
      case 'run_log':
        return <FileText className="w-4 h-4 text-blue-400" />;
      default:
        return <FileCode className="w-4 h-4 text-emerald-400" />;
    }
  };

  // Simple diff renderer
  const renderDiff = (diffText: string) => {
    const lines = diffText.split('\n');
    return (
      <div className="font-mono text-xs leading-relaxed overflow-x-auto whitespace-pre">
        {lines.map((line, idx) => {
          let bg = 'hover:bg-slate-900/50';
          let text = 'text-slate-300';

          if (line.startsWith('+') && !line.startsWith('+++')) {
            bg = 'bg-emerald-950/40 text-emerald-300 border-l-2 border-emerald-500/80 px-1';
          } else if (line.startsWith('-') && !line.startsWith('---')) {
            bg = 'bg-rose-950/40 text-rose-300 border-l-2 border-rose-500/80 px-1';
          } else if (line.startsWith('@@')) {
            bg = 'bg-blue-950/20 text-blue-400/80 italic font-semibold';
          } else if (line.startsWith('diff --git') || line.startsWith('index ')) {
            bg = 'bg-slate-900 text-slate-400 font-semibold';
          }

          return (
            <div key={idx} className={`min-h-[1.5rem] px-2 py-0.5 border-b border-slate-950/20 ${bg} ${text}`}>
              {line}
            </div>
          );
        })}
      </div>
    );
  };

  const getFileName = (path: string) => {
    return path.split('/').pop() || path;
  };

  return (
    <div className="flex h-full bg-slate-950 rounded-lg border border-slate-800 overflow-hidden">
      {/* Sidebar List */}
      <div className="w-1/3 border-r border-slate-800 flex flex-col h-full bg-slate-950/60">
        <div className="p-3 border-b border-slate-800 flex items-center justify-between">
          <span className="font-mono font-bold text-xs uppercase tracking-wider text-slate-400">{t.assets}</span>
          <button 
            onClick={fetchArtifacts}
            className="p-1 hover:bg-slate-800 rounded transition text-slate-500 hover:text-slate-300"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {artifacts.length === 0 ? (
            <div className="text-center py-8 text-xs text-slate-600 italic font-mono">
              {t.noArtifacts}
            </div>
          ) : (
            artifacts.map((art) => (
              <button
                key={art.id}
                onClick={() => setSelectedArtifact(art)}
                className={`w-full text-left p-2.5 rounded-md flex items-start gap-2.5 transition border text-xs font-mono ${
                  selectedArtifact?.id === art.id
                    ? 'bg-slate-900 border-slate-700 text-slate-100 shadow-sm'
                    : 'bg-transparent border-transparent text-slate-400 hover:bg-slate-900/40 hover:text-slate-300'
                }`}
              >
                <div className="mt-0.5">{getArtifactIcon(art.type)}</div>
                <div className="flex-1 min-w-0">
                  <div className="font-semibold truncate text-[11px]">{getFileName(art.path)}</div>
                  <div className="text-[9px] text-slate-500 truncate mt-0.5">{art.id.split('/').pop()}</div>
                </div>
              </button>
            ))
          )}
        </div>
      </div>

      {/* Code Viewer Panel */}
      <div className="flex-1 flex flex-col h-full bg-black/40">
        {selectedArtifact ? (
          <>
            {/* Toolbar */}
            <div className="px-4 py-2 border-b border-slate-800 bg-slate-950 flex items-center justify-between text-xs font-mono">
              <div className="flex items-center gap-2">
                <span className="text-slate-400 truncate max-w-sm" title={selectedArtifact.path}>
                  {selectedArtifact.path}
                </span>
                <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-slate-500 uppercase border border-slate-700">
                  {selectedArtifact.type}
                </span>
              </div>
              <a
                href={`http://localhost:18080/api/artifacts/content?path=${encodeURIComponent(selectedArtifact.path)}`}
                download={getFileName(selectedArtifact.path)}
                className="flex items-center gap-1 text-slate-400 hover:text-blue-400 transition"
              >
                <Download className="w-3.5 h-3.5" /> {t.download}
              </a>
            </div>

            {/* Viewer Content */}
            <div className="flex-1 overflow-auto p-2 bg-black/60 relative">
              {loading ? (
                <div className="absolute inset-0 flex items-center justify-center bg-slate-950/50 backdrop-blur-sm">
                  <RefreshCw className="w-6 h-6 animate-spin text-blue-500" />
                </div>
              ) : error ? (
                <div className="p-4 text-xs text-red-400 font-mono">{error}</div>
              ) : selectedArtifact.type === 'code_patch' ? (
                renderDiff(content)
              ) : (
                <pre className="font-mono text-xs text-slate-300 p-2 leading-relaxed whitespace-pre-wrap select-text">
                  {content}
                </pre>
              )}
            </div>
          </>
        ) : (
          <div className="flex-1 flex items-center justify-center flex-col text-slate-600 gap-2">
            <FileText className="w-12 h-12 text-slate-800 animate-pulse" />
            <span className="font-mono text-xs italic">{t.selectPrompt}</span>
          </div>
        )}
      </div>
    </div>
  );
};
