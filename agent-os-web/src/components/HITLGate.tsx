import React, { useState } from 'react';
import { ShieldAlert, Check, X, Terminal, HelpCircle } from 'lucide-react';

interface HITLRequest {
  task_id: string;
  worker_id: string;
  reason: string;
  command: string;
  timestamp: string;
}

interface HITLGateProps {
  requests: HITLRequest[];
  onRespond: (taskId: string, decision: string) => void;
  lang?: 'zh' | 'en';
}

const translations = {
  zh: {
    titleSafety: '安全拦截网关',
    titleOTAR: '任务挂起与自愈决策',
    titleContract: '交付合同确认',
    titleContext: '上下文预算确认',
    reasonSafety: '拦截原因 / 上下文：',
    reasonOTAR: '挂起原因 / 错误详情：',
    reasonContract: '缺失交付物 / 上游合同：',
    reasonContext: '预算超限 / 上下文策略：',
    action: '被拦截的动作：',
    approveSafety: '批准执行',
    approveOTAR: '重试并应用反馈',
    approveContract: '确认继续',
    approveContext: '确认继续',
    rejectSafety: '拒绝并终止',
    rejectOTAR: '终止任务',
    rejectContract: '终止下游',
    rejectContext: '终止任务',
    feedbackPlaceholder: '输入人工指导反馈（例如：请使用 pip 安装 numpy 并重新运行...）',
  },
  en: {
    titleSafety: 'Security Interception Gate',
    titleOTAR: 'Task Suspension & Healing Gate',
    titleContract: 'Handoff Contract Review',
    titleContext: 'Context Budget Review',
    reasonSafety: 'REASON / CONTEXT:',
    reasonOTAR: 'SUSPENSION REASON / ERROR:',
    reasonContract: 'MISSING DELIVERABLES / UPSTREAM CONTRACT:',
    reasonContext: 'BUDGET OVERRUN / CONTEXT POLICY:',
    action: 'INTERCEPTED ACTION:',
    approveSafety: 'Approve Action',
    approveOTAR: 'Apply Feedback & Retry',
    approveContract: 'Continue Anyway',
    approveContext: 'Continue Anyway',
    rejectSafety: 'Reject & Abort',
    rejectOTAR: 'Abort Task',
    rejectContract: 'Abort Downstream',
    rejectContext: 'Abort Task',
    feedbackPlaceholder: 'Input manual guidance feedback (e.g. please run pip install numpy and retry...)',
  }
};

