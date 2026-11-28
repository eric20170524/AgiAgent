import {
  IssueStatus,
  Severity,
  TribunalStage,
  VerdictOutcome,
} from '../../../services/tribunalService';

export interface OutcomeTheme {
  key: 'approved' | 'conditional' | 'deadlock' | 'rejected';
  bannerBg: string;
  borderColor: string;
  accentBar: string;
  badgeClass: string;
  titleColor: string;
  zhLabel: string;
  enLabel: string;
}

export function getOutcomeTheme(outcome?: string | null): OutcomeTheme {
  const normalized = (outcome || '').toUpperCase();
  if (normalized === 'SURVIVED' || normalized === 'APPROVED') {
    return {
      key: 'approved',
      bannerBg: 'bg-gradient-to-br from-emerald-50 via-white to-green-50/70',
      borderColor: 'border-emerald-300',
      accentBar: 'bg-emerald-500',
      badgeClass: 'bg-emerald-600 text-white shadow-sm',
      titleColor: 'text-emerald-900',
      zhLabel: '通过 (APPROVED)',
      enLabel: 'APPROVED (SURVIVED)',
    };
  }
  if (normalized === 'MODIFIED' || normalized === 'CONDITIONAL') {
    return {
      key: 'conditional',
      bannerBg: 'bg-gradient-to-br from-amber-50 via-white to-yellow-50/70',
      borderColor: 'border-amber-300',
      accentBar: 'bg-amber-500',
      badgeClass: 'bg-amber-500 text-white shadow-sm',
      titleColor: 'text-amber-900',
      zhLabel: '附条件通过 (CONDITIONAL)',
      enLabel: 'CONDITIONAL (MODIFIED)',
    };
  }
  if (normalized === 'OVERTURNED' || normalized === 'REJECTED') {
    return {
      key: 'rejected',
      bannerBg: 'bg-gradient-to-br from-rose-50 via-white to-red-50/70',
      borderColor: 'border-red-300',
      accentBar: 'bg-red-600',
      badgeClass: 'bg-red-600 text-white shadow-sm',
      titleColor: 'text-red-900',
      zhLabel: '驳回 (REJECTED)',
      enLabel: 'REJECTED (OVERTURNED)',
    };
  }
  return {
    key: 'deadlock',
    bannerBg: 'bg-gradient-to-br from-purple-50 via-white to-orange-50/80',
    borderColor: 'border-purple-300',
    accentBar: 'bg-gradient-to-r from-purple-600 to-orange-500',
    badgeClass: 'bg-gradient-to-r from-purple-600 to-orange-500 text-white shadow-sm',
    titleColor: 'text-purple-950',
    zhLabel: '意见僵持·待拍板 (DEADLOCK)',
    enLabel: 'DEADLOCK — DECISION NEEDED',
  };
}

