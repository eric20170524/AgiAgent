import React, { useEffect, useMemo, useState } from 'react';
import {
  Award,
  Calendar,
  Coins,
  Gavel,
  History,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  X,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import { TribunalCaseSummary } from '../../../services/tribunalService';
import {
  HistoryOutcomeBucket,
  classifyHistoryOutcome,
  formatHitlDecision,
  formatLocalDateTime,
  formatShortStage,
  formatStopReason,
} from './tribunalFormatters';

interface HistoryDrawerProps {
  open: boolean;
  cases: TribunalCaseSummary[];
  selectedCaseId: string | null;
  deletingCaseId: string | null;
  onClose: () => void;
  onSelectCase: (caseId: string) => void;
  onDeleteCase: (caseId: string) => void;
}

export const HistoryDrawer: React.FC<HistoryDrawerProps> = ({
  open,
  cases,
  selectedCaseId,
  deletingCaseId,
  onClose,
  onSelectCase,
  onDeleteCase,
}) => {
  const { t, locale } = useI18n();
  const [searchQuery, setSearchQuery] = useState('');
  const [outcomeFilter, setOutcomeFilter] = useState<HistoryOutcomeBucket>('ALL');

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [open, onClose]);

  const bucketCounts = useMemo(() => {
    const counts: Record<HistoryOutcomeBucket, number> = {
      ALL: cases.length,
      APPROVED: 0,
      CONDITIONAL: 0,
      DEADLOCK: 0,
      REJECTED: 0,
      RUNNING: 0,
    };
    for (const c of cases) {
      const b = classifyHistoryOutcome(c.outcome, c.stage, c.running);
      counts[b] += 1;
    }
    return counts;
  }, [cases]);

  const filteredCases = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return cases.filter((c) => {
      const bucket = classifyHistoryOutcome(c.outcome, c.stage, c.running);
      if (outcomeFilter !== 'ALL' && bucket !== outcomeFilter) return false;
      if (q) {
        const hay = [
          c.case_id,
          c.topic,
          c.preset,
          c.verdict_summary || '',
          c.recommended_winner || '',
          c.stop_reason || '',
        ]
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [cases, outcomeFilter, searchQuery]);

  if (!open) {
    return null;
  }

  const getBadgeProps = (bucket: Exclude<HistoryOutcomeBucket, 'ALL'>) => {
    switch (bucket) {
      case 'APPROVED':
        return {
          label: t('tribunal.history.badgeApproved'),
          cls: 'bg-emerald-50 text-emerald-700 border-emerald-200',
        };
      case 'CONDITIONAL':
        return {
          label: t('tribunal.history.badgeConditional'),
          cls: 'bg-amber-50 text-amber-700 border-amber-300',
        };
      case 'DEADLOCK':
        return {
          label: t('tribunal.history.badgeDeadlock'),
          cls: 'bg-gradient-to-r from-purple-50 to-orange-50 text-purple-800 border-purple-300',
        };
      case 'REJECTED':
        return {
          label: t('tribunal.history.badgeRejected'),
          cls: 'bg-red-50 text-red-700 border-red-200',
        };
      case 'RUNNING':
      default:
        return {
          label: t('tribunal.history.badgeRunning'),
          cls: 'bg-indigo-50 text-indigo-700 border-indigo-200',
        };
    }
  };

  const getPresetLabel = (preset: string) => {
    const key = `tribunal.preset.${preset}`;
    const translated = t(key);
    return translated !== key ? translated.replace(/\s*\([^)]+\)$/, '') : preset;
  };

  const filterPills: Array<{ id: HistoryOutcomeBucket; labelKey: string }> = [
    { id: 'ALL', labelKey: 'tribunal.history.filterAll' },
    { id: 'APPROVED', labelKey: 'tribunal.history.filterApproved' },
    { id: 'CONDITIONAL', labelKey: 'tribunal.history.filterConditional' },
    { id: 'DEADLOCK', labelKey: 'tribunal.history.filterDeadlock' },
    { id: 'REJECTED', labelKey: 'tribunal.history.filterRejected' },
    { id: 'RUNNING', labelKey: 'tribunal.history.filterRunning' },
  ];

  return (
    <div
      data-testid="tribunal-history-drawer-backdrop"
      className="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-[2px] flex justify-end"
      onClick={onClose}
    >
      <div
        data-testid="tribunal-history-drawer"
        className="w-full max-w-2xl h-full bg-white shadow-2xl border-l border-slate-200 flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-5 py-4 bg-slate-900 text-white flex items-center justify-between gap-3 flex-shrink-0">
          <div className="flex items-center gap-2.5">
            <History size={18} className="text-indigo-400" />
            <h2 className="text-sm font-bold">{t('tribunal.history.title')}</h2>
            <span className="px-2 py-0.5 rounded-full bg-white/15 text-xs font-mono">
              {cases.length}
            </span>
          </div>
          <button
            type="button"
            data-testid="tribunal-history-drawer-close"
            onClick={onClose}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-medium transition-colors"
          >
            <X size={14} />
            {t('tribunal.close')}
          </button>
        </div>

        {/* Search & Outcome Filters */}
        <div className="px-5 py-3.5 border-b border-slate-200 bg-slate-50/80 space-y-2.5 flex-shrink-0">
          <div className="relative">
            <Search
              size={14}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none"
            />
            <input
              type="text"
              data-testid="tribunal-history-search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={t('tribunal.history.searchPlaceholder')}
              className="w-full pl-9 pr-8 py-2 text-xs bg-white border border-slate-200 rounded-xl text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
              >
                <X size={14} />
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {filterPills.map((pill) => {
              const active = outcomeFilter === pill.id;
              return (
                <button
                  key={pill.id}
                  type="button"
                  data-testid={`tribunal-history-filter-${pill.id}`}
                  onClick={() => setOutcomeFilter(pill.id)}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-colors ${
                    active
                      ? 'bg-indigo-600 text-white border-indigo-600'
                      : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-100'
                  }`}
                >
                  {t(pill.labelKey)} ({bucketCounts[pill.id]})
                </button>
              );
            })}
          </div>
        </div>

        {/* History Cards List */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-slate-50/60">
          {filteredCases.length === 0 ? (
            <div className="bg-white border border-slate-200 rounded-xl py-12 px-4 text-center text-xs text-slate-400">
              {t('tribunal.history.empty')}
            </div>
          ) : (
            filteredCases.map((c) => {
              const isSelected = c.case_id === selectedCaseId;
              const bucket = classifyHistoryOutcome(c.outcome, c.stage, c.running);
              const badge = getBadgeProps(bucket);
              const displayTime = formatLocalDateTime(c.updated_at || c.created_at);
              const summarySnippet =
                c.verdict_summary?.trim() ||
                (c.stop_reason ? formatStopReason(c.stop_reason, locale) : '') ||
                t('tribunal.history.noSummary');
              const isHitlPending =
                (c.hitl_required || bucket === 'DEADLOCK') && !c.hitl_decision;

              return (
                <div
                  key={c.case_id}
                  data-testid={`tribunal-history-card-${c.case_id}`}
                  role="button"
                  tabIndex={0}
                  onClick={() => {
                    onSelectCase(c.case_id);
                    onClose();
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectCase(c.case_id);
                      onClose();
                    }
                  }}
                  className={`w-full text-left rounded-2xl border p-4 space-y-2.5 cursor-pointer transition-all ${
                    isSelected
                      ? 'bg-indigo-50/50 border-indigo-400 ring-2 ring-indigo-500/20 shadow-sm'
                      : 'bg-white border-slate-200 hover:border-indigo-300 hover:shadow-sm'
                  }`}
                >
                  {/* Top Row: Date + Outcome Badge + HITL + Delete */}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${badge.cls}`}
                      >
                        {badge.label}
                      </span>
                      {bucket === 'RUNNING' && c.stage && (
                        <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 text-[10px] font-medium border border-slate-200">
                          {formatShortStage(c.stage, locale)}
                        </span>
                      )}
                      {isHitlPending && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-purple-100 text-purple-800 border border-purple-200 text-[10px] font-bold">
                          <Gavel size={10} />
                          {t('tribunal.history.hitlPending')}
                        </span>
                      )}
                      {c.hitl_decision?.decision && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-semibold">
                          <Gavel size={10} />
                          {t('tribunal.history.hitlDone')}:{' '}
                          {formatHitlDecision(c.hitl_decision.decision, locale)}
                        </span>
                      )}
                      {isSelected && (
                        <span className="px-2 py-0.5 rounded-full bg-indigo-600 text-white text-[10px] font-bold">
                          {t('tribunal.history.currentActive')}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-2 flex-shrink-0">
                      <span className="inline-flex items-center gap-1 text-[11px] font-mono text-slate-500">
                        <Calendar size={11} className="text-slate-400" />
                        {displayTime}
                      </span>
                      <button
                        type="button"
                        data-testid={`tribunal-history-delete-${c.case_id}`}
                        disabled={deletingCaseId === c.case_id}
                        title={t('tribunal.deleteCase')}
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteCase(c.case_id);
                        }}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50 transition-colors disabled:opacity-40"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>

                  {/* Topic Title (Multi-line readable) */}
                  <h3 className="text-[13px] font-bold text-slate-900 leading-snug line-clamp-3">
                    {c.topic}
                  </h3>

                  {/* Verdict Brief + Recommended Winner */}
                  <div className="bg-slate-50 border border-slate-200/80 rounded-xl px-3 py-2 space-y-1">
                    {c.recommended_winner && (
                      <div className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-700">
                        <Award size={12} className="text-emerald-600" />
                        {t('tribunal.history.winner')}: {c.recommended_winner}
                      </div>
                    )}
                    <p className="text-xs text-slate-600 leading-relaxed line-clamp-2">
                      {summarySnippet}
                    </p>
                  </div>

                  {/* Metrics Footer */}
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px] text-slate-500">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                        {getPresetLabel(c.preset)}
                      </span>
                      <span className="inline-flex items-center gap-1 font-mono">
                        <RefreshCw size={11} className="text-indigo-500" />
                        {c.current_round}/{c.max_rounds}
                      </span>
                      <span className="inline-flex items-center gap-1 font-mono">
                        <ShieldCheck size={11} className="text-emerald-600" />
                        {Math.round((c.approval_ratio || 0) * 100)}%
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 font-mono ${
                          c.open_blockers_count > 0 ? 'text-red-600 font-semibold' : 'text-emerald-600'
                        }`}
                      >
                        <ShieldAlert size={11} />
                        {c.open_blockers_count}
                      </span>
                      <span className="inline-flex items-center gap-1 font-mono">
                        <Coins size={11} className="text-amber-500" />$
                        {Number(c.total_cost_usd || 0).toFixed(4)}
                      </span>
                    </div>
                    <span className="font-mono text-[10px] text-slate-400">{c.case_id}</span>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};
