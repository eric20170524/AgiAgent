import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Cpu,
  Gavel,
  ListChecks,
  Maximize2,
  RefreshCw,
  Send,
  Users,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import {
  SeatAssignment,
  SeatState,
  TribunalCaseView,
  TribunalProviderItem,
} from '../../../services/tribunalService';

interface RosterAndLedgerPanelProps {
  activeCase: TribunalCaseView;
  providers: TribunalProviderItem[];
  defaultModels: Record<string, string>;
  actionLoading: string | null;
  onOpenWideLedger?: () => void;
  onOpenLedgerModal?: () => void;
  onHotSwapModel: (seatId: string, providerName: string, model: string) => Promise<void>;
  onIntervene: (note: string, vetoProposalId?: string | null) => Promise<void>;
}

export const RosterAndLedgerPanel: React.FC<RosterAndLedgerPanelProps> = ({
  activeCase,
  providers,
  defaultModels,
  actionLoading,
  onOpenWideLedger,
  onOpenLedgerModal,
  onHotSwapModel,
  onIntervene,
}) => {
  const { t } = useI18n();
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

  const issueStats = useMemo(() => {
    const stats = { total: activeCase.issues.length, open: 0, resolved: 0, blockersOpen: 0 };
    for (const i of activeCase.issues) {
      if (i.status === 'OPEN') {
        stats.open += 1;
        if (i.severity === 'BLOCKER') stats.blockersOpen += 1;
      } else if (i.status === 'RESOLVED') {
        stats.resolved += 1;
      }
    }
    return stats;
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
      className="w-full xl:w-[340px] flex-shrink-0 border border-slate-200 rounded-2xl bg-white flex flex-col overflow-hidden shadow-sm self-start"
    >
      {/* Upper: Heterogeneous Seat Roster (generous height, no longer cramped!) */}
      <div
        data-testid="tribunal-roster-section"
        className="p-4 space-y-2.5 max-h-[520px] overflow-y-auto"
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
                    <div className="flex items-center gap-1.5 min-w-0 flex-wrap">
                      <span className="text-xs font-bold text-slate-800 truncate">
                        {seat.seat_id}
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600 text-[10px] font-semibold">
                        {t(`tribunal.roster.role.${seat.role}`)}
                      </span>
                      {seat.assigned_tier && (
                        <span
                          data-testid={`tribunal-roster-tier-${seat.seat_id}`}
                          className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200 text-[10px] font-mono font-semibold"
                        >
                          {seat.assigned_tier}
                        </span>
                      )}
                    </div>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${getSeatStateBadgeClass(
                        seat.state
                      )}`}
                    >
                      {t(`tribunal.roster.state.${seat.state}`)}
                    </span>
                  </div>

                  {seat.persona && (
                    <p
                      data-testid={`tribunal-roster-persona-${seat.seat_id}`}
                      className="text-[11px] text-slate-600 leading-snug"
                    >
                      {seat.persona}
                    </p>
                  )}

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

      {/* Compact Issue Ledger Quick-Summary Card (full spacious ledger lives in main pane + modal) */}
      <div
        data-testid="tribunal-ledger-quick-summary"
        className="border-t border-slate-200 bg-slate-50/70 p-4 space-y-2.5 flex-shrink-0"
      >
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
            <ListChecks size={14} className="text-indigo-600" />
            {t('tribunal.ledger.title')}
          </h3>
          <span className="text-xs font-mono font-bold text-slate-700">{issueStats.total}</span>
        </div>

        <div className="grid grid-cols-3 gap-1.5 text-center">
          <div className="rounded-lg bg-white border border-slate-200 py-1.5 px-1">
            <span className="text-[10px] text-slate-500 block">{t('tribunal.issueStatus.OPEN').split(' ')[0]}</span>
            <span className={`text-xs font-bold ${issueStats.open > 0 ? 'text-red-600' : 'text-slate-700'}`}>
              {issueStats.open}
            </span>
          </div>
          <div className="rounded-lg bg-white border border-slate-200 py-1.5 px-1">
            <span className="text-[10px] text-slate-500 block">{t('tribunal.severity.BLOCKER').split(' ')[0]}</span>
            <span className={`text-xs font-bold ${issueStats.blockersOpen > 0 ? 'text-red-600' : 'text-emerald-600'}`}>
              {issueStats.blockersOpen}
            </span>
          </div>
          <div className="rounded-lg bg-white border border-slate-200 py-1.5 px-1">
            <span className="text-[10px] text-slate-500 block">{t('tribunal.issueStatus.RESOLVED').split(' ')[0]}</span>
            <span className="text-xs font-bold text-emerald-600">{issueStats.resolved}</span>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {onOpenWideLedger && (
            <button
              type="button"
              onClick={onOpenWideLedger}
              className="flex-1 inline-flex items-center justify-center gap-1 px-2.5 py-1.5 rounded-lg bg-white hover:bg-indigo-50 text-indigo-700 border border-indigo-200 text-[11px] font-semibold transition-colors"
            >
              <ListChecks size={12} />
              {t('tribunal.ledger.openWideLedger')}
            </button>
          )}
          {onOpenLedgerModal && (
            <button
              type="button"
              onClick={onOpenLedgerModal}
              className="inline-flex items-center justify-center gap-1 px-2.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-[11px] font-semibold transition-colors"
            >
              <Maximize2 size={12} />
              {t('tribunal.ledger.openModal').split(' / ')[0]}
            </button>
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
