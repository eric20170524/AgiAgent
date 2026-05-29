import React, { useState, useEffect } from 'react';
import { 
  X, 
  Terminal, 
  Cpu, 
  Clock, 
  Copy, 
  Check, 
  AlertTriangle, 
  FileText, 
  Download, 
  RefreshCw, 
  BookOpen, 
  ShieldAlert
} from 'lucide-react';

interface Artifact {
  id: string;
  task_id: string;
  worker_id: string;
  type: 'code_patch' | 'run_log' | 'benchmark' | 'file';
  path: string;
  checksum: string;
  created_at: number;
}

interface WorkerTask {
  task_id: string;
  goal: string;
  context_refs?: Record<string, any>;
  skills?: string[];
  constraints?: string[];
  timeout_ms?: number;
  artifacts_out: string;
}

interface WorkerResult {
  task_id: string;
  worker_id: string;
  status: string;
  artifacts: Artifact[];
  logs: string;
  error?: string;
  duration_ms: number;
}

interface DAGNode {
  task: WorkerTask;
  dependencies: string[];
  status: 'PENDING' | 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CANCELLED' | 'SUSPENDED';
  result?: WorkerResult;
  retry_count: number;
}

interface NodeResultPanelProps {
  nodeId: string | null;
  node: DAGNode | null;
  onClose: () => void;
  lang?: 'zh' | 'en';
}

const translations = {
  zh: {
    title: '任务执行详情',
    taskGoal: '任务目标',
    executionStatus: '执行状态',
    workerId: '执行节点',
    duration: '耗时',
    retryCount: '重试次数',
    skills: '所需技能',
    constraints: '安全限制',
    logsTitle: '执行日志',
    artifactsTitle: '生成资产',
    errorTitle: '错误详情',
    copySuccess: '已复制!',
    copyLogs: '复制日志',
    copyError: '复制错误',
    noLogs: '暂无日志输出',
    noArtifacts: '无生成的资产文件',
    previewArtifact: '预览资产',
    close: '关闭',
    download: '下载',
    noNode: '选择子任务查看执行详情',
    loadingArtifact: '正在加载资产内容...',
    failedLoadArtifact: '资产加载失败',
  },
  en: {
    title: 'Task Execution Details',
    taskGoal: 'Task Goal',
    executionStatus: 'Status',
    workerId: 'Worker Daemon',
    duration: 'Duration',
    retryCount: 'Retries',
    skills: 'Skills Required',
    constraints: 'Constraints',
    logsTitle: 'Execution Logs',
    artifactsTitle: 'Generated Artifacts',
    errorTitle: 'Error Details',
    copySuccess: 'Copied!',
    copyLogs: 'Copy Logs',
    copyError: 'Copy Error',
    noLogs: 'No logs output available',
    noArtifacts: 'No artifacts generated',
    previewArtifact: 'Preview Artifact',
    close: 'Close',
    download: 'Download',
    noNode: 'Select a task node to view execution details',
    loadingArtifact: 'Loading artifact content...',
    failedLoadArtifact: 'Failed to load artifact',
  }
};

