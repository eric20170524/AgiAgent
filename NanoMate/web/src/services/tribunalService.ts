/**
 * NanoMate Tribunal API Client & SSE Stream Helper
 *
 * 与后端 /api/v1/tribunal/* 接口及 SSE 事件流通信
 */

import { ApiError } from './nanobotService';

// @ts-ignore
const API_BASE_URL = typeof __API_BASE_URL__ !== 'undefined' ? __API_BASE_URL__ : '/api';

// ============== Enums & Literal Types ==============

export type VoteType = 'APPROVE' | 'CONDITIONAL' | 'REJECT';
export type Severity = 'BLOCKER' | 'MAJOR' | 'MINOR';
export type IssueStatus = 'OPEN' | 'RESOLVED' | 'INVALIDATED';
export type VerdictOutcome = 'SURVIVED' | 'MODIFIED' | 'OVERTURNED' | 'DEADLOCK';
export type SeatRole = 'CHAIR' | 'PROPOSER' | 'CRITIC';
export type TribunalStage =
  | 'OPENING'
  | 'PROPOSAL'
  | 'CRITIQUE'
  | 'GATE_EVAL'
  | 'REBUTTAL'
  | 'STEELMAN'
  | 'FINAL_VERDICT'
  | 'PAUSED'
  | 'ESCALATED';
export type SeatState = 'IDLE' | 'THINKING' | 'VOTED' | 'FAILED' | 'DEFECTED';

// ============== Core Schema Interfaces ==============

export interface CritiqueIssue {
  issue_id: string;
  target_proposal: string;
  severity: Severity;
  claim: string;
  evidence: string;
  status: IssueStatus;
  round_raised: number;
  raised_by: string[];
  resolution_note?: string | null;
  resolved_in_round?: number | null;
}

export interface ProposalSubmission {
  proposal_id: string;
  seat_id: string;
  round_num: number;
  anon_id?: string | null;
  title: string;
  content: string;
  patch_notes: Array<string | Record<string, any>>;
  defected_to?: string | null;
  evidence_refs: string[];
  word_count: number;
  reasoning?: string | null;
  cost_usd: number;
  tokens_used: number;
  latency_ms: number;
}

export interface CriticSubmission {
  seat_id: string;
  round_num: number;
  vote: VoteType;
  score: number;
  preferred_proposal: string;
  issues: CritiqueIssue[];
  vote_change_justification?: string | null;
  reasoning?: string | null;
  tool_evidence_logs: string[];
  cost_usd: number;
  tokens_used: number;
  latency_ms: number;
}

export interface FramedBrief {
  case_id: string;
  raw_topic: string;
  neutral_question: string;
  decision_boundaries: string[];
  hard_constraints: string[];
  evaluation_criteria: string[];
  workspace_context_summary: string;
  precedent_hints: Array<Record<string, any> | string>;
}

export interface SeatAssignment {
  seat_id: string;
  role: SeatRole;
  provider_name: string;
  model: string;
  family: string;
  fallback_chain: Array<Record<string, string> | string>;
  weight: number;
  state: SeatState;
  cost_usd: number;
  tokens_used: number;
  latency_ms: number;
  fallback_used?: boolean;
  last_error?: string | null;
  persona?: string | null;
  assigned_tier?: string | null;
  allowed_tools?: string[];
}

export interface SeatModelSpec {
  provider_name: string;
  model: string;
  family?: string | null;
}

export interface TribunalConfig {
  preset: string;
  num_proposers: number;
  num_critics: number;
  max_rounds: number;
  max_cost_usd: number;
  max_tokens: number;
  max_duration_sec: number;
  min_approval_ratio: number;
  max_open_blockers: number;
  patience_rounds: number;
  budget_warning_threshold: number;
  r1_word_limit: number;
  rebuttal_word_limit: number;
  enable_fast_path: boolean;
  enable_steelman: boolean;
  enable_prescan: boolean;
  seat_weights: Record<string, number>;
  project_path?: string | null;
  workspace_path?: string | null;
  role_overrides?: Record<string, SeatModelSpec>;
  seat_overrides?: Record<string, SeatModelSpec>;
  hitl_escalation: boolean;
}

