import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Cpu,
  Eye,
  EyeOff,
  FileSearch,
  Gavel,
  GitBranch,
  History,
  MessageSquareWarning,
  Scale,
  Shield,
  ShieldAlert,
  Sparkles,
  Wrench,
  XCircle,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import {
  CriticSubmission,
  CritiqueIssue,
  ProposalSubmission,
  Severity,
  TribunalCaseView,
  VerdictIdentityEntry,
  VoteType,
} from '../../../services/tribunalService';

interface LiveDocketStreamProps {
  activeCase: TribunalCaseView;
  highlightedIssueId: string | null;
}

export const LiveDocketStream: React.FC<LiveDocketStreamProps> = ({
  activeCase,
  highlightedIssueId,
}) => {
  const { t } = useI18n();
  const containerRef = useRef<HTMLDivElement>(null);
  const [briefExpanded, setBriefExpanded] = useState(true);
  const [expandedThink, setExpandedThink] = useState<Record<string, boolean>>({});
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});

  const isRevealed =
    activeCase.identity_revealed || activeCase.stage === 'FINAL_VERDICT';

  useEffect(() => {
    if (!highlightedIssueId || !containerRef.current) {
      return;
    }
    const candidates = containerRef.current.querySelectorAll<HTMLElement>('[data-issue-id]');
    for (const el of Array.from(candidates)) {
      if (el.getAttribute('data-issue-id') === highlightedIssueId) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        break;
      }
    }
  }, [highlightedIssueId]);

  const toggleThink = (key: string) => {
    setExpandedThink((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const toggleTools = (key: string) => {
    setExpandedTools((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const resolveProposalIdentity = (
    proposal: ProposalSubmission
  ): VerdictIdentityEntry | null => {
    if (!isRevealed) {
      return null;
    }
    const anonKey = proposal.anon_id || '';
    const verdictReveal = activeCase.verdict?.identity_reveal;
    if (verdictReveal) {
      if (anonKey && verdictReveal[anonKey]) {
        return verdictReveal[anonKey];
      }
      if (proposal.seat_id && verdictReveal[proposal.seat_id]) {
        return verdictReveal[proposal.seat_id];
      }
    }
    const mappedSeatId =
      (anonKey && activeCase.anonymization_map?.[anonKey]) || proposal.seat_id;
    const seat = activeCase.roster.find((s) => s.seat_id === mappedSeatId);
    if (!seat) {
      return null;
    }
    return {
      seat_id: seat.seat_id,
      role: seat.role,
      provider_name: seat.provider_name,
      model: seat.model,
      family: seat.family,
    };
  };

  const resolveSeatIdentity = (seatId: string) => {
    return activeCase.roster.find((s) => s.seat_id === seatId) || null;
  };

  const getVoteBadgeStyle = (vote: VoteType) => {
    switch (vote) {
      case 'APPROVE':
        return {
          cls: 'bg-green-50 text-green-600 border-green-200',
          icon: <CheckCircle2 size={13} />,
        };
      case 'CONDITIONAL':
        return {
          cls: 'bg-yellow-50 text-yellow-700 border-yellow-300',
          icon: <AlertCircle size={13} className="text-yellow-500" />,
        };
      case 'REJECT':
      default:
        return {
          cls: 'bg-red-50 text-red-600 border-red-200',
          icon: <XCircle size={13} />,
        };
    }
  };

  const getSeverityBadgeClass = (severity: Severity) => {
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

  const getIssueStatusClass = (status: CritiqueIssue['status']) => {
    switch (status) {
      case 'RESOLVED':
        return 'bg-green-50 text-green-600 border-green-200';
      case 'INVALIDATED':
        return 'bg-slate-100 text-slate-500 border-slate-200 line-through';
      case 'OPEN':
      default:
        return 'bg-red-50 text-red-600 border-red-200';
    }
  };

  const renderPatchNote = (
    note: string | Record<string, any>,
    idx: number
  ): React.ReactNode => {
    if (typeof note === 'string') {
      return (
        <li key={idx} className="text-xs text-slate-700 flex items-start gap-1.5">
          <GitBranch size={12} className="text-indigo-600 mt-0.5 flex-shrink-0" />
          <span>{note}</span>
        </li>
      );
    }
    const issueTag = note.issue_id ? `[${String(note.issue_id)}] ` : '';
    const detail =
      note.patch || note.note || note.summary || note.action || JSON.stringify(note);
    return (
      <li
        key={idx}
        data-issue-id={note.issue_id ? String(note.issue_id) : undefined}
        className={`text-xs text-slate-700 flex items-start gap-1.5 rounded px-1.5 py-0.5 ${
          highlightedIssueId && note.issue_id === highlightedIssueId
            ? 'bg-indigo-50 ring-1 ring-indigo-500'
            : ''
        }`}
      >
        <GitBranch size={12} className="text-indigo-600 mt-0.5 flex-shrink-0" />
        <span>
          {issueTag && <strong className="font-mono text-indigo-600">{issueTag}</strong>}
          {String(detail)}
        </span>
      </li>
    );
  };

  const hasContent =
    Boolean(activeCase.brief) ||
    activeCase.proposals.length > 0 ||
    activeCase.critiques.length > 0 ||
    activeCase.events.length > 0 ||
    Boolean(activeCase.verdict);

  const keyEvents = activeCase.events.filter(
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
  );

  return (
    <div
      ref={containerRef}
      data-testid="tribunal-docket-stream"
      className="flex-1 overflow-y-auto p-5 space-y-5 bg-slate-50"
    >
      <div className="flex items-center justify-between">
        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
          <BookOpen size={14} className="text-indigo-600" />
          {t('tribunal.docket.title')}
        </h3>
        <span className="text-[11px] font-mono text-slate-400">
          {activeCase.events.length}
        </span>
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
            onClick={() => setBriefExpanded((prev) => !prev)}
            className="w-full px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between text-left hover:bg-slate-100 transition-colors"
          >
            <span className="text-xs font-bold text-slate-800 flex items-center gap-2">
              <Scale size={15} className="text-indigo-600" />
              {t('tribunal.docket.framedBrief')}
            </span>
            {briefExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
          </button>

          {briefExpanded && (
            <div className="p-4 space-y-3 text-xs">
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
                  <p className="text-slate-700 whitespace-pre-wrap font-mono text-[11px]">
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
                              <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600 font-mono text-[10px]">
                                {String(hint.outcome)}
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
          className="bg-white border border-yellow-300 rounded-xl p-4 space-y-2 shadow-sm"
        >
          <h4 className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
            <Gavel size={14} className="text-yellow-500" />
            {t('tribunal.docket.judgeInterventions')}
          </h4>
          <div className="space-y-2">
            {activeCase.judge_interventions.map((item, idx) => (
              <div
                key={idx}
                className="text-xs bg-yellow-50/70 border border-yellow-200 rounded-lg p-2.5 flex flex-wrap items-center justify-between gap-2"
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

      {/* Proposals Stream */}
      {activeCase.proposals.length > 0 && (
        <section className="space-y-3">
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
            {t('tribunal.docket.proposalsSection')}
          </h4>
          <div className="space-y-3">
            {activeCase.proposals.map((proposal, idx) => {
              const label = proposal.anon_id || proposal.seat_id;
              const identity = resolveProposalIdentity(proposal);
              const thinkKey = `prop-${proposal.proposal_id || idx}-${proposal.round_num}`;
              const isVetoed =
                activeCase.vetoed_proposals.includes(label) ||
                activeCase.vetoed_proposals.includes(proposal.proposal_id);

              return (
                <div
                  key={thinkKey}
                  data-testid={`tribunal-proposal-card-${proposal.proposal_id || idx}`}
                  className={`bg-white border rounded-xl p-4 shadow-sm space-y-3 ${
                    isVetoed ? 'border-red-300 bg-red-50/20' : 'border-slate-200'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-indigo-600 text-white">
                        {label}
                      </span>
                      <span className="px-2 py-0.5 rounded text-[11px] font-mono bg-slate-100 text-slate-700">
                        {t('tribunal.docket.round').replace('{n}', String(proposal.round_num))}
                      </span>
                      <span className="text-[11px] text-slate-400">
                        {proposal.word_count} {t('tribunal.docket.words')}
                      </span>
                      {proposal.defected_to && (
                        <span className="px-2 py-0.5 rounded bg-yellow-50 border border-yellow-300 text-yellow-700 text-[11px] font-semibold">
                          {t('tribunal.docket.defectedTo')}: {proposal.defected_to}
                        </span>
                      )}
                      {isVetoed && (
                        <span className="px-2 py-0.5 rounded bg-red-600 text-white text-[10px] font-bold">
                          {t('tribunal.docket.vetoedProposal')}
                        </span>
                      )}
                    </div>

                    {/* Anonymity Shield vs Identity Reveal */}
                    {!isRevealed ? (
                      <span
                        data-testid="tribunal-anon-badge"
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 text-[11px] font-medium border border-slate-200"
                      >
                        <EyeOff size={12} />
                        {t('tribunal.docket.identityHidden')}
                      </span>
                    ) : (
                      <span
                        data-testid="tribunal-revealed-identity"
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-green-50 text-green-700 text-[11px] font-semibold border border-green-200"
                      >
                        <Eye size={12} />
                        <Cpu size={12} />
                        {identity
                          ? `${identity.provider_name || identity.provider || ''}/${identity.model || ''}`
                          : proposal.seat_id}
                      </span>
                    )}
                  </div>

                  {proposal.title && (
                    <h5 className="text-xs font-bold text-slate-800">{proposal.title}</h5>
                  )}

                  <p className="text-xs text-slate-700 whitespace-pre-wrap leading-relaxed">
                    {proposal.content}
                  </p>

                  {proposal.patch_notes && proposal.patch_notes.length > 0 && (
                    <div className="bg-slate-50 border border-slate-200 rounded-lg p-2.5 space-y-1">
                      <span className="text-[10px] font-bold uppercase text-slate-500 block">
                        {t('tribunal.docket.patchNotes')}
                      </span>
                      <ul className="space-y-1">
                        {proposal.patch_notes.map((pn, pnIdx) =>
                          renderPatchNote(pn, pnIdx)
                        )}
                      </ul>
                    </div>
                  )}

                  {proposal.evidence_refs && proposal.evidence_refs.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[10px] font-semibold text-slate-400">
                        {t('tribunal.docket.evidenceRefs')}:
                      </span>
                      {proposal.evidence_refs.map((refItem, refIdx) => (
                        <span
                          key={refIdx}
                          className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 font-mono text-[10px]"
                        >
                          {refItem}
                        </span>
                      ))}
                    </div>
                  )}

                  {proposal.reasoning && (
                    <div className="border-t border-slate-100 pt-2">
                      <button
                        type="button"
                        data-testid={`tribunal-proposal-think-toggle-${proposal.proposal_id || idx}`}
                        onClick={() => toggleThink(thinkKey)}
                        className="inline-flex items-center gap-1.5 text-[11px] font-medium text-indigo-600 hover:text-indigo-700 transition-colors"
                      >
                        <Brain size={13} />
                        {expandedThink[thinkKey]
                          ? t('tribunal.docket.hideThinking')
                          : t('tribunal.docket.showThinking')}
                      </button>
                      {expandedThink[thinkKey] && (
                        <pre className="mt-2 p-2.5 rounded-lg bg-slate-900 text-slate-100 text-[11px] font-mono whitespace-pre-wrap overflow-x-auto">
                          {proposal.reasoning}
                        </pre>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Critiques Stream */}
      {activeCase.critiques.length > 0 && (
        <section className="space-y-3">
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
            {t('tribunal.docket.critiquesSection')}
          </h4>
          <div className="space-y-3">
            {activeCase.critiques.map((critique: CriticSubmission, idx: number) => {
              const voteStyle = getVoteBadgeStyle(critique.vote);
              const seatMeta = resolveSeatIdentity(critique.seat_id);
              const key = `crit-${critique.seat_id}-${critique.round_num}-${idx}`;

              return (
                <div
                  key={key}
                  data-testid={`tribunal-critique-card-${critique.seat_id}-${critique.round_num}`}
                  className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-bold text-slate-800">
                        {critique.seat_id}
                      </span>
                      {seatMeta && (
                        <span className="text-[11px] font-mono text-slate-500">
                          ({seatMeta.provider_name}/{seatMeta.model})
                        </span>
                      )}
                      <span className="px-2 py-0.5 rounded text-[11px] font-mono bg-slate-100 text-slate-700">
                        {t('tribunal.docket.round').replace('{n}', String(critique.round_num))}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {critique.preferred_proposal && (
                        <span className="text-[11px] text-slate-500">
                          {t('tribunal.docket.preferredProposal')}:{' '}
                          <strong className="text-indigo-600">{critique.preferred_proposal}</strong>
                        </span>
                      )}
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 text-[11px] font-mono font-semibold">
                        {t('tribunal.docket.score')}: {critique.score.toFixed(1)}/10
                      </span>
                      <span
                        data-testid={`tribunal-critique-vote-${critique.seat_id}-${critique.round_num}`}
                        className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold border ${voteStyle.cls}`}
                      >
                        {voteStyle.icon}
                        {t(`tribunal.vote.${critique.vote}`)}
                      </span>
                    </div>
                  </div>

                  {critique.vote_change_justification && (
                    <div className="bg-indigo-50 border border-indigo-200 rounded-lg p-2.5 text-xs text-indigo-800">
                      <span className="font-bold block text-[10px] uppercase mb-0.5">
                        {t('tribunal.docket.voteChangeJustification')}
                      </span>
                      {critique.vote_change_justification}
                    </div>
                  )}

                  {critique.issues && critique.issues.length > 0 && (
                    <div className="space-y-2">
                      <span className="text-[10px] font-bold uppercase text-slate-500 block">
                        {t('tribunal.docket.issuesRaised')}
                      </span>
                      {critique.issues.map((issue) => {
                        const isHighlighted = highlightedIssueId === issue.issue_id;
                        return (
                          <div
                            key={issue.issue_id}
                            data-issue-id={issue.issue_id}
                            data-testid={`tribunal-docket-issue-${issue.issue_id}`}
                            className={`rounded-lg border p-2.5 text-xs space-y-1 transition-all ${
                              isHighlighted
                                ? 'border-indigo-600 bg-indigo-50/70 ring-2 ring-indigo-500/40'
                                : 'border-slate-200 bg-slate-50'
                            }`}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex items-center gap-1.5">
                                <span className="font-mono font-bold text-slate-700">
                                  {issue.issue_id}
                                </span>
                                <span
                                  className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${getSeverityBadgeClass(
                                    issue.severity
                                  )}`}
                                >
                                  {t(`tribunal.severity.${issue.severity}`)}
                                </span>
                                <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-[10px] text-slate-600">
                                  {issue.target_proposal}
                                </span>
                              </div>
                              <span
                                className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${getIssueStatusClass(
                                  issue.status
                                )}`}
                              >
                                {t(`tribunal.issueStatus.${issue.status}`)}
                              </span>
                            </div>
                            <p className="text-slate-800 font-medium">{issue.claim}</p>
                            {issue.evidence && (
                              <p className="text-[11px] font-mono text-slate-600 bg-white border border-slate-200 rounded px-2 py-1">
                                {t('tribunal.docket.evidence')}: {issue.evidence}
                              </p>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {/* Collapsible Reasoning & Read-only Tool Logs */}
                  {(critique.reasoning ||
                    (critique.tool_evidence_logs &&
                      critique.tool_evidence_logs.length > 0)) && (
                    <div className="flex flex-wrap items-center gap-4 border-t border-slate-100 pt-2">
                      {critique.reasoning && (
                        <button
                          type="button"
                          data-testid={`tribunal-critique-think-toggle-${idx}`}
                          onClick={() => toggleThink(key)}
                          className="inline-flex items-center gap-1.5 text-[11px] font-medium text-indigo-600 hover:text-indigo-700 transition-colors"
                        >
                          <Brain size={13} />
                          {expandedThink[key]
                            ? t('tribunal.docket.hideThinking')
                            : t('tribunal.docket.showThinking')}
                        </button>
                      )}
                      {critique.tool_evidence_logs &&
                        critique.tool_evidence_logs.length > 0 && (
                          <button
                            type="button"
                            data-testid={`tribunal-critique-tools-toggle-${idx}`}
                            onClick={() => toggleTools(key)}
                            className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-600 hover:text-slate-800 transition-colors"
                          >
                            <Wrench size={13} />
                            {expandedTools[key]
                              ? t('tribunal.docket.hideToolLogs')
                              : t('tribunal.docket.showToolLogs')}{' '}
                            ({critique.tool_evidence_logs.length})
                          </button>
                        )}
                    </div>
                  )}

                  {critique.reasoning && expandedThink[key] && (
                    <pre className="p-2.5 rounded-lg bg-slate-900 text-slate-100 text-[11px] font-mono whitespace-pre-wrap overflow-x-auto">
                      {critique.reasoning}
                    </pre>
                  )}

                  {critique.tool_evidence_logs &&
                    critique.tool_evidence_logs.length > 0 &&
                    expandedTools[key] && (
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                        {critique.tool_evidence_logs.map((logEntry, logIdx) => (
                          <div
                            key={logIdx}
                            className="text-[11px] font-mono text-slate-700 whitespace-pre-wrap"
                          >
                            {logEntry}
                          </div>
                        ))}
                      </div>
                    )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Key Events Timeline (Gate Eval, Steelman, Fallbacks, Controls) */}
      {keyEvents.length > 0 && (
        <section
          data-testid="tribunal-events-timeline"
          className="bg-white border border-slate-200 rounded-xl p-4 space-y-2 shadow-sm"
        >
          <h4 className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
            <Sparkles size={14} className="text-indigo-600" />
            {t('tribunal.docket.eventsSection')}
          </h4>
          <div className="space-y-1.5">
            {keyEvents.map((evt) => {
              const summaryText =
                evt.payload?.summary ||
                evt.payload?.stop_reason ||
                (evt.payload?.snapshot?.stop_reason ? String(evt.payload.snapshot.stop_reason) : '') ||
                evt.event_type;
              return (
                <div
                  key={evt.seq}
                  className="text-[11px] bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-2"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-mono text-[10px] text-slate-400">#{evt.seq}</span>
                    <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600 font-mono text-[10px] font-semibold">
                      {evt.event_type || evt.stage}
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
        </section>
      )}

      {/* Stage 4: Final Verdict Report Card */}
      {activeCase.verdict && (
        <section
          data-testid="tribunal-verdict-report-card"
          className="bg-white border-2 border-indigo-200 rounded-xl p-5 shadow-sm space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <h4 className="text-sm font-bold text-slate-800 flex items-center gap-2">
              <Shield size={17} className="text-indigo-600" />
              {t('tribunal.verdict.title')}
            </h4>
            <span className="px-3 py-1 rounded-full text-xs font-bold bg-indigo-600 text-white">
              {t(`tribunal.outcome.${activeCase.verdict.outcome}`)}
            </span>
          </div>

          <div className="text-xs text-slate-600 flex flex-wrap items-center gap-3">
            <span>
              <strong>{t('tribunal.verdict.stopReason')}:</strong>{' '}
              <span className="font-mono">{activeCase.verdict.stop_reason}</span>
            </span>
            {activeCase.verdict.winning_proposal_id && (
              <span>
                <strong>{t('tribunal.verdict.winningProposal')}:</strong>{' '}
                <span className="px-2 py-0.5 rounded bg-green-50 text-green-700 font-semibold">
                  {activeCase.verdict.winning_proposal_id}
                </span>
              </span>
            )}
          </div>

          <div className="bg-slate-50 border border-slate-200 rounded-lg p-3.5 space-y-1.5">
            <span className="text-[10px] font-bold uppercase text-slate-500 block">
              {t('tribunal.verdict.recommendedPlan')}
            </span>
            <p className="text-xs text-slate-800 whitespace-pre-wrap leading-relaxed">
              {activeCase.verdict.recommended_plan ||
                activeCase.verdict.winning_proposal_summary}
            </p>
          </div>

          {activeCase.verdict.steelman_notes && (
            <div
              data-testid="tribunal-steelman-notes"
              className="bg-indigo-50/60 border border-indigo-200 rounded-lg p-3 space-y-1"
            >
              <span className="text-[10px] font-bold uppercase text-indigo-600 flex items-center gap-1">
                <Sparkles size={12} />
                {t('tribunal.verdict.steelmanNotes')}
              </span>
              <p className="text-xs text-slate-700 whitespace-pre-wrap">
                {activeCase.verdict.steelman_notes}
              </p>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {activeCase.verdict.dissenting_opinions.length > 0 && (
              <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1">
                <span className="text-[10px] font-bold uppercase text-slate-500 flex items-center gap-1">
                  <MessageSquareWarning size={12} />
                  {t('tribunal.verdict.dissentingOpinions')}
                </span>
                <ul className="list-disc list-inside text-xs text-slate-700 space-y-1">
                  {activeCase.verdict.dissenting_opinions.map((d, i) => (
                    <li key={i}>{d}</li>
                  ))}
                </ul>
              </div>
            )}

            {activeCase.verdict.residual_risks.length > 0 && (
              <div className="bg-yellow-50/70 border border-yellow-200 rounded-lg p-3 space-y-1">
                <span className="text-[10px] font-bold uppercase text-yellow-700 flex items-center gap-1">
                  <ShieldAlert size={12} />
                  {t('tribunal.verdict.residualRisks')}
                </span>
                <ul className="list-disc list-inside text-xs text-slate-700 space-y-1">
                  {activeCase.verdict.residual_risks.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* Identity Reveal Map */}
          {Object.keys(activeCase.verdict.identity_reveal || {}).length > 0 && (
            <div className="space-y-1.5">
              <span className="text-[10px] font-bold uppercase text-slate-500 block">
                {t('tribunal.verdict.identityRevealTitle')}
              </span>
              <div className="flex flex-wrap gap-2">
                {Object.entries(activeCase.verdict.identity_reveal).map(([anonId, info]) => (
                  <div
                    key={anonId}
                    className="px-2.5 py-1 rounded-lg bg-green-50 border border-green-200 text-[11px] text-green-800 font-mono"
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
                  {t('tribunal.verdict.totalRounds')}: {activeCase.verdict.total_rounds}
                </span>
                <span>
                  {t('tribunal.verdict.totalTokens')}:{' '}
                  {activeCase.verdict.total_tokens.toLocaleString()}
                </span>
                <span>
                  {t('tribunal.verdict.totalCost')}: $
                  {activeCase.verdict.total_cost_usd.toFixed(4)}
                </span>
                <span>
                  {t('tribunal.verdict.elapsedSec')}: {activeCase.verdict.elapsed_sec.toFixed(1)}s
                </span>
              </div>
            </div>

            {activeCase.verdict.cost_breakdown.length > 0 && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                {activeCase.verdict.cost_breakdown.map((item, idx) => (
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
        </section>
      )}
    </div>
  );
};
