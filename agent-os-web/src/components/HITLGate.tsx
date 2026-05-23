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
    reasonSafety: '拦截原因 / 上下文：',
    reasonOTAR: '挂起原因 / 错误详情：',
    action: '被拦截的动作：',
    approveSafety: '批准执行',
    approveOTAR: '重试并应用反馈',
    rejectSafety: '拒绝并终止',
    rejectOTAR: '终止任务',
    feedbackPlaceholder: '输入人工指导反馈（例如：请使用 pip 安装 numpy 并重新运行...）',
  },
  en: {
    titleSafety: 'Security Interception Gate',
    titleOTAR: 'Task Suspension & Healing Gate',
    reasonSafety: 'REASON / CONTEXT:',
    reasonOTAR: 'SUSPENSION REASON / ERROR:',
    action: 'INTERCEPTED ACTION:',
    approveSafety: 'Approve Action',
    approveOTAR: 'Apply Feedback & Retry',
    rejectSafety: 'Reject & Abort',
    rejectOTAR: 'Abort Task',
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
        let formattedCommand = req.command;
        try {
          if (!isOTAR) {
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

        const borderClass = isOTAR 
          ? 'border-amber-500 shadow-[0_0_20px_rgba(245,158,11,0.25)]' 
          : 'border-red-500 shadow-[0_0_20px_rgba(239,68,68,0.25)]';
          
        const headerClass = isOTAR 
          ? 'bg-amber-950/80 border-amber-500/30' 
          : 'bg-red-950/80 border-red-500/30';
          
        const reasonBgClass = isOTAR
          ? 'bg-amber-950/20 border-amber-500/10'
          : 'bg-red-950/20 border-red-500/10';

        const headerTitle = isOTAR ? t.titleOTAR : t.titleSafety;
        const reasonTitle = isOTAR ? t.reasonOTAR : t.reasonSafety;
        const approveText = isOTAR ? t.approveOTAR : t.approveSafety;
        const rejectText = isOTAR ? t.rejectOTAR : t.rejectSafety;

        return (
          <div 
            key={req.task_id} 
            className={`rounded-lg border bg-slate-950/95 text-slate-100 backdrop-blur-md overflow-hidden ${borderClass}`}
          >
            {/* Header */}
            <div className={`border-b px-4 py-3 flex items-center gap-2 ${headerClass}`}>
              {isOTAR ? (
                <HelpCircle className="w-5 h-5 text-amber-400 animate-pulse" />
              ) : (
                <ShieldAlert className="w-5 h-5 text-red-400 animate-pulse" />
              )}
              <div>
                <h3 className={`font-semibold text-sm ${isOTAR ? 'text-amber-300' : 'text-red-300'}`}>{headerTitle}</h3>
                <p className={`text-[10px] font-mono ${isOTAR ? 'text-amber-400' : 'text-red-400'}`}>{req.task_id}</p>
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
                    className="w-full bg-slate-900 border border-slate-700 focus:border-amber-500 rounded p-2 text-xs text-slate-100 placeholder-slate-600 focus:outline-none focus:ring-1 focus:ring-amber-500 resize-none font-sans"
                  />
                </div>
              )}

              {req.command && !isOTAR && (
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
                    isOTAR 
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