export function formatLatency(ms?: number | null): string {
  if (!ms || ms <= 0) return '';
  if (ms >= 60000) {
    const mins = Math.floor(ms / 60000);
    const secs = Math.round((ms % 60000) / 1000);
    return `${mins}m${secs}s`;
  }
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(1)}s`;
  }
  return `${Math.round(ms)}ms`;
}

export function formatDuration(sec?: number | null, locale: 'zh' | 'en' = 'zh'): string {
  if (sec === undefined || sec === null || Number.isNaN(sec)) return '-';
  if (sec >= 60) {
    const mins = Math.floor(sec / 60);
    const rem = Math.round(sec % 60);
    return locale === 'zh' ? `${mins}分${rem}秒` : `${mins}m ${rem}s`;
  }
  return `${sec.toFixed(1)}s`;
}

export function formatStopReason(reason?: string | null, locale: 'zh' | 'en' = 'zh'): string {
  if (!reason) return '-';
  const raw = String(reason).trim();
  const detailMatch = raw.match(/\(([^)]+)\)/);
  const detail = detailMatch ? ` (${detailMatch[1]})` : '';
  const upper = raw.toUpperCase();

  if (locale !== 'zh') {
    return raw;
  }
  if (upper.startsWith('WALL_CLOCK_TIMEOUT')) {
    return `评审超时熔断${detail}`;
  }
  if (upper.startsWith('TOKEN_CAP_REACHED')) {
    return `达到 Token 上限熔断${detail}`;
  }
  if (upper.startsWith('BUDGET_EXCEEDED') || upper.startsWith('COST_CAP')) {
    return `达到费用熔断上限${detail}`;
  }
  if (upper.startsWith('CONSENSUS') || upper.startsWith('CONVERGED') || upper.startsWith('APPROVED')) {
    return `达成收敛共识${detail}`;
  }
  if (upper.startsWith('MAX_ROUNDS')) {
    return `达到最大博弈轮次${detail}`;
  }
  if (upper.startsWith('FORCE_VERDICT')) {
    return `人工强制收敛${detail}`;
  }
  if (upper.startsWith('PATIENCE') || upper.startsWith('STAGNATION') || upper.startsWith('NO_PROGRESS')) {
    return `连续轮次无收敛进展${detail}`;
  }
  if (upper.startsWith('HITL') || upper.startsWith('ESCALAT')) {
    return `触发人工复核门禁${detail}`;
  }
  if (upper.startsWith('FAST_PATH')) {
    return `快速通道直接收敛${detail}`;
  }
  return raw;
}

export function formatEventType(eventType?: string | null, locale: 'zh' | 'en' = 'zh'): string {
  if (!eventType) return '';
  const upper = eventType.toUpperCase();
  if (locale !== 'zh') return upper;
  const map: Record<string, string> = {
    OPENING: '阶段 0 框定',
    PROPOSAL: '提交提案',
    CRITIQUE: '红队质询',
    GATE_EVAL: '收敛门禁判定',
    REBUTTAL: '定向补丁答辩',
    STEELMAN: '反共识压力推演',
    FINAL_VERDICT: '终审决策',
    PAUSED: '暂停评审',
    RESUMED: '恢复评审',
    ESCALATED: '人工升级介入',
    FORCE_VERDICT: '强制收敛',
    SEAT_HOT_SWAP: '席位热切换',
    SEAT_FALLBACK: '备选模型回退',
    SEAT_FAILED: '席位调用异常',
  };
  return map[upper] || eventType;
}

export function formatShortStage(stage?: TribunalStage | string | null, locale: 'zh' | 'en' = 'zh'): string {
  if (!stage) return '';
  const upper = String(stage).toUpperCase();
  if (locale !== 'zh') return upper;
  const map: Record<string, string> = {
    OPENING: '框定中',
    PROPOSAL: '提案中',
    CRITIQUE: '质询中',
    GATE_EVAL: '门禁判定',
    REBUTTAL: '答辩修订',
    STEELMAN: '压力推演',
    FINAL_VERDICT: '已出结论',
    PAUSED: '已暂停',
    ESCALATED: '待人工复核',
  };
  return map[upper] || upper;
}

export function formatShortOutcome(outcome?: VerdictOutcome | string | null, locale: 'zh' | 'en' = 'zh'): string {
  if (!outcome) return '';
  const theme = getOutcomeTheme(outcome);
  return locale === 'zh' ? theme.zhLabel : theme.enLabel;
}

export function formatHitlDecision(decision?: string | null, locale: 'zh' | 'en' = 'zh'): string {
  const upper = (decision || '').toUpperCase();
  if (locale !== 'zh') return upper;
  if (upper === 'APPROVE') return '批准采纳 (APPROVE)';
  if (upper === 'MODIFY') return '附条件修订通过 (MODIFY)';
  if (upper === 'REJECT') return '驳回方案 (REJECT)';
  return upper;
}

export function extractIssueCategory(claim: string): { category: string | null; body: string } {
  if (!claim) return { category: null, body: '' };
  const bracketMatch = claim.match(/^\[([A-Za-z0-9_.\-/]+)\]\s*(.+)$/s);
  if (bracketMatch) {
    return { category: bracketMatch[1], body: bracketMatch[2].trim() };
  }
  const colonMatch = claim.match(/^([A-Z][A-Z0-9_]{2,28})\s*[:：]\s*(.+)$/s);
  if (colonMatch) {
    return { category: colonMatch[1], body: colonMatch[2].trim() };
  }
  return { category: null, body: claim.trim() };
}

export function buildPreviewText(text?: string | null, maxLen: number = 160): string {
  if (!text) return '';
  const cleaned = text
    .replace(/```[\s\S]*?```/g, ' [代码片段] ')
    .replace(/[#>*`]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
  if (cleaned.length <= maxLen) return cleaned;
  return `${cleaned.slice(0, maxLen).trim()}…`;
}

export function getSeverityBadgeClass(severity: Severity): string {
  switch (severity) {
    case 'BLOCKER':
      return 'bg-red-600 text-white';
    case 'MAJOR':
      return 'bg-amber-500 text-white';
    case 'MINOR':
    default:
      return 'bg-slate-200 text-slate-700';
  }
}

export function getIssueStatusBadgeClass(status: IssueStatus): string {
  switch (status) {
    case 'RESOLVED':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    case 'INVALIDATED':
      return 'bg-slate-100 text-slate-500 border-slate-200 line-through';
    case 'OPEN':
    default:
      return 'bg-red-50 text-red-700 border-red-200';
  }
}

export function formatLocalDateTime(iso?: string | null): string {
  if (!iso) return '-';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const pad = (n: number) => String(n).padStart(2, '0');
  const y = d.getFullYear();
  const m = pad(d.getMonth() + 1);
  const day = pad(d.getDate());
  const hh = pad(d.getHours());
  const mm = pad(d.getMinutes());
  return `${y}-${m}-${day} ${hh}:${mm}`;
}

export type HistoryOutcomeBucket = 'ALL' | 'APPROVED' | 'CONDITIONAL' | 'DEADLOCK' | 'REJECTED' | 'RUNNING';

export function classifyHistoryOutcome(
  outcome?: string | null,
  stage?: string | null,
  running?: boolean
): Exclude<HistoryOutcomeBucket, 'ALL'> {
  const norm = (outcome || '').toUpperCase();
  if (norm === 'SURVIVED' || norm === 'APPROVED') return 'APPROVED';
  if (norm === 'MODIFIED' || norm === 'CONDITIONAL') return 'CONDITIONAL';
  if (norm === 'OVERTURNED' || norm === 'REJECTED') return 'REJECTED';
  if (norm === 'DEADLOCK') return 'DEADLOCK';
  if (running || (stage && stage !== 'FINAL_VERDICT')) return 'RUNNING';
  return 'RUNNING';
}

