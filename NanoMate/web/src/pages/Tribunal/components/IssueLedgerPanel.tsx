import React, { useEffect, useMemo, useState } from 'react';
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronsDownUp,
  ChevronsUpDown,
  Code2,
  Crosshair,
  ListChecks,
  Maximize2,
  Search,
  Tag,
  Users,
  X,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import {
  CritiqueIssue,
  IssueStatus,
  Severity,
} from '../../../services/tribunalService';
import {
  extractIssueCategory,
  getIssueStatusBadgeClass,
  getSeverityBadgeClass,
} from './tribunalFormatters';

interface IssueLedgerPanelProps {
  issues: CritiqueIssue[];
  highlightedIssueId: string | null;
  onSelectIssue: (issueId: string) => void;
  onOpenModal?: () => void;
  isModal?: boolean;
  className?: string;
}

const SEVERITY_ORDER: Record<Severity, number> = {
  BLOCKER: 0,
  MAJOR: 1,
  MINOR: 2,
};

const STATUS_ORDER: Record<IssueStatus, number> = {
  OPEN: 0,
  RESOLVED: 1,
  INVALIDATED: 2,
};

function parseIssueNumber(id: string): number {
  const m = id.match(/(\d+)/);
  return m ? Number(m[1]) : 9999;
}

