import React, { useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Check,
  Coins,
  FolderOpen,
  Gavel,
  Pause,
  Play,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Terminal,
  X,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import {
  ExecuteVerdictResponse,
  NotifyChannelsResponse,
  TribunalCaseView,
} from '../../../services/tribunalService';
import { formatHitlDecision, getOutcomeTheme } from './tribunalFormatters';

interface GuardrailHeaderProps {
  activeCase: TribunalCaseView;
  sseConnected: boolean;
  actionLoading: string | null;
  executionResult: ExecuteVerdictResponse | null;
  notifyResult: NotifyChannelsResponse | null;
  hitlHighlighted?: boolean;
  onPause: () => void;
  onResume: () => void;
  onForceVerdict: () => void;
  onContinueRound?: (note?: string) => void;
  onResolveHitl: (decision: 'approve' | 'reject' | 'modify', note: string) => void;
  onExecuteVerdict: () => void;
  onNotifyChannels: (channel?: string, chatId?: string) => void;
}

export const GuardrailHeader: React.FC<GuardrailHeaderProps> = ({
  activeCase,
  sseConnected,
  actionLoading,
  executionResult,
  notifyResult,
  hitlHighlighted = false,
  onPause,
  onResume,
  onForceVerdict,
  onContinueRound,
  onResolveHitl,
  onExecuteVerdict,
  onNotifyChannels,
}) => {
  const { t, locale } = useI18n();
  const [hitlNote, setHitlNote] = useState('');
  const [showNotifyOptions, setShowNotifyOptions] = useState(false);
  const [notifyChannel, setNotifyChannel] = useState('');
  const [notifyChatId, setNotifyChatId] = useState('');

  const snapshot = activeCase.snapshot;
  const config = activeCase.config;
  const currentRound = snapshot?.current_round ?? 0;
  const maxRounds = config?.max_rounds ?? 3;
  const totalCostUsd = snapshot?.total_cost_usd ?? activeCase.verdict?.total_cost_usd ?? 0;
  const maxCostUsd = snapshot?.max_cost_usd ?? config?.max_cost_usd ?? 0.5;
  const totalTokens = snapshot?.total_tokens ?? activeCase.verdict?.total_tokens ?? 0;
  const maxTokens = snapshot?.max_tokens ?? config?.max_tokens ?? 80000;
  const approvalRatio = snapshot?.approval_ratio ?? 0;
  const minApprovalRatio = config?.min_approval_ratio ?? 0.75;
  const openBlockers = snapshot?.open_blockers_count ?? activeCase.issues.filter((i) => i.severity === 'BLOCKER' && i.status === 'OPEN').length;
  const warningThreshold = config?.budget_warning_threshold ?? 0.8;

  const isBudgetWarning =
    Boolean(snapshot?.budget_warning) ||
    (maxCostUsd > 0 && totalCostUsd >= maxCostUsd * warningThreshold) ||
    (maxTokens > 0 && totalTokens >= maxTokens * warningThreshold);

  const isPaused = Boolean(snapshot?.paused) || activeCase.stage === 'PAUSED';
  const isFinal = activeCase.stage === 'FINAL_VERDICT' && Boolean(activeCase.verdict);
  const needsHitlResolution =
    (activeCase.verdict?.outcome === 'DEADLOCK' || activeCase.hitl_required) &&
    !activeCase.hitl_decision;

  const stageLabel = t(`tribunal.stage.${activeCase.stage}`);
  const outcomeTheme = activeCase.verdict ? getOutcomeTheme(activeCase.verdict.outcome) : null;
  const outcomeLabel = outcomeTheme
    ? locale === 'zh'
      ? outcomeTheme.zhLabel
      : outcomeTheme.enLabel
    : null;
  const presetKey = `tribunal.preset.${activeCase.preset}`;
  const translatedPreset = t(presetKey);
  const presetLabel = translatedPreset !== presetKey ? translatedPreset : activeCase.preset;

  const getStageBadgeClass = () => {
    if (activeCase.stage === 'FINAL_VERDICT') {
      if (activeCase.verdict?.outcome === 'OVERTURNED') {
        return 'bg-red-50 text-red-600 border-red-200';
      }
      if (activeCase.verdict?.outcome === 'DEADLOCK') {
        return 'bg-purple-50 text-purple-700 border-purple-200';
      }
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    }
    if (isPaused) {
      return 'bg-yellow-50 text-yellow-700 border-yellow-300';
    }
    return 'bg-indigo-50 text-indigo-600 border-indigo-200';
  };

  return (
    <div
      data-testid="tribunal-guardrail-header"
      className="bg-white border-b border-slate-200 px-5 py-3 space-y-2.5 flex-shrink-0"
    >
      {/* Top Row: Case Title, Stage, Controls */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              data-testid="tribunal-stage-badge"
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${getStageBadgeClass()}`}
            >
              <Activity size={13} className={activeCase.running && !isPaused ? 'animate-pulse' : ''} />
              {stageLabel}
            </span>
            {outcomeLabel && outcomeTheme && (
              <span
                data-testid="tribunal-outcome-badge"
                className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold ${outcomeTheme.badgeClass}`}
              >
                <Gavel size={12} />
                {outcomeLabel}
              </span>
            )}
            <span className="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium bg-slate-100 text-slate-600 border border-slate-200">
              {presetLabel}
            </span>
            <span
              data-testid="tribunal-sse-status"
              className={`inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full ${
                sseConnected
                  ? 'bg-green-50 text-green-600 border border-green-200'
                  : 'bg-slate-100 text-slate-500 border border-slate-200'
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  sseConnected ? 'bg-green-600 animate-ping' : 'bg-slate-400'
                }`}
              />
              {sseConnected ? t('tribunal.header.liveStream') : t('tribunal.header.streamIdle')}
            </span>
          </div>
          <h2 className="text-sm font-bold text-slate-800 truncate" title={activeCase.topic}>
            {activeCase.topic}
          </h2>
          <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
            <span className="font-mono">{activeCase.case_id}</span>
            {(activeCase.project_path || activeCase.config?.project_path || activeCase.config?.workspace_path) && (
              <span
                data-testid="tribunal-bound-project-path"
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200 font-mono max-w-[420px] truncate"
                title={
                  activeCase.project_path ||
                  activeCase.config?.project_path ||
                  activeCase.config?.workspace_path ||
                  ''
                }
              >
                <FolderOpen size={11} className="text-indigo-600 flex-shrink-0" />
                {t('tribunal.header.projectPath')}:{' '}
                {activeCase.project_path ||
                  activeCase.config?.project_path ||
                  activeCase.config?.workspace_path}
              </span>
            )}
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2">
          {!isFinal && (
            <>
              <button
                type="button"
                data-testid="tribunal-pause-resume-btn"
                onClick={isPaused ? onResume : onPause}
                disabled={actionLoading === 'pause' || actionLoading === 'resume'}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors disabled:opacity-50 ${
                  isPaused
                    ? 'bg-green-600 hover:bg-green-700 text-white border-green-600'
                    : 'bg-white hover:bg-slate-50 text-slate-700 border-slate-200'
                }`}
              >
                {actionLoading === 'pause' || actionLoading === 'resume' ? (
                  <RefreshCw size={14} className="animate-spin" />
                ) : isPaused ? (
                  <Play size={14} />
                ) : (
                  <Pause size={14} />
                )}
                {isPaused ? t('tribunal.header.resume') : t('tribunal.header.pause')}
              </button>

              <button
                type="button"
                data-testid="tribunal-force-verdict-btn"
                onClick={onForceVerdict}
                disabled={actionLoading === 'force' || Boolean(snapshot?.force_verdict_requested)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-red-600 hover:bg-red-700 text-white transition-colors disabled:opacity-50"
              >
                <Gavel size={14} />
                {actionLoading === 'force'
                  ? t('tribunal.header.forcingVerdict')
                  : t('tribunal.header.forceVerdict')}
              </button>
            </>
          )}

          {activeCase.verdict && (
            <>
              {onContinueRound && !activeCase.running && (
                <button
                  type="button"
                  data-testid="tribunal-continue-round-btn"
                  onClick={() => onContinueRound(hitlNote.trim() || undefined)}
                  disabled={actionLoading === 'continue'}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 text-white transition-colors disabled:opacity-50"
                >
                  {actionLoading === 'continue' ? (
                    <RefreshCw size={14} className="animate-spin" />
                  ) : (
                    <Play size={14} />
                  )}
                  {actionLoading === 'continue'
                    ? t('tribunal.header.continuingRound')
                    : t('tribunal.header.continueRound')}
                </button>
              )}

              <button
                type="button"
                data-testid="tribunal-execute-verdict-btn"
                onClick={onExecuteVerdict}
                disabled={
                  actionLoading === 'execute' ||
                  activeCase.verdict.outcome === 'OVERTURNED' ||
                  needsHitlResolution
                }
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-700 text-white transition-colors disabled:opacity-50"
              >
                {actionLoading === 'execute' ? (
                  <RefreshCw size={14} className="animate-spin" />
                ) : (
                  <Terminal size={14} />
                )}
                {actionLoading === 'execute'
                  ? t('tribunal.header.executing')
                  : t('tribunal.header.executeVerdict')}
              </button>

              <button
                type="button"
                data-testid="tribunal-notify-channel-btn"
                onClick={() =>
                  onNotifyChannels(
                    notifyChannel.trim() || undefined,
                    notifyChatId.trim() || undefined
                  )
                }
                disabled={actionLoading === 'notify'}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-white hover:bg-slate-50 text-indigo-600 border border-indigo-200 transition-colors disabled:opacity-50"
              >
                {actionLoading === 'notify' ? (
                  <RefreshCw size={14} className="animate-spin" />
                ) : (
                  <Send size={14} />
                )}
                {actionLoading === 'notify'
                  ? t('tribunal.header.notifying')
                  : t('tribunal.header.notifyChannel')}
              </button>

              <button
                type="button"
                data-testid="tribunal-notify-options-toggle"
                onClick={() => setShowNotifyOptions((prev) => !prev)}
                title={t('tribunal.header.notifyOptions')}
                className="p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 transition-colors"
              >
                <SlidersHorizontal size={14} />
              </button>
            </>
          )}
        </div>
      </div>

      {/* Optional Channel Target Row */}
      {showNotifyOptions && activeCase.verdict && (
        <div className="flex flex-wrap items-center gap-2 bg-slate-50 border border-slate-200 rounded-lg p-2.5">
          <input
            type="text"
            data-testid="tribunal-notify-channel-input"
            value={notifyChannel}
            onChange={(e) => setNotifyChannel(e.target.value)}
            placeholder={t('tribunal.header.channelPlaceholder')}
            className="text-xs px-2.5 py-1.5 bg-white border border-slate-200 rounded-md text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
          <input
            type="text"
            data-testid="tribunal-notify-chat-input"
            value={notifyChatId}
            onChange={(e) => setNotifyChatId(e.target.value)}
            placeholder={t('tribunal.header.chatIdPlaceholder')}
            className="text-xs px-2.5 py-1.5 bg-white border border-slate-200 rounded-md text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
        </div>
      )}

      {/* 4 Live Metric Cards (compact strip when verdict Hero is already shown) */}
      <div className={`grid grid-cols-2 lg:grid-cols-4 ${isFinal ? 'gap-2' : 'gap-3'}`}>
        {/* 1. Current Round */}
        <div
          data-testid="tribunal-metric-round"
          className={`bg-slate-50 border border-slate-200 rounded-xl flex items-center justify-between ${
            isFinal ? 'px-3 py-1.5' : 'px-3.5 py-2.5'
          }`}
        >
          <div className={isFinal ? 'flex items-baseline gap-2' : ''}>
            <span className="text-[11px] font-medium text-slate-500 block">
              {t('tribunal.header.round')}
            </span>
            <span className={`${isFinal ? 'text-xs' : 'text-base'} font-bold text-slate-800`}>
              {currentRound} / {maxRounds}
            </span>
          </div>
          <RefreshCw size={isFinal ? 14 : 18} className="text-indigo-600" />
        </div>

        {/* 2. Accumulated Cost + 80% Warning Badge */}
        <div
          data-testid="tribunal-metric-cost"
          className={`border rounded-xl flex flex-col justify-between ${
            isFinal ? 'px-3 py-1.5' : 'px-3.5 py-2.5'
          } ${
            isBudgetWarning
              ? 'bg-yellow-50/70 border-yellow-400'
              : 'bg-slate-50 border-slate-200'
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <div className={isFinal ? 'flex items-baseline gap-2 min-w-0' : ''}>
              <span className="text-[11px] font-medium text-slate-500 block flex-shrink-0">
                {t('tribunal.header.cost')}
              </span>
              <span className={`${isFinal ? 'text-xs' : 'text-base'} font-bold text-slate-800 truncate`}>
                ${totalCostUsd.toFixed(4)} / ${maxCostUsd.toFixed(2)}
              </span>
            </div>
            <Coins size={isFinal ? 14 : 18} className={isBudgetWarning ? 'text-yellow-500' : 'text-indigo-600'} />
          </div>
          {!isFinal && (
            <div className="flex items-center justify-between gap-2 mt-1">
              <span className="text-[10px] text-slate-500 font-mono">
                {totalTokens.toLocaleString()} {t('tribunal.header.tokens')}
              </span>
              {isBudgetWarning && (
                <span
                  data-testid="tribunal-budget-warning-badge"
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-yellow-500 text-white text-[10px] font-bold"
                >
                  <AlertTriangle size={10} />
                  {t('tribunal.header.budgetWarning')}
                </span>
              )}
            </div>
          )}
        </div>

        {/* 3. Approval Ratio */}
        <div
          data-testid="tribunal-metric-approval"
          className={`bg-slate-50 border border-slate-200 rounded-xl flex items-center justify-between ${
            isFinal ? 'px-3 py-1.5' : 'px-3.5 py-2.5'
          }`}
        >
          <div className={isFinal ? 'flex items-baseline gap-2' : ''}>
            <span className="text-[11px] font-medium text-slate-500 block">
              {t('tribunal.header.approval')}
            </span>
            <div className="flex items-baseline gap-1.5">
              <span
                className={`${isFinal ? 'text-xs' : 'text-base'} font-bold ${
                  approvalRatio >= minApprovalRatio ? 'text-green-600' : 'text-slate-800'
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
            size={isFinal ? 14 : 18}
            className={approvalRatio >= minApprovalRatio ? 'text-green-600' : 'text-slate-400'}
          />
        </div>

        {/* 4. Open Blockers */}
        <div
          data-testid="tribunal-metric-blockers"
          className={`border rounded-xl flex items-center justify-between ${
            isFinal ? 'px-3 py-1.5' : 'px-3.5 py-2.5'
          } ${
            openBlockers > 0
              ? 'bg-red-50/70 border-red-200'
              : 'bg-slate-50 border-slate-200'
          }`}
        >
          <div className={isFinal ? 'flex items-baseline gap-2' : ''}>
            <span className="text-[11px] font-medium text-slate-500 block">
              {t('tribunal.header.blockers')}
            </span>
            <span
              className={`${isFinal ? 'text-xs' : 'text-base'} font-bold ${
                openBlockers > 0 ? 'text-red-600' : 'text-green-600'
              }`}
            >
              {openBlockers}
            </span>
          </div>
          <ShieldAlert
            size={isFinal ? 14 : 18}
            className={openBlockers > 0 ? 'text-red-600' : 'text-green-600'}
          />
        </div>
      </div>

      {/* DEADLOCK / HITL Resolution Controls */}
      {needsHitlResolution && (
        <div
          id="tribunal-hitl-panel"
          data-testid="tribunal-deadlock-hitl-panel"
          className={`bg-amber-50 border border-amber-300 rounded-xl p-3 flex flex-col lg:flex-row lg:items-center justify-between gap-3 transition-all ${
            hitlHighlighted ? 'ring-2 ring-purple-500 shadow-md' : ''
          }`}
        >
          <div className="flex items-start gap-2.5">
            <ShieldAlert size={18} className="text-yellow-600 flex-shrink-0 mt-0.5" />
            <div>
              <h4 className="text-xs font-bold text-slate-800">{t('tribunal.deadlock.title')}</h4>
              <p className="text-[11px] text-slate-600 mt-0.5">{t('tribunal.deadlock.desc')}</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              data-testid="tribunal-hitl-note-input"
              value={hitlNote}
              onChange={(e) => setHitlNote(e.target.value)}
              placeholder={t('tribunal.deadlock.notePlaceholder')}
              className="text-xs px-2.5 py-1.5 bg-white border border-yellow-300 rounded-lg text-slate-700 w-56 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
            <button
              type="button"
              data-testid="tribunal-hitl-reject-btn"
              onClick={() => onResolveHitl('reject', hitlNote)}
              disabled={actionLoading === 'hitl'}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-red-600 hover:bg-red-700 text-white transition-colors disabled:opacity-50"
            >
              <X size={14} />
              {t('tribunal.deadlock.reject')}
            </button>
            <button
              type="button"
              data-testid="tribunal-hitl-modify-btn"
              onClick={() => onResolveHitl('modify', hitlNote)}
              disabled={actionLoading === 'hitl'}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-yellow-500 hover:bg-yellow-600 text-white transition-colors disabled:opacity-50"
            >
              <Gavel size={14} />
              {t('tribunal.deadlock.modify')}
            </button>
            <button
              type="button"
              data-testid="tribunal-hitl-approve-btn"
              onClick={() => onResolveHitl('approve', hitlNote)}
              disabled={actionLoading === 'hitl'}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-green-600 hover:bg-green-700 text-white transition-colors disabled:opacity-50"
            >
              <Check size={14} />
              {t('tribunal.deadlock.approve')}
            </button>
          </div>
        </div>
      )}

      {activeCase.hitl_decision && (
        <div
          data-testid="tribunal-deadlock-resolved-badge"
          className="bg-green-50 border border-green-200 rounded-lg px-3 py-2 text-xs text-green-700 flex items-center gap-2"
        >
          <Check size={14} />
          <span className="font-semibold">{t('tribunal.deadlock.resolved')}:</span>
          <span className="font-semibold">
            {formatHitlDecision(String(activeCase.hitl_decision.decision || ''), locale)}
          </span>
          {activeCase.hitl_decision.note && (
            <span className="text-slate-600">— {String(activeCase.hitl_decision.note)}</span>
          )}
        </div>
      )}

      {/* Execute / Notify Feedback Cards */}
      {executionResult && (
        <div
          data-testid="tribunal-execute-result"
          className={`rounded-lg border px-3 py-2 text-xs space-y-1 ${
            executionResult.action_required
              ? 'bg-yellow-50 border-yellow-200 text-yellow-800'
              : 'bg-indigo-50 border-indigo-200 text-indigo-800'
          }`}
        >
          <div className="font-semibold">
            {executionResult.action_required
              ? t('tribunal.result.actionRequired')
              : executionResult.status === 'queued'
              ? t('tribunal.result.queued')
              : t('tribunal.result.executed')}
          </div>
          {executionResult.output && (
            <p className="text-[11px] font-mono whitespace-pre-wrap text-slate-700">
              {executionResult.output}
            </p>
          )}
        </div>
      )}

      {notifyResult && (
        <div
          data-testid="tribunal-notify-result"
          className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs space-y-1.5"
        >
          <div className="flex items-center justify-between font-semibold text-slate-700">
            <span>
              {notifyResult.sent
                ? t('tribunal.result.notifySuccess')
                : t('tribunal.result.notifyEmpty')}
            </span>
            <span className="text-[11px] font-normal text-slate-500">{notifyResult.message}</span>
          </div>
          {notifyResult.results && notifyResult.results.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {notifyResult.results.map((r, idx) => (
                <span
                  key={`${r.channel}-${idx}`}
                  className={`px-2 py-0.5 rounded text-[11px] border ${
                    r.ok
                      ? 'bg-green-50 text-green-700 border-green-200'
                      : 'bg-red-50 text-red-700 border-red-200'
                  }`}
                >
                  {r.channel}: {r.detail}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
