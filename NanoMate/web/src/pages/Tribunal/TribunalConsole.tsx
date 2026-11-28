import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  ChevronDown,
  Cpu,
  FolderOpen,
  History,
  LayoutGrid,
  ListChecks,
  Loader2,
  Maximize2,
  Play,
  Plus,
  RefreshCw,
  Scale,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { useI18n } from '../../i18n';
import { ApiError } from '../../services/nanobotService';
import {
  BoardEvent,
  CriticSeatSpec,
  ExecuteVerdictResponse,
  NotifyChannelsResponse,
  PrecedentItem,
  SeatModelSpec,
  TribunalCaseSummary,
  TribunalCaseView,
  TribunalPresetGroup,
  TribunalPresetItem,
  TribunalProviderItem,
  ValidateProjectPathResponse,
  tribunalApi,
} from '../../services/tribunalService';
import { GuardrailHeader } from './components/GuardrailHeader';
import { HistoryDrawer } from './components/HistoryDrawer';
import { IssueLedgerModal } from './components/IssueLedgerModal';
import { IssueLedgerPanel } from './components/IssueLedgerPanel';
import { LiveDocketStream } from './components/LiveDocketStream';
import { RosterAndLedgerPanel } from './components/RosterAndLedgerPanel';
import { VerdictHeroCard } from './components/VerdictHeroCard';
import {
  classifyHistoryOutcome,
  formatShortOutcome,
} from './components/tribunalFormatters';

interface TribunalConsoleProps {
  externalCaseId?: string | null;
  onExternalCaseHandled?: () => void;
}

type SeatDraft = { provider_name: string; model: string };
type DomainFilter = 'all' | 'engineering' | 'game';
const MAX_ROLE_SEATS = 4;

const PRESET_GROUP_ORDER = [
  'engineering_ops',
  'game_genre_gdd',
  'game_specialized_gate',
] as const;

const FALLBACK_PRESET_CATALOG: Record<string, string[]> = {
  engineering_ops: ['default', 'architecture_review', 'high_risk_ops', 'tech_selection'],
  game_genre_gdd: [
    'game_minigame_hybrid',
    'game_indie_buyout',
    'game_live_gaas',
    'game_multiplayer_pvp',
    'game_aaa_production',
  ],
  game_specialized_gate: [
    'game_economy_numeric',
    'game_level_performance',
    'game_compliance_ai_gate',
  ],
};

const isGroupInDomain = (groupId: string, domain: DomainFilter): boolean => {
  if (domain === 'engineering') return groupId === 'engineering_ops';
  if (domain === 'game') return groupId !== 'engineering_ops';
  return true;
};

const createEmptySeatDraft = (): SeatDraft => ({ provider_name: '', model: '' });

const resizeSeatDrafts = (prev: SeatDraft[], targetCount: number): SeatDraft[] => {
  const clamped = Math.min(MAX_ROLE_SEATS, Math.max(1, targetCount));
  return Array.from({ length: clamped }, (_, idx) =>
    prev[idx] ? { ...prev[idx] } : createEmptySeatDraft()
  );
};

