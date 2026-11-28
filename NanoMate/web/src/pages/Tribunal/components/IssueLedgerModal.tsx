import React, { useEffect } from 'react';
import { ListChecks, X } from 'lucide-react';
import { useI18n } from '../../../i18n';
import { CritiqueIssue } from '../../../services/tribunalService';
import { IssueLedgerPanel } from './IssueLedgerPanel';

interface IssueLedgerModalProps {
  open: boolean;
  issues: CritiqueIssue[];
  highlightedIssueId: string | null;
  onClose: () => void;
  onSelectIssue: (issueId: string) => void;
}

export const IssueLedgerModal: React.FC<IssueLedgerModalProps> = ({
  open,
  issues,
  highlightedIssueId,
  onClose,
  onSelectIssue,
}) => {
  const { t } = useI18n();

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  return (
    <div
      data-testid="tribunal-issue-ledger-modal"
      className="fixed inset-0 z-50 bg-slate-900/55 backdrop-blur-[2px] flex items-center justify-center p-3 sm:p-6"
      onClick={onClose}
    >
      <div
        className="w-full max-w-6xl h-[88vh] bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Chrome Bar */}
        <div className="px-5 py-3 bg-slate-900 text-white flex items-center justify-between gap-3 flex-shrink-0">
          <div className="flex items-center gap-2">
            <ListChecks size={17} className="text-indigo-400" />
            <h2 className="text-sm font-bold tracking-tight">
              {t('tribunal.ledger.modalTitle')}
            </h2>
            <span className="px-2 py-0.5 rounded-full bg-white/15 text-xs font-mono">
              {issues.length}
            </span>
          </div>
          <button
            type="button"
            data-testid="tribunal-issue-ledger-modal-close"
            onClick={onClose}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-semibold transition-colors"
          >
            <X size={14} />
            {t('tribunal.ledger.closeModal')}
          </button>
        </div>

        {/* Full-Width Reusable Issue Ledger Body */}
        <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
          <IssueLedgerPanel
            issues={issues}
            highlightedIssueId={highlightedIssueId}
            isModal={true}
            onSelectIssue={(issueId) => {
              onSelectIssue(issueId);
              onClose();
            }}
          />
        </div>
      </div>
    </div>
  );
};
