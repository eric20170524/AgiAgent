import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Cpu,
  Gavel,
  ListChecks,
  RefreshCw,
  Send,
  Users,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import {
  IssueStatus,
  SeatAssignment,
  SeatState,
  Severity,
  TribunalCaseView,
  TribunalProviderItem,
} from '../../../services/tribunalService';

interface RosterAndLedgerPanelProps {
  activeCase: TribunalCaseView;
  providers: TribunalProviderItem[];
  defaultModels: Record<string, string>;
  highlightedIssueId: string | null;
  actionLoading: string | null;
  onSelectIssue: (issueId: string) => void;
  onHotSwapModel: (seatId: string, providerName: string, model: string) => Promise<void>;
  onIntervene: (note: string, vetoProposalId?: string | null) => Promise<void>;
}

export const RosterAndLedgerPanel: React.FC<RosterAndLedgerPanelProps> = ({
  activeCase,
  providers,
  defaultModels,
  highlightedIssueId,
  actionLoading,
  onSelectIssue,
  onHotSwapModel,
  onIntervene,
}) => {
  const { t } = useI18n();
  const [issueFilter, setIssueFilter] = useState<'ALL' | IssueStatus>('ALL');
  const [interventionNote, setInterventionNote] = useState('');
  const [vetoProposalId, setVetoProposalId] = useState('');
  const [swapDrafts, setSwapDrafts] = useState<
    Record<string, { provider_name: string; model: string }>
  >({});

  const isPaused =
    Boolean(activeCase.snapshot?.paused) || activeCase.stage === 'PAUSED';
  const isFinal = activeCase.stage === 'FINAL_VERDICT';

  const proposalOptions = useMemo(() => {
    const seen = new Set<string>();
    const options: string[] = [];
    for (const p of activeCase.proposals) {
      const label = p.anon_id || p.proposal_id;
      if (label && !seen.has(label)) {
        seen.add(label);
        options.push(label);
      }
    }
    return options;
  }, [activeCase.proposals]);

  const filteredIssues = useMemo(() => {
    if (issueFilter === 'ALL') {
      return activeCase.issues;
    }
    return activeCase.issues.filter((i) => i.status === issueFilter);
  }, [activeCase.issues, issueFilter]);

  const issueCounts = useMemo(() => {
    const counts = { ALL: activeCase.issues.length, OPEN: 0, RESOLVED: 0, INVALIDATED: 0 };
    for (const i of activeCase.issues) {
      counts[i.status] += 1;
    }
    return counts;
  }, [activeCase.issues]);

  const getSeatStateBadgeClass = (state: SeatState) => {
    switch (state) {
      case 'THINKING':
        return 'bg-indigo-50 text-indigo-600 border-indigo-200';
      case 'VOTED':
        return 'bg-green-50 text-green-600 border-green-200';
      case 'FAILED':
        return 'bg-red-50 text-red-600 border-red-200';
      case 'DEFECTED':
        return 'bg-yellow-50 text-yellow-700 border-yellow-300';
      case 'IDLE':
      default:
        return 'bg-slate-100 text-slate-600 border-slate-200';
    }
  };

  const getSeverityClass = (severity: Severity) => {
    switch (severity) {
      case 'BLOCKER':
        return 'bg-red-600 text-white';
      case 'MAJOR':
        return 'bg-yellow-500 text-white';
      case 'MINOR':
      default:
        return 'bg-slate-200 text-slate-700';
    }
  };

  const getStatusClass = (status: IssueStatus) => {
    switch (status) {
      case 'RESOLVED':
        return 'bg-green-50 text-green-600 border-green-200';
      case 'INVALIDATED':
        return 'bg-slate-100 text-slate-500 border-slate-200';
      case 'OPEN':
      default:
        return 'bg-red-50 text-red-600 border-red-200';
    }
  };

  const getSwapDraft = (seat: SeatAssignment) => {
    return (
      swapDrafts[seat.seat_id] || {
        provider_name: seat.provider_name,
        model: seat.model,
      }
    );
  };

  const handleProviderDraftChange = (seat: SeatAssignment, providerName: string) => {
    const matched = providers.find((p) => p.provider_name === providerName);
    const nextModel =
      matched?.model || defaultModels[providerName] || seat.model;
    setSwapDrafts((prev) => ({
      ...prev,
      [seat.seat_id]: { provider_name: providerName, model: nextModel },
    }));
  };

  const handleModelDraftChange = (seat: SeatAssignment, model: string) => {
    const current = getSwapDraft(seat);
    setSwapDrafts((prev) => ({
      ...prev,
      [seat.seat_id]: { ...current, model },
    }));
  };

  const handleSubmitIntervention = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!interventionNote.trim()) {
      return;
    }
    await onIntervene(
      interventionNote.trim(),
      vetoProposalId ? vetoProposalId : null
    );
    setInterventionNote('');
    setVetoProposalId('');
  };

  return (
    <aside
      data-testid="tribunal-roster-ledger-panel"
      className="w-full lg:w-[400px] xl:w-[430px] flex-shrink-0 border-l border-slate-200 bg-white flex flex-col h-full overflow-hidden"
    >
      {/* Upper: Heterogeneous Seat Roster */}
      <div
        data-testid="tribunal-roster-section"
        className="border-b border-slate-200 p-4 space-y-2.5 max-h-[38%] overflow-y-auto"
      >
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
            <Users size={14} className="text-indigo-600" />
            {t('tribunal.roster.title')}
          </h3>
          <span className="text-[11px] font-mono text-slate-400">
            {activeCase.roster.length}
          </span>
        </div>

        {!isPaused && !isFinal && activeCase.roster.length > 0 && (
          <p className="text-[11px] text-slate-400">{t('tribunal.roster.pauseToSwap')}</p>
        )}

        {activeCase.roster.length === 0 ? (
          <p className="text-xs text-slate-400 py-2">{t('tribunal.roster.empty')}</p>
        ) : (
          <div className="space-y-2">
            {activeCase.roster.map((seat) => {
              const draft = getSwapDraft(seat);
              const isSwapping = actionLoading === `swap-${seat.seat_id}`;

              return (
                <div
                  key={seat.seat_id}
                  data-testid={`tribunal-roster-seat-${seat.seat_id}`}
                  className="bg-slate-50 border border-slate-200 rounded-xl p-2.5 space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="text-xs font-bold text-slate-800 truncate">
                        {seat.seat_id}
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600 text-[10px] font-semibold">
                        {t(`tribunal.roster.role.${seat.role}`)}
                      </span>
                    </div>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${getSeatStateBadgeClass(
                        seat.state
                      )}`}
                    >
                      {t(`tribunal.roster.state.${seat.state}`)}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600 font-mono">
                    <span className="inline-flex items-center gap-1 truncate max-w-[230px]" title={`${seat.provider_name}/${seat.model}`}>
                      <Cpu size={12} className="text-slate-400 flex-shrink-0" />
                      {seat.provider_name}/{seat.model}
                    </span>
                    <span className="text-slate-500">
                      {Math.round(seat.latency_ms)}ms · ${seat.cost_usd.toFixed(4)}
                    </span>
                  </div>

                  {seat.fallback_used && (
                    <span className="inline-flex items-center gap-1 text-[10px] text-yellow-700 bg-yellow-50 border border-yellow-200 rounded px-1.5 py-0.5">
                      <AlertTriangle size={10} />
                      {t('tribunal.roster.fallbackUsed')}
                    </span>
                  )}

                  {/* Model Hot-Swap Controls (active when paused) */}
                  {!isFinal && (
                    <div className="flex items-center gap-1.5 pt-1 border-t border-slate-200/70">
                      <select
                        data-testid={`tribunal-hotswap-select-${seat.seat_id}`}
                        value={draft.provider_name}
                        disabled={!isPaused || isSwapping}
                        onChange={(e) =>
                          handleProviderDraftChange(seat, e.target.value)
                        }
                        className="text-[11px] px-1.5 py-1 bg-white border border-slate-200 rounded text-slate-700 disabled:opacity-50 max-w-[110px]"
                      >
                        {!providers.some((p) => p.provider_name === draft.provider_name) && (
                          <option value={draft.provider_name}>
                            {draft.provider_name}
                          </option>
                        )}
                        {providers.map((p) => (
                          <option key={p.provider_name} value={p.provider_name}>
                            {p.provider_name} ({p.family})
                          </option>
                        ))}
                      </select>

                      <input
                        type="text"
                        list={`tribunal-hotswap-models-${seat.seat_id}`}
                        data-testid={`tribunal-hotswap-model-${seat.seat_id}`}
                        value={draft.model}
                        disabled={!isPaused || isSwapping}
                        onChange={(e) =>
                          handleModelDraftChange(seat, e.target.value)
                        }
                        placeholder={t('tribunal.roster.hotSwapLabel')}
                        className="flex-1 min-w-0 text-[11px] px-2 py-1 bg-white border border-slate-200 rounded text-slate-700 font-mono disabled:opacity-50"
                      />
                      <datalist id={`tribunal-hotswap-models-${seat.seat_id}`}>
                        {(
                          providers.find((p) => p.provider_name === draft.provider_name)
                            ?.available_models || []
                        ).map((m) => (
                          <option key={m} value={m} />
                        ))}
                      </datalist>

                      <button
                        type="button"
                        data-testid={`tribunal-hotswap-btn-${seat.seat_id}`}
                        disabled={!isPaused || isSwapping || !draft.model.trim()}
                        onClick={() =>
                          onHotSwapModel(
                            seat.seat_id,
                            draft.provider_name,
                            draft.model.trim()
                          )
                        }
                        className="px-2 py-1 rounded bg-indigo-600 hover:bg-indigo-700 text-white text-[11px] font-semibold transition-colors disabled:opacity-40 inline-flex items-center gap-1"
                      >
                        {isSwapping && <RefreshCw size={10} className="animate-spin" />}
                        {t('tribunal.roster.hotSwapApply')}
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Middle: Issue Ledger */}
      <div
        data-testid="tribunal-issue-ledger"
        className="flex-1 min-h-0 flex flex-col p-4 space-y-2.5 overflow-hidden"
      >
        <div className="flex items-center justify-between flex-shrink-0">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
            <ListChecks size={14} className="text-indigo-600" />
            {t('tribunal.ledger.title')}
          </h3>
          <span className="text-[11px] text-slate-400">
            {t('tribunal.ledger.clickToLocate')}
          </span>
        </div>

        {/* Status Filters */}
        <div className="flex flex-wrap gap-1 flex-shrink-0">
          {(['ALL', 'OPEN', 'RESOLVED', 'INVALIDATED'] as const).map((status) => (
            <button
              key={status}
              type="button"
              data-testid={`tribunal-issue-filter-${status}`}
              onClick={() => setIssueFilter(status)}
              className={`px-2 py-1 rounded-lg text-[10px] font-semibold border transition-colors ${
                issueFilter === status
                  ? 'bg-indigo-600 text-white border-indigo-600'
                  : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
              }`}
            >
              {t(`tribunal.issueStatus.${status}`)} ({issueCounts[status]})
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto space-y-2 pr-1">
          {filteredIssues.length === 0 ? (
            <p className="text-xs text-slate-400 py-4 text-center">
              {t('tribunal.ledger.empty')}
            </p>
          ) : (
            filteredIssues.map((issue) => {
              const selected = highlightedIssueId === issue.issue_id;
              return (
                <button
                  key={issue.issue_id}
                  type="button"
                  data-testid={`tribunal-ledger-issue-${issue.issue_id}`}
                  onClick={() => onSelectIssue(issue.issue_id)}
                  className={`w-full text-left rounded-xl border p-2.5 space-y-1 transition-all ${
                    selected
                      ? 'border-indigo-600 bg-indigo-50/70 ring-2 ring-indigo-500/30'
                      : 'border-slate-200 bg-slate-50 hover:bg-white hover:border-indigo-300'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="font-mono text-[11px] font-bold text-slate-800">
                        {issue.issue_id}
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[9px] font-bold ${getSeverityClass(
                          issue.severity
                        )}`}
                      >
                        {t(`tribunal.severity.${issue.severity}`)}
                      </span>
                      <span className="text-[10px] text-slate-500 truncate">
                        {issue.target_proposal}
                      </span>
                    </div>
                    <span
                      className={`px-1.5 py-0.5 rounded-full text-[9px] font-semibold border flex-shrink-0 ${getStatusClass(
                        issue.status
                      )}`}
                    >
                      {t(`tribunal.issueStatus.${issue.status}`)}
                    </span>
                  </div>
                  <p className="text-xs text-slate-700 line-clamp-2">{issue.claim}</p>
                  {issue.resolution_note && (
                    <p className="text-[10px] text-green-700 bg-green-50 border border-green-200 rounded px-1.5 py-0.5">
                      {t('tribunal.ledger.resolutionNote')}: {issue.resolution_note}
                    </p>
                  )}
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* Bottom: Supreme Judge Intervention */}
      <form
        data-testid="tribunal-judge-intervention-box"
        onSubmit={handleSubmitIntervention}
        className="border-t border-slate-200 bg-slate-50 p-4 space-y-2.5 flex-shrink-0"
      >
        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
          <Gavel size={14} className="text-indigo-600" />
          {t('tribunal.intervene.title')}
        </h3>

        <textarea
          data-testid="tribunal-intervene-note-input"
          value={interventionNote}
          onChange={(e) => setInterventionNote(e.target.value)}
          rows={2}
          disabled={isFinal || actionLoading === 'intervene'}
          placeholder={t('tribunal.intervene.notePlaceholder')}
          className="w-full text-xs px-3 py-2 bg-white border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 resize-none disabled:opacity-50"
        />

        <div className="flex items-center gap-2">
          <select
            data-testid="tribunal-intervene-veto-select"
            value={vetoProposalId}
            disabled={isFinal || actionLoading === 'intervene'}
            onChange={(e) => setVetoProposalId(e.target.value)}
            aria-label={t('tribunal.intervene.vetoLabel')}
            className="flex-1 min-w-0 text-xs px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:opacity-50"
          >
            <option value="">{t('tribunal.intervene.noVeto')}</option>
            {proposalOptions.map((opt) => (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ))}
          </select>

          <button
            type="submit"
            data-testid="tribunal-intervene-submit-btn"
            disabled={
              isFinal ||
              actionLoading === 'intervene' ||
              !interventionNote.trim()
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold transition-colors disabled:opacity-50 flex-shrink-0"
          >
            {actionLoading === 'intervene' ? (
              <RefreshCw size={13} className="animate-spin" />
            ) : (
              <Send size={13} />
            )}
            {actionLoading === 'intervene'
              ? t('tribunal.intervene.submitting')
              : t('tribunal.intervene.submitBtn')}
          </button>
        </div>
      </form>
    </aside>
  );
};