export const TribunalConsole: React.FC<TribunalConsoleProps> = ({
  externalCaseId,
  onExternalCaseHandled,
}) => {
  const { t, locale } = useI18n();

  // Reference metadata
  const [presets, setPresets] = useState<TribunalPresetItem[]>([]);
  const [presetGroups, setPresetGroups] = useState<TribunalPresetGroup[]>([]);
  const [providers, setProviders] = useState<TribunalProviderItem[]>([]);
  const [defaultModels, setDefaultModels] = useState<Record<string, string>>({});

  // Case list & active case
  const [cases, setCases] = useState<TribunalCaseSummary[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [activeCase, setActiveCase] = useState<TribunalCaseView | null>(null);
  const [loadingCase, setLoadingCase] = useState(false);
  const [sseConnected, setSseConnected] = useState(false);

  // Launcher drawer
  const [launcherOpen, setLauncherOpen] = useState(false);
  const [topic, setTopic] = useState('');
  const [domainFilter, setDomainFilter] = useState<DomainFilter>('all');
  const [preset, setPreset] = useState('default');
  const [maxRounds, setMaxRounds] = useState('3');
  const [maxCostUsd, setMaxCostUsd] = useState('0.50');
  const [minApprovalRatio, setMinApprovalRatio] = useState('0.75');
  const [workspacePath, setWorkspacePath] = useState<string>(() => {
    try {
      return localStorage.getItem('nanomate_tribunal_project_path') || '';
    } catch {
      return '';
    }
  });
  const [validatingPath, setValidatingPath] = useState(false);
  const [pathValidation, setPathValidation] = useState<ValidateProjectPathResponse | null>(null);
  const [browsingDir, setBrowsingDir] = useState(false);
  const [chairConfig, setChairConfig] = useState<SeatDraft>(createEmptySeatDraft);
  const [proposerSeats, setProposerSeats] = useState<SeatDraft[]>([
    createEmptySeatDraft(),
    createEmptySeatDraft(),
  ]);
  const [criticSeats, setCriticSeats] = useState<SeatDraft[]>([
    createEmptySeatDraft(),
    createEmptySeatDraft(),
  ]);
  const [precedents, setPrecedents] = useState<PrecedentItem[]>([]);
  const [loadingPrecedents, setLoadingPrecedents] = useState(false);
  const [launching, setLaunching] = useState(false);

  // Interaction & feedback
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [highlightedIssueId, setHighlightedIssueId] = useState<string | null>(null);
  const [executionResult, setExecutionResult] = useState<ExecuteVerdictResponse | null>(null);
  const [notifyResult, setNotifyResult] = useState<NotifyChannelsResponse | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [ledgerModalOpen, setLedgerModalOpen] = useState(false);
  const [workspaceTab, setWorkspaceTab] = useState<'combined' | 'docket' | 'ledger'>('combined');
  const [jumpToVerdictTick, setJumpToVerdictTick] = useState(0);
  const [hitlHighlighted, setHitlHighlighted] = useState(false);
  const [deletingCaseId, setDeletingCaseId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{
    type: 'error' | 'success' | 'info';
    message: string;
  } | null>(null);

  const highlightTimerRef = useRef<number | null>(null);
  const hitlTimerRef = useRef<number | null>(null);

  const showError = useCallback(
    (err: unknown, fallbackKey: string) => {
      if (err instanceof ApiError && err.statusCode === 403) {
        setFeedback({ type: 'error', message: t('tribunal.error.licenseRequired') });
        return;
      }
      const msg =
        err instanceof Error && err.message ? err.message : t(fallbackKey);
      setFeedback({ type: 'error', message: msg });
    },
    [t]
  );

  const applyPresetDefaults = useCallback(
    (presetName: string, presetItems: TribunalPresetItem[]) => {
      const matched = presetItems.find((p) => p.name === presetName);
      if (matched) {
        setMaxRounds(String(matched.config.max_rounds));
        setMaxCostUsd(String(matched.config.max_cost_usd));
        setMinApprovalRatio(String(matched.config.min_approval_ratio));
        setProposerSeats((prev) =>
          resizeSeatDrafts(prev, matched.config.num_proposers || 2)
        );
        setCriticSeats((prev) =>
          resizeSeatDrafts(prev, matched.config.num_critics || 2)
        );
      }
    },
    []
  );

  const loadBootstrap = useCallback(async () => {
    try {
      const [presetsRes, providersRes, casesRes] = await Promise.all([
        tribunalApi.listPresets(),
        tribunalApi.listProviders(),
        tribunalApi.listCases(),
      ]);
      const loadedPresets = presetsRes.presets || [];
      setPresets(loadedPresets);
      setPresetGroups(presetsRes.groups || []);
      setProviders(providersRes.providers || []);
      setDefaultModels(providersRes.default_models || {});
      const loadedCases = casesRes.cases || [];
      setCases(loadedCases);
      applyPresetDefaults('default', loadedPresets);

      if (loadedCases.length > 0) {
        setSelectedCaseId((prev) => prev ?? loadedCases[0].case_id);
      } else {
        setLauncherOpen(true);
      }
    } catch (err) {
      showError(err, 'tribunal.error.loadFailed');
    }
  }, [applyPresetDefaults, showError]);

  useEffect(() => {
    loadBootstrap();
  }, []);

  const refreshCases = useCallback(async () => {
    try {
      const res = await tribunalApi.listCases();
      setCases(res.cases || []);
    } catch (err) {
      showError(err, 'tribunal.error.loadFailed');
    }
  }, [showError]);

  const fetchCaseDetail = useCallback(
    async (caseId: string, showSpinner: boolean = false) => {
      if (showSpinner) {
        setLoadingCase(true);
      }
      try {
        const detail = await tribunalApi.getCase(caseId);
        setActiveCase(detail);
      } catch (err) {
        showError(err, 'tribunal.error.loadFailed');
      } finally {
        if (showSpinner) {
          setLoadingCase(false);
        }
      }
    },
    [showError]
  );

  // Sync when navigated from EngineeringTaskPanel HITL escalation
  const [syncEpoch, setSyncEpoch] = useState(0);
  useEffect(() => {
    if (!externalCaseId) {
      return;
    }
    setSelectedCaseId(externalCaseId);
    setLauncherOpen(false);
    setExecutionResult(null);
    setNotifyResult(null);
    refreshCases();
    onExternalCaseHandled?.();
  }, [externalCaseId, onExternalCaseHandled, refreshCases]);

  // Load case + subscribe SSE whenever selectedCaseId changes
  useEffect(() => {
    if (!selectedCaseId) {
      setActiveCase(null);
      setSseConnected(false);
      return;
    }

    let cancelled = false;
    let subscription: { close: () => void } | null = null;
    setExecutionResult(null);
    setNotifyResult(null);

    const startSync = async () => {
      setLoadingCase(true);
      try {
        const detail = await tribunalApi.getCase(selectedCaseId);
        if (cancelled) {
          return;
        }
        setActiveCase(detail);
        setLoadingCase(false);

        const lastSeq = detail.events.reduce(
          (acc, evt) => (evt.seq > acc ? evt.seq : acc),
          0
        );
        const isTerminal =
          detail.stage === 'FINAL_VERDICT' && Boolean(detail.verdict) && !detail.running;

        if (!isTerminal) {
          subscription = tribunalApi.subscribeCaseEvents(selectedCaseId, lastSeq, {
            onOpen: () => {
              if (!cancelled) {
                setSseConnected(true);
              }
            },
            onEvent: (evt: BoardEvent) => {
              if (cancelled) {
                return;
              }
              setActiveCase((prev) => {
                if (!prev || prev.case_id !== evt.case_id) {
                  return prev;
                }
                const alreadyHas = prev.events.some((e) => e.seq === evt.seq);
                const nextEvents = alreadyHas ? prev.events : [...prev.events, evt];
                const nextSnapshot = evt.payload?.snapshot
                  ? evt.payload.snapshot
                  : prev.snapshot;
                const nextBrief =
                  evt.payload?.framed_brief || evt.payload?.brief || prev.brief;
                const nextVerdict = evt.payload?.verdict || prev.verdict;
                const nextIssues = Array.isArray(evt.payload?.issues)
                  ? evt.payload.issues
                  : prev.issues;
                const nextRoster = Array.isArray(evt.payload?.roster)
                  ? evt.payload.roster
                  : prev.roster;

                let nextProposals = prev.proposals;
                if (
                  (evt.stage === 'PROPOSAL' || evt.stage === 'REBUTTAL') &&
                  evt.payload?.proposal
                ) {
                  const incoming = evt.payload.proposal;
                  const exists = prev.proposals.some(
                    (p) =>
                      p.proposal_id === incoming.proposal_id &&
                      p.round_num === incoming.round_num
                  );
                  if (!exists) {
                    nextProposals = [...prev.proposals, incoming];
                  }
                }

                let nextCritiques = prev.critiques;
                if (evt.stage === 'CRITIQUE' && evt.payload?.critique) {
                  const incoming = evt.payload.critique;
                  const exists = prev.critiques.some(
                    (c) =>
                      c.seat_id === incoming.seat_id &&
                      c.round_num === incoming.round_num
                  );
                  if (!exists) {
                    nextCritiques = [...prev.critiques, incoming];
                  }
                }

                return {
                  ...prev,
                  stage: evt.stage,
                  snapshot: nextSnapshot,
                  brief: nextBrief,
                  verdict: nextVerdict,
                  issues: nextIssues,
                  roster: nextRoster,
                  proposals: nextProposals,
                  critiques: nextCritiques,
                  identity_revealed:
                    prev.identity_revealed || evt.stage === 'FINAL_VERDICT',
                  running: evt.stage !== 'FINAL_VERDICT',
                  events: nextEvents,
                };
              });

              if (
                evt.stage === 'OPENING' ||
                evt.stage === 'GATE_EVAL' ||
                evt.stage === 'STEELMAN' ||
                evt.stage === 'FINAL_VERDICT' ||
                evt.stage === 'PAUSED'
              ) {
                fetchCaseDetail(selectedCaseId, false);
                refreshCases();
              }
            },
            onComplete: () => {
              if (!cancelled) {
                setSseConnected(false);
                fetchCaseDetail(selectedCaseId, false);
                refreshCases();
              }
            },
            onError: () => {
              if (!cancelled) {
                setSseConnected(false);
              }
            },
          });
        }
      } catch (err) {
        if (!cancelled) {
          setLoadingCase(false);
          showError(err, 'tribunal.error.loadFailed');
        }
      }
    };

    startSync();

    return () => {
      cancelled = true;
      setSseConnected(false);
      subscription?.close();
    };
  }, [selectedCaseId, syncEpoch, fetchCaseDetail, refreshCases, showError]);

  const handleRecallPrecedents = useCallback(
    async (queryTopic?: string) => {
      const targetTopic = (queryTopic ?? topic).trim();
      if (!targetTopic) {
        setPrecedents([]);
        return;
      }
      setLoadingPrecedents(true);
      try {
        const res = await tribunalApi.searchPrecedents(targetTopic, 3);
        setPrecedents(res.precedents || []);
      } catch {
        setPrecedents([]);
      } finally {
        setLoadingPrecedents(false);
      }
    },
    [topic]
  );

  // Debounced auto-preview of historical precedents when typing a topic in launcher
  useEffect(() => {
    if (!launcherOpen) {
      return;
    }
    const trimmed = topic.trim();
    if (trimmed.length < 4) {
      setPrecedents([]);
      return;
    }
    const timer = window.setTimeout(() => {
      handleRecallPrecedents(trimmed);
    }, 350);
    return () => window.clearTimeout(timer);
  }, [topic, launcherOpen, handleRecallPrecedents]);

  // Persist and debounced validate bound project_path
  useEffect(() => {
    try {
      localStorage.setItem('nanomate_tribunal_project_path', workspacePath);
    } catch {
      // ignore storage quota errors
    }
    const trimmed = workspacePath.trim();
    if (!trimmed) {
      setPathValidation(null);
      setValidatingPath(false);
      return;
    }
    if (!launcherOpen) {
      return;
    }
    let cancelled = false;
    setValidatingPath(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await tribunalApi.validateProjectPath(trimmed);
        if (!cancelled) {
          setPathValidation(res);
        }
      } catch {
        if (!cancelled) {
          setPathValidation(null);
        }
      } finally {
        if (!cancelled) {
          setValidatingPath(false);
        }
      }
    }, 350);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [workspacePath, launcherOpen]);

  const handleBrowseProjectPath = async () => {
    setBrowsingDir(true);
    try {
      const win = window as any;
      if (win.pywebview?.api?.select_project_directory) {
        const res = await win.pywebview.api.select_project_directory();
        if (res?.status === 'success' && res.path) {
          setWorkspacePath(String(res.path));
        }
        return;
      }
      const res = await tribunalApi.browseDirectory(workspacePath.trim() || undefined);
      if (res.status === 'success' && res.path) {
        setWorkspacePath(res.path);
      } else if (res.status === 'unsupported' && res.error) {
        setFeedback({ type: 'info', message: res.error });
      }
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setBrowsingDir(false);
    }
  };

  const resolveDefaultModel = useCallback(
    (providerName: string): string => {
      if (!providerName) return '';
      const matched = providers.find((p) => p.provider_name === providerName);
      return matched?.model || defaultModels[providerName] || '';
    },
    [providers, defaultModels]
  );

  const handleChairProviderChange = (providerName: string) => {
    setChairConfig({
      provider_name: providerName,
      model: resolveDefaultModel(providerName),
    });
  };

  const handleChairModelChange = (model: string) => {
    setChairConfig((prev) => ({ ...prev, model }));
  };

  const handleSeatProviderChange = (
    group: 'proposer' | 'critic',
    index: number,
    providerName: string
  ) => {
    const updater = (prev: SeatDraft[]) =>
      prev.map((item, idx) =>
        idx === index
          ? { provider_name: providerName, model: resolveDefaultModel(providerName) }
          : item
      );
    if (group === 'proposer') {
      setProposerSeats(updater);
    } else {
      setCriticSeats(updater);
    }
  };

  const handleSeatModelChange = (
    group: 'proposer' | 'critic',
    index: number,
    model: string
  ) => {
    const updater = (prev: SeatDraft[]) =>
      prev.map((item, idx) => (idx === index ? { ...item, model } : item));
    if (group === 'proposer') {
      setProposerSeats(updater);
    } else {
      setCriticSeats(updater);
    }
  };

  const handleAddSeat = (group: 'proposer' | 'critic') => {
    const updater = (prev: SeatDraft[]) =>
      prev.length >= MAX_ROLE_SEATS ? prev : [...prev, createEmptySeatDraft()];
    if (group === 'proposer') {
      setProposerSeats(updater);
    } else {
      setCriticSeats(updater);
    }
  };

  const handleRemoveSeat = (group: 'proposer' | 'critic', index: number) => {
    const updater = (prev: SeatDraft[]) =>
      prev.length <= 1 ? prev : prev.filter((_, idx) => idx !== index);
    if (group === 'proposer') {
      setProposerSeats(updater);
    } else {
      setCriticSeats(updater);
    }
  };

  const handlePresetChange = (nextPreset: string) => {
    setPreset(nextPreset);
    applyPresetDefaults(nextPreset, presets);
  };

  const getGroupLabel = useCallback(
    (groupId: string) => {
      const i18nKey = `tribunal.presetGroup.${groupId}`;
      const translated = t(i18nKey);
      if (translated !== i18nKey) {
        return translated;
      }
      const matched = presetGroups.find((g) => g.group_id === groupId);
      if (matched) {
        return locale === 'en'
          ? matched.group_label_en || matched.group_label
          : matched.group_label;
      }
      return groupId;
    },
    [locale, presetGroups, t]
  );

  const getPresetOptionLabel = useCallback(
    (name: string, item?: TribunalPresetItem) => {
      const i18nKey = `tribunal.preset.${name}`;
      const translated = t(i18nKey);
      if (translated !== i18nKey) {
        return translated;
      }
      if (locale === 'en' && item?.title_en) {
        return `${item.title_en} (${name})`;
      }
      return item?.display_label || item?.title || name;
    },
    [locale, t]
  );

  const buildGroupedPresets = useCallback(
    (domain: DomainFilter) => {
      const orderedGroupIds =
        presetGroups.length > 0
          ? presetGroups.map((g) => g.group_id)
          : [...PRESET_GROUP_ORDER];

      return orderedGroupIds
        .filter((groupId) => isGroupInDomain(groupId, domain))
        .map((groupId) => {
          if (presets.length > 0) {
            const items = presets.filter(
              (p) => (p.group_id || 'engineering_ops') === groupId
            );
            return {
              groupId,
              label: getGroupLabel(groupId),
              items: items.map((p) => ({ name: p.name, item: p })),
            };
          }
          const fallbackNames = FALLBACK_PRESET_CATALOG[groupId] || [];
          return {
            groupId,
            label: getGroupLabel(groupId),
            items: fallbackNames.map((name) => ({ name, item: undefined })),
          };
        })
        .filter((g) => g.items.length > 0);
    },
    [getGroupLabel, presetGroups, presets]
  );

  const visiblePresetGroups = useMemo(
    () => buildGroupedPresets(domainFilter),
    [buildGroupedPresets, domainFilter]
  );

  const handleDomainChange = (nextDomain: DomainFilter) => {
    setDomainFilter(nextDomain);
    const groupsInDomain = buildGroupedPresets(nextDomain);
    const allowedNames = groupsInDomain.flatMap((g) => g.items.map((it) => it.name));
    if (allowedNames.length > 0 && !allowedNames.includes(preset)) {
      const firstPreset = allowedNames[0];
      setPreset(firstPreset);
      applyPresetDefaults(firstPreset, presets);
    }
  };

  const handleLaunchCase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topic.trim()) {
      return;
    }
    setLaunching(true);
    setFeedback(null);
    try {
      const parsedRounds = Number(maxRounds);
      const parsedCost = Number(maxCostUsd);
      const parsedApproval = Number(minApprovalRatio);
      const overrides: Record<string, any> = {
        num_proposers: proposerSeats.length,
        num_critics: criticSeats.length,
      };
      if (!Number.isNaN(parsedRounds) && parsedRounds >= 1) {
        overrides.max_rounds = parsedRounds;
      }
      if (!Number.isNaN(parsedCost) && parsedCost > 0) {
        overrides.max_cost_usd = parsedCost;
      }
      if (!Number.isNaN(parsedApproval) && parsedApproval >= 0 && parsedApproval <= 1) {
        overrides.min_approval_ratio = parsedApproval;
      }

      const seatOverrides: Record<string, SeatModelSpec> = {};
      const addSeatOverride = (seatId: string, cfg: SeatDraft) => {
        if (!cfg.provider_name) return;
        seatOverrides[seatId] = {
          provider_name: cfg.provider_name,
          model: cfg.model.trim() || resolveDefaultModel(cfg.provider_name),
        };
      };
      addSeatOverride('chair', chairConfig);
      proposerSeats.forEach((cfg, idx) => addSeatOverride(`proposer_${idx + 1}`, cfg));
      criticSeats.forEach((cfg, idx) => addSeatOverride(`critic_${idx + 1}`, cfg));

      const trimmedPath = workspacePath.trim();
      const created = await tribunalApi.createCase({
        topic: topic.trim(),
        preset,
        config_overrides: overrides,
        project_path: trimmedPath || undefined,
        workspace_path: trimmedPath || undefined,
        seat_overrides: Object.keys(seatOverrides).length > 0 ? seatOverrides : undefined,
        auto_start: true,
      });

      setTopic('');
      setLauncherOpen(false);
      setActiveCase(created);
      setSelectedCaseId(created.case_id);
      await refreshCases();
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setLaunching(false);
    }
  };

  const handleDeleteCase = async (targetId?: string) => {
    const idToDelete = targetId || selectedCaseId;
    if (!idToDelete) return;
    if (!window.confirm(t('tribunal.deleteConfirm'))) {
      return;
    }
    setActionLoading('delete');
    setDeletingCaseId(idToDelete);
    try {
      await tribunalApi.deleteCase(idToDelete);
      const res = await tribunalApi.listCases();
      const remaining = res.cases || [];
      setCases(remaining);
      if (idToDelete === selectedCaseId) {
        if (remaining.length > 0) {
          setSelectedCaseId(remaining[0].case_id);
        } else {
          setSelectedCaseId(null);
          setActiveCase(null);
          setLauncherOpen(true);
        }
      }
      setFeedback({ type: 'success', message: t('tribunal.deleteSuccess') });
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
      setDeletingCaseId(null);
    }
  };

  const handleSelectIssue = (issueId: string) => {
    if (workspaceTab === 'ledger') {
      setWorkspaceTab('combined');
    }
    setHighlightedIssueId(issueId);
    if (highlightTimerRef.current) {
      window.clearTimeout(highlightTimerRef.current);
    }
    highlightTimerRef.current = window.setTimeout(() => {
      setHighlightedIssueId(null);
    }, 4500);
  };

  const handleJumpToReport = () => {
    if (workspaceTab === 'ledger') {
      setWorkspaceTab('combined');
    }
    setJumpToVerdictTick((prev) => prev + 1);
  };

  const handleJumpToHitl = () => {
    const el = document.getElementById('tribunal-hitl-panel');
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
    setHitlHighlighted(true);
    if (hitlTimerRef.current) {
      window.clearTimeout(hitlTimerRef.current);
    }
    hitlTimerRef.current = window.setTimeout(() => {
      setHitlHighlighted(false);
    }, 2500);
  };

  const handleJumpToLedger = () => {
    if (workspaceTab === 'docket') {
      setWorkspaceTab('ledger');
      return;
    }
    window.setTimeout(() => {
      document
        .getElementById('tribunal-issue-ledger-section')
        ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 40);
  };

  const handlePause = async () => {
    if (!selectedCaseId) return;
    setActionLoading('pause');
    try {
      await tribunalApi.pauseCase(selectedCaseId);
      await fetchCaseDetail(selectedCaseId, false);
      await refreshCases();
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
    }
  };

  const handleResume = async () => {
    if (!selectedCaseId) return;
    setActionLoading('resume');
    try {
      await tribunalApi.resumeCase(selectedCaseId);
      await fetchCaseDetail(selectedCaseId, false);
      await refreshCases();
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
    }
  };

  const handleForceVerdict = async () => {
    if (!selectedCaseId) return;
    setActionLoading('force');
    try {
      await tribunalApi.forceVerdict(selectedCaseId);
      await fetchCaseDetail(selectedCaseId, false);
      await refreshCases();
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
    }
  };

  const handleContinueRound = async (note?: string) => {
    if (!selectedCaseId) return;
    setActionLoading('continue');
    try {
      const openCount = activeCase?.issues.filter((i) => i.status === 'OPEN').length ?? 0;
      const updated = await tribunalApi.continueCase(selectedCaseId, {
        additional_rounds: 1,
        rebuttal_word_limit: openCount > 4 ? 500 : undefined,
        note: note?.trim() || undefined,
      });
      setActiveCase(updated);
      setSyncEpoch((prev) => prev + 1);
      await refreshCases();
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
    }
  };

  const handleResolveHitl = async (
    decision: 'approve' | 'reject' | 'modify',
    note: string
  ) => {
    if (!selectedCaseId) return;
    setActionLoading('hitl');
    try {
      const res = await tribunalApi.resolveDeadlockHitl(selectedCaseId, {
        decision,
        note: note.trim() || undefined,
      });
      setActiveCase(res.case);
      await refreshCases();
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
    }
  };

  const handleExecuteVerdict = async () => {
    if (!selectedCaseId) return;
    setActionLoading('execute');
    try {
      const res = await tribunalApi.executeVerdict(selectedCaseId, {});
      setExecutionResult(res);
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
    }
  };

  const handleNotifyChannels = async (channel?: string, chatId?: string) => {
    if (!selectedCaseId) return;
    setActionLoading('notify');
    try {
      const res = await tribunalApi.notifyChannels(selectedCaseId, {
        channel,
        chat_id: chatId,
      });
      setNotifyResult(res);
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
    }
  };

  const handleHotSwapModel = async (
    seatId: string,
    providerName: string,
    model: string
  ) => {
    if (!selectedCaseId) return;
    setActionLoading(`swap-${seatId}`);
    try {
      await tribunalApi.hotSwapSeatModel(selectedCaseId, seatId, {
        provider_name: providerName,
        model,
      });
      await fetchCaseDetail(selectedCaseId, false);
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
    }
  };

  const handleIntervene = async (note: string, vetoProposalId?: string | null) => {
    if (!selectedCaseId) return;
    setActionLoading('intervene');
    try {
      const res = await tribunalApi.intervene(selectedCaseId, {
        note,
        veto_proposal_id: vetoProposalId || null,
      });
      setActiveCase(res.case);
      setFeedback({ type: 'success', message: t('tribunal.intervene.success') });
    } catch (err) {
      showError(err, 'tribunal.error.actionFailed');
    } finally {
      setActionLoading(null);
    }
  };

  const selectedPresetItem = useMemo(
    () => presets.find((p) => p.name === preset) || null,
    [presets, preset]
  );

  const renderSeatRow = (
    seatId: string,
    seatLabel: string | null,
    seat: SeatDraft,
    onProviderChange: (providerName: string) => void,
    onModelChange: (model: string) => void,
    onRemove?: () => void,
    criticSpec?: CriticSeatSpec | null
  ) => {
    const selectedProv = providers.find((p) => p.provider_name === seat.provider_name);
    const modelListId = `tribunal-seat-models-${seatId}`;
    const modelChoices = selectedProv?.available_models?.length
      ? selectedProv.available_models
      : selectedProv?.model
      ? [selectedProv.model]
      : [];

    return (
      <div key={seatId} data-testid={`tribunal-seat-row-${seatId}`} className="space-y-1">
        {criticSpec && (criticSpec.label || criticSpec.persona || criticSpec.assigned_tier) && (
          <div className="flex flex-wrap items-center gap-1.5 pl-0.5 text-[10px] text-slate-600">
            {criticSpec.assigned_tier && (
              <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200 font-mono font-semibold">
                {criticSpec.assigned_tier}
              </span>
            )}
            {criticSpec.label && (
              <span className="font-semibold text-slate-700">{criticSpec.label}</span>
            )}
            {criticSpec.persona && (
              <span className="text-slate-500 truncate max-w-[340px]" title={criticSpec.persona}>
                · {criticSpec.persona}
              </span>
            )}
          </div>
        )}
        <div className="flex items-center gap-1.5">
          {seatLabel && (
            <span className="text-[11px] font-medium text-slate-600 w-16 flex-shrink-0 truncate">
              {seatLabel}
            </span>
          )}
          <select
            data-testid={`tribunal-seat-provider-${seatId}`}
            value={seat.provider_name}
            onChange={(e) => onProviderChange(e.target.value)}
            className="w-[46%] text-xs px-2 py-1.5 bg-slate-50 border border-slate-200 rounded-md text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          >
            <option value="">{t('tribunal.launcher.autoAllocate')}</option>
            {providers.map((p) => (
              <option key={p.provider_name} value={p.provider_name}>
                {p.display_name || p.provider_name}
                {p.is_cli
                  ? p.headless_ready === false
                    ? ` [${t('tribunal.launcher.cliNotReadyBadge')}]`
                    : ` [${t('tribunal.launcher.cliBadge')}]`
                  : ` (${p.family})`}
              </option>
            ))}
          </select>

          <input
            type="text"
            list={modelListId}
            data-testid={`tribunal-seat-model-${seatId}`}
            value={seat.model}
            disabled={!seat.provider_name}
            onChange={(e) => onModelChange(e.target.value)}
            placeholder={t('tribunal.launcher.modelPlaceholder')}
            className="flex-1 min-w-0 text-xs px-2 py-1.5 bg-slate-50 border border-slate-200 rounded-md text-slate-800 font-mono disabled:opacity-50"
          />
          <datalist id={modelListId}>
            {modelChoices.map((m) => (
              <option key={m} value={m} />
            ))}
          </datalist>

          {selectedProv?.is_cli && (
            <span
              className={`px-1.5 py-0.5 rounded text-[10px] font-semibold flex-shrink-0 ${
                selectedProv.headless_ready === false
                  ? 'bg-yellow-50 text-yellow-700 border border-yellow-200'
                  : 'bg-indigo-50 text-indigo-600 border border-indigo-200'
              }`}
            >
              {selectedProv.headless_ready === false
                ? t('tribunal.launcher.cliNotReadyBadge')
                : t('tribunal.launcher.cliBadge')}
            </span>
          )}

          {onRemove && (
            <button
              type="button"
              data-testid={`tribunal-remove-seat-${seatId}`}
              title={t('tribunal.launcher.removeSeat')}
              onClick={onRemove}
              className="p-1 rounded text-slate-400 hover:text-red-600 hover:bg-red-50 transition-colors flex-shrink-0"
            >
              <X size={13} />
            </button>
          )}
        </div>

        {selectedProv && selectedProv.headless_ready === false && (
          <div className="flex items-start gap-1 text-[10px] text-yellow-800 bg-yellow-50 border border-yellow-200 rounded px-2 py-1">
            <AlertTriangle size={11} className="text-yellow-600 flex-shrink-0 mt-0.5" />
            <span>
              {selectedProv.status_detail}
              {selectedProv.install_hint
                ? ` (${t('tribunal.launcher.installHintLabel')}: ${selectedProv.install_hint})`
                : ''}
            </span>
          </div>
        )}
      </div>
    );
  };

  return (
    <div
      data-testid="tribunal-console-page"
      className="flex flex-col h-full w-full bg-slate-50 overflow-hidden"
    >
      {/* Top Console Toolbar */}
      <div
        data-testid="tribunal-top-toolbar"
        className="bg-white border-b border-slate-200 px-5 py-3 flex flex-wrap items-center justify-between gap-3 flex-shrink-0"
      >
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center shadow-sm">
            <Scale size={20} />
          </div>
          <div>
            <h1 className="text-base font-bold text-slate-800">{t('tribunal.title')}</h1>
            <p className="text-xs text-slate-500">{t('tribunal.subtitle')}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-testid="tribunal-history-btn"
            onClick={() => setHistoryOpen(true)}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 bg-slate-50 hover:bg-indigo-50 hover:border-indigo-200 text-xs font-semibold text-slate-700 transition-colors max-w-[360px]"
          >
            <History size={14} className="text-indigo-600 flex-shrink-0" />
            <span className="flex-shrink-0">
              {t('tribunal.history.button')} ({cases.length})
            </span>
            {activeCase && (
              <>
                <span className="text-slate-300">|</span>
                <span
                  className={`px-1.5 py-0.5 rounded text-[10px] font-bold flex-shrink-0 ${
                    (() => {
                      const b = classifyHistoryOutcome(
                        activeCase.verdict?.outcome,
                        activeCase.stage,
                        activeCase.running
                      );
                      if (b === 'APPROVED') return 'bg-emerald-100 text-emerald-700';
                      if (b === 'CONDITIONAL') return 'bg-amber-100 text-amber-800';
                      if (b === 'DEADLOCK') return 'bg-purple-100 text-purple-800';
                      if (b === 'REJECTED') return 'bg-red-100 text-red-700';
                      return 'bg-indigo-100 text-indigo-700';
                    })()
                  }`}
                >
                  {(() => {
                    const b = classifyHistoryOutcome(
                      activeCase.verdict?.outcome,
                      activeCase.stage,
                      activeCase.running
                    );
                    if (b === 'APPROVED') return t('tribunal.history.badgeApproved');
                    if (b === 'CONDITIONAL') return t('tribunal.history.badgeConditional');
                    if (b === 'DEADLOCK') return t('tribunal.history.badgeDeadlock');
                    if (b === 'REJECTED') return t('tribunal.history.badgeRejected');
                    return t('tribunal.history.badgeRunning');
                  })()}
                </span>
                <span className="truncate text-slate-500 font-normal hidden sm:inline max-w-[140px]">
                  {activeCase.topic}
                </span>
              </>
            )}
            <ChevronDown size={13} className="text-slate-400 flex-shrink-0" />
          </button>

          <button
            type="button"
            data-testid="tribunal-refresh-btn"
            onClick={() => {
              refreshCases();
              if (selectedCaseId) {
                fetchCaseDetail(selectedCaseId, true);
              }
            }}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700 transition-colors"
          >
            <RefreshCw size={14} className={loadingCase ? 'animate-spin' : ''} />
            {t('tribunal.refresh')}
          </button>

          {selectedCaseId && (
            <button
              type="button"
              data-testid="tribunal-delete-case-btn"
              disabled={actionLoading === 'delete'}
              onClick={() => handleDeleteCase(selectedCaseId)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-red-200 bg-white hover:bg-red-50 text-xs font-medium text-red-600 transition-colors disabled:opacity-50"
            >
              <Trash2 size={14} />
              {t('tribunal.deleteCase')}
            </button>
          )}

          <button
            type="button"
            data-testid="tribunal-new-case-toggle-btn"
            onClick={() => setLauncherOpen((prev) => !prev)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold transition-colors"
          >
            {launcherOpen ? <X size={14} /> : <Plus size={14} />}
            {launcherOpen ? t('tribunal.close') : t('tribunal.newCase')}
          </button>
        </div>
      </div>

      {/* Feedback Banner */}
      {feedback && (
        <div
          data-testid="tribunal-feedback-banner"
          className={`px-5 py-2 text-xs font-medium border-b flex items-center justify-between ${
            feedback.type === 'error'
              ? 'bg-red-50 border-red-200 text-red-700'
              : feedback.type === 'success'
              ? 'bg-green-50 border-green-200 text-green-700'
              : 'bg-indigo-50 border-indigo-200 text-indigo-700'
          }`}
        >
          <span>{feedback.message}</span>
          <button
            type="button"
            data-testid="tribunal-feedback-dismiss-btn"
            onClick={() => setFeedback(null)}
            className="p-0.5 hover:opacity-75"
          >
            <X size={14} />
          </button>
        </div>
      )}

      {/* Case Launcher Drawer */}
      {launcherOpen && (
        <form
          data-testid="tribunal-launcher-drawer"
          onSubmit={handleLaunchCase}
          className="bg-white border-b border-slate-200 px-5 py-4 space-y-3 flex-shrink-0 shadow-sm overflow-y-auto max-h-[calc(100vh-88px)]"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
              <Sparkles size={14} className="text-indigo-600" />
              {t('tribunal.launcher.title')}
            </h2>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
            <div className="lg:col-span-6 space-y-1.5">
              <label className="text-[11px] font-semibold text-slate-600 block">
                {t('tribunal.launcher.topicLabel')}
              </label>
              <textarea
                data-testid="tribunal-topic-input"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                required
                rows={3}
                placeholder={selectedPresetItem?.ui_hint || t('tribunal.launcher.topicPlaceholder')}
                className="w-full text-xs px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 resize-none"
              />
            </div>

            <div className="lg:col-span-6 grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div className="sm:col-span-2 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-[11px] font-semibold text-slate-600 block">
                    {t('tribunal.launcher.presetLabel')}
                  </label>
                  <div
                    data-testid="tribunal-domain-filter-pills"
                    className="inline-flex items-center gap-1"
                  >
                    {(
                      [
                        { id: 'all' as const, labelKey: 'tribunal.launcher.domainAll' },
                        { id: 'engineering' as const, labelKey: 'tribunal.launcher.domainEngineering' },
                        { id: 'game' as const, labelKey: 'tribunal.launcher.domainGame' },
                      ] as const
                    ).map((pill) => {
                      const active = domainFilter === pill.id;
                      return (
                        <button
                          key={pill.id}
                          type="button"
                          data-testid={`tribunal-domain-filter-${pill.id}`}
                          onClick={() => handleDomainChange(pill.id)}
                          className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border transition-colors ${
                            active
                              ? 'bg-indigo-600 text-white border-indigo-600'
                              : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                          }`}
                        >
                          {t(pill.labelKey)}
                        </button>
                      );
                    })}
                  </div>
                </div>
                <select
                  data-testid="tribunal-preset-select"
                  value={preset}
                  onChange={(e) => handlePresetChange(e.target.value)}
                  className="w-full text-xs px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                >
                  {visiblePresetGroups.map((group) => (
                    <optgroup key={group.groupId} label={group.label}>
                      {group.items.map(({ name, item }) => (
                        <option key={name} value={name}>
                          {getPresetOptionLabel(name, item)}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </div>

              <div className="space-y-1">
                <label className="text-[11px] font-semibold text-slate-600 block">
                  {t('tribunal.launcher.maxRounds')}
                </label>
                <input
                  type="number"
                  min={1}
                  max={10}
                  data-testid="tribunal-max-rounds-input"
                  value={maxRounds}
                  onChange={(e) => setMaxRounds(e.target.value)}
                  className="w-full text-xs px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-800"
                />
              </div>

              <div className="space-y-1">
                <label className="text-[11px] font-semibold text-slate-600 block">
                  {t('tribunal.launcher.maxCost')}
                </label>
                <input
                  type="number"
                  step="0.05"
                  min="0.05"
                  data-testid="tribunal-max-cost-input"
                  value={maxCostUsd}
                  onChange={(e) => setMaxCostUsd(e.target.value)}
                  className="w-full text-xs px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-800"
                />
              </div>

              <div className="space-y-1">
                <label className="text-[11px] font-semibold text-slate-600 block">
                  {t('tribunal.launcher.minApproval')}
                </label>
                <input
                  type="number"
                  step="0.05"
                  min="0"
                  max="1"
                  data-testid="tribunal-min-approval-input"
                  value={minApprovalRatio}
                  onChange={(e) => setMinApprovalRatio(e.target.value)}
                  className="w-full text-xs px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-800"
                />
              </div>

              <div className="sm:col-span-2 space-y-1">
                <label className="text-[11px] font-semibold text-slate-600 block">
                  {t('tribunal.launcher.workspaceLabel')}
                </label>
                <div className="flex items-center gap-1.5">
                  <input
                    type="text"
                    data-testid="tribunal-project-path-input"
                    value={workspacePath}
                    onChange={(e) => setWorkspacePath(e.target.value)}
                    placeholder={t('tribunal.launcher.workspacePlaceholder')}
                    className="flex-1 min-w-0 text-xs px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-800 font-mono"
                  />
                  <button
                    type="button"
                    data-testid="tribunal-browse-project-btn"
                    onClick={handleBrowseProjectPath}
                    disabled={browsingDir}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700 transition-colors disabled:opacity-50 flex-shrink-0"
                  >
                    {browsingDir ? (
                      <Loader2 size={13} className="animate-spin" />
                    ) : (
                      <FolderOpen size={13} className="text-indigo-600" />
                    )}
                    {t('tribunal.launcher.browseBtn')}
                  </button>
                </div>
                {(validatingPath || pathValidation) && (
                  <div
                    data-testid="tribunal-project-path-status"
                    className={`text-[11px] flex items-center gap-1.5 ${
                      validatingPath
                        ? 'text-slate-500'
                        : pathValidation?.valid
                        ? 'text-green-600'
                        : 'text-red-600'
                    }`}
                  >
                    {validatingPath ? (
                      <span>{t('tribunal.launcher.validatingPath')}</span>
                    ) : pathValidation?.valid ? (
                      <span>
                        {t('tribunal.launcher.pathValid').replace(
                          '{count}',
                          String(pathValidation.entry_count)
                        )}
                      </span>
                    ) : (
                      <span>
                        {t('tribunal.launcher.pathInvalid')}: {pathValidation?.error}
                      </span>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Role Provider & Model Configuration */}
          <div
            data-testid="tribunal-role-config-section"
            className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-2.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-bold text-slate-700 flex items-center gap-1.5">
                <Cpu size={13} className="text-indigo-600" />
                {t('tribunal.launcher.roleConfigTitle')}
              </span>
              <span className="text-[11px] text-slate-500">
                {t('tribunal.launcher.roleConfigHint')}
              </span>
            </div>

            {/* Chair (1 Moderator Seat) */}
            <div
              data-testid="tribunal-role-card-chair"
              className="bg-white border border-slate-200 rounded-lg p-2.5 space-y-1.5"
            >
              <div className="text-[11px] font-semibold text-slate-700">
                {t('tribunal.roster.role.CHAIR')}
              </div>
              {renderSeatRow(
                'chair',
                null,
                chairConfig,
                handleChairProviderChange,
                handleChairModelChange
              )}
            </div>

            {/* Multiple Proposers & Multiple Critics */}
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-2.5">
              {(
                [
                  {
                    group: 'proposer' as const,
                    seats: proposerSeats,
                    roleLabelKey: 'tribunal.roster.role.PROPOSER',
                    seatLabelKey: 'tribunal.launcher.proposerSeat',
                  },
                  {
                    group: 'critic' as const,
                    seats: criticSeats,
                    roleLabelKey: 'tribunal.roster.role.CRITIC',
                    seatLabelKey: 'tribunal.launcher.criticSeat',
                  },
                ] as const
              ).map(({ group, seats, roleLabelKey, seatLabelKey }) => (
                <div
                  key={group}
                  data-testid={`tribunal-role-card-${group}`}
                  className="bg-white border border-slate-200 rounded-lg p-2.5 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span className="text-[11px] font-semibold text-slate-700">
                        {t(roleLabelKey)}
                      </span>
                      <span
                        data-testid={`tribunal-seat-count-${group}`}
                        className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-mono"
                      >
                        {t('tribunal.launcher.seatCount')
                          .replace('{count}', String(seats.length))
                          .replace('{max}', String(MAX_ROLE_SEATS))}
                      </span>
                    </div>

                    <button
                      type="button"
                      data-testid={`tribunal-add-${group}-btn`}
                      disabled={seats.length >= MAX_ROLE_SEATS}
                      onClick={() => handleAddSeat(group)}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-200 bg-slate-50 hover:bg-indigo-50 hover:border-indigo-200 text-[11px] font-medium text-slate-700 hover:text-indigo-700 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                    >
                      <Plus size={12} />
                      {t('tribunal.launcher.addSeat')}
                    </button>
                  </div>

                  <div className="space-y-1.5">
                    {seats.map((seat, idx) => {
                      const seatId = `${group}_${idx + 1}`;
                      const seatLabel = t(seatLabelKey).replace('{index}', String(idx + 1));
                      const criticSpec =
                        group === 'critic'
                          ? selectedPresetItem?.critic_seats?.[idx] ?? null
                          : null;
                      return renderSeatRow(
                        seatId,
                        seatLabel,
                        seat,
                        (prov) => handleSeatProviderChange(group, idx, prov),
                        (mod) => handleSeatModelChange(group, idx, mod),
                        seats.length > 1 ? () => handleRemoveSeat(group, idx) : undefined,
                        criticSpec
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {selectedPresetItem && (
            <div
              data-testid="tribunal-preset-summary"
              className="bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 space-y-1.5 text-[11px] text-slate-600"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-700">
                  {selectedPresetItem.description}
                </span>
                {selectedPresetItem.focus_areas.length > 0 && (
                  <span className="text-slate-400">
                    · {t('tribunal.launcher.focusAreas')}:{' '}
                    {selectedPresetItem.focus_areas.join(' / ')}
                  </span>
                )}
              </div>

              {(selectedPresetItem.hydrated_routing?.priority_stack?.length ||
                (selectedPresetItem.hydrated_routing?.threshold_slots &&
                  Object.keys(selectedPresetItem.hydrated_routing.threshold_slots).length > 0) ||
                selectedPresetItem.blocker_redlines?.length ||
                selectedPresetItem.waiver_rules?.length) && (
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 pt-1 border-t border-slate-200/70 text-[10px]">
                  {selectedPresetItem.hydrated_routing?.priority_stack &&
                    selectedPresetItem.hydrated_routing.priority_stack.length > 0 && (
                      <div className="inline-flex flex-wrap items-center gap-1">
                        <span className="font-semibold text-slate-700">
                          {t('tribunal.launcher.priorityStack')}:
                        </span>
                        {selectedPresetItem.hydrated_routing.priority_stack.map((tier) => (
                          <span
                            key={tier}
                            className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200 font-mono"
                          >
                            {tier}
                          </span>
                        ))}
                      </div>
                    )}

                  {selectedPresetItem.hydrated_routing?.threshold_slots &&
                    Object.keys(selectedPresetItem.hydrated_routing.threshold_slots).length > 0 && (
                      <div className="inline-flex flex-wrap items-center gap-1">
                        <span className="font-semibold text-slate-700">
                          {t('tribunal.launcher.thresholds')}:
                        </span>
                        {Object.entries(selectedPresetItem.hydrated_routing.threshold_slots)
                          .slice(0, 4)
                          .map(([k, v]) => (
                            <span
                              key={k}
                              className="px-1.5 py-0.5 rounded bg-white text-slate-600 border border-slate-200 font-mono"
                            >
                              {k}={Array.isArray(v) ? v.join('/') : String(v)}
                            </span>
                          ))}
                      </div>
                    )}

                  {selectedPresetItem.blocker_redlines &&
                    selectedPresetItem.blocker_redlines.length > 0 && (
                      <div className="inline-flex flex-wrap items-center gap-1">
                        <span className="font-semibold text-red-700">
                          {t('tribunal.launcher.redlines')} ({selectedPresetItem.blocker_redlines.length}):
                        </span>
                        <span className="text-red-700/90 truncate max-w-[360px]" title={selectedPresetItem.blocker_redlines.join(' | ')}>
                          {selectedPresetItem.blocker_redlines[0]}
                        </span>
                      </div>
                    )}

                  {selectedPresetItem.waiver_rules &&
                    selectedPresetItem.waiver_rules.length > 0 && (
                      <div className="inline-flex flex-wrap items-center gap-1">
                        <span className="font-semibold text-amber-700">
                          {t('tribunal.launcher.waivers')} ({selectedPresetItem.waiver_rules.length}):
                        </span>
                        <span className="text-amber-700/90 truncate max-w-[320px]" title={selectedPresetItem.waiver_rules.map((w) => `${w.trigger} -> ${w.required_compensations.join(', ')}`).join(' | ')}>
                          {selectedPresetItem.waiver_rules[0].trigger}
                        </span>
                      </div>
                    )}
                </div>
              )}
            </div>
          )}

          {/* Precedent Recall Preview */}
          <div
            data-testid="tribunal-precedent-preview"
            className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-2"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-slate-600 flex items-center gap-1.5">
                <History size={13} className="text-indigo-600" />
                {t('tribunal.launcher.precedentsTitle')}
              </span>
              <button
                type="button"
                data-testid="tribunal-recall-precedents-btn"
                onClick={() => handleRecallPrecedents()}
                disabled={loadingPrecedents || !topic.trim()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-white border border-slate-200 hover:bg-slate-100 text-[11px] font-medium text-slate-700 disabled:opacity-50"
              >
                {loadingPrecedents ? (
                  <Loader2 size={12} className="animate-spin" />
                ) : (
                  <Search size={12} />
                )}
                {t('tribunal.launcher.recallBtn')}
              </button>
            </div>

            {precedents.length === 0 ? (
              <p className="text-[11px] text-slate-400">
                {t('tribunal.launcher.noPrecedents')}
              </p>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                {precedents.map((item) => (
                  <div
                    key={item.case_id}
                    className="bg-white border border-slate-200 rounded-lg p-2 text-[11px] space-y-1"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-semibold text-slate-800 truncate">
                        {item.topic}
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600 text-[10px] font-semibold">
                        {formatShortOutcome(item.outcome, locale)}
                      </span>
                    </div>
                    <p className="text-slate-500 line-clamp-2">{item.summary}</p>
                    <span className="text-[10px] font-mono text-slate-400 block">
                      {t('tribunal.launcher.scoreLabel')}: {item.score.toFixed(2)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              data-testid="tribunal-launch-btn"
              disabled={launching || !topic.trim()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold transition-colors disabled:opacity-50"
            >
              {launching ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <Play size={14} />
              )}
              {launching
                ? t('tribunal.launcher.launching')
                : t('tribunal.launcher.launchBtn')}
            </button>
          </div>
        </form>
      )}

      {/* Main Three-Region Console Body */}
      {loadingCase && !activeCase ? (
        <div
          data-testid="tribunal-loading-state"
          className="flex-1 flex flex-col items-center justify-center text-slate-500 gap-2"
        >
          <Loader2 size={24} className="animate-spin text-indigo-600" />
          <span className="text-xs font-medium">{t('tribunal.loading')}</span>
        </div>
      ) : !activeCase ? (
        <div
          data-testid="tribunal-empty-state"
          className="flex-1 flex flex-col items-center justify-center text-slate-400 p-8 text-center gap-3"
        >
          <Scale size={40} className="text-slate-300" />
          <p className="text-sm font-medium text-slate-500">
            {cases.length === 0
              ? t('tribunal.noCases')
              : t('tribunal.error.selectCase')}
          </p>
        </div>
      ) : (
        <div className="flex-1 min-h-0 overflow-y-auto bg-slate-50">
          <GuardrailHeader
            activeCase={activeCase}
            sseConnected={sseConnected}
            actionLoading={actionLoading}
            executionResult={executionResult}
            notifyResult={notifyResult}
            hitlHighlighted={hitlHighlighted}
            onPause={handlePause}
            onResume={handleResume}
            onForceVerdict={handleForceVerdict}
            onContinueRound={handleContinueRound}
            onResolveHitl={handleResolveHitl}
            onExecuteVerdict={handleExecuteVerdict}
            onNotifyChannels={handleNotifyChannels}
          />

          <div className="max-w-[1680px] mx-auto p-4 sm:p-5 space-y-5">
            {/* Prominent Pinned-Top Final Verdict Hero Callout */}
            {(activeCase.verdict || activeCase.stage === 'FINAL_VERDICT') && (
              <VerdictHeroCard
                activeCase={activeCase}
                actionLoading={actionLoading}
                onContinueRound={() => handleContinueRound()}
                onJumpToReport={handleJumpToReport}
                onJumpToHitl={handleJumpToHitl}
                onJumpToLedger={handleJumpToLedger}
              />
            )}

            {/* Workspace View Switcher Bar */}
            <div
              data-testid="tribunal-workspace-tabs"
              className="flex flex-wrap items-center justify-between gap-2 bg-white border border-slate-200 rounded-xl px-3 py-2 shadow-sm"
            >
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    {
                      id: 'combined' as const,
                      label: t('tribunal.ledger.viewCombined'),
                      icon: <LayoutGrid size={13} />,
                    },
                    {
                      id: 'docket' as const,
                      label: `${t('tribunal.ledger.viewDocket')} (${
                        activeCase.proposals.length + activeCase.critiques.length
                      })`,
                      icon: <BookOpen size={13} />,
                    },
                    {
                      id: 'ledger' as const,
                      label: `${t('tribunal.ledger.viewLedger')} (${activeCase.issues.length})`,
                      icon: <ListChecks size={13} />,
                    },
                  ] as const
                ).map((tab) => {
                  const active = workspaceTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      data-testid={`tribunal-workspace-tab-${tab.id}`}
                      onClick={() => setWorkspaceTab(tab.id)}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                        active
                          ? 'bg-indigo-600 text-white shadow-sm'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      {tab.icon}
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              <button
                type="button"
                data-testid="tribunal-toolbar-open-ledger-modal"
                onClick={() => setLedgerModalOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 transition-colors"
              >
                <Maximize2 size={13} />
                {t('tribunal.ledger.openModal')}
              </button>
            </div>

            {/* Main Wide Content + Clean Right Rail */}
            <div className="flex flex-col xl:flex-row items-start gap-5">
              <div className="flex-1 min-w-0 w-full space-y-5">
                {workspaceTab !== 'ledger' && (
                  <LiveDocketStream
                    activeCase={activeCase}
                    highlightedIssueId={highlightedIssueId}
                    jumpToVerdictTick={jumpToVerdictTick}
                  />
                )}

                {workspaceTab !== 'docket' && (
                  <IssueLedgerPanel
                    issues={activeCase.issues}
                    highlightedIssueId={highlightedIssueId}
                    onSelectIssue={handleSelectIssue}
                    onOpenModal={() => setLedgerModalOpen(true)}
                  />
                )}
              </div>

              <RosterAndLedgerPanel
                activeCase={activeCase}
                providers={providers}
                defaultModels={defaultModels}
                actionLoading={actionLoading}
                onOpenWideLedger={() => setWorkspaceTab('ledger')}
                onOpenLedgerModal={() => setLedgerModalOpen(true)}
                onHotSwapModel={handleHotSwapModel}
                onIntervene={handleIntervene}
              />
            </div>
          </div>
        </div>
      )}

      {/* Rich History List Drawer */}
      <HistoryDrawer
        open={historyOpen}
        cases={cases}
        selectedCaseId={selectedCaseId}
        deletingCaseId={deletingCaseId}
        onClose={() => setHistoryOpen(false)}
        onSelectCase={(caseId) => {
          setSelectedCaseId(caseId);
          setLauncherOpen(false);
        }}
        onDeleteCase={(caseId) => handleDeleteCase(caseId)}
      />

      {/* Full-Screen Issue Ledger Reader Modal */}
      {activeCase && (
        <IssueLedgerModal
          open={ledgerModalOpen}
          issues={activeCase.issues}
          highlightedIssueId={highlightedIssueId}
          onClose={() => setLedgerModalOpen(false)}
          onSelectIssue={handleSelectIssue}
        />
      )}
    </div>
  );
};

export default TribunalConsole;
