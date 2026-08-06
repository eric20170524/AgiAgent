import React, { useState, useEffect } from 'react';
import { FileText, Download, GitCommit, FileCode, RefreshCw, ChevronDown, ChevronRight } from 'lucide-react';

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
  dagNodes?: {
    [key: string]: {
      status: 'PENDING' | 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CANCELLED' | 'SUSPENDED';
      task?: {
        task_id: string;
        goal: string;
      };
    };
  };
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

export const ArtifactExplorer: React.FC<ArtifactExplorerProps> = ({ taskId, refreshTrigger, lang = 'zh', dagNodes }) => {
  const t = translations[lang];
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [selectedArtifact, setSelectedArtifact] = useState<Artifact | null>(null);
  const [content, setContent] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string>('');
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>({});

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
        ? `/api/artifacts?task_id=${encodeURIComponent(taskId)}`
        : '/api/artifacts';
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        const filtered = data.filter((art: Artifact) => {
          const lower = art.path.toLowerCase();
          return !lower.includes('.venv/') && !lower.includes('.venv\\') &&
                 !lower.includes('/.venv/') && !lower.includes('\\.venv\\');
        });
        setArtifacts(filtered);
        // Auto-select first if none selected
        if (filtered.length > 0 && !selectedArtifact) {
          setSelectedArtifact(filtered[0]);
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
      const res = await fetch(`/api/artifacts/content?path=${encodeURIComponent(path)}`);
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

  // Group artifacts by task_id
  const groupedArtifacts = React.useMemo(() => {
    const groups: { [taskId: string]: Artifact[] } = {};
    artifacts.forEach((art) => {
      const tid = art.task_id || 'global';
      if (!groups[tid]) {
        groups[tid] = [];
      }
      groups[tid].push(art);
    });
    return groups;
  }, [artifacts]);

  // Keep track of collapsed/expanded groups
  useEffect(() => {
    if (artifacts.length > 0) {
      setExpandedGroups(prev => {
        const next = { ...prev };
        artifacts.forEach(art => {
          const tid = art.task_id || 'global';
          if (next[tid] === undefined) {
            next[tid] = true; // expanded by default
          }
        });
        return next;
      });
    }
  }, [artifacts]);

  const toggleGroup = (tid: string) => {
    setExpandedGroups(prev => ({
      ...prev,
      [tid]: !prev[tid]
    }));
  };

  const getStatusDot = (status?: string) => {
    switch (status) {
      case 'SUCCESS':
        return <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />;
      case 'FAILED':
        return <span className="w-1.5 h-1.5 rounded-full bg-rose-500 shadow-[0_0_6px_rgba(239,68,68,0.5)]" />;
      case 'RUNNING':
        return (
          <span className="relative flex h-1.5 w-1.5">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-blue-500"></span>
          </span>
        );
      case 'CANCELLED':
        return <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />;
      default:
        return <span className="w-1.5 h-1.5 rounded-full bg-slate-500" />;
    }
  };

  const formatTaskId = (tid: string) => {
    if (tid === 'global') return lang === 'zh' ? '全局 / 其他' : 'Global / Other';
    return tid.split(':').pop() || tid;
  };

  // Sort groups chronologically by the earliest created_at in each group
  const sortedTaskIds = React.useMemo(() => {
    return Object.keys(groupedArtifacts).sort((a, b) => {
      if (a === 'global') return 1;
      if (b === 'global') return -1;
      const minA = Math.min(...groupedArtifacts[a].map(art => art.created_at || 0));
      const minB = Math.min(...groupedArtifacts[b].map(art => art.created_at || 0));
      return minA - minB;
    });
  }, [groupedArtifacts]);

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
        <div className="flex-1 overflow-y-auto p-2 space-y-3">
          {artifacts.length === 0 ? (
            <div className="text-center py-8 text-xs text-slate-600 italic font-mono">
              {t.noArtifacts}
            </div>
          ) : (
            sortedTaskIds.map((tid) => {
              const groupArts = groupedArtifacts[tid] || [];
              const isExpanded = !!expandedGroups[tid];
              const nodeStatus = dagNodes && dagNodes[tid] ? dagNodes[tid].status : undefined;

              return (
                <div key={tid} className="space-y-1">
                  {/* Group Header */}
                  <button
                    onClick={() => toggleGroup(tid)}
                    className="w-full flex items-center justify-between p-1.5 hover:bg-slate-900/60 rounded transition text-left font-mono text-[11px] text-slate-400 hover:text-slate-200 border border-transparent hover:border-slate-800/40"
                  >
                    <div className="flex items-center gap-1.5 min-w-0">
                      {isExpanded ? (
                        <ChevronDown className="w-3 h-3 shrink-0 text-slate-500" />
                      ) : (
                        <ChevronRight className="w-3 h-3 shrink-0 text-slate-500" />
                      )}
                      {getStatusDot(nodeStatus)}
                      <span className="font-bold truncate text-slate-300">
                        {formatTaskId(tid)}
                      </span>
                    </div>
                    <span className="text-[9px] text-slate-600 font-semibold px-1 bg-slate-900 rounded-sm">
                      {groupArts.length}
                    </span>
                  </button>

                  {/* Group Items */}
                  {isExpanded && (
                    <div className="pl-3.5 space-y-1 border-l border-slate-900/60 ml-2">
                      {groupArts.map((art) => (
                        <button
                          key={art.id}
                          onClick={() => setSelectedArtifact(art)}
                          className={`w-full text-left p-2 rounded flex items-start gap-2 transition border text-xs font-mono ${
                            selectedArtifact?.id === art.id
                              ? 'bg-slate-900 border-slate-700/80 text-slate-100 shadow-sm'
                              : 'bg-transparent border-transparent text-slate-400 hover:bg-slate-900/40 hover:text-slate-300'
                          }`}
                        >
                          <div className="mt-0.5 shrink-0">{getArtifactIcon(art.type)}</div>
                          <div className="flex-1 min-w-0">
                            <div className="font-semibold truncate text-[11px]">{getFileName(art.path)}</div>
                            <div className="text-[8px] text-slate-500/80 truncate mt-0.5">
                              {art.id.split('/').pop()}
                            </div>
                          </div>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Code Viewer Panel */}
      <div className="flex-1 flex flex-col h-full theme-code-bg">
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
                href={`/api/artifacts/content?path=${encodeURIComponent(selectedArtifact.path)}`}
                download={getFileName(selectedArtifact.path)}
                className="flex items-center gap-1 text-slate-400 hover:text-blue-400 transition"
              >
                <Download className="w-3.5 h-3.5" /> {t.download}
              </a>
            </div>

            {/* Viewer Content */}
            <div className="flex-1 overflow-auto p-2 theme-code-bg relative">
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
            <FileText className="w-12 h-12 text-slate-600 animate-pulse" />
            <span className="font-mono text-xs italic">{t.selectPrompt}</span>
          </div>
        )}
      </div>
    </div>
  );
};
