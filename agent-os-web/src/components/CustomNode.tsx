import React from 'react';
import { Handle, Position } from 'reactflow';
import { Play, CheckCircle2, XCircle, AlertTriangle, RefreshCw, Clock, Cpu, BookOpen, Wrench } from 'lucide-react';

interface CustomNodeProps {
  data: {
    label: string;
    goal: string;
    status: 'PENDING' | 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CANCELLED' | 'SUSPENDED';
    retry_count: number;
    duration_ms?: number;
    error?: string;
    agent_profile?: string;
    skills?: string[];
    required_tools?: string[];
    execution_route?: Record<string, any>;
    scheduler_wait_reason?: string;
    scheduler_wait_type?: string;
    is_handoff_repair?: boolean;
    handoff_repair_target?: string;
    handoff_repair_missing?: string[];
    repaired_blockers_count?: number;
    handoff_repair_task_ids?: string[];
    lang?: 'zh' | 'en';
  };
}

const translations = {
  zh: {
    retry: '重试次数',
    error: '错误信息',
    pending: '排队中',
    running: '执行中',
    success: '已成功',
    failed: '已失败',
    cancelled: '已取消',
    suspended: '等待指令',
    profile: 'Subagent',
    route: 'Lane',
    skills: 'Skills',
    tools: 'Tools',
    waitingLane: '等待能力 Lane',
    waitingContract: '等待交付合同',
    waitingRepair: '等待补交节点',
    waitingContext: '等待上下文预算',
    repairNode: '补交 Subagent',
    repairTarget: '目标',
    repaired: '已补交',
  },
  en: {
    retry: 'Retry',
    error: 'Error',
    pending: 'PENDING',
    running: 'RUNNING',
    success: 'SUCCESS',
    failed: 'FAILED',
    cancelled: 'CANCELLED',
    suspended: 'AWAITING HITL',
    profile: 'Subagent',
    route: 'Lane',
    skills: 'Skills',
    tools: 'Tools',
    waitingLane: 'Waiting for Lane',
    waitingContract: 'Waiting for Contract',
    waitingRepair: 'Waiting for Repair',
    waitingContext: 'Waiting for Context Budget',
    repairNode: 'Repair Subagent',
    repairTarget: 'Target',
    repaired: 'Repaired',
  }
};

