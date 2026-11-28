import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  AlertCircle,
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Coins,
  Cpu,
  Eye,
  EyeOff,
  GitBranch,
  Wrench,
  XCircle,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import {
  CriticSubmission,
  ProposalSubmission,
  SeatAssignment,
  VerdictIdentityEntry,
  VoteType,
} from '../../../services/tribunalService';
import {
  buildPreviewText,
  formatLatency,
  getIssueStatusBadgeClass,
  getSeverityBadgeClass,
} from './tribunalFormatters';

interface ProposalReplyCardProps {
  proposal: ProposalSubmission;
  idx: number;
  cardKey: string;
  expanded: boolean;
  isRevealed: boolean;
  isVetoed: boolean;
  identity: VerdictIdentityEntry | null;
  highlightedIssueId: string | null;
  thinkExpanded: boolean;
  onToggleExpand: () => void;
  onToggleThink: () => void;
}

export const ProposalReplyCard: React.FC<ProposalReplyCardProps> = ({
  proposal,
  idx,
  expanded,
  isRevealed,
  isVetoed,
  identity,
  highlightedIssueId,
  thinkExpanded,
  onToggleExpand,
  onToggleThink,
}) => {
  const { t } = useI18n();
  const label = proposal.anon_id || proposal.seat_id;
  const isRebuttal = proposal.round_num > 1;
  const latencyText = formatLatency(proposal.latency_ms);
  const preview = buildPreviewText(
    proposal.title ? `${proposal.title} — ${proposal.content}` : proposal.content,
    180
  );

  const renderPatchNote = (note: string | Record<string, any>, nIdx: number) => {
    if (typeof note === 'string') {
      return (
        <li key={nIdx} className="text-xs text-slate-700 flex items-start gap-1.5">
          <GitBranch size={12} className="text-indigo-600 mt-0.5 flex-shrink-0" />
          <span className="leading-relaxed">{note}</span>
        </li>
      );
    }
    const issueTag = note.issue_id ? `[${String(note.issue_id)}] ` : '';
    const detail =
      note.patch || note.note || note.summary || note.action || JSON.stringify(note);
    return (
      <li
        key={nIdx}
        data-issue-id={note.issue_id ? String(note.issue_id) : undefined}
        className={`text-xs text-slate-700 flex items-start gap-1.5 rounded px-2 py-1 ${
          highlightedIssueId && note.issue_id === highlightedIssueId
            ? 'bg-indigo-50 ring-1 ring-indigo-500'
            : ''
        }`}
      >
        <GitBranch size={12} className="text-indigo-600 mt-0.5 flex-shrink-0" />
        <span className="leading-relaxed">
          {issueTag && <strong className="font-mono text-indigo-600">{issueTag}</strong>}
          {String(detail)}
        </span>
      </li>
    );
  };

  return (
    <div
      data-testid={`tribunal-proposal-card-${proposal.proposal_id || idx}`}
      className={`bg-white border rounded-xl shadow-sm overflow-hidden transition-colors ${
        isVetoed ? 'border-red-300 bg-red-50/15' : 'border-slate-200 hover:border-slate-300'
      }`}
    >
      {/* Clickable Collapsible Header */}
      <button
        type="button"
        data-testid={`tribunal-proposal-toggle-${proposal.proposal_id || idx}-${proposal.round_num}`}
        onClick={onToggleExpand}
        className="w-full px-4 py-3 text-left hover:bg-slate-50/90 transition-colors space-y-1.5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <span className="text-slate-400 flex-shrink-0">
              {expanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
            </span>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-indigo-600 text-white">
              {label}
            </span>
            <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200">
              {t('tribunal.roster.role.PROPOSER').split(' ')[0]} ·{' '}
              {isRebuttal ? t('tribunal.docket.rebuttalBadge') : t('tribunal.docket.proposalBadge')}
            </span>
            <span className="px-2 py-0.5 rounded text-[11px] font-mono bg-slate-100 text-slate-700">
              {t('tribunal.docket.round').replace('{n}', String(proposal.round_num))}
            </span>
            {proposal.defected_to && (
              <span className="px-2 py-0.5 rounded bg-amber-50 border border-amber-300 text-amber-800 text-[10px] font-semibold">
                {t('tribunal.docket.defectedTo')}: {proposal.defected_to}
              </span>
            )}
            {isVetoed && (
              <span className="px-2 py-0.5 rounded bg-red-600 text-white text-[10px] font-bold">
                {t('tribunal.docket.vetoedProposal')}
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            {!isRevealed ? (
              <span
                data-testid="tribunal-anon-badge"
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 font-medium border border-slate-200"
              >
                <EyeOff size={11} />
                {t('tribunal.docket.anonymousLabel')}
              </span>
            ) : (
              <span
                data-testid="tribunal-revealed-identity"
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-mono font-semibold border border-emerald-200"
              >
                <Eye size={11} />
                <Cpu size={11} />
                {identity
                  ? `${identity.provider_name || identity.provider || ''}/${identity.model || ''}`
                  : proposal.seat_id}
              </span>
            )}
            {latencyText && (
              <span className="inline-flex items-center gap-1 text-slate-500 font-mono">
                <Clock size={11} className="text-slate-400" />
                {latencyText}
              </span>
            )}
            {proposal.cost_usd > 0 && (
              <span className="inline-flex items-center gap-0.5 text-slate-500 font-mono">
                <Coins size={11} className="text-amber-500" />${proposal.cost_usd.toFixed(4)}
              </span>
            )}
            <span className="text-slate-400 font-mono">
              {proposal.word_count} {t('tribunal.docket.words')}
            </span>
          </div>
        </div>

        {/* Concise 1-2 line preview when collapsed */}
        {!expanded && (
          <p className="pl-6 text-xs text-slate-600 line-clamp-2 leading-relaxed">
            {preview || t('tribunal.docket.noPreview')}
          </p>
        )}
      </button>

      {/* Expanded Body */}
      {expanded && (
        <div className="px-4 pb-4 pt-3 border-t border-slate-100 space-y-3">
          {proposal.title && (
            <h5 className="text-xs font-bold text-slate-900">{proposal.title}</h5>
          )}

          <div className="prose prose-sm prose-slate max-w-none text-xs leading-relaxed text-slate-700">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{proposal.content}</ReactMarkdown>
          </div>

          {proposal.patch_notes && proposal.patch_notes.length > 0 && (
            <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1.5">
              <span className="text-[10px] font-bold uppercase text-slate-500 block">
                {t('tribunal.docket.patchNotes')} ({proposal.patch_notes.length})
              </span>
              <ul className="space-y-1">
                {proposal.patch_notes.map((pn, pnIdx) => renderPatchNote(pn, pnIdx))}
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
                onClick={onToggleThink}
                className="inline-flex items-center gap-1.5 text-[11px] font-medium text-indigo-600 hover:text-indigo-700 transition-colors"
              >
                <Brain size={13} />
                {thinkExpanded
                  ? t('tribunal.docket.hideThinking')
                  : t('tribunal.docket.showThinking')}
              </button>
              {thinkExpanded && (
                <pre className="mt-2 p-2.5 rounded-lg bg-slate-900 text-slate-100 text-[11px] font-mono whitespace-pre-wrap overflow-x-auto">
                  {proposal.reasoning}
                </pre>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

interface CritiqueReplyCardProps {
  critique: CriticSubmission;
  idx: number;
  expanded: boolean;
  seatMeta: SeatAssignment | null;
  highlightedIssueId: string | null;
  thinkExpanded: boolean;
  toolsExpanded: boolean;
  onToggleExpand: () => void;
  onToggleThink: () => void;
  onToggleTools: () => void;
}

export const CritiqueReplyCard: React.FC<CritiqueReplyCardProps> = ({
  critique,
  idx,
  expanded,
  seatMeta,
  highlightedIssueId,
  thinkExpanded,
  toolsExpanded,
  onToggleExpand,
  onToggleThink,
  onToggleTools,
}) => {
  const { t } = useI18n();
  const latencyText = formatLatency(critique.latency_ms);
  const blockersCount = (critique.issues || []).filter((i) => i.severity === 'BLOCKER').length;

  const getVoteBadgeStyle = (vote: VoteType) => {
    switch (vote) {
      case 'APPROVE':
        return {
          cls: 'bg-emerald-50 text-emerald-700 border-emerald-200',
          icon: <CheckCircle2 size={12} />,
        };
      case 'CONDITIONAL':
        return {
          cls: 'bg-amber-50 text-amber-800 border-amber-300',
          icon: <AlertCircle size={12} className="text-amber-600" />,
        };
      case 'REJECT':
      default:
        return {
          cls: 'bg-red-50 text-red-700 border-red-200',
          icon: <XCircle size={12} />,
        };
    }
  };

  const voteStyle = getVoteBadgeStyle(critique.vote);
  const topIssue = critique.issues?.[0];
  const collapsedSummary = topIssue
    ? `${t('tribunal.docket.issuesCount').replace('{count}', String(critique.issues.length))}${
        blockersCount > 0
          ? `（${t('tribunal.docket.blockersCount').replace('{count}', String(blockersCount))}）`
          : ''
      } · [${topIssue.issue_id}] ${buildPreviewText(topIssue.claim, 150)}`
    : buildPreviewText(critique.vote_change_justification || critique.reasoning, 160);

  return (
    <div
      data-testid={`tribunal-critique-card-${critique.seat_id}-${critique.round_num}`}
      className="bg-white border border-slate-200 hover:border-slate-300 rounded-xl shadow-sm overflow-hidden transition-colors"
    >
      {/* Clickable Collapsible Header */}
      <button
        type="button"
        data-testid={`tribunal-critique-toggle-${critique.seat_id}-${critique.round_num}`}
        onClick={onToggleExpand}
        className="w-full px-4 py-3 text-left hover:bg-slate-50/90 transition-colors space-y-1.5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <span className="text-slate-400 flex-shrink-0">
              {expanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
            </span>
            <span className="text-xs font-bold text-slate-900">{critique.seat_id}</span>
            <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">
              {t('tribunal.roster.role.CRITIC').split(' ')[0]}
            </span>
            <span className="px-2 py-0.5 rounded text-[11px] font-mono bg-slate-100 text-slate-700">
              {t('tribunal.docket.round').replace('{n}', String(critique.round_num))}
            </span>
            {seatMeta && (
              <span className="inline-flex items-center gap-1 text-[11px] font-mono text-slate-500 truncate max-w-[240px]">
                <Cpu size={11} className="text-slate-400 flex-shrink-0" />
                {seatMeta.provider_name}/{seatMeta.model}
              </span>
            )}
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
              className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${voteStyle.cls}`}
            >
              {voteStyle.icon}
              {t(`tribunal.vote.${critique.vote}`)}
            </span>
            {latencyText && (
              <span className="inline-flex items-center gap-1 text-[11px] text-slate-500 font-mono">
                <Clock size={11} className="text-slate-400" />
                {latencyText}
              </span>
            )}
            {critique.cost_usd > 0 && (
              <span className="inline-flex items-center gap-0.5 text-[11px] text-slate-500 font-mono">
                <Coins size={11} className="text-amber-500" />${critique.cost_usd.toFixed(4)}
              </span>
            )}
          </div>
        </div>

        {/* Concise 1-2 line preview when collapsed */}
        {!expanded && (
          <p className="pl-6 text-xs text-slate-600 line-clamp-2 leading-relaxed">
            {collapsedSummary || t('tribunal.docket.noPreview')}
          </p>
        )}
      </button>

      {/* Expanded Body */}
      {expanded && (
        <div className="px-4 pb-4 pt-3 border-t border-slate-100 space-y-3">
          {critique.vote_change_justification && (
            <div className="bg-indigo-50 border border-indigo-200 rounded-lg p-2.5 text-xs text-indigo-800 leading-relaxed">
              <span className="font-bold block text-[10px] uppercase mb-0.5">
                {t('tribunal.docket.voteChangeJustification')}
              </span>
              {critique.vote_change_justification}
            </div>
          )}

          {critique.issues && critique.issues.length > 0 && (
            <div className="space-y-2">
              <span className="text-[10px] font-bold uppercase text-slate-500 block">
                {t('tribunal.docket.issuesRaised')} ({critique.issues.length})
              </span>
              {critique.issues.map((issue) => {
                const isHighlighted = highlightedIssueId === issue.issue_id;
                return (
                  <div
                    key={issue.issue_id}
                    data-issue-id={issue.issue_id}
                    data-testid={`tribunal-docket-issue-${issue.issue_id}`}
                    className={`rounded-lg border p-3 text-xs space-y-1.5 transition-all ${
                      isHighlighted
                        ? 'border-indigo-600 bg-indigo-50/70 ring-2 ring-indigo-500/40'
                        : 'border-slate-200 bg-slate-50'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono font-bold text-slate-800">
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
                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${getIssueStatusBadgeClass(
                          issue.status
                        )}`}
                      >
                        {t(`tribunal.issueStatus.${issue.status}`)}
                      </span>
                    </div>
                    <p className="text-slate-800 font-medium leading-relaxed">{issue.claim}</p>
                    {issue.evidence && (
                      <p className="text-[11px] font-mono text-slate-600 bg-white border border-slate-200 rounded px-2.5 py-1.5 leading-relaxed whitespace-pre-wrap break-words">
                        {t('tribunal.docket.evidence')}: {issue.evidence}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {(critique.reasoning ||
            (critique.tool_evidence_logs && critique.tool_evidence_logs.length > 0)) && (
            <div className="flex flex-wrap items-center gap-4 border-t border-slate-100 pt-2">
              {critique.reasoning && (
                <button
                  type="button"
                  data-testid={`tribunal-critique-think-toggle-${idx}`}
                  onClick={onToggleThink}
                  className="inline-flex items-center gap-1.5 text-[11px] font-medium text-indigo-600 hover:text-indigo-700 transition-colors"
                >
                  <Brain size={13} />
                  {thinkExpanded
                    ? t('tribunal.docket.hideThinking')
                    : t('tribunal.docket.showThinking')}
                </button>
              )}
              {critique.tool_evidence_logs && critique.tool_evidence_logs.length > 0 && (
                <button
                  type="button"
                  data-testid={`tribunal-critique-tools-toggle-${idx}`}
                  onClick={onToggleTools}
                  className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-600 hover:text-slate-800 transition-colors"
                >
                  <Wrench size={13} />
                  {toolsExpanded
                    ? t('tribunal.docket.hideToolLogs')
                    : t('tribunal.docket.showToolLogs')}{' '}
                  ({critique.tool_evidence_logs.length})
                </button>
              )}
            </div>
          )}

          {critique.reasoning && thinkExpanded && (
            <pre className="p-2.5 rounded-lg bg-slate-900 text-slate-100 text-[11px] font-mono whitespace-pre-wrap overflow-x-auto">
              {critique.reasoning}
            </pre>
          )}

          {critique.tool_evidence_logs &&
            critique.tool_evidence_logs.length > 0 &&
            toolsExpanded && (
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                {critique.tool_evidence_logs.map((logEntry, logIdx) => (
                  <div
                    key={logIdx}
                    className="text-[11px] font-mono text-slate-700 whitespace-pre-wrap break-words"
                  >
                    {logEntry}
                  </div>
                ))}
              </div>
            )}
        </div>
      )}
    </div>
  );
};