export interface TribunalStateSnapshot {
  case_id: string;
  stage: TribunalStage;
  current_round: number;
  total_cost_usd: number;
  total_tokens: number;
  elapsed_sec: number;
  approval_ratio: number;
  open_blockers_count: number;
  approval_history: number[];
  blocker_history: number[];
  budget_warning: boolean;
  max_cost_usd: number;
  max_tokens: number;
  paused: boolean;
  force_verdict_requested: boolean;
  stop_reason?: string | null;
}

export interface VerdictIdentityEntry {
  seat_id?: string;
  role?: string;
  provider_name?: string;
  provider?: string;
  model?: string;
  family?: string;
}

export interface VerdictCostItem {
  seat_id?: string;
  role?: string;
  provider_name?: string;
  provider?: string;
  model?: string;
  cost_usd?: number;
  tokens_used?: number;
  latency_ms?: number;
}

export interface VerdictReport {
  case_id: string;
  topic: string;
  outcome: VerdictOutcome;
  stop_reason: string;
  winning_proposal_id?: string | null;
  winning_proposal_summary: string;
  recommended_plan: string;
  steelman_notes?: string | null;
  dissenting_opinions: string[];
  residual_risks: string[];
  resolved_issues: CritiqueIssue[];
  open_issues: CritiqueIssue[];
  identity_reveal: Record<string, VerdictIdentityEntry>;
  total_rounds: number;
  total_cost_usd: number;
  total_tokens: number;
  elapsed_sec: number;
  cost_breakdown: VerdictCostItem[];
  hitl_required: boolean;
  hitl_reason?: string | null;
  created_at: string;
}

export interface BoardEvent {
  seq: number;
  ts: string;
  case_id: string;
  stage: TribunalStage;
  event_type: string;
  round?: number | null;
  seat_id?: string | null;
  anon_id?: string | null;
  provider?: string | null;
  model?: string | null;
  cost_usd: number;
  tokens_used: number;
  payload: Record<string, any>;
}

export interface JudgeIntervention {
  note?: string;
  veto_proposal_id?: string | null;
  ts?: string;
  [key: string]: any;
}

export interface TribunalCaseView {
  case_id: string;
  topic: string;
  preset: string;
  stage: TribunalStage;
  config: TribunalConfig;
  brief: FramedBrief | null;
  roster: SeatAssignment[];
  anonymization_map: Record<string, string>;
  proposals: ProposalSubmission[];
  critiques: CriticSubmission[];
  issues: CritiqueIssue[];
  snapshot: TribunalStateSnapshot | null;
  verdict: VerdictReport | null;
  judge_interventions: JudgeIntervention[];
  vetoed_proposals: string[];
  hitl_decision: Record<string, any> | null;
  audit_notes: string[];
  created_at: string;
  updated_at: string;
  identity_revealed: boolean;
  running: boolean;
  hitl_required: boolean;
  project_path?: string | null;
  events: BoardEvent[];
}

export interface TribunalCaseSummary {
  case_id: string;
  topic: string;
  preset: string;
  stage: TribunalStage;
  status?: string;
  outcome: VerdictOutcome | string | null;
  verdict_summary?: string | null;
  recommended_winner?: string | null;
  stop_reason?: string | null;
  current_round: number;
  max_rounds: number;
  total_cost_usd: number;
  max_cost_usd: number;
  total_tokens: number;
  approval_ratio: number;
  open_blockers_count: number;
  paused: boolean;
  running?: boolean;
  hitl_required: boolean;
  hitl_decision?: {
    decision?: string;
    note?: string | null;
    selected_proposal_id?: string | null;
    resolved_at?: string;
  } | null;
  project_path?: string | null;
  created_at: string;
  updated_at: string;
}