export const CustomNode: React.FC<CustomNodeProps> = ({ data }) => {
  const lang = data.lang || 'zh';
  const t = translations[lang];

  const getStatusStyles = () => {
    switch (data.status) {
      case 'RUNNING':
        return {
          border: 'border-blue-500 shadow-[0_0_15px_rgba(59,130,246,0.5)] animate-pulse-glow',
          headerBg: 'bg-blue-950/80 text-blue-400 border-blue-500/30',
          icon: <RefreshCw className="w-4 h-4 animate-spin text-blue-400" />,
          badge: 'bg-blue-500/20 text-blue-300 border-blue-500/30',
          statusText: t.running,
        };
      case 'SUSPENDED':
        return {
          border: 'border-amber-500 shadow-[0_0_15px_rgba(245,158,11,0.5)] animate-pulse-glow',
          headerBg: 'bg-amber-950/80 text-amber-400 border-amber-500/30',
          icon: <AlertTriangle className="w-4 h-4 text-amber-400 animate-pulse" />,
          badge: 'bg-amber-500/20 text-amber-300 border-amber-500/30',
          statusText: t.suspended,
        };
      case 'SUCCESS':
        return {
          border: 'border-emerald-500/60 shadow-[0_0_10px_rgba(16,185,129,0.15)]',
          headerBg: 'bg-emerald-950/40 text-emerald-400 border-emerald-500/20',
          icon: <CheckCircle2 className="w-4 h-4 text-emerald-400" />,
          badge: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/20',
          statusText: t.success,
        };
      case 'FAILED':
        return {
          border: 'border-rose-500 shadow-[0_0_15px_rgba(239,68,68,0.3)]',
          headerBg: 'bg-rose-950/80 text-rose-400 border-rose-500/30',
          icon: <XCircle className="w-4 h-4 text-rose-400" />,
          badge: 'bg-rose-500/20 text-rose-300 border-rose-500/30',
          statusText: t.failed,
        };
      case 'CANCELLED':
        return {
          border: 'border-amber-500/60 shadow-[0_0_10px_rgba(245,158,11,0.15)]',
          headerBg: 'bg-amber-950/40 text-amber-400 border-amber-500/20',
          icon: <AlertTriangle className="w-4 h-4 text-amber-400" />,
          badge: 'bg-amber-500/20 text-amber-300 border-amber-500/20',
          statusText: t.cancelled,
        };
      default: // PENDING
        return {
          border: 'border-slate-800',
          headerBg: 'bg-slate-900 text-slate-400 border-slate-800',
          icon: <Play className="w-4 h-4 text-slate-500" />,
          badge: 'bg-slate-800 text-slate-400 border-slate-700',
          statusText: t.pending,
        };
    }
  };

  const styles = getStatusStyles();
  const isClickable = ['SUCCESS', 'FAILED', 'RUNNING', 'SUSPENDED'].includes(data.status) || Boolean(data.scheduler_wait_reason);
  const skillCount = data.skills?.length || 0;
  const toolCount = data.required_tools?.length || 0;
  const routePool = typeof data.execution_route?.worker_pool === 'string' ? data.execution_route.worker_pool : undefined;
  const hasCapabilitySummary = Boolean(data.agent_profile || routePool || skillCount > 0 || toolCount > 0);
  const waitTitle = data.scheduler_wait_type === 'dependency_handoff_repair'
    ? t.waitingRepair
    : data.scheduler_wait_type === 'dependency_handoff_contract'
    ? t.waitingContract
    : data.scheduler_wait_type === 'context_budget_gate'
    ? t.waitingContext
    : t.waitingLane;
  const repairMissing = data.handoff_repair_missing || [];
  const repairTaskIds = data.handoff_repair_task_ids || [];

  return (
    <div className={`w-80 rounded-lg border bg-slate-950/90 backdrop-blur-md text-slate-100 text-xs transition-all duration-300 ${styles.border} ${isClickable ? 'cursor-pointer hover:scale-[1.02] hover:border-blue-500/80 hover:shadow-[0_0_20px_rgba(59,130,246,0.15)] bg-slate-950/95' : ''}`}>
      {/* Handles for ReactFlow connections */}
      <Handle type="target" position={Position.Top} className="!bg-slate-700 !w-2.5 !h-2.5 !border-slate-900" />
      
      {/* Node Header */}
      <div className={`flex items-center justify-between px-3 py-2 border-b rounded-t-lg font-mono font-semibold ${styles.headerBg}`}>
        <span className="truncate max-w-[160px]" title={data.label}>{data.label}</span>
        <div className="flex items-center gap-1.5">
          {styles.icon}
          <span className={`px-1.5 py-0.5 rounded text-[10px] uppercase border ${styles.badge}`}>
            {styles.statusText}
          </span>
        </div>
      </div>

      {/* Node Body */}
      <div className="p-3 space-y-2.5">
        <p className="text-slate-300 leading-relaxed font-sans line-clamp-3" title={data.goal}>
          {data.goal}
        </p>

        {data.is_handoff_repair && (
          <div className="rounded border border-cyan-500/25 bg-cyan-950/10 px-2.5 py-2 font-mono text-[10px] text-cyan-300">
            <div className="flex items-center gap-1.5 font-bold uppercase tracking-wider">
              <Wrench className="w-3 h-3 shrink-0" />
              {t.repairNode}
            </div>
            {data.handoff_repair_target && (
              <div className="mt-1 truncate text-cyan-200/80" title={data.handoff_repair_target}>
                {t.repairTarget}: {data.handoff_repair_target}
              </div>
            )}
            {repairMissing.length > 0 && (
              <div className="mt-1 flex flex-wrap gap-1">
                {repairMissing.slice(0, 4).map((item) => (
                  <span key={item} className="rounded border border-cyan-500/20 bg-black/20 px-1.5 py-0.5 text-[9px] text-cyan-200">
                    {item}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        {!data.is_handoff_repair && (data.repaired_blockers_count || 0) > 0 && (
          <div className="rounded border border-emerald-500/25 bg-emerald-950/10 px-2.5 py-2 font-mono text-[10px] text-emerald-300">
            <div className="flex items-center gap-1.5 font-bold uppercase tracking-wider">
              <CheckCircle2 className="w-3 h-3 shrink-0" />
              {t.repaired}: {data.repaired_blockers_count}
            </div>
          </div>
        )}

        {!data.is_handoff_repair && repairTaskIds.length > 0 && (data.repaired_blockers_count || 0) === 0 && (
          <div className="rounded border border-cyan-500/20 bg-cyan-950/10 px-2.5 py-2 font-mono text-[10px] text-cyan-300">
            <div className="flex items-center gap-1.5 font-bold uppercase tracking-wider">
              <Wrench className="w-3 h-3 shrink-0" />
              {t.waitingRepair}
            </div>
            <div className="mt-1 truncate text-cyan-200/80" title={repairTaskIds.join(', ')}>
              {repairTaskIds.join(', ')}
            </div>
          </div>
        )}

        {hasCapabilitySummary && (
          <div className="rounded-md border border-slate-850 bg-slate-950/70 px-2.5 py-2 space-y-1.5 font-mono">
            {data.agent_profile && (
              <div className="flex items-center gap-1.5 min-w-0 text-[10px] text-cyan-300">
                <Cpu className="w-3 h-3 shrink-0" />
                <span className="text-slate-500">{t.profile}</span>
                <span className="truncate font-semibold" title={data.agent_profile}>
                  {data.agent_profile}
                </span>
              </div>
            )}
            {routePool && (
              <div className="flex items-center gap-1.5 min-w-0 text-[10px] text-blue-300">
                <Cpu className="w-3 h-3 shrink-0" />
                <span className="text-slate-500">{t.route}</span>
                <span className="truncate font-semibold" title={routePool}>
                  {routePool}
                </span>
              </div>
            )}
            <div className="grid grid-cols-2 gap-1.5 text-[10px]">
              <div className="flex items-center gap-1.5 rounded border border-emerald-500/20 bg-emerald-950/10 px-2 py-1 text-emerald-300">
                <BookOpen className="w-3 h-3 shrink-0" />
                <span className="truncate">{t.skills}</span>
                <span className="ml-auto font-bold">{skillCount}</span>
              </div>
              <div className="flex items-center gap-1.5 rounded border border-blue-500/20 bg-blue-950/10 px-2 py-1 text-blue-300">
                <Wrench className="w-3 h-3 shrink-0" />
                <span className="truncate">{t.tools}</span>
                <span className="ml-auto font-bold">{toolCount}</span>
              </div>
            </div>
          </div>
        )}

        {data.scheduler_wait_reason && (
          <div className="rounded border border-amber-500/30 bg-amber-950/20 px-2.5 py-2 font-mono text-[10px] text-amber-300">
            <div className="flex items-center gap-1.5 font-bold uppercase tracking-wider">
              <AlertTriangle className="w-3 h-3 shrink-0" />
              {waitTitle}
            </div>
            <div className="mt-1 leading-relaxed text-amber-200/80" title={data.scheduler_wait_reason}>
              {data.scheduler_wait_reason}
            </div>
          </div>
        )}

        {/* Node Metadata Footer */}
        <div className="flex items-center justify-between pt-2 border-t border-slate-900 text-[10px] text-slate-500 font-mono">
          <div className="flex items-center gap-2">
            {data.retry_count > 0 && (
              <span className="flex items-center gap-1 text-amber-400">
                <RefreshCw className="w-3 h-3 animate-spin" />
                {t.retry}: {data.retry_count}
              </span>
            )}
          </div>
          {data.duration_ms !== undefined && data.duration_ms > 0 && (
            <span className="flex items-center gap-1">
              <Clock className="w-3 h-3" />
              {(data.duration_ms / 1000).toFixed(1)}s
            </span>
          )}
        </div>

        {/* Error Message if Failed */}
        {data.status === 'FAILED' && data.error && (
          <div className="mt-2 p-2 rounded bg-rose-950/40 border border-rose-500/20 text-[10px] text-rose-300 font-mono break-all max-h-20 overflow-y-auto">
            <strong>{t.error}:</strong> {data.error}
          </div>
        )}

        {/* Click to inspect hint */}
        {isClickable && (
          <div className="text-[9px] text-slate-500/60 hover:text-blue-400/80 font-mono text-right pt-1 transition-colors flex items-center justify-end gap-1 select-none">
            <span>{lang === 'zh' ? '查看详情' : 'Inspect'}</span>
            <span>↗</span>
          </div>
        )}
      </div>

      <Handle type="source" position={Position.Bottom} className="!bg-slate-700 !w-2.5 !h-2.5 !border-slate-900" />
    </div>
  );
};
