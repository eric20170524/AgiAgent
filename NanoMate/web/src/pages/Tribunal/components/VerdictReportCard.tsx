import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  ChevronDown,
  ChevronRight,
  MessageSquareWarning,
  Shield,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import { VerdictReport } from '../../../services/tribunalService';
import {
  buildPreviewText,
  formatDuration,
  formatStopReason,
  getOutcomeTheme,
} from './tribunalFormatters';

interface VerdictReportCardProps {
  verdict: VerdictReport;
  expanded: boolean;
  onToggleExpand: () => void;
}

export const VerdictReportCard: React.FC<VerdictReportCardProps> = ({
  verdict,
  expanded,
  onToggleExpand,
}) => {
  const { t, locale } = useI18n();
  const theme = getOutcomeTheme(verdict.outcome);
  const preview = buildPreviewText(
    verdict.winning_proposal_summary || verdict.recommended_plan,
    180
  );

  return (
    <section
      id="tribunal-final-verdict-section"
      data-testid="tribunal-verdict-report-card"
      className={`bg-white border-2 rounded-xl shadow-sm overflow-hidden ${theme.borderColor}`}
    >
      {/* Clickable Collapsible Header */}
      <button
        type="button"
        data-testid="tribunal-verdict-report-toggle"
        onClick={onToggleExpand}
        className="w-full px-5 py-3.5 text-left bg-slate-50/70 hover:bg-slate-100/80 transition-colors space-y-1.5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-slate-400 flex-shrink-0">
              {expanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
            </span>
            <h4 className="text-sm font-bold text-slate-800 flex items-center gap-2">
              <Shield size={16} className="text-indigo-600" />
              {t('tribunal.verdict.title')}
            </h4>
            {verdict.winning_proposal_id && (
              <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-semibold">
                {verdict.winning_proposal_id}
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-mono text-slate-500">
              ${verdict.total_cost_usd.toFixed(4)} · {formatDuration(verdict.elapsed_sec, locale)}
            </span>
            <span className={`px-3 py-0.5 rounded-full text-xs font-bold ${theme.badgeClass}`}>
              {locale === 'zh' ? theme.zhLabel : theme.enLabel}
            </span>
          </div>
        </div>

        {!expanded && preview && (
          <p className="pl-6 text-xs text-slate-600 line-clamp-2 leading-relaxed">{preview}</p>
        )}
      </button>

      {expanded && (
        <div className="p-5 border-t border-slate-100 space-y-4">
          <div className="text-xs text-slate-600 flex flex-wrap items-center gap-3">
            <span>
              <strong>{t('tribunal.verdict.stopReason')}:</strong>{' '}
              <span title={verdict.stop_reason} className="font-medium text-slate-800">
                {formatStopReason(verdict.stop_reason, locale)}
              </span>
            </span>
            {verdict.winning_proposal_id && (
              <span>
                <strong>{t('tribunal.verdict.winningProposal')}:</strong>{' '}
                <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 font-semibold border border-emerald-200">
                  {verdict.winning_proposal_id}
                </span>
              </span>
            )}
          </div>

          {verdict.winning_proposal_summary && (
            <div className="bg-indigo-50/40 border border-indigo-100 rounded-lg p-3.5 space-y-1">
              <span className="text-[10px] font-bold uppercase text-indigo-600 block">
                {t('tribunal.verdict.coreSummary')}
              </span>
              <div className="prose prose-sm prose-slate max-w-none text-xs leading-relaxed text-slate-800">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {verdict.winning_proposal_summary}
                </ReactMarkdown>
              </div>
            </div>
          )}

          {verdict.recommended_plan && (
            <div className="bg-slate-50 border border-slate-200 rounded-lg p-3.5 space-y-1.5">
              <span className="text-[10px] font-bold uppercase text-slate-500 block">
                {t('tribunal.verdict.recommendedPlan')}
              </span>
              <div className="prose prose-sm prose-slate max-w-none text-xs leading-relaxed text-slate-800">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {verdict.recommended_plan}
                </ReactMarkdown>
              </div>
            </div>
          )}

          {verdict.steelman_notes && (
            <div
              data-testid="tribunal-steelman-notes"
              className="bg-indigo-50/60 border border-indigo-200 rounded-lg p-3 space-y-1"
            >
              <span className="text-[10px] font-bold uppercase text-indigo-600 flex items-center gap-1">
                <Sparkles size={12} />
                {t('tribunal.verdict.steelmanNotes')}
              </span>
              <div className="prose prose-sm prose-slate max-w-none text-xs text-slate-700 leading-relaxed">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {verdict.steelman_notes}
                </ReactMarkdown>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {verdict.dissenting_opinions.length > 0 && (
              <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1">
                <span className="text-[10px] font-bold uppercase text-slate-500 flex items-center gap-1">
                  <MessageSquareWarning size={12} />
                  {t('tribunal.verdict.dissentingOpinions')}
                </span>
                <ul className="list-disc list-inside text-xs text-slate-700 space-y-1 leading-relaxed">
                  {verdict.dissenting_opinions.map((d, i) => (
                    <li key={i}>{d}</li>
                  ))}
                </ul>
              </div>
            )}

            {verdict.residual_risks.length > 0 && (
              <div className="bg-amber-50/70 border border-amber-200 rounded-lg p-3 space-y-1">
                <span className="text-[10px] font-bold uppercase text-amber-800 flex items-center gap-1">
                  <ShieldAlert size={12} />
                  {t('tribunal.verdict.residualRisks')}
                </span>
                <ul className="list-disc list-inside text-xs text-slate-700 space-y-1 leading-relaxed">
                  {verdict.residual_risks.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {Object.keys(verdict.identity_reveal || {}).length > 0 && (
            <div className="space-y-1.5">
              <span className="text-[10px] font-bold uppercase text-slate-500 block">
                {t('tribunal.verdict.identityRevealTitle')}
              </span>
              <div className="flex flex-wrap gap-2">
                {Object.entries(verdict.identity_reveal).map(([anonId, info]) => (
                  <div
                    key={anonId}
                    className="px-2.5 py-1 rounded-lg bg-emerald-50 border border-emerald-200 text-[11px] text-emerald-800 font-mono"
                  >
                    <strong>{anonId}</strong> → {info.seat_id || ''} (
                    {info.provider_name || info.provider || ''}/{info.model || ''})
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Cost Breakdown */}
          <div data-testid="tribunal-cost-breakdown" className="space-y-2 border-t border-slate-100 pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-bold text-slate-700">
                {t('tribunal.verdict.costBreakdownTitle')}
              </span>
              <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-slate-600">
                <span>
                  {t('tribunal.verdict.totalRounds')}: {verdict.total_rounds}
                </span>
                <span>
                  {t('tribunal.verdict.totalTokens')}: {verdict.total_tokens.toLocaleString()}
                </span>
                <span>
                  {t('tribunal.verdict.totalCost')}: ${verdict.total_cost_usd.toFixed(4)}
                </span>
                <span>
                  {t('tribunal.verdict.elapsedSec')}: {formatDuration(verdict.elapsed_sec, locale)}
                </span>
              </div>
            </div>

            {verdict.cost_breakdown.length > 0 && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                {verdict.cost_breakdown.map((item, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between px-3 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-[11px] font-mono text-slate-700"
                  >
                    <span className="truncate pr-2">
                      {item.seat_id || item.role || `#${idx + 1}`} ·{' '}
                      {item.provider_name || item.provider || ''}/{item.model || ''}
                    </span>
                    <span>${Number(item.cost_usd || 0).toFixed(4)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
};