export interface TribunalPresetGroup {
  group_id: string;
  group_label: string;
  group_label_en?: string;
}

export interface CriticSeatSpec {
  id: string;
  label?: string;
  persona?: string;
  assigned_tier?: string | null;
  tools?: string[];
}

export interface HydratedRoutingConfig {
  axis1_container?: string | null;
  axis2_monetization?: string | null;
  axis3_topology?: string | null;
  priority_stack?: string[];
  threshold_slots?: Record<string, any>;
}

export interface WaiverRuleSpec {
  trigger: string;
  required_compensations: string[];
}

export interface TribunalPresetItem {
  name: string;
  title: string;
  description: string;
  focus_areas: string[];
  config: TribunalConfig;
  group_id?: string;
  group_label?: string;
  display_label?: string;
  title_en?: string;
  ui_hint?: string;
  blocker_redlines?: string[];
  hydrated_routing?: HydratedRoutingConfig | null;
  waiver_rules?: WaiverRuleSpec[];
  critic_seats?: CriticSeatSpec[];
}

export interface TribunalProviderItem {
  provider_name: string;
  display_name: string;
  model: string;
  available_models?: string[];
  family: string;
  is_gateway: boolean;
  is_local: boolean;
  is_cli?: boolean;
  available?: boolean;
  headless_ready?: boolean;
  cli_path?: string | null;
  api_base: string | null;
  status_detail?: string;
  install_hint?: string | null;
}

export interface ValidateProjectPathResponse {
  valid: boolean;
  resolved_path: string;
  entry_count: number;
  sample_entries: string[];
  error?: string | null;
}

export interface BrowseDirectoryResponse {
  status: 'success' | 'cancelled' | 'unsupported';
  path?: string | null;
  error?: string;
}

export interface DeleteCaseResponse {
  deleted: boolean;
  case_id: string;
}

export interface PrecedentItem {
  case_id: string;
  topic: string;
  outcome: string;
  score: number;
  summary: string;
  metadata: Record<string, any>;
}

// ============== Request & Response Payloads ==============

export interface CreateCaseRequest {
  topic: string;
  preset?: string;
  config_overrides?: Partial<TribunalConfig>;
  project_path?: string;
  workspace_path?: string;
  role_overrides?: Record<string, SeatModelSpec>;
  seat_overrides?: Record<string, SeatModelSpec>;
  auto_start?: boolean;
}

export interface InterveneRequest {
  note: string;
  veto_proposal_id?: string | null;
}

export interface HotSwapModelRequest {
  provider_name: string;
  model: string;
}

export interface HitlResolveRequest {
  decision: 'approve' | 'reject' | 'modify';
  note?: string;
  selected_proposal_id?: string;
}

export interface ContinueRoundsRequest {
  additional_rounds?: number;
  max_cost_usd?: number;
  max_duration_sec?: number;
  max_tokens?: number;
  rebuttal_word_limit?: number;
  patience_rounds?: number;
  language?: string;
  note?: string;
}

export interface ExecuteVerdictRequest {
  session_id?: string;
  extra_instruction?: string;
}

export interface ExecuteVerdictResponse {
  case_id: string;
  status: 'executed' | 'action_required' | 'queued';
  session_id: string;
  output: string;
  action_required: boolean;
}

export interface NotifyChannelsRequest {
  channel?: string;
  chat_id?: string;
}

export interface NotifyChannelResult {
  channel: string;
  ok: boolean;
  detail: string;
}

export interface NotifyChannelsResponse {
  case_id: string;
  sent: boolean;
  summary_card: string;
  results: NotifyChannelResult[];
  message: string;
}

export interface EscalateHitlRequest {
  action_text: string;
  session_id?: string;
  context?: Record<string, any>;
  task_id?: string;
  project_path?: string;
  workspace_path?: string;
}