export const IssueLedgerPanel: React.FC<IssueLedgerPanelProps> = ({
  issues,
  highlightedIssueId,
  onSelectIssue,
  onOpenModal,
  isModal = false,
  className = '',
}) => {
  const { t } = useI18n();
  const [statusFilter, setStatusFilter] = useState<'ALL' | IssueStatus>('ALL');
  const [severityFilter, setSeverityFilter] = useState<'ALL' | Severity>('ALL');
  const [proposalFilter, setProposalFilter] = useState<string>('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  // Default expand OPEN BLOCKER issues (up to 4) or all when <= 4 total
  useEffect(() => {
    const initial: Record<string, boolean> = {};
    let autoExpanded = 0;
    for (const issue of issues) {
      if (issues.length <= 4) {
        initial[issue.issue_id] = true;
      } else if (issue.status === 'OPEN' && issue.severity === 'BLOCKER' && autoExpanded < 4) {
        initial[issue.issue_id] = true;
        autoExpanded += 1;
      }
    }
    setExpandedIds(initial);
  }, [issues.length]);

  useEffect(() => {
    if (highlightedIssueId) {
      setExpandedIds((prev) => ({ ...prev, [highlightedIssueId]: true }));
    }
  }, [highlightedIssueId]);

  const statusCounts = useMemo(() => {
    const counts = { ALL: issues.length, OPEN: 0, RESOLVED: 0, INVALIDATED: 0 };
    for (const i of issues) {
      counts[i.status] = (counts[i.status] || 0) + 1;
    }
    return counts;
  }, [issues]);

  const severityCounts = useMemo(() => {
    const counts = { ALL: issues.length, BLOCKER: 0, MAJOR: 0, MINOR: 0 };
    for (const i of issues) {
      counts[i.severity] = (counts[i.severity] || 0) + 1;
    }
    return counts;
  }, [issues]);

  const proposalOptions = useMemo(() => {
    const seen = new Set<string>();
    const opts: string[] = [];
    for (const i of issues) {
      if (i.target_proposal && !seen.has(i.target_proposal)) {
        seen.add(i.target_proposal);
        opts.push(i.target_proposal);
      }
    }
    return opts;
  }, [issues]);

  const filteredIssues = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return [...issues]
      .filter((issue) => {
        if (statusFilter !== 'ALL' && issue.status !== statusFilter) return false;
        if (severityFilter !== 'ALL' && issue.severity !== severityFilter) return false;
        if (proposalFilter !== 'ALL' && issue.target_proposal !== proposalFilter) return false;
        if (q) {
          const hay = [
            issue.issue_id,
            issue.claim,
            issue.evidence,
            issue.resolution_note || '',
            issue.target_proposal,
            ...(issue.raised_by || []),
          ]
            .join(' ')
            .toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .sort((a, b) => {
        const stDiff = (STATUS_ORDER[a.status] ?? 9) - (STATUS_ORDER[b.status] ?? 9);
        if (stDiff !== 0) return stDiff;
        const sevDiff = (SEVERITY_ORDER[a.severity] ?? 9) - (SEVERITY_ORDER[b.severity] ?? 9);
        if (sevDiff !== 0) return sevDiff;
        return parseIssueNumber(a.issue_id) - parseIssueNumber(b.issue_id);
      });
  }, [issues, statusFilter, severityFilter, proposalFilter, searchQuery]);

  const toggleIssue = (issueId: string) => {
    setExpandedIds((prev) => ({ ...prev, [issueId]: !prev[issueId] }));
  };

  const expandAll = () => {
    const next: Record<string, boolean> = {};
    for (const i of filteredIssues) {
      next[i.issue_id] = true;
    }
    setExpandedIds((prev) => ({ ...prev, ...next }));
  };

  const collapseAll = () => {
    const next: Record<string, boolean> = { ...expandedIds };
    for (const i of filteredIssues) {
      next[i.issue_id] = false;
    }
    setExpandedIds(next);
  };

  const allExpanded =
    filteredIssues.length > 0 && filteredIssues.every((i) => Boolean(expandedIds[i.issue_id]));

  return (
    <section
      id={isModal ? undefined : 'tribunal-issue-ledger-section'}
      data-testid={isModal ? 'tribunal-issue-ledger-modal-body' : 'tribunal-issue-ledger'}
      className={`bg-white border border-slate-200 rounded-2xl shadow-sm flex flex-col ${
        isModal ? 'h-full border-0 rounded-none shadow-none' : ''
      } ${className}`}
    >
      {/* Header Bar */}
      <div className="px-5 py-3.5 border-b border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-3 flex-shrink-0 rounded-t-2xl">
        <div className="flex flex-wrap items-center gap-2.5">
          <h3 className="text-sm font-bold text-slate-800 flex items-center gap-2">
            <ListChecks size={16} className="text-indigo-600" />
            {t('tribunal.ledger.title')}
          </h3>
          <span className="px-2 py-0.5 rounded-full text-[11px] font-mono font-semibold bg-slate-200/80 text-slate-700">
            {filteredIssues.length} / {issues.length}
          </span>
          {statusCounts.OPEN > 0 && (
            <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-50 text-red-700 border border-red-200">
              {t('tribunal.issueStatus.OPEN')}: {statusCounts.OPEN}
            </span>
          )}
          {severityCounts.BLOCKER > 0 && (
            <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-600 text-white">
              {t('tribunal.severity.BLOCKER')}: {severityCounts.BLOCKER}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {filteredIssues.length > 0 && (
            <button
              type="button"
              data-testid={isModal ? 'tribunal-ledger-modal-toggle-all' : 'tribunal-ledger-toggle-all'}
              onClick={allExpanded ? collapseAll : expandAll}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 transition-colors"
            >
              {allExpanded ? <ChevronsDownUp size={13} /> : <ChevronsUpDown size={13} />}
              {allExpanded ? t('tribunal.docket.collapseAll') : t('tribunal.docket.expandAll')}
            </button>
          )}

          {!isModal && onOpenModal && (
            <button
              type="button"
              data-testid="tribunal-ledger-open-modal-btn"
              onClick={onOpenModal}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-700 text-white shadow-sm transition-colors"
            >
              <Maximize2 size={13} />
              {t('tribunal.ledger.openModal')}
            </button>
          )}
        </div>
      </div>

      {/* Filter & Search Toolbar */}
      <div className="px-5 py-3 border-b border-slate-100 bg-white space-y-2.5 flex-shrink-0">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          {/* Status Pills */}
          <div className="flex flex-wrap items-center gap-1.5">
            {(['ALL', 'OPEN', 'RESOLVED', 'INVALIDATED'] as const).map((st) => (
              <button
                key={st}
                type="button"
                data-testid={
                  isModal ? `tribunal-modal-issue-filter-${st}` : `tribunal-issue-filter-${st}`
                }
                onClick={() => setStatusFilter(st)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition-colors ${
                  statusFilter === st
                    ? 'bg-indigo-600 text-white border-indigo-600'
                    : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                }`}
              >
                {t(`tribunal.issueStatus.${st}`)} ({statusCounts[st]})
              </button>
            ))}
          </div>

          {/* Search Box */}
          <div className="relative min-w-[220px] flex-1 sm:flex-initial sm:w-72">
            <Search
              size={13}
              className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none"
            />
            <input
              type="text"
              data-testid={isModal ? 'tribunal-ledger-modal-search' : 'tribunal-ledger-search'}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={t('tribunal.ledger.searchPlaceholder')}
              className="w-full pl-8 pr-7 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
              >
                <X size={13} />
              </button>
            )}
          </div>
        </div>

        {/* Severity & Proposal Filter Row */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {(['ALL', 'BLOCKER', 'MAJOR', 'MINOR'] as const).map((sev) => (
              <button
                key={sev}
                type="button"
                data-testid={
                  isModal ? `tribunal-modal-severity-filter-${sev}` : `tribunal-severity-filter-${sev}`
                }
                onClick={() => setSeverityFilter(sev)}
                className={`px-2 py-0.5 rounded-full text-[11px] font-semibold border transition-colors ${
                  severityFilter === sev
                    ? sev === 'BLOCKER'
                      ? 'bg-red-600 text-white border-red-600'
                      : sev === 'MAJOR'
                      ? 'bg-amber-500 text-white border-amber-500'
                      : 'bg-slate-700 text-white border-slate-700'
                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                }`}
              >
                {t(`tribunal.severity.${sev}`)} ({severityCounts[sev]})
              </button>
            ))}
          </div>

          {proposalOptions.length > 1 && (
            <div className="flex flex-wrap items-center gap-1.5 pl-2 border-l border-slate-200">
              <button
                type="button"
                onClick={() => setProposalFilter('ALL')}
                className={`px-2 py-0.5 rounded-full text-[11px] font-medium border transition-colors ${
                  proposalFilter === 'ALL'
                    ? 'bg-indigo-50 text-indigo-700 border-indigo-300 font-semibold'
                    : 'bg-white text-slate-500 border-slate-200 hover:bg-slate-50'
                }`}
              >
                {t('tribunal.ledger.allProposals')}
              </button>
              {proposalOptions.map((opt) => (
                <button
                  key={opt}
                  type="button"
                  onClick={() => setProposalFilter(opt)}
                  className={`px-2 py-0.5 rounded-full text-[11px] font-medium border transition-colors ${
                    proposalFilter === opt
                      ? 'bg-indigo-50 text-indigo-700 border-indigo-300 font-semibold'
                      : 'bg-white text-slate-500 border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  {opt}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Spacious Issue Cards List */}
      <div
        className={`p-5 space-y-3 ${
          isModal ? 'flex-1 overflow-y-auto bg-slate-50/50' : 'bg-slate-50/40 rounded-b-2xl'
        }`}
      >
        {filteredIssues.length === 0 ? (
          <div className="bg-white border border-slate-200 rounded-xl py-10 px-4 text-center text-xs text-slate-400">
            {t('tribunal.ledger.empty')}
          </div>
        ) : (
          filteredIssues.map((issue) => {
            const isSelected = highlightedIssueId === issue.issue_id;
            const isExpanded = Boolean(expandedIds[issue.issue_id]);
            const { category, body } = extractIssueCategory(issue.claim);
            const hasDetails = Boolean(issue.evidence) || Boolean(issue.resolution_note);

            return (
              <article
                key={issue.issue_id}
                data-testid={
                  isModal
                    ? `tribunal-modal-ledger-issue-${issue.issue_id}`
                    : `tribunal-ledger-issue-${issue.issue_id}`
                }
                className={`bg-white rounded-xl border transition-all overflow-hidden ${
                  isSelected
                    ? 'border-indigo-500 ring-2 ring-indigo-500/25 shadow-sm'
                    : issue.status === 'OPEN' && issue.severity === 'BLOCKER'
                    ? 'border-red-200 hover:border-red-300 shadow-sm'
                    : 'border-slate-200 hover:border-slate-300'
                }`}
              >
                {/* Card Header */}
                <div className="px-4 py-3 flex flex-wrap items-center justify-between gap-2 bg-slate-50/70 border-b border-slate-100">
                  <button
                    type="button"
                    onClick={() => toggleIssue(issue.issue_id)}
                    className="flex flex-wrap items-center gap-2 text-left min-w-0 flex-1"
                  >
                    <span className="text-slate-400 flex-shrink-0">
                      {isExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                    </span>
                    <span className="font-mono text-xs font-bold text-slate-900">
                      {issue.issue_id}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold ${getSeverityBadgeClass(
                        issue.severity
                      )}`}
                    >
                      {t(`tribunal.severity.${issue.severity}`)}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${getIssueStatusBadgeClass(
                        issue.status
                      )}`}
                    >
                      {t(`tribunal.issueStatus.${issue.status}`)}
                    </span>
                    {issue.target_proposal && (
                      <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200 text-[10px] font-semibold">
                        {issue.target_proposal}
                      </span>
                    )}
                    {category && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200 font-mono text-[10px]">
                        <Tag size={10} className="text-slate-400" />
                        {category}
                      </span>
                    )}
                    <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-[10px] font-mono text-slate-500">
                      {t('tribunal.docket.round').replace('{n}', String(issue.round_raised))}
                    </span>
                  </button>

                  <div className="flex items-center gap-2 flex-shrink-0">
                    {issue.raised_by && issue.raised_by.length > 0 && (
                      <span className="hidden sm:inline-flex items-center gap-1 text-[11px] text-slate-500 font-mono">
                        <Users size={11} className="text-slate-400" />
                        {issue.raised_by.join(', ')}
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() => onSelectIssue(issue.issue_id)}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-white hover:bg-indigo-50 text-[11px] font-medium text-indigo-600 border border-slate-200 hover:border-indigo-200 transition-colors"
                    >
                      <Crosshair size={12} />
                      {t('tribunal.ledger.clickToLocate')}
                    </button>
                  </div>
                </div>

                {/* Readable Claim Body */}
                <div className="px-4 py-3 space-y-3">
                  <p className="text-[13px] text-slate-800 leading-relaxed font-medium break-words">
                    {body}
                  </p>

                  {hasDetails && (
                    <div className="flex items-center justify-between">
                      <button
                        type="button"
                        onClick={() => toggleIssue(issue.issue_id)}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-600 hover:text-indigo-800 transition-colors"
                      >
                        {isExpanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                        {isExpanded
                          ? t('tribunal.ledger.collapseDetails')
                          : t('tribunal.ledger.expandDetails')}
                      </button>
                      {!isExpanded && issue.resolution_note && (
                        <span className="text-[11px] text-emerald-700 font-medium truncate max-w-[60%]">
                          ✓ {issue.resolution_note}
                        </span>
                      )}
                    </div>
                  )}

                  {isExpanded && hasDetails && (
                    <div className="space-y-2.5 pt-1">
                      {issue.evidence && (
                        <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 space-y-1.5">
                          <div className="flex items-center gap-1.5 text-[11px] font-bold text-slate-600">
                            <Code2 size={13} className="text-indigo-500" />
                            {t('tribunal.ledger.evidenceTitle')}
                          </div>
                          <div className="text-xs font-mono text-slate-700 leading-relaxed whitespace-pre-wrap break-words bg-white border border-slate-200/80 rounded-lg px-3 py-2">
                            {issue.evidence}
                          </div>
                        </div>
                      )}

                      {issue.resolution_note && (
                        <div className="rounded-xl bg-emerald-50/80 border border-emerald-200 p-3 space-y-1">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-emerald-800">
                              <CheckCircle2 size={13} className="text-emerald-600" />
                              {t('tribunal.ledger.resolutionNote')}
                            </span>
                            {issue.resolved_in_round !== undefined &&
                              issue.resolved_in_round !== null && (
                                <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-mono font-semibold">
                                  {t('tribunal.ledger.resolvedInRound').replace(
                                    '{n}',
                                    String(issue.resolved_in_round)
                                  )}
                                </span>
                              )}
                          </div>
                          <p className="text-xs text-emerald-950 leading-relaxed whitespace-pre-wrap break-words">
                            {issue.resolution_note}
                          </p>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </article>
            );
          })
        )}
      </div>
    </section>
  );
};
