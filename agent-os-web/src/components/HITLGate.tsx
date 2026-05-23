import React from 'react';
import { ShieldAlert, Check, X, Terminal } from 'lucide-react';

interface HITLRequest {
  task_id: string;
  worker_id: string;
  reason: string;
  command: string;
  timestamp: string;
}

interface HITLGateProps {
  requests: HITLRequest[];
  onRespond: (taskId: string, decision: 'approve' | 'reject') => void;
  lang?: 'zh' | 'en';
}

const translations = {
  zh: {
    title: '安全拦截网关',
    reason: '拦截原因 / 上下文：',
    action: '被拦截的动作：',
    approve: '批准执行',
    reject: '拒绝并终止',
  },
  en: {
    title: 'Security Interception Gate',
    reason: 'REASON / CONTEXT:',
    action: 'INTERCEPTED ACTION:',
    approve: 'Approve Action',
    reject: 'Reject & Abort',
  }
};

export const HITLGate: React.FC<HITLGateProps> = ({ requests, onRespond, lang = 'zh' }) => {
  if (requests.length === 0) return null;
  const t = translations[lang];

  return (
    <div className="fixed bottom-6 right-6 z-50 flex flex-col gap-4 max-w-md w-full animate-bounce-subtle">
      {requests.map((req) => {
        let formattedCommand = req.command;
        try {
          // Parse command if it is a JSON string of tool calls
          const parsed = JSON.parse(req.command);
          if (Array.isArray(parsed)) {
            formattedCommand = parsed.map((tc: any) => {
              const args = typeof tc.arguments === 'string' ? tc.arguments : JSON.stringify(tc.arguments, null, 2);
              return `${tc.name}(\n${args}\n)`;
            }).join('\n\n');
          }
        } catch (e) {
          // Fallback to raw text
        }

        return (
          <div 
            key={req.task_id} 
            className="rounded-lg border border-red-500 bg-slate-950/95 shadow-[0_0_20px_rgba(239,68,68,0.25)] text-slate-100 backdrop-blur-md overflow-hidden"
          >
            {/* Header */}
            <div className="bg-red-950/80 border-b border-red-500/30 px-4 py-3 flex items-center gap-2">
              <ShieldAlert className="w-5 h-5 text-red-400 animate-pulse" />
              <div>
                <h3 className="font-semibold text-red-300 text-sm">{t.title}</h3>
                <p className="text-[10px] text-red-400 font-mono">{req.task_id}</p>
              </div>
            </div>

            {/* Content */}
            <div className="p-4 space-y-3 text-xs">
              <div className="space-y-1">
                <span className="text-slate-500 font-mono text-[10px]">{t.reason}</span>
                <p className="text-slate-300 bg-red-950/20 border border-red-500/10 p-2 rounded leading-relaxed">
                  {req.reason}
                </p>
              </div>

              {req.command && (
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
                  onClick={() => onRespond(req.task_id, 'approve')}
                  className="flex-1 flex items-center justify-center gap-1.5 py-2 px-3 rounded bg-emerald-600 hover:bg-emerald-500 active:bg-emerald-700 text-slate-100 font-semibold transition shadow-[0_0_10px_rgba(16,185,129,0.2)]"
                >
                  <Check className="w-4 h-4" /> {t.approve}
                </button>
                <button
                  onClick={() => onRespond(req.task_id, 'reject')}
                  className="flex-1 flex items-center justify-center gap-1.5 py-2 px-3 rounded bg-red-600 hover:bg-red-500 active:bg-red-700 text-slate-100 font-semibold transition shadow-[0_0_10px_rgba(239,68,68,0.2)]"
                >
                  <X className="w-4 h-4" /> {t.reject}
                </button>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
};