export const HITLGate: React.FC<HITLGateProps> = ({ requests, onRespond, lang = 'zh' }) => {
  const [feedbackMap, setFeedbackMap] = useState<{[key: string]: string}>({});
  
  if (requests.length === 0) return null;
  const t = translations[lang];

  return (
    <div className="fixed bottom-6 right-6 z-50 flex flex-col gap-4 max-w-md w-full animate-bounce-subtle">
      {requests.map((req) => {
        const isOTAR = req.command === "OTAR_RETRY_WITH_FEEDBACK";
        const isContract = req.command === "HANDOFF_CONTRACT_REVIEW";
        const isContext = req.command === "CONTEXT_BUDGET_GATE_REVIEW";
        let formattedCommand = req.command;
        try {
          if (!isOTAR && !isContract && !isContext) {
            // Parse command if it is a JSON string of tool calls
            const parsed = JSON.parse(req.command);
            if (Array.isArray(parsed)) {
              formattedCommand = parsed.map((tc: any) => {
                const args = typeof tc.arguments === 'string' ? tc.arguments : JSON.stringify(tc.arguments, null, 2);
                return `${tc.name}(\n${args}\n)`;
              }).join('\n\n');
            }
          }
        } catch (e) {
          // Fallback to raw text
        }

        const useAmber = isOTAR || isContract || isContext;
        const borderClass = useAmber
          ? 'border-amber-500 shadow-[0_0_20px_rgba(245,158,11,0.25)]' 
          : 'border-red-500 shadow-[0_0_20px_rgba(239,68,68,0.25)]';
          
        const headerClass = useAmber
          ? 'bg-amber-950/80 border-amber-500/30' 
          : 'bg-red-950/80 border-red-500/30';
          
        const reasonBgClass = useAmber
          ? 'bg-amber-950/20 border-amber-500/10'
          : 'bg-red-950/20 border-red-500/10';

        const headerTitle = isContext ? t.titleContext : isContract ? t.titleContract : isOTAR ? t.titleOTAR : t.titleSafety;
        const reasonTitle = isContext ? t.reasonContext : isContract ? t.reasonContract : isOTAR ? t.reasonOTAR : t.reasonSafety;
        const approveText = isContext ? t.approveContext : isContract ? t.approveContract : isOTAR ? t.approveOTAR : t.approveSafety;
        const rejectText = isContext ? t.rejectContext : isContract ? t.rejectContract : isOTAR ? t.rejectOTAR : t.rejectSafety;

        return (
          <div 
            key={req.task_id} 
            className={`rounded-lg border bg-cyber-panel/95 text-cyber-text backdrop-blur-md overflow-hidden shadow-xl ${borderClass}`}
          >
            {/* Header */}
            <div className={`border-b px-4 py-3 flex items-center gap-2 ${headerClass}`}>
              {isOTAR || isContext ? (
                <HelpCircle className="w-5 h-5 text-amber-400 animate-pulse" />
              ) : isContract ? (
                <HelpCircle className="w-5 h-5 text-amber-400 animate-pulse" />
              ) : (
                <ShieldAlert className="w-5 h-5 text-red-400 animate-pulse" />
              )}
              <div>
                <h3 className={`font-semibold text-sm ${useAmber ? 'text-amber-300' : 'text-red-300'}`}>{headerTitle}</h3>
                <p className={`text-[10px] font-mono ${useAmber ? 'text-amber-400' : 'text-red-400'}`}>{req.task_id}</p>
              </div>
            </div>

            {/* Content */}
            <div className="p-4 space-y-3 text-xs">
              <div className="space-y-1">
                <span className="text-slate-500 font-mono text-[10px]">{reasonTitle}</span>
                <p className={`text-slate-300 border p-2 rounded leading-relaxed break-words ${reasonBgClass}`}>
                  {req.reason}
                </p>
              </div>

              {/* OTAR Feedback Input Area */}
              {isOTAR && (
                <div className="space-y-1">
                  <span className="text-slate-500 font-mono text-[10px]">{lang === 'zh' ? '人工指导反馈：' : 'MANUAL FEEDBACK:'}</span>
                  <textarea
                    value={feedbackMap[req.task_id] || ''}
                    onChange={(e) => setFeedbackMap({ ...feedbackMap, [req.task_id]: e.target.value })}
                    placeholder={t.feedbackPlaceholder}
                    rows={3}
                    className="w-full bg-slate-950 border border-slate-700 focus:border-amber-500 rounded p-2 text-xs text-cyber-text placeholder-slate-600 focus:outline-none focus:ring-1 focus:ring-amber-500 resize-none font-sans"
                  />
                </div>
              )}

              {req.command && !isOTAR && !isContract && !isContext && (
                <div className="space-y-1">
                  <span className="text-slate-500 font-mono text-[10px] flex items-center gap-1">
                    <Terminal className="w-3.5 h-3.5" /> {t.action}
                  </span>
                  <pre className="text-emerald-400 bg-black/90 p-2.5 rounded font-mono text-[10px] overflow-x-auto max-h-32 border border-slate-900">
                    {formattedCommand}
                  </pre>
                </div>
              )}

              {/* Action Buttons */}
              <div className="flex gap-3 pt-2">
                <button
                  onClick={() => {
                    const text = feedbackMap[req.task_id]?.trim();
                    onRespond(req.task_id, text ? text : 'approve');
                  }}
                  className={`flex-1 flex items-center justify-center gap-1.5 py-2 px-3 rounded font-semibold transition text-slate-100 ${
                    useAmber
                      ? 'bg-amber-600 hover:bg-amber-500 active:bg-amber-700 shadow-[0_0_10px_rgba(245,158,11,0.2)]'
                      : 'bg-emerald-600 hover:bg-emerald-500 active:bg-emerald-700 shadow-[0_0_10px_rgba(16,185,129,0.2)]'
                  }`}
                >
                  <Check className="w-4 h-4" /> {approveText}
                </button>
                <button
                  onClick={() => onRespond(req.task_id, 'reject')}
                  className="flex-1 flex items-center justify-center gap-1.5 py-2 px-3 rounded bg-red-600 hover:bg-red-500 active:bg-red-700 text-slate-100 font-semibold transition shadow-[0_0_10px_rgba(239,68,68,0.2)]"
                >
                  <X className="w-4 h-4" /> {rejectText}
                </button>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
};
