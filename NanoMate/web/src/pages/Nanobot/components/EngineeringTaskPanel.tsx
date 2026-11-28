import React, { useEffect, useState, useCallback, useRef } from 'react';
import { 
  FolderOpen, Play, CheckCircle2, Loader2, 
  ShieldAlert, FileText, ExternalLink, RefreshCw, 
  XCircle, Info, ShieldCheck, Check, X, Scale
} from 'lucide-react';
import { nanobotApi, EngineeringTaskStatus } from '../../../services/nanobotService';
import { tribunalApi, EscalateHitlResponse } from '../../../services/tribunalService';
import { useI18n } from '../../../i18n';

export const EngineeringTaskPanel: React.FC = () => {
  const { t } = useI18n();
  const [threadId] = useState('cli:direct');
  
  // Project state
  const [projectPath, setProjectPath] = useState('');
  const [projectId, setProjectId] = useState('');
  
  // Submit state
  const [goalText, setGoalText] = useState('');
  const [submitting, setSubmitting] = useState(false);
  
  // Monitoring state
  const [activeDagId, setActiveDagId] = useState<string | null>(null);
  const [taskStatus, setTaskStatus] = useState<EngineeringTaskStatus | null>(null);
  const [polling, setPolling] = useState(false);
  const [, setLoadingThread] = useState(true);
  
  // Final report / history
  const [finalReport, setFinalReport] = useState<string | null>(null);
  const [artifacts, setArtifacts] = useState<any[]>([]);
  const [escalatingTaskId, setEscalatingTaskId] = useState<string | null>(null);
  const [escalatedByTask, setEscalatedByTask] = useState<Record<string, EscalateHitlResponse>>({});

  // Toast alert state
  const [toast, setToast] = useState<{
    visible: boolean;
    message: string;
    type: 'success' | 'error' | 'info';
  }>({ visible: false, message: '', type: 'info' });

  const showToast = (message: string, type: 'success' | 'error' | 'info' = 'info') => {
    setToast({ visible: true, message, type });
    setTimeout(() => setToast(prev => ({ ...prev, visible: false })), 4000);
  };

  const loadThreadState = useCallback(async () => {
    setLoadingThread(true);
    try {
      const thread = await nanobotApi.getEngineeringThread(threadId);
      if (thread) {
        setProjectPath(thread.project_path || '');
        setProjectId(thread.project_id || '');
        
        if (thread.active_dag_id) {
          setActiveDagId(thread.active_dag_id);
        } else {
          setActiveDagId(null);
        }

        if (thread.last_report) {
          setFinalReport(thread.last_report);
        } else {
          setFinalReport(null);
        }

        if (thread.last_artifacts) {
          setArtifacts(thread.last_artifacts);
        } else {
          setArtifacts([]);
        }

        if (thread.last_status) {
          setTaskStatus(thread.last_status);
        }
      }
    } catch (e) {
      console.error('Failed to load engineering thread state', e);
    } finally {
      setLoadingThread(false);
    }
  }, [threadId]);

  useEffect(() => {
    loadThreadState();
  }, [loadThreadState]);

  // Status Polling Loop
  const pollTimerRef = useRef<any>(null);

  const fetchStatus = useCallback(async (dagId: string) => {
    try {
      const status = await nanobotApi.getEngineeringStatus(dagId, { thread_id: threadId });
      setTaskStatus(status);
      
      if (status.artifacts) {
        setArtifacts(status.artifacts);
      }
      
      // @ts-ignore
      if (status.final_report) {
        // @ts-ignore
        setFinalReport(status.final_report);
      }

      if (status.phase === 'completed' || status.phase === 'failed') {
        setPolling(false);
        setActiveDagId(null);
        showToast(status.phase === 'completed' ? '工程任务执行成功！' : '工程任务执行失败，请查看错误详情。', status.phase === 'completed' ? 'success' : 'error');
      }
    } catch (e) {
      console.error('Failed to fetch engineering task status', e);
    }
  }, [threadId]);

  useEffect(() => {
    if (activeDagId) {
      setPolling(true);
      fetchStatus(activeDagId);
      pollTimerRef.current = setInterval(() => {
        fetchStatus(activeDagId);
      }, 3000);
    } else {
      setPolling(false);
      if (pollTimerRef.current) {
        clearInterval(pollTimerRef.current);
      }
    }

    return () => {
      if (pollTimerRef.current) {
        clearInterval(pollTimerRef.current);
      }
    };
  }, [activeDagId, fetchStatus]);

  // pywebview project directory picker
  const handleSelectFolder = async () => {
    const win = window as any;
    if (win.pywebview && win.pywebview.api && win.pywebview.api.select_project_directory) {
      try {
        const res = await win.pywebview.api.select_project_directory();
        if (res && res.status === 'success' && res.path) {
          setProjectPath(res.path);
          showToast(`已选择项目目录: ${res.path}`, 'success');
        } else if (res && res.status === 'cancelled') {
          showToast('目录选择已取消', 'info');
        }
      } catch (err) {
        showToast(`目录选择错误: ${err}`, 'error');
      }
    } else {
      // Browser fallback (prompt text)
      const path = prompt('请输入本地项目目录绝对路径:', projectPath);
      if (path) {
        setProjectPath(path);
        showToast(`已设置项目目录: ${path}`, 'success');
      }
    }
  };

  // Submit new engineering task
  const handleSubmitTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalText.trim()) return;
    if (!projectPath.trim() && !projectId) {
      showToast('请先选择或输入项目目录路径', 'error');
      return;
    }

    setSubmitting(true);
    setFinalReport(null);
    setArtifacts([]);
    setTaskStatus(null);
    
    try {
      const response = await nanobotApi.submitEngineeringTask({
        message: goalText.trim(),
        thread_id: threadId,
        project_path: projectPath.trim() || undefined,
        project_id: projectId || undefined,
      });

      if (response.status === 'needs_project') {
        showToast('需要指定有效的项目目录路径', 'error');
      } else if (response.status === 'submitted') {
        showToast('任务已成功提交至 Agent-OS 执行！', 'success');
        setGoalText('');
        if (response.dag_id) {
          setActiveDagId(response.dag_id);
        }
        if (response.task_status) {
          setTaskStatus(response.task_status);
        }
      }
    } catch (err: any) {
      showToast(`任务提交失败: ${err.message || err}`, 'error');
    } finally {
      setSubmitting(false);
    }
  };

  // Human-in-the-loop action
  const handleHitlDecision = async (taskId: string, decision: 'approve' | 'reject') => {
    try {
      showToast(`正在发送 ${decision === 'approve' ? '同意' : '拒绝'} 审批...`, 'info');
      await nanobotApi.respondEngineeringHitl({
        task_id: taskId,
        decision,
        thread_id: threadId,
      });
      showToast('审批响应已提交！', 'success');
      if (activeDagId) {
        fetchStatus(activeDagId);
      }
    } catch (err) {
      showToast(`审批提交失败: ${err}`, 'error');
    }
  };

  const handleEscalateToTribunal = async (req: Record<string, any>) => {
    const taskKey = String(req.task_id || 'default');
    const actionText = [req.reason, req.command].filter(Boolean).join('\n') || taskKey;
    setEscalatingTaskId(taskKey);
    try {
      showToast(t('tribunal.hitl.escalating'), 'info');
      const res = await tribunalApi.escalateHitl({
        action_text: actionText,
        session_id: threadId,
        context: {
          dag_id: activeDagId || undefined,
          project_id: projectId || undefined,
          project_path: projectPath || undefined,
          reason: req.reason,
          command: req.command,
        },
        task_id: req.task_id,
        project_path: projectPath.trim() || undefined,
        workspace_path: projectPath.trim() || undefined,
      });
      setEscalatedByTask((prev) => ({ ...prev, [taskKey]: res }));
      showToast(t('tribunal.hitl.escalateSuccess'), 'success');
      window.dispatchEvent(
        new CustomEvent('open-tribunal-case', { detail: { caseId: res.case_id } })
      );
    } catch (err: any) {
      const detail = err?.message ? `: ${err.message}` : '';
      showToast(`${t('tribunal.hitl.escalateFailed')}${detail}`, 'error');
    } finally {
      setEscalatingTaskId(null);
    }
  };

  const handleOpenEscalatedCase = (caseId: string) => {
    window.dispatchEvent(
      new CustomEvent('open-tribunal-case', { detail: { caseId } })
    );
  };

  // Open artifact file natively
  const handleOpenArtifact = (path: string) => {
    const win = window as any;
    if (win.pywebview && win.pywebview.api && win.pywebview.api.open_workspace_file) {
      win.pywebview.api.open_workspace_file(path).catch((err: any) => {
        showToast(`打开产物文件失败: ${err}`, 'error');
      });
    } else {
      showToast(`产物路径: ${path} (仅支持在桌面客户端打开)`, 'info');
    }
  };

  // Render Status Badge
  const getPhaseStyles = (phase: string) => {
    switch (phase.toLowerCase()) {
      case 'planning':
        return { bg: 'bg-blue-50 border-blue-200 text-blue-700', label: '规划中 (Planning)', icon: <Loader2 className="animate-spin text-blue-500" size={14} /> };
      case 'running':
        return { bg: 'bg-indigo-50 border-indigo-200 text-indigo-700', label: '执行中 (Running)', icon: <Loader2 className="animate-spin text-indigo-500" size={14} /> };
      case 'needs_approval':
        return { bg: 'bg-amber-50 border-amber-200 text-amber-700 animate-pulse', label: '待审批 (Needs Approval)', icon: <ShieldAlert className="text-amber-500" size={14} /> };
      case 'completed':
        return { bg: 'bg-emerald-50 border-emerald-200 text-emerald-700', label: '已完成 (Completed)', icon: <CheckCircle2 className="text-emerald-500" size={14} /> };
      case 'failed':
        return { bg: 'bg-rose-50 border-rose-200 text-rose-700', label: '执行失败 (Failed)', icon: <XCircle className="text-rose-500" size={14} /> };
      default:
        return { bg: 'bg-slate-50 border-slate-200 text-slate-700', label: phase.toUpperCase(), icon: <Info className="text-slate-500" size={14} /> };
    }
  };

  const getProgressPercentage = () => {
    if (!taskStatus || !taskStatus.progress) return 0;
    const { total, success, failed, cancelled } = taskStatus.progress;
    if (total === 0) return 0;
    return Math.round(((success + failed + cancelled) / total) * 100);
  };

  return (
    <div className="flex flex-col h-full bg-slate-50 w-full overflow-hidden border-l border-slate-200 relative font-sans">
      
      {/* Header */}
      <div className="flex-shrink-0 flex items-center justify-between p-3 border-b border-slate-200 bg-white shadow-sm">
        <div className="flex items-center gap-2 overflow-hidden">
          <div className="p-1.5 bg-indigo-50 text-indigo-600 rounded-lg">
            <RefreshCw size={15} className={polling ? "animate-spin" : ""} />
          </div>
          <span className="text-sm font-semibold text-slate-800 truncate">
            {t('preview.engineering') || 'Engineering Task Hub'}
          </span>
        </div>
        
        {activeDagId && (
          <div className="flex items-center gap-1 bg-indigo-50 border border-indigo-100 px-2 py-0.5 rounded-full text-[10px] font-medium text-indigo-600">
            <span className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-ping"></span>
            Agent-OS Active
          </div>
        )}
      </div>

      {/* Main Content Area */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4 custom-scrollbar">
        
        {/* Project Binding Card */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
              <FolderOpen size={14} className="text-slate-500" />
              项目绑定 (Project Path)
            </h3>
            {projectId && (
              <span className="bg-slate-100 text-[10px] text-slate-500 px-2 py-0.5 rounded-full font-mono">
                ID: {projectId.slice(0, 8)}...
              </span>
            )}
          </div>
          
          <div className="flex gap-2">
            <input 
              type="text" 
              value={projectPath}
              onChange={(e) => setProjectPath(e.target.value)}
              placeholder="请选择项目根目录..."
              className="flex-1 text-xs px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
            <button
              onClick={handleSelectFolder}
              className="px-3 py-2 bg-slate-100 hover:bg-slate-200 border border-slate-200 hover:border-slate-300 rounded-lg text-slate-700 transition-all flex items-center justify-center"
              title="选择文件夹"
            >
              <FolderOpen size={15} />
            </button>
          </div>
        </div>

        {/* Task Submit Area */}
        {!polling && (
          <form onSubmit={handleSubmitTask} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3">
            <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
              <Play size={14} className="text-slate-500" />
              委派新任务 (Delegate Engineering Goal)
            </h3>
            
            <textarea
              value={goalText}
              onChange={(e) => setGoalText(e.target.value)}
              required
              rows={3}
              placeholder="请输入您希望 Agent-OS 规划执行的复杂工程任务目标（如：修复构建错误、重构测试用例、自动测试修复等）..."
              className="w-full text-xs p-3 bg-slate-50 border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 resize-none"
            />
            
            <button
              type="submit"
              disabled={submitting || !goalText.trim()}
              className="w-full py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-xs font-medium transition-all shadow-md shadow-indigo-600/10 hover:shadow-indigo-600/20 flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {submitting ? (
                <>
                  <Loader2 className="animate-spin" size={14} />
                  正在规划并分发任务...
                </>
              ) : (
                <>
                  <Play size={12} className="fill-white text-white" />
                  提给 Agent-OS 执行
                </>
              )}
            </button>
          </form>
        )}

        {/* Active Task Progress Visualization */}
        {taskStatus && (
          <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-4">
            
            {/* Status Phase Header */}
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">当前任务状态</span>
                {taskStatus.dag_id && (
                  <p className="text-[10px] text-slate-400 font-mono mt-0.5">DAG: {taskStatus.dag_id.slice(0, 12)}...</p>
                )}
              </div>
              
              {(() => {
                const styles = getPhaseStyles(taskStatus.phase);
                return (
                  <div className={`flex items-center gap-1.5 border px-2.5 py-1 rounded-full text-xs font-semibold ${styles.bg}`}>
                    {styles.icon}
                    {styles.label}
                  </div>
                );
              })()}
            </div>

            {/* Progress Bar */}
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs text-slate-600 font-medium">
                <span>执行总进度</span>
                <span>{getProgressPercentage()}%</span>
              </div>
              <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                <div 
                  className="bg-indigo-600 h-full rounded-full transition-all duration-500 ease-out"
                  style={{ width: `${getProgressPercentage()}%` }}
                />
              </div>
              
              {taskStatus.progress && (
                <div className="grid grid-cols-4 gap-1.5 text-center pt-2">
                  <div className="bg-slate-50 border border-slate-100 rounded-lg py-1">
                    <span className="block text-[10px] text-slate-400">成功</span>
                    <span className="text-xs font-bold text-emerald-600">{taskStatus.progress.success}</span>
                  </div>
                  <div className="bg-slate-50 border border-slate-100 rounded-lg py-1">
                    <span className="block text-[10px] text-slate-400">失败</span>
                    <span className="text-xs font-bold text-rose-600">{taskStatus.progress.failed}</span>
                  </div>
                  <div className="bg-slate-50 border border-slate-100 rounded-lg py-1">
                    <span className="block text-[10px] text-slate-400">运行中</span>
                    <span className="text-xs font-bold text-indigo-600">{taskStatus.progress.running}</span>
                  </div>
                  <div className="bg-slate-50 border border-slate-100 rounded-lg py-1">
                    <span className="block text-[10px] text-slate-400">总计</span>
                    <span className="text-xs font-bold text-slate-700">{taskStatus.progress.total}</span>
                  </div>
                </div>
              )}
            </div>

            {/* Current/Failed Nodes List */}
            {taskStatus.current_nodes && taskStatus.current_nodes.length > 0 && (
              <div className="space-y-2 border-t border-slate-100 pt-3">
                <h4 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">活动执行节点 (Nodes)</h4>
                <div className="space-y-1.5 max-h-[160px] overflow-y-auto custom-scrollbar">
                  {taskStatus.current_nodes.map((node: any, idx: number) => (
                    <div key={idx} className="flex flex-col p-2.5 bg-slate-50/50 border border-slate-200/50 rounded-lg text-xs space-y-1">
                      <div className="flex justify-between items-start">
                        <span className="font-semibold text-slate-800 truncate max-w-[70%]" title={node.node_id}>{node.node_id}</span>
                        <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold ${
                          node.status.toUpperCase() === 'RUNNING' 
                            ? 'bg-indigo-50 text-indigo-600' 
                            : node.status.toUpperCase() === 'SUSPENDED' 
                            ? 'bg-amber-50 text-amber-600' 
                            : 'bg-rose-50 text-rose-600'
                        }`}>
                          {node.status}
                        </span>
                      </div>
                      {node.goal && (
                        <p className="text-[10px] text-slate-500 line-clamp-2">{node.goal}</p>
                      )}
                      {node.error && (
                        <p className="text-[9px] text-rose-500 font-mono overflow-x-auto whitespace-pre bg-rose-50/30 p-1 border border-rose-100/50 rounded">{node.error}</p>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Human In The Loop (HITL) Actions */}
            {taskStatus.phase === 'needs_approval' && taskStatus.hitl_pending && taskStatus.hitl_pending.length > 0 && (
              <div className="border border-amber-200 bg-amber-50/50 rounded-xl p-3.5 space-y-3 animate-pulse">
                <div className="flex gap-2 text-amber-800">
                  <ShieldAlert size={18} className="flex-shrink-0 mt-0.5 text-amber-600" />
                  <div>
                    <h4 className="text-xs font-bold">审批授权请求 (Approval Needed)</h4>
                    <p className="text-[10px] text-amber-700/90 mt-1 leading-normal">
                      Agent-OS 规划了需要高危权限或确认的步骤，请主人评估并授权或拒绝。
                    </p>
                  </div>
                </div>
                
                {taskStatus.hitl_pending.map((req: any, idx: number) => {
                  const taskKey = String(req.task_id || 'default');
                  const isEscalating = escalatingTaskId === taskKey;
                  const escalatedInfo = escalatedByTask[taskKey];

                  return (
                    <div key={idx} className="bg-white border border-amber-200/55 rounded-lg p-2.5 text-xs space-y-2">
                      {req.reason && <p className="text-slate-700 font-semibold">{req.reason}</p>}
                      {req.command && (
                        <div className="bg-slate-50 border border-slate-200 rounded p-1.5 font-mono text-[10px] text-slate-600 overflow-x-auto">
                          {req.command}
                        </div>
                      )}
                      <div className="flex flex-wrap gap-2 pt-1.5 justify-end">
                        <button
                          type="button"
                          data-testid="tribunal-escalate-btn"
                          onClick={() => handleEscalateToTribunal(req)}
                          disabled={isEscalating}
                          className="px-3 py-1 bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-indigo-700 text-xs font-semibold rounded-lg transition-all flex items-center gap-1 disabled:opacity-50"
                        >
                          {isEscalating ? (
                            <Loader2 size={13} className="animate-spin" />
                          ) : (
                            <Scale size={13} />
                          )}
                          {isEscalating
                            ? t('tribunal.hitl.escalating')
                            : t('tribunal.hitl.escalateBtn')}
                        </button>
                        <button
                          onClick={() => handleHitlDecision(req.task_id, 'reject')}
                          className="px-3 py-1 bg-slate-100 hover:bg-rose-50 border border-slate-200 hover:border-rose-200 text-slate-600 hover:text-rose-600 text-xs font-semibold rounded-lg transition-all flex items-center gap-1"
                        >
                          <X size={13} />
                          拒绝 (Reject)
                        </button>
                        <button
                          onClick={() => handleHitlDecision(req.task_id, 'approve')}
                          className="px-3 py-1 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold rounded-lg transition-all shadow-md shadow-indigo-600/10 hover:shadow-indigo-600/20 flex items-center gap-1"
                        >
                          <Check size={13} />
                          同意授权 (Approve)
                        </button>
                      </div>

                      {escalatedInfo && (
                        <div
                          data-testid="tribunal-hitl-summary-card"
                          className="mt-2 bg-slate-50 border border-indigo-200 rounded-lg p-2.5 space-y-1.5 text-[11px]"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-bold text-indigo-700 flex items-center gap-1">
                              <Scale size={12} />
                              {t('tribunal.hitl.escalatedTitle')}
                            </span>
                            <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-semibold text-slate-700">
                              {t('tribunal.hitl.riskLevel')}: {t(`tribunal.risk.${escalatedInfo.risk_level}`)}
                            </span>
                          </div>
                          <div className="flex flex-wrap gap-3 text-slate-600 font-mono text-[10px]">
                            <span>
                              {t('tribunal.hitl.recommendation')}:{' '}
                              {t(`tribunal.vote.${escalatedInfo.recommendation}`)}
                            </span>
                            <span>
                              {t('tribunal.hitl.openBlockers')}: {escalatedInfo.open_blockers_count}
                            </span>
                            <span>
                              {t('tribunal.hitl.approvalRatio')}:{' '}
                              {Math.round(escalatedInfo.approval_ratio * 100)}%
                            </span>
                          </div>
                          {escalatedInfo.summary && (
                            <p className="text-slate-700 leading-relaxed">{escalatedInfo.summary}</p>
                          )}
                          <div className="flex justify-end">
                            <button
                              type="button"
                              data-testid="tribunal-open-case-btn"
                              onClick={() => handleOpenEscalatedCase(escalatedInfo.case_id)}
                              className="inline-flex items-center gap-1 text-indigo-600 hover:text-indigo-700 font-semibold transition-colors"
                            >
                              <ExternalLink size={12} />
                              {t('tribunal.hitl.openCaseBtn')}
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* Final Markdown Report and Artifacts Summary */}
        {finalReport && (
          <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-4">
            <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5 border-b border-slate-100 pb-2">
              <ShieldCheck size={15} className="text-emerald-500" />
              执行报告与产物 (Final Execution Report)
            </h3>
            
            {/* Artifacts list */}
            {artifacts.length > 0 && (
              <div className="space-y-1.5">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">交付产物文件 (Artifacts)</span>
                <div className="grid grid-cols-1 gap-1.5">
                  {artifacts.map((art, idx) => (
                    <button
                      key={idx}
                      onClick={() => handleOpenArtifact(art.path)}
                      className="flex items-center justify-between p-2 bg-slate-50 border border-slate-200 rounded-lg hover:bg-indigo-50/50 hover:border-indigo-200 text-left text-xs text-slate-700 transition-all font-mono group"
                    >
                      <div className="flex items-center gap-2 truncate max-w-[85%]">
                        <FileText size={13} className="text-indigo-500 flex-shrink-0" />
                        <span className="truncate" title={art.path}>{art.path.split('/').pop()}</span>
                      </div>
                      <ExternalLink size={12} className="text-slate-400 group-hover:text-indigo-600 transition-colors flex-shrink-0" />
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Markdown Report rendering */}
            <div className="space-y-2">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">执行摘要报告</span>
              <div className="text-xs text-slate-700 font-sans border border-slate-100 rounded-lg p-3.5 bg-slate-50 max-h-[300px] overflow-y-auto custom-scrollbar select-text leading-relaxed markdown-body">
                {finalReport.split('\n').map((line, idx) => {
                  if (line.startsWith('# ')) {
                    return <h1 key={idx} className="text-sm font-bold text-slate-900 mb-2 border-b border-slate-200 pb-1.5 mt-2">{line.replace('# ', '')}</h1>;
                  }
                  if (line.startsWith('## ')) {
                    return <h2 key={idx} className="text-xs font-bold text-slate-800 mb-2 mt-3 flex items-center gap-1.5">{line.replace('## ', '')}</h2>;
                  }
                  if (line.startsWith('### ')) {
                    return <h3 key={idx} className="text-xs font-semibold text-slate-700 mb-1 mt-2">{line.replace('### ', '')}</h3>;
                  }
                  if (line.startsWith('- ')) {
                    return <li key={idx} className="list-disc list-inside ml-2 my-0.5 text-slate-600">{line.replace('- ', '')}</li>;
                  }
                  if (line.startsWith('```')) {
                    return null; // Simple codeblock wrapper exclusion
                  }
                  return line.trim() ? <p key={idx} className="my-1.5 text-slate-600">{line}</p> : <div key={idx} className="h-2" />;
                })}
              </div>
            </div>
          </div>
        )}

      </div>

      {/* Dynamic Toast Alert */}
      {toast.visible && (
        <div className={`fixed bottom-4 right-4 z-50 flex items-center gap-2 px-3 py-2 rounded-xl shadow-lg border text-xs font-medium animate-in fade-in slide-in-from-bottom-4 duration-200 ${
          toast.type === 'success' 
            ? 'bg-emerald-50 border-emerald-100 text-emerald-800' 
            : toast.type === 'error' 
            ? 'bg-rose-50 border-rose-100 text-rose-800' 
            : 'bg-indigo-50 border-indigo-100 text-indigo-800'
        }`}>
          <span>{toast.message}</span>
        </div>
      )}

    </div>
  );
};
