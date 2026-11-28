import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  BookOpen,
  ChevronDown,
  ChevronRight,
  ChevronsDownUp,
  ChevronsUpDown,
  Cpu,
  FileSearch,
  Gavel,
  History,
  Layers,
  Scale,
  Sparkles,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import {
  CriticSubmission,
  ProposalSubmission,
  TribunalCaseView,
  VerdictIdentityEntry,
} from '../../../services/tribunalService';
import { CritiqueReplyCard, ProposalReplyCard } from './DocketReplyCard';
import { VerdictReportCard } from './VerdictReportCard';
import {
  buildPreviewText,
  formatEventType,
  formatShortOutcome,
} from './tribunalFormatters';

interface LiveDocketStreamProps {
  activeCase: TribunalCaseView;
  highlightedIssueId: string | null;
  jumpToVerdictTick?: number;
}

export const LiveDocketStream: React.FC<LiveDocketStreamProps> = ({
  activeCase,
  highlightedIssueId,
  jumpToVerdictTick = 0,
}) => {
  const { t, locale } = useI18n();
  const containerRef = useRef<HTMLDivElement>(null);
  const [expandedCards, setExpandedCards] = useState<Record<string, boolean>>({});
  const [expandedThink, setExpandedThink] = useState<Record<string, boolean>>({});
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});

  const isRevealed =
    activeCase.identity_revealed || activeCase.stage === 'FINAL_VERDICT';

  const keyEvents = useMemo(
    () =>
      activeCase.events.filter(
        (evt) =>
          evt.stage === 'STEELMAN' ||
          evt.stage === 'GATE_EVAL' ||
          evt.stage === 'PAUSED' ||
          evt.stage === 'ESCALATED' ||
          [
            'RESUMED',
            'FORCE_VERDICT',
            'SEAT_HOT_SWAP',
            'SEAT_FALLBACK',
            'SEAT_FAILED',
          ].includes(evt.event_type)
      ),
    [activeCase.events]
  );

  const roundGroups = useMemo(() => {
    const roundSet = new Set<number>();
    activeCase.proposals.forEach((p) => roundSet.add(p.round_num));
    activeCase.critiques.forEach((c) => roundSet.add(c.round_num));
    const sortedRounds = Array.from(roundSet).sort((a, b) => a - b);

    return sortedRounds.map((roundNum) => ({
      roundNum,
      proposals: activeCase.proposals
        .map((proposal, idx) => ({
          proposal,
          idx,
          key: `prop-${proposal.proposal_id || idx}-${proposal.round_num}`,
        }))
        .filter((item) => item.proposal.round_num === roundNum),
      critiques: activeCase.critiques
        .map((critique, idx) => ({
          critique,
          idx,
          key: `crit-${critique.seat_id}-${critique.round_num}-${idx}`,
        }))
        .filter((item) => item.critique.round_num === roundNum),
    }));
  }, [activeCase.proposals, activeCase.critiques]);

  const allCardKeys = useMemo(() => {
    const keys: string[] = [];
    if (activeCase.brief) keys.push('brief');
    for (const g of roundGroups) {
      g.proposals.forEach((p) => keys.push(p.key));
      g.critiques.forEach((c) => keys.push(c.key));
    }
    if (keyEvents.length > 0) keys.push('events');
    if (activeCase.verdict) keys.push('verdict');
    return keys;
  }, [activeCase.brief, activeCase.verdict, keyEvents.length, roundGroups]);

  // Smart default expansion state when case changes or transitions to FINAL_VERDICT
  useEffect(() => {
    const hasVerdict = Boolean(activeCase.verdict);
    const latestRound =
      roundGroups.length > 0 ? roundGroups[roundGroups.length - 1].roundNum : 0;

    const defaults: Record<string, boolean> = {};
    if (activeCase.brief) {
      defaults.brief = !hasVerdict && latestRound === 0;
    }
    for (const g of roundGroups) {
      const expandRound = !hasVerdict && g.roundNum === latestRound;
      g.proposals.forEach((p) => {
        defaults[p.key] = expandRound;
      });
      g.critiques.forEach((c) => {
        defaults[c.key] = expandRound;
      });
    }
    if (keyEvents.length > 0) {
      defaults.events = false;
    }
    if (activeCase.verdict) {
      defaults.verdict = true;
    }
    setExpandedCards(defaults);
  }, [activeCase.case_id, Boolean(activeCase.verdict)]);

  // Auto-expand the card containing highlightedIssueId before scrolling to it
  useEffect(() => {
    if (!highlightedIssueId) return;
    const keysToExpand: string[] = [];
    for (const g of roundGroups) {
      for (const item of g.critiques) {
        if (item.critique.issues?.some((i) => i.issue_id === highlightedIssueId)) {
          keysToExpand.push(item.key);
        }
      }
      for (const item of g.proposals) {
        if (
          item.proposal.patch_notes?.some(
            (pn) => typeof pn === 'object' && pn?.issue_id === highlightedIssueId
          )
        ) {
          keysToExpand.push(item.key);
        }
      }
    }
    if (keysToExpand.length > 0) {
      setExpandedCards((prev) => {
        const next = { ...prev };
        keysToExpand.forEach((k) => {
          next[k] = true;
        });
        return next;
      });
    }

    const timer = window.setTimeout(() => {
      if (!containerRef.current) return;
      const candidates = containerRef.current.querySelectorAll<HTMLElement>('[data-issue-id]');
      for (const el of Array.from(candidates)) {
        if (el.getAttribute('data-issue-id') === highlightedIssueId) {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
          break;
        }
      }
    }, 80);
    return () => window.clearTimeout(timer);
  }, [highlightedIssueId, roundGroups]);

  // Jump to Stage 4 Verdict Report when triggered from VerdictHeroCard
  useEffect(() => {
    if (!jumpToVerdictTick || !activeCase.verdict) return;
    setExpandedCards((prev) => ({ ...prev, verdict: true }));
    const timer = window.setTimeout(() => {
      document
        .getElementById('tribunal-final-verdict-section')
        ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 60);
    return () => window.clearTimeout(timer);
  }, [jumpToVerdictTick, activeCase.verdict]);

  const toggleCard = (key: string) => {
    setExpandedCards((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleExpandAll = () => {
    const next: Record<string, boolean> = {};
    allCardKeys.forEach((k) => {
      next[k] = true;
    });
    setExpandedCards(next);
  };

  const handleCollapseAll = () => {
    const next: Record<string, boolean> = {};
    allCardKeys.forEach((k) => {
      next[k] = false;
    });
    setExpandedCards(next);
  };

  const toggleThink = (key: string) => {
    setExpandedThink((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const toggleTools = (key: string) => {
    setExpandedTools((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const resolveProposalIdentity = (
    proposal: ProposalSubmission
  ): VerdictIdentityEntry | null => {
    if (!isRevealed) return null;
    const anonKey = proposal.anon_id || '';
    const verdictReveal = activeCase.verdict?.identity_reveal;
    if (verdictReveal) {
      if (anonKey && verdictReveal[anonKey]) return verdictReveal[anonKey];
      if (proposal.seat_id && verdictReveal[proposal.seat_id]) {
        return verdictReveal[proposal.seat_id];
      }
    }
    const mappedSeatId =
      (anonKey && activeCase.anonymization_map?.[anonKey]) || proposal.seat_id;
    const seat = activeCase.roster.find((s) => s.seat_id === mappedSeatId);
    if (!seat) return null;
    return {
      seat_id: seat.seat_id,
      role: seat.role,
      provider_name: seat.provider_name,
      model: seat.model,
      family: seat.family,
    };
  };

  const resolveSeatIdentity = (seatId: string) =>
    activeCase.roster.find((s) => s.seat_id === seatId) || null;

  const chairSeat = activeCase.roster.find((s) => s.role === 'CHAIR') || null;
  const hasContent =
    Boolean(activeCase.brief) ||
    activeCase.proposals.length > 0 ||
    activeCase.critiques.length > 0 ||
    activeCase.events.length > 0 ||
    Boolean(activeCase.verdict);

  const briefExpanded = Boolean(expandedCards.brief);
  const eventsExpanded = Boolean(expandedCards.events);
  const verdictExpanded = expandedCards.verdict ?? true;

  return (
    <div
      ref={containerRef}
      data-testid="tribunal-docket-stream"
      className="space-y-4"
    >
      {/* Docket Header Bar with Expand All / Collapse All */}
      <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-2.5 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-bold text-slate-800 flex items-center gap-2">
            <BookOpen size={15} className="text-indigo-600" />
            {t('tribunal.docket.title')}
          </h3>
          <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 text-[11px] font-mono">
            {activeCase.proposals.length} {t('tribunal.docket.proposalBadge')} ·{' '}
            {activeCase.critiques.length} {t('tribunal.roster.role.CRITIC').split(' ')[0]} ·{' '}
            {activeCase.events.length} evt
          </span>
        </div>

        {allCardKeys.length > 0 && (
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              data-testid="tribunal-docket-expand-all"
              onClick={handleExpandAll}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-50 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 border border-slate-200 hover:border-indigo-200 transition-colors"
            >
              <ChevronsUpDown size={13} />
              {t('tribunal.docket.expandAll')}
            </button>
            <button
              type="button"
              data-testid="tribunal-docket-collapse-all"
              onClick={handleCollapseAll}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-50 hover:bg-slate-100 text-slate-700 border border-slate-200 transition-colors"
            >
              <ChevronsDownUp size={13} />
              {t('tribunal.docket.collapseAll')}
            </button>
          </div>
        )}
      </div>

      {!hasContent && (
        <div
          data-testid="tribunal-docket-empty"
          className="bg-white border border-slate-200 rounded-xl p-8 text-center text-xs text-slate-500"
        >
          {t('tribunal.docket.empty')}
        </div>
      )}

      {/* Stage 0: FramedBrief & Recalled Precedents */}
      {activeCase.brief && (
        <section
          data-testid="tribunal-framed-brief-card"
          className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden"
        >
          <button
            type="button"
            data-testid="tribunal-brief-toggle"
            onClick={() => toggleCard('brief')}
            className="w-full px-4 py-3 bg-slate-50/70 hover:bg-slate-100/80 text-left transition-colors space-y-1"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-slate-400">
                  {briefExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                </span>
                <Scale size={15} className="text-indigo-600" />
                <span className="text-xs font-bold text-slate-800">
                  {t('tribunal.docket.framedBrief')}
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200">
                  {t('tribunal.roster.role.CHAIR').split(' ')[0]}
                </span>
              </div>
              {chairSeat && (
                <span className="inline-flex items-center gap-1 text-[11px] font-mono text-slate-500">
                  <Cpu size={11} className="text-slate-400" />
                  {chairSeat.provider_name}/{chairSeat.model}
                </span>
              )}
            </div>
            {!briefExpanded && activeCase.brief.neutral_question && (
              <p className="pl-6 text-xs text-slate-600 line-clamp-2 leading-relaxed">
                {buildPreviewText(activeCase.brief.neutral_question, 180)}
              </p>
            )}
          </button>

          {briefExpanded && (
            <div className="p-4 border-t border-slate-100 space-y-3 text-xs">
              <div className="bg-indigo-50/50 border border-indigo-100 rounded-lg p-3">
                <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600 block mb-1">
                  {t('tribunal.docket.neutralQuestion')}
                </span>
                <p className="text-slate-800 font-medium leading-relaxed">
                  {activeCase.brief.neutral_question}
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {activeCase.brief.decision_boundaries.length > 0 && (
                  <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1">
                    <span className="text-[10px] font-bold uppercase text-slate-500 block">
                      {t('tribunal.docket.boundaries')}
                    </span>
                    <ul className="list-disc list-inside space-y-1 text-slate-700">
                      {activeCase.brief.decision_boundaries.map((b, i) => (
                        <li key={i}>{b}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {activeCase.brief.hard_constraints.length > 0 && (
                  <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1">
                    <span className="text-[10px] font-bold uppercase text-slate-500 block">
                      {t('tribunal.docket.constraints')}
                    </span>
                    <ul className="list-disc list-inside space-y-1 text-slate-700">
                      {activeCase.brief.hard_constraints.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {activeCase.brief.evaluation_criteria.length > 0 && (
                  <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1">
                    <span className="text-[10px] font-bold uppercase text-slate-500 block">
                      {t('tribunal.docket.criteria')}
                    </span>
                    <ul className="list-disc list-inside space-y-1 text-slate-700">
                      {activeCase.brief.evaluation_criteria.map((cr, i) => (
                        <li key={i}>{cr}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {activeCase.brief.workspace_context_summary && (
                <div className="bg-slate-50 border border-slate-200 rounded-lg p-3">
                  <span className="text-[10px] font-bold uppercase text-slate-500 flex items-center gap-1 mb-1">
                    <FileSearch size={12} />
                    {t('tribunal.docket.workspaceContext')}
                  </span>
                  <p className="text-slate-700 whitespace-pre-wrap font-mono text-[11px] leading-relaxed">
                    {activeCase.brief.workspace_context_summary}
                  </p>
                </div>
              )}

              {activeCase.brief.precedent_hints &&
                activeCase.brief.precedent_hints.length > 0 && (
                  <div
                    data-testid="tribunal-brief-precedents"
                    className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1.5"
                  >
                    <span className="text-[10px] font-bold uppercase text-slate-500 flex items-center gap-1">
                      <History size={12} className="text-indigo-600" />
                      {t('tribunal.docket.recalledPrecedents')}
                    </span>
                    <div className="space-y-1.5">
                      {activeCase.brief.precedent_hints.map((hint, idx) => {
                        if (typeof hint === 'string') {
                          return (
                            <div
                              key={idx}
                              className="text-[11px] text-slate-700 bg-white border border-slate-200 rounded px-2.5 py-1.5"
                            >
                              {hint}
                            </div>
                          );
                        }
                        return (
                          <div
                            key={idx}
                            className="text-[11px] bg-white border border-slate-200 rounded px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-2"
                          >
                            <div className="font-medium text-slate-800">
                              {String(hint.topic || hint.case_id || '')}
                              {hint.summary && (
                                <p className="text-slate-500 font-normal mt-0.5">
                                  {String(hint.summary)}
                                </p>
                              )}
                            </div>
                            {hint.outcome && (
                              <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 text-[10px] font-semibold">
                                {formatShortOutcome(String(hint.outcome), locale)}
                              </span>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
            </div>
          )}
        </section>
      )}

      {/* Judge Interventions */}
      {activeCase.judge_interventions.length > 0 && (
        <section
          data-testid="tribunal-judge-interventions-list"
          className="bg-white border border-amber-300 rounded-xl p-4 space-y-2 shadow-sm"
        >
          <h4 className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
            <Gavel size={14} className="text-amber-500" />
            {t('tribunal.docket.judgeInterventions')}
          </h4>
          <div className="space-y-2">
            {activeCase.judge_interventions.map((item, idx) => (
              <div
                key={idx}
                className="text-xs bg-amber-50/70 border border-amber-200 rounded-lg p-2.5 flex flex-wrap items-center justify-between gap-2"
              >
                <span className="text-slate-800">{String(item.note || '')}</span>
                {item.veto_proposal_id && (
                  <span className="px-2 py-0.5 rounded bg-red-600 text-white text-[10px] font-semibold">
                    {t('tribunal.docket.vetoedProposal')}: {String(item.veto_proposal_id)}
                  </span>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Per-Round Grouped Participant Replies (Proposals/Rebuttals + Critiques) */}
      {roundGroups.map((group) => (
        <section
          key={group.roundNum}
          data-testid={`tribunal-round-group-${group.roundNum}`}
          className="space-y-2.5"
        >
          <div className="flex items-center justify-between px-1">
            <h4 className="text-xs font-bold text-slate-600 flex items-center gap-1.5">
              <Layers size={13} className="text-indigo-600" />
              {(group.roundNum > 1
                ? t('tribunal.docket.roundRebuttalTitle')
                : t('tribunal.docket.roundGroupTitle')
              ).replace('{n}', String(group.roundNum))}
            </h4>
            <span className="text-[11px] font-mono text-slate-400">
              {group.proposals.length} {t('tribunal.docket.proposalBadge')} ·{' '}
              {group.critiques.length} {t('tribunal.roster.role.CRITIC').split(' ')[0]}
            </span>
          </div>

          <div className="space-y-2.5">
            {group.proposals.map(({ proposal, idx, key }) => {
              const label = proposal.anon_id || proposal.seat_id;
              const isVetoed =
                activeCase.vetoed_proposals.includes(label) ||
                activeCase.vetoed_proposals.includes(proposal.proposal_id);
              return (
                <ProposalReplyCard
                  key={key}
                  proposal={proposal}
                  idx={idx}
                  cardKey={key}
                  expanded={Boolean(expandedCards[key])}
                  isRevealed={isRevealed}
                  isVetoed={isVetoed}
                  identity={resolveProposalIdentity(proposal)}
                  highlightedIssueId={highlightedIssueId}
                  thinkExpanded={Boolean(expandedThink[key])}
                  onToggleExpand={() => toggleCard(key)}
                  onToggleThink={() => toggleThink(key)}
                />
              );
            })}

            {group.critiques.map(({ critique, idx, key }: { critique: CriticSubmission; idx: number; key: string }) => (
              <CritiqueReplyCard
                key={key}
                critique={critique}
                idx={idx}
                expanded={Boolean(expandedCards[key])}
                seatMeta={resolveSeatIdentity(critique.seat_id)}
                highlightedIssueId={highlightedIssueId}
                thinkExpanded={Boolean(expandedThink[key])}
                toolsExpanded={Boolean(expandedTools[key])}
                onToggleExpand={() => toggleCard(key)}
                onToggleThink={() => toggleThink(key)}
                onToggleTools={() => toggleTools(key)}
              />
            ))}
          </div>
        </section>
      ))}

      {/* Key Events Timeline (Collapsible) */}
      {keyEvents.length > 0 && (
        <section
          data-testid="tribunal-events-timeline"
          className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden"
        >
          <button
            type="button"
            data-testid="tribunal-events-toggle"
            onClick={() => toggleCard('events')}
            className="w-full px-4 py-3 bg-slate-50/70 hover:bg-slate-100/80 flex items-center justify-between text-left transition-colors"
          >
            <span className="text-xs font-bold text-slate-700 flex items-center gap-2">
              <span className="text-slate-400">
                {eventsExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
              </span>
              <Sparkles size={14} className="text-indigo-600" />
              {t('tribunal.docket.eventsSection')}
              <span className="px-1.5 py-0.5 rounded bg-slate-200/70 text-slate-600 font-mono text-[10px]">
                {keyEvents.length}
              </span>
            </span>
          </button>

          {eventsExpanded && (
            <div className="p-4 border-t border-slate-100 space-y-1.5">
              {keyEvents.map((evt) => {
                const summaryText =
                  evt.payload?.summary ||
                  evt.payload?.stop_reason ||
                  (evt.payload?.snapshot?.stop_reason
                    ? String(evt.payload.snapshot.stop_reason)
                    : '') ||
                  formatEventType(evt.event_type, locale);
                return (
                  <div
                    key={evt.seq}
                    className="text-[11px] bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-2"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="font-mono text-[10px] text-slate-400">#{evt.seq}</span>
                      <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 text-[10px] font-semibold">
                        {formatEventType(evt.event_type || evt.stage, locale)}
                      </span>
                      <span className="text-slate-700 truncate">{String(summaryText)}</span>
                    </div>
                    {evt.round !== undefined && evt.round !== null && (
                      <span className="text-[10px] font-mono text-slate-400">
                        {t('tribunal.docket.round').replace('{n}', String(evt.round))}
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* Stage 4: Final Verdict Report Card */}
      {activeCase.verdict && (
        <VerdictReportCard
          verdict={activeCase.verdict}
          expanded={verdictExpanded}
          onToggleExpand={() => toggleCard('verdict')}
        />
      )}
    </div>
  );
};