export const NodeResultPanel: React.FC<NodeResultPanelProps> = ({
  nodeId,
  node,
  onClose,
  lang = 'zh',
}) => {
  const t = translations[lang];
  const [copiedLogs, setCopiedLogs] = useState(false);
  const [copiedError, setCopiedError] = useState(false);
  const [activeTab, setActiveTab] = useState<'logs' | 'artifacts' | 'details'>('logs');
  const [selectedArtifactPath, setSelectedArtifactPath] = useState<string | null>(null);
  const [artifactContent, setArtifactContent] = useState<string>('');
  const [artifactLoading, setArtifactLoading] = useState(false);

  useEffect(() => {
    // Reset selection and tab on node change
    setSelectedArtifactPath(null);
    setArtifactContent('');
    if (node?.status === 'FAILED') {
      setActiveTab('logs');
    } else {
      setActiveTab('logs');
    }
  }, [nodeId]);

  useEffect(() => {
    if (selectedArtifactPath) {
      fetchArtifactContent(selectedArtifactPath);
    } else {
      setArtifactContent('');
    }
  }, [selectedArtifactPath]);

  const fetchArtifactContent = async (path: string) => {
    setArtifactLoading(true);
    try {
      const res = await fetch(`/api/artifacts/content?path=${encodeURIComponent(path)}`);
      if (res.ok) {
        const text = await res.text();
        setArtifactContent(text);
      } else {
        setArtifactContent(`${t.failedLoadArtifact}: ${res.statusText}`);
      }
    } catch (e) {
      setArtifactContent(`${t.failedLoadArtifact}: ${e}`);
    } finally {
      setArtifactLoading(false);
    }
  };

  if (!node || !nodeId) return null;

  const result = node.result;
  const status = node.status;
  const shortId = nodeId.split(':').pop() || nodeId;

  const handleCopyLogs = () => {
    if (!result?.logs) return;
    navigator.clipboard.writeText(result.logs);
    setCopiedLogs(true);
    setTimeout(() => setCopiedLogs(false), 2000);
  };

  const handleCopyError = () => {
    if (!result?.error) return;
    navigator.clipboard.writeText(result.error);
    setCopiedError(true);
    setTimeout(() => setCopiedError(false), 2000);
  };

  // Color schemes based on node status
  const getStatusColor = (s: string) => {
    switch (s) {
      case 'SUCCESS':
        return {
          bg: 'bg-emerald-950/40 border-emerald-500/30 text-emerald-400',
          badge: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
          shadow: 'shadow-[0_0_15px_rgba(16,185,129,0.15)]',
        };
      case 'FAILED':
        return {
          bg: 'bg-rose-950/40 border-rose-500/30 text-rose-400',
          badge: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
          shadow: 'shadow-[0_0_15px_rgba(239,68,68,0.15)]',
        };
      case 'RUNNING':
        return {
          bg: 'bg-blue-950/40 border-blue-500/30 text-blue-400',
          badge: 'bg-blue-500/20 text-blue-300 border-blue-500/40 animate-pulse',
          shadow: 'shadow-[0_0_15px_rgba(59,130,246,0.15)]',
        };
      case 'SUSPENDED':
        return {
          bg: 'bg-amber-950/40 border-amber-500/30 text-amber-400',
          badge: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
          shadow: 'shadow-[0_0_15px_rgba(245,158,11,0.15)]',
        };
      default:
        return {
          bg: 'bg-slate-900/60 border-slate-700 text-slate-400',
          badge: 'bg-slate-800 text-slate-400 border-slate-700',
          shadow: '',
        };
    }
  };

  const colors = getStatusColor(status);
  const artifactsList = React.useMemo(() => {
    const list = result?.artifacts || [];
    return list.filter((art) => {
      const lower = art.path.toLowerCase();
      return !lower.includes('.venv/') && !lower.includes('.venv\\') &&
             !lower.includes('/.venv/') && !lower.includes('\\.venv\\');
    });
  }, [result]);

  const renderDiff = (diffText: string) => {
    const lines = diffText.split('\n');
    return (
      <div className="font-mono text-xs leading-relaxed overflow-x-auto whitespace-pre bg-slate-950 p-3 rounded-lg border border-slate-900">
        {lines.map((line, idx) => {
          let bg = 'hover:bg-slate-900/40';
          let text = 'text-slate-350';

          if (line.startsWith('+') && !line.startsWith('+++')) {
            bg = 'bg-emerald-950/30 text-emerald-300 border-l-2 border-emerald-500/60 px-1';
          } else if (line.startsWith('-') && !line.startsWith('---')) {
            bg = 'bg-rose-950/30 text-rose-300 border-l-2 border-rose-500/60 px-1';
          } else if (line.startsWith('@@')) {
            bg = 'bg-blue-950/20 text-blue-400/80 italic font-semibold';
          } else if (line.startsWith('diff --git') || line.startsWith('index ')) {
            bg = 'bg-slate-900/80 text-slate-400 font-semibold';
          }

          return (
            <div key={idx} className={`min-h-[1.5rem] px-2 py-0.5 border-b border-slate-900/20 ${bg} ${text}`}>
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
    <div className={`fixed top-0 right-0 h-screen w-[480px] md:w-[600px] lg:w-[700px] z-50 bg-[#070b13]/95 border-l border-cyber-border shadow-2xl flex flex-col transition-all duration-300 backdrop-blur-md`}>
      {/* Panel Header */}
      <div className={`px-6 py-4 border-b border-cyber-border flex items-center justify-between ${colors.bg} ${colors.shadow}`}>
        <div className="flex items-center gap-3 min-w-0">
          <div className={`p-1.5 rounded-lg border ${colors.badge}`}>
            <Terminal className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <h2 className="font-extrabold text-sm text-white tracking-wide truncate max-w-[280px]" title={nodeId}>
              {shortId}
            </h2>
            <div className="flex items-center gap-2 mt-0.5">
              <span className={`text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border uppercase ${colors.badge}`}>
                {status}
              </span>
              {result && (
                <span className="text-[10px] text-slate-500 font-mono flex items-center gap-1">
                  <Clock className="w-3 h-3" /> {(result.duration_ms / 1000).toFixed(2)}s
                </span>
              )}
            </div>
          </div>
        </div>
        <button 
          onClick={onClose}
          className="p-1.5 hover:bg-slate-900 rounded-md transition text-slate-400 hover:text-white border border-transparent hover:border-slate-800"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-cyber-border bg-slate-950/60 font-mono text-xs">
        <button
          onClick={() => setActiveTab('logs')}
          className={`flex-1 py-3 text-center border-b-2 font-semibold transition ${
            activeTab === 'logs'
              ? 'border-blue-500 text-blue-400 bg-blue-950/10'
              : 'border-transparent text-slate-500 hover:text-slate-350'
          }`}
        >
          {t.logsTitle}
        </button>
        <button
          onClick={() => setActiveTab('artifacts')}
          className={`flex-1 py-3 text-center border-b-2 font-semibold transition relative ${
            activeTab === 'artifacts'
              ? 'border-blue-500 text-blue-400 bg-blue-950/10'
              : 'border-transparent text-slate-500 hover:text-slate-350'
          }`}
        >
          {t.artifactsTitle}
          {artifactsList.length > 0 && (
            <span className="absolute top-2.5 right-4 px-1 rounded-sm bg-blue-600 text-[8px] text-white font-bold">
              {artifactsList.length}
            </span>
          )}
        </button>
        <button
          onClick={() => setActiveTab('details')}
          className={`flex-1 py-3 text-center border-b-2 font-semibold transition ${
            activeTab === 'details'
              ? 'border-blue-500 text-blue-400 bg-blue-950/10'
              : 'border-transparent text-slate-500 hover:text-slate-350'
          }`}
        >
          {lang === 'zh' ? '运行参数' : 'Parameters'}
        </button>
      </div>

      {/* Panel Content (Scrollable) */}
      <div className="flex-1 overflow-y-auto p-6 space-y-5 bg-[#03060c]">
        {/* Goal Description (always visible at top of tabs for context) */}
        <div className="p-4 rounded-lg bg-slate-950 border border-cyber-border">
          <h3 className="text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono mb-2">
            {t.taskGoal}
          </h3>
          <p className="text-slate-300 text-xs leading-relaxed whitespace-pre-wrap select-text font-sans">
            {node.task.goal}
          </p>
        </div>

        {activeTab === 'logs' && (
          <div className="space-y-4">
            {/* Error Message if Failed */}
            {status === 'FAILED' && result?.error && (
              <div className="rounded-lg bg-rose-950/20 border border-rose-500/30 overflow-hidden">
                <div className="bg-rose-950/40 px-4 py-2 border-b border-rose-500/20 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-rose-400 font-mono text-xs font-bold">
                    <ShieldAlert className="w-4 h-4" /> {t.errorTitle}
                  </div>
                  <button
                    onClick={handleCopyError}
                    className="flex items-center gap-1.5 text-[10px] font-mono text-rose-300/80 hover:text-rose-200 transition"
                  >
                    {copiedError ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                    {copiedError ? t.copySuccess : t.copyError}
                  </button>
                </div>
                <div className="p-4 font-mono text-xs text-rose-350 select-text overflow-x-auto break-all whitespace-pre-wrap max-h-48 overflow-y-auto">
                  {result.error}
                </div>
              </div>
            )}

            {/* Standard Terminal Output Logs */}
            <div className="rounded-lg bg-slate-950 border border-cyber-border flex flex-col min-h-[300px]">
              <div className="px-4 py-2.5 border-b border-cyber-border bg-slate-950/90 flex items-center justify-between text-xs font-mono">
                <div className="flex items-center gap-2 text-slate-400">
                  <Terminal className="w-3.5 h-3.5 text-blue-400" />
                  <span>CONSOLE OUTPUT</span>
                </div>
                {result?.logs && (
                  <button
                    onClick={handleCopyLogs}
                    className="flex items-center gap-1.5 text-[10px] text-slate-400 hover:text-blue-400 transition"
                  >
                    {copiedLogs ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                    {copiedLogs ? t.copySuccess : t.copyLogs}
                  </button>
                )}
              </div>
              
              <div className="flex-1 p-4 font-mono text-xs text-slate-350 leading-relaxed overflow-x-auto select-text whitespace-pre bg-black/40 min-h-[250px] max-h-[500px]">
                {result?.logs ? (
                  result.logs
                ) : (
                  <div className="h-full flex items-center justify-center italic text-slate-650">
                    {t.noLogs}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === 'artifacts' && (
          <div className="space-y-4">
            <h3 className="text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono">
              {t.artifactsTitle}
            </h3>

            {artifactsList.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-650 italic font-mono border border-dashed border-slate-800 rounded-lg bg-slate-950/20">
                {t.noArtifacts}
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-2">
                {artifactsList.map((art) => (
                  <div 
                    key={art.id} 
                    className={`p-3.5 rounded-lg border transition-all ${
                      selectedArtifactPath === art.path 
                        ? 'bg-blue-950/10 border-blue-500/80 shadow-md' 
                        : 'bg-slate-950 border-cyber-border hover:border-slate-700/80'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex items-start gap-2.5 min-w-0">
                        <div className="p-2 rounded bg-slate-900 border border-slate-800 mt-0.5">
                          <FileText className="w-4 h-4 text-emerald-400" />
                        </div>
                        <div className="min-w-0 font-mono">
                          <div className="text-xs font-bold text-slate-200 truncate" title={getFileName(art.path)}>
                            {getFileName(art.path)}
                          </div>
                          <div className="text-[9px] text-slate-500/80 truncate mt-0.5" title={art.path}>
                            {art.path}
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          onClick={() => setSelectedArtifactPath(selectedArtifactPath === art.path ? null : art.path)}
                          className={`px-2 py-1 rounded text-[10px] font-mono font-bold flex items-center gap-1 transition ${
                            selectedArtifactPath === art.path
                              ? 'bg-blue-600 text-white'
                              : 'bg-slate-900 hover:bg-slate-800 text-slate-350 border border-slate-850'
                          }`}
                        >
                          <BookOpen className="w-3 h-3" />
                          {t.previewArtifact}
                        </button>
                        <a
                          href={`/api/artifacts/content?path=${encodeURIComponent(art.path)}`}
                          download={getFileName(art.path)}
                          className="p-1 bg-slate-900 hover:bg-slate-800 text-slate-400 hover:text-white border border-slate-850 rounded"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </a>
                      </div>
                    </div>

                    {/* Preview window embedded */}
                    {selectedArtifactPath === art.path && (
                      <div className="mt-4 border-t border-slate-850 pt-4">
                        {artifactLoading ? (
                          <div className="py-8 flex items-center justify-center gap-2 text-xs font-mono text-slate-500">
                            <RefreshCw className="w-4 h-4 animate-spin text-blue-500" />
                            <span>{t.loadingArtifact}</span>
                          </div>
                        ) : art.type === 'code_patch' ? (
                          renderDiff(artifactContent)
                        ) : (
                          <pre className="font-mono text-[11px] text-slate-300 p-3 leading-relaxed whitespace-pre-wrap select-text bg-black/60 rounded-lg border border-slate-900 max-h-[300px] overflow-y-auto">
                            {artifactContent}
                          </pre>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'details' && (
          <div className="space-y-4">
            <h3 className="text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono">
              {lang === 'zh' ? '节点详细运行参数' : 'Node Parameters'}
            </h3>

            <div className="rounded-lg bg-slate-950 border border-cyber-border divide-y divide-cyber-border font-mono text-xs">
              <div className="p-3 flex justify-between gap-4">
                <span className="text-slate-550">Task ID</span>
                <span className="text-slate-300 text-right select-all break-all">{node.task.task_id}</span>
              </div>
              {result?.worker_id && (
                <div className="p-3 flex justify-between gap-4">
                  <span className="text-slate-550">{t.workerId}</span>
                  <span className="text-blue-450 font-bold flex items-center gap-1">
                    <Cpu className="w-3.5 h-3.5" /> {result.worker_id}
                  </span>
                </div>
              )}
              {node.retry_count !== undefined && (
                <div className="p-3 flex justify-between gap-4">
                  <span className="text-slate-550">{t.retryCount}</span>
                  <span className={`font-semibold ${node.retry_count > 0 ? 'text-amber-450' : 'text-slate-400'}`}>
                    {node.retry_count}
                  </span>
                </div>
              )}
              {node.task.timeout_ms && (
                <div className="p-3 flex justify-between gap-4">
                  <span className="text-slate-550">{lang === 'zh' ? '超时设置' : 'Timeout'}</span>
                  <span className="text-slate-450">{(node.task.timeout_ms / 1000).toFixed(0)}s</span>
                </div>
              )}
              {node.task.artifacts_out && (
                <div className="p-3 flex justify-between gap-4">
                  <span className="text-slate-550">{lang === 'zh' ? '产物路径' : 'Artifacts Out'}</span>
                  <span className="text-slate-450 truncate select-all max-w-[280px]" title={node.task.artifacts_out}>
                    {node.task.artifacts_out}
                  </span>
                </div>
              )}
            </div>

            {/* Skills Requirement list */}
            {node.task.skills && node.task.skills.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                  {t.skills}
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {node.task.skills.map((s, i) => (
                    <span key={i} className="px-2 py-1 rounded bg-slate-900 border border-slate-800 text-[10px] font-mono text-slate-350">
                      {s}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Safety limits list */}
            {node.task.constraints && node.task.constraints.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[10px] font-bold text-slate-550 uppercase tracking-widest font-mono flex items-center gap-1 text-amber-500/80">
                  <AlertTriangle className="w-3 h-3" /> {t.constraints}
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {node.task.constraints.map((c, i) => (
                    <span key={i} className="px-2 py-1 rounded bg-amber-950/10 border border-amber-500/20 text-[10px] font-mono text-amber-300">
                      {c}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Dependencies */}
            {node.dependencies && node.dependencies.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                  {lang === 'zh' ? '上游依赖任务' : 'Dependencies'}
                </h4>
                <div className="space-y-1">
                  {node.dependencies.map((dep, i) => (
                    <div key={i} className="flex items-center gap-2 px-3 py-1.5 bg-slate-950 border border-slate-900 rounded font-mono text-[10px] text-slate-400">
                      <span className="w-1.5 h-1.5 rounded-full bg-slate-650" />
                      <span className="truncate">{dep.split(':').pop() || dep}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
