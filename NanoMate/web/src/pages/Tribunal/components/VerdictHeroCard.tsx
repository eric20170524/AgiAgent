import React, { useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Coins,
  Cpu,
  FileText,
  Gavel,
  ListChecks,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import { TribunalCaseView } from '../../../services/tribunalService';
import {
  formatDuration,
  formatStopReason,
  getOutcomeTheme,
} from './tribunalFormatters';

interface VerdictHeroCardProps {
  activeCase: TribunalCaseView;
  actionLoading?: string | null;
  onContinueRound?: () => void;
  onJumpToReport: () => void;
  onJumpToHitl: () => void;
  onJumpToLedger: () => void;
}

export const VerdictHeroCard: React.FC<VerdictHeroCardProps> = ({
  activeCase,
  actionLoading,
  onContinueRound,
  onJumpToReport,
  onJumpToHitl,
  onJumpToLedger,
}) => {
  const { t, locale } = useI18n();
  const [planExpanded, setPlanExpanded] = useState(false);

  const verdict = activeCase.verdict;
  if (!verdict && activeCase.stage !== 'FINAL_VERDICT') {
    return null;
  }

  const outcome = verdict?.outcome || 'DEADLOCK';
  const theme = getOutcomeTheme(outcome);
  const snapshot = activeCase.snapshot;
  const config = activeCase.config;

  const totalRounds = verdict?.total_rounds ?? snapshot?.current_round ?? 0;
  const maxRounds = config?.max_rounds ?? 3;
  const approvalRatio = snapshot?.approval_ratio ?? 0;
  const minApprovalRatio = config?.min_approval_ratio ?? 0.75;
  const openBlockers =
    snapshot?.open_blockers_count ??
    activeCase.issues.filter((i) => i.severity === 'BLOCKER' && i.status === 'OPEN').length;
  const totalCostUsd = verdict?.total_cost_usd ?? snapshot?.total_cost_usd ?? 0;
  const totalTokens = verdict?.total_tokens ?? snapshot?.total_tokens ?? 0;
  const elapsedSec = verdict?.elapsed_sec ?? snapshot?.elapsed_sec ?? 0;

  const needsHitlResolution =
    (outcome === 'DEADLOCK' || Boolean(verdict?.hitl_required) || Boolean(activeCase.hitl_required)) &&
    !activeCase.hitl_decision;

  const winningIdentity = useMemo(() => {
    const winId = verdict?.winning_proposal_id;
    if (!winId) return null;
    const rev = verdict?.identity_reveal?.[winId];
    if (rev) {
      const prov = rev.provider_name || rev.provider || '';
      const mod = rev.model || '';
      return prov || mod ? `${prov}/${mod}` : rev.seat_id || null;
    }
    const mappedSeatId = activeCase.anonymization_map?.[winId];
    if (mappedSeatId) {
      const seat = activeCase.roster.find((s) => s.seat_id === mappedSeatId);
      if (seat) return `${seat.provider_name}/${seat.model}`;
    }
    return null;
  }, [activeCase.anonymization_map, activeCase.roster, verdict]);

  const summaryText = verdict?.winning_proposal_summary?.trim() || '';
  const planText = verdict?.recommended_plan?.trim() || '';
  const hasSeparatePlan = Boolean(planText) && planText !== summaryText;
  const isLongPlan = planText.length > 360 || planText.split('\n').length > 5;
  const displayedPlan =
    !hasSeparatePlan
      ? ''
      : planExpanded || !isLongPlan
      ? planText
      : `${planText.slice(0, 360).trim()}…`;

  const renderOutcomeIcon = () => {
    switch (theme.key) {
      case 'approved':
        return <CheckCircle2 size={20} className="text-emerald-600 flex-shrink-0" />;
      case 'conditional':
        return <AlertTriangle size={20} className="text-amber-600 flex-shrink-0" />;
      case 'rejected':
        return <XCircle size={20} className="text-red-600 flex-shrink-0" />;
      case 'deadlock':
      default:
        return <Gavel size={20} className="text-purple-700 flex-shrink-0" />;
    }
  };

  return (
    <section
      data-testid="tribunal-verdict-hero-card"
      className={`rounded-2xl border-2 shadow-sm overflow-hidden ${theme.borderColor} ${theme.bannerBg}`}
    >
      <div className={`h-1.5 w-full ${theme.accentBar}`} />

      <div className="p-4 sm:p-5 space-y-4">
        {/* Top Row: Outcome & Quick Navigation */}
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-2 min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              {renderOutcomeIcon()}
              <h2 className={`text-base font-extrabold tracking-tight ${theme.titleColor}`}>
                {t('tribunal.verdict.heroTitle')}
              </h2>
              <span
                data-testid="tribunal-verdict-hero-outcome"
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold ${theme.badgeClass}`}
              >
                {locale === 'zh' ? theme.zhLabel : theme.enLabel}
              </span>
              {verdict?.stop_reason && (
                <span
                  title={verdict.stop_reason}
                  className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-white/90 text-slate-600 border border-slate-200"
                >
                  {t('tribunal.verdict.stopReason')}:{' '}
                  {formatStopReason(verdict.stop_reason, locale)}
                </span>
              )}
            </div>

            {verdict?.winning_proposal_id && (
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-emerald-600/10 border border-emerald-300 text-emerald-900 text-xs font-bold">
                  <Award size={14} className="text-emerald-600" />
                  {t('tribunal.verdict.winningProposal')}: {verdict.winning_proposal_id}
                </span>
                {winningIdentity && (
                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white/90 border border-slate-200 text-[11px] font-mono text-slate-600">
                    <Cpu size={12} className="text-indigo-500" />
                    {winningIdentity}
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Quick Jump Buttons */}
          <div className="flex flex-wrap items-center gap-2 flex-shrink-0">
            {onContinueRound && !activeCase.running && (
              <button
                type="button"
                data-testid="tribunal-hero-continue-round-btn"
                onClick={onContinueRound}
                disabled={actionLoading === 'continue'}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm transition-colors disabled:opacity-50"
              >
                <RefreshCw
                  size={14}
                  className={actionLoading === 'continue' ? 'animate-spin' : ''}
                />
                {actionLoading === 'continue'
                  ? t('tribunal.header.continuingRound')
                  : t('tribunal.header.continueRound')}
              </button>
            )}
            {needsHitlResolution && (
              <button
                type="button"
                data-testid="tribunal-hero-jump-hitl"
                onClick={onJumpToHitl}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold bg-gradient-to-r from-purple-600 to-orange-500 hover:from-purple-700 hover:to-orange-600 text-white shadow-sm transition-all"
              >
                <Gavel size={14} />
                {t('tribunal.verdict.jumpToHitl')}
              </button>
            )}
            <button
              type="button"
              data-testid="tribunal-hero-jump-report"
              onClick={onJumpToReport}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-white hover:bg-slate-50 text-indigo-700 border border-indigo-200 shadow-sm transition-colors"
            >
              <FileText size={14} />
              {t('tribunal.verdict.jumpToReport')}
            </button>
            <button
              type="button"
              data-testid="tribunal-hero-jump-ledger"
              onClick={onJumpToLedger}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 shadow-sm transition-colors"
            >
              <ListChecks size={14} className="text-indigo-600" />
              {t('tribunal.verdict.jumpToLedger')} ({activeCase.issues.length})
            </button>
          </div>
        </div>

        {/* Key Statistics Row */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
          <div className="bg-white/90 border border-slate-200/80 rounded-xl px-3.5 py-2.5 flex items-center justify-between">
            <div>
              <span className="text-[11px] font-medium text-slate-500 block">
                {t('tribunal.verdict.totalRounds')}
              </span>
              <span className="text-sm font-bold text-slate-800">
                {totalRounds} / {maxRounds}
              </span>
            </div>
            <RefreshCw size={16} className="text-indigo-500" />
          </div>

          <div className="bg-white/90 border border-slate-200/80 rounded-xl px-3.5 py-2.5 flex items-center justify-between">
            <div>
              <span className="text-[11px] font-medium text-slate-500 block">
                {t('tribunal.header.approval')}
              </span>
              <div className="flex items-baseline gap-1.5">
                <span
                  className={`text-sm font-bold ${
                    approvalRatio >= minApprovalRatio ? 'text-emerald-600' : 'text-slate-800'
                  }`}
                >
                  {Math.round(approvalRatio * 100)}%
                </span>
                <span className="text-[10px] text-slate-400">
                  ({t('tribunal.header.target')} {Math.round(minApprovalRatio * 100)}%)
                </span>
              </div>
            </div>
            <ShieldCheck
              size={16}
              className={approvalRatio >= minApprovalRatio ? 'text-emerald-600' : 'text-slate-400'}
            />
          </div>

          <div
            className={`border rounded-xl px-3.5 py-2.5 flex items-center justify-between ${
              openBlockers > 0
                ? 'bg-red-50/90 border-red-200'
                : 'bg-emerald-50/70 border-emerald-200'
            }`}
          >
            <div>
              <span className="text-[11px] font-medium text-slate-600 block">
                {t('tribunal.header.blockers')}
              </span>
              <span
                className={`text-sm font-bold ${
                  openBlockers > 0 ? 'text-red-600' : 'text-emerald-600'
                }`}
              >
                {openBlockers}
              </span>
            </div>
            <ShieldAlert
              size={16}
              className={openBlockers > 0 ? 'text-red-600' : 'text-emerald-600'}
            />
          </div>

          <div className="bg-white/90 border border-slate-200/80 rounded-xl px-3.5 py-2.5 flex items-center justify-between">
            <div className="min-w-0">
              <span className="text-[11px] font-medium text-slate-500 block">
                {t('tribunal.verdict.totalCost')}
              </span>
              <span className="text-sm font-bold text-slate-800 font-mono">
                ${totalCostUsd.toFixed(4)}
              </span>
              <span className="text-[10px] text-slate-400 font-mono block truncate">
                {totalTokens.toLocaleString()} tok · {formatDuration(elapsedSec, locale)}
              </span>
            </div>
            <Coins size={16} className="text-amber-500 flex-shrink-0" />
          </div>
        </div>

        {/* Core Verdict Summary & Roadmap Highlights */}
        {(summaryText || displayedPlan) && (
          <div className="bg-white/95 border border-slate-200/90 rounded-xl p-4 space-y-3">
            {summaryText && (
              <div className="space-y-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 block">
                  {t('tribunal.verdict.coreSummary')}
                </span>
                <div className="prose prose-sm prose-slate max-w-none text-[13px] leading-relaxed text-slate-800">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{summaryText}</ReactMarkdown>
                </div>
              </div>
            )}

            {displayedPlan && (
              <div className="border-t border-slate-100 pt-3 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-indigo-600">
                    {t('tribunal.verdict.planHighlights')}
                  </span>
                  {isLongPlan && (
                    <button
                      type="button"
                      data-testid="tribunal-hero-plan-toggle"
                      onClick={() => setPlanExpanded((prev) => !prev)}
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-600 hover:text-indigo-800 transition-colors"
                    >
                      {planExpanded ? (
                        <>
                          <ChevronUp size={13} />
                          {t('tribunal.verdict.collapsePlan')}
                        </>
                      ) : (
                        <>
                          <ChevronDown size={13} />
                          {t('tribunal.verdict.expandPlan')}
                        </>
                      )}
                    </button>
                  )}
                </div>
                <div className="prose prose-sm prose-slate max-w-none text-xs leading-relaxed text-slate-700">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{displayedPlan}</ReactMarkdown>
                </div>
              </div>
            )}
          </div>
        )}

        {/* HITL Attention Strip */}
        {needsHitlResolution && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-purple-100/70 border border-purple-200 px-3.5 py-2 text-xs text-purple-950">
            <div className="flex items-center gap-2 min-w-0">
              <Gavel size={14} className="text-purple-700 flex-shrink-0" />
              <span className="font-medium truncate">
                {verdict?.hitl_reason || t('tribunal.verdict.hitlRequiredHint')}
              </span>
            </div>
            <button
              type="button"
              onClick={onJumpToHitl}
              className="text-xs font-bold text-purple-700 hover:text-purple-900 underline underline-offset-2 flex-shrink-0"
            >
              {t('tribunal.verdict.jumpToHitl')} →
            </button>
          </div>
        )}
      </div>
    </section>
  );
};