export interface EscalateHitlResponse {
  case_id: string;
  risk_level: 'HIGH' | 'MEDIUM' | 'LOW';
  recommendation: VoteType;
  summary: string;
  approval_ratio: number;
  open_blockers_count: number;
  issues: CritiqueIssue[];
  case: TribunalCaseView;
}

export interface CaseEventHandlers {
  onEvent: (event: BoardEvent) => void;
  onOpen?: () => void;
  onError?: (err: Event) => void;
  onComplete?: () => void;
}

export interface CaseEventSubscription {
  close: () => void;
}

// ============== HTTP Helper ==============

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    ...options,
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new ApiError(
      errorData.detail || errorData.message || `API Error: ${response.statusText}`,
      response.status,
      errorData.code
    );
  }

  return (await response.json()) as T;
}

// ============== Tribunal REST & SSE Client ==============

export const tribunalApi = {
  listPresets: (): Promise<{
    presets: TribunalPresetItem[];
    groups?: TribunalPresetGroup[];
  }> => {
    return request<{
      presets: TribunalPresetItem[];
      groups?: TribunalPresetGroup[];
    }>('/v1/tribunal/presets');
  },

  listProviders: (): Promise<{
    providers: TribunalProviderItem[];
    default_models: Record<string, string>;
  }> => {
    return request<{
      providers: TribunalProviderItem[];
      default_models: Record<string, string>;
    }>('/v1/tribunal/providers');
  },

  searchPrecedents: (
    topic: string,
    topK: number = 3
  ): Promise<{ precedents: PrecedentItem[] }> => {
    const search = new URLSearchParams({
      topic,
      top_k: String(topK),
    });
    return request<{ precedents: PrecedentItem[] }>(
      `/v1/tribunal/precedents?${search.toString()}`
    );
  },

  listCases: (): Promise<{ cases: TribunalCaseSummary[] }> => {
    return request<{ cases: TribunalCaseSummary[] }>('/v1/tribunal/cases');
  },

  createCase: (payload: CreateCaseRequest): Promise<TribunalCaseView> => {
    return request<TribunalCaseView>('/v1/tribunal/cases', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  getCase: (caseId: string): Promise<TribunalCaseView> => {
    return request<TribunalCaseView>(
      `/v1/tribunal/cases/${encodeURIComponent(caseId)}`
    );
  },

  deleteCase: (caseId: string): Promise<DeleteCaseResponse> => {
    return request<DeleteCaseResponse>(
      `/v1/tribunal/cases/${encodeURIComponent(caseId)}`,
      { method: 'DELETE' }
    );
  },

  validateProjectPath: (path: string): Promise<ValidateProjectPathResponse> => {
    return request<ValidateProjectPathResponse>(
      '/v1/tribunal/validate-project-path',
      {
        method: 'POST',
        body: JSON.stringify({ path }),
      }
    );
  },

  browseDirectory: (initialDir?: string): Promise<BrowseDirectoryResponse> => {
    return request<BrowseDirectoryResponse>('/v1/tribunal/browse-directory', {
      method: 'POST',
      body: JSON.stringify({ initial_dir: initialDir || null }),
    });
  },

  pauseCase: (
    caseId: string
  ): Promise<{ case_id: string; paused: boolean; stage: TribunalStage }> => {
    return request<{ case_id: string; paused: boolean; stage: TribunalStage }>(
      `/v1/tribunal/cases/${encodeURIComponent(caseId)}/pause`,
      { method: 'POST' }
    );
  },

  resumeCase: (
    caseId: string
  ): Promise<{ case_id: string; paused: boolean; stage: TribunalStage }> => {
    return request<{ case_id: string; paused: boolean; stage: TribunalStage }>(
      `/v1/tribunal/cases/${encodeURIComponent(caseId)}/resume`,
      { method: 'POST' }
    );
  },

  continueCase: (
    caseId: string,
    payload: ContinueRoundsRequest = {}
  ): Promise<TribunalCaseView> => {
    return request<TribunalCaseView>(
      `/v1/tribunal/cases/${encodeURIComponent(caseId)}/continue`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  },

  forceVerdict: (
    caseId: string
  ): Promise<{ case_id: string; force_verdict_requested: boolean; stage: TribunalStage }> => {
    return request<{
      case_id: string;
      force_verdict_requested: boolean;
      stage: TribunalStage;
    }>(`/v1/tribunal/cases/${encodeURIComponent(caseId)}/force-verdict`, {
      method: 'POST',
    });
  },

  intervene: (
    caseId: string,
    payload: InterveneRequest
  ): Promise<{
    case_id: string;
    accepted: boolean;
    intervention: JudgeIntervention;
    case: TribunalCaseView;
  }> => {
    return request<{
      case_id: string;
      accepted: boolean;
      intervention: JudgeIntervention;
      case: TribunalCaseView;
    }>(`/v1/tribunal/cases/${encodeURIComponent(caseId)}/intervene`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  hotSwapSeatModel: (
    caseId: string,
    seatId: string,
    payload: HotSwapModelRequest
  ): Promise<{ case_id: string; seat: SeatAssignment }> => {
    return request<{ case_id: string; seat: SeatAssignment }>(
      `/v1/tribunal/cases/${encodeURIComponent(caseId)}/seats/${encodeURIComponent(seatId)}/model`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  },

  resolveDeadlockHitl: (
    caseId: string,
    payload: HitlResolveRequest
  ): Promise<{
    case_id: string;
    decision: string;
    verdict: VerdictReport;
    case: TribunalCaseView;
  }> => {
    return request<{
      case_id: string;
      decision: string;
      verdict: VerdictReport;
      case: TribunalCaseView;
    }>(`/v1/tribunal/cases/${encodeURIComponent(caseId)}/hitl-resolve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  executeVerdict: (
    caseId: string,
    payload: ExecuteVerdictRequest = {}
  ): Promise<ExecuteVerdictResponse> => {
    return request<ExecuteVerdictResponse>(
      `/v1/tribunal/cases/${encodeURIComponent(caseId)}/execute`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  },

  notifyChannels: (
    caseId: string,
    payload: NotifyChannelsRequest = {}
  ): Promise<NotifyChannelsResponse> => {
    return request<NotifyChannelsResponse>(
      `/v1/tribunal/cases/${encodeURIComponent(caseId)}/notify`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  },

  escalateHitl: (payload: EscalateHitlRequest): Promise<EscalateHitlResponse> => {
    return request<EscalateHitlResponse>('/v1/tribunal/escalate-hitl', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  subscribeCaseEvents: (
    caseId: string,
    sinceSeq: number = 0,
    handlers: CaseEventHandlers
  ): CaseEventSubscription => {
    const url = `${API_BASE_URL}/v1/tribunal/cases/${encodeURIComponent(caseId)}/events?since_seq=${Math.max(0, sinceSeq)}`;
    const es = new EventSource(url);
    let closed = false;
    let sawTerminalVerdict = false;

    es.onopen = () => {
      if (!closed) {
        handlers.onOpen?.();
      }
    };

    es.onmessage = (messageEvent: MessageEvent) => {
      if (closed || !messageEvent.data) {
        return;
      }
      try {
        const parsed = JSON.parse(messageEvent.data) as BoardEvent;
        handlers.onEvent(parsed);
        if (parsed.stage === 'FINAL_VERDICT') {
          sawTerminalVerdict = true;
        }
      } catch (err) {
        console.error('Failed to parse Tribunal SSE event:', err);
      }
    };

    es.onerror = (err: Event) => {
      if (closed) {
        return;
      }
      if (sawTerminalVerdict) {
        closed = true;
        es.close();
        handlers.onComplete?.();
        return;
      }
      handlers.onError?.(err);
    };

    return {
      close: () => {
        if (!closed) {
          closed = true;
          es.close();
        }
      },
    };
  },
};
