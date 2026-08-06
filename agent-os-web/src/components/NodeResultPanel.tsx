import React, { useState, useEffect } from 'react';
import { 
  X, 
  Terminal, 
  Cpu, 
  Clock, 
  Copy, 
  Check, 
  AlertTriangle, 
  FileText, 
  Download, 
  RefreshCw, 
  BookOpen, 
  ShieldAlert,
  Wrench
} from 'lucide-react';

interface Artifact {
  id: string;
  task_id: string;
  worker_id: string;
  type: 'code_patch' | 'run_log' | 'benchmark' | 'file';
  path: string;
  checksum: string;
  created_at: number;
}

interface WorkerTask {
  task_id: string;
  goal: string;
  context_refs?: Record<string, any>;
  agent_profile?: string;
  skills?: string[];
  required_tools?: string[];
  execution_route?: Record<string, any>;
  capability_contract?: Record<string, any>;
  handoff_contract?: Record<string, any>;
  constraints?: string[];
  timeout_ms?: number;
  artifacts_out: string;
}

interface WorkerResult {
  task_id: string;
  worker_id: string;
  status: string;
  artifacts: Artifact[];
  logs: string;
  error?: string;
  execution_telemetry?: Record<string, any>;
  duration_ms: number;
}

interface DAGNode {
  task: WorkerTask;
  dependencies: string[];
  status: 'PENDING' | 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CANCELLED' | 'SUSPENDED';
  result?: WorkerResult;
  retry_count: number;
}

interface NodeResultPanelProps {
  nodeId: string | null;
  node: DAGNode | null;
  onClose: () => void;
  lang?: 'zh' | 'en';
}

const translations = {
  zh: {
    title: '任务执行详情',
    taskGoal: '任务目标',
    executionStatus: '执行状态',
    workerId: '执行节点',
    duration: '耗时',
    retryCount: '重试次数',
    skills: '所需技能',
    constraints: '安全限制',
    logsTitle: '执行日志',
    artifactsTitle: '生成资产',
    errorTitle: '错误详情',
    copySuccess: '已复制!',
    copyLogs: '复制日志',
    copyError: '复制错误',
    capabilityTitle: '能力合同',
    capabilityContract: '执行合同',
    contractType: '合同类型',
    contractReady: 'Ready',
    contractWarnings: '合同告警',
    capabilityBinding: '能力绑定',
    capabilitySnapshot: '能力快照',
    profileSource: 'Profile 来源',
    bindingReason: '绑定理由',
    skillBindings: 'Skill 来源',
    toolBindings: '工具来源',
    routeBinding: '路由绑定',
    handoffBinding: '交付绑定',
    noCapabilityBinding: '未声明能力绑定说明',
    noCapabilityContract: '未声明执行合同',
    noCapabilitySnapshot: '未声明能力快照引用',
    agentProfile: 'Subagent 档案',
    activeSkills: '激活 Skills',
    allowedTools: '允许工具',
    toolPolicy: '工具策略',
    preferredTools: '优先顺序',
    toolGuidance: '策略指引',
    executionRoute: '执行路由',
    routeRuntime: '运行时',
    workerPool: 'Worker Lane',
    isolationMode: '隔离模式',
    handoffMode: '交付模式',
    modelPolicy: '模型策略',
    requestedModel: '请求策略',
    effectiveModel: '实际生效',
    modelPolicySource: '策略来源',
    modelProvider: 'Provider',
    modelName: '模型',
    reasoningEffort: '推理强度',
    noModelPolicy: '未声明模型策略',
    hookPolicy: '生命周期 Hook',
    requiredHooks: '必备 Hooks',
    optionalHooks: '可选 Hooks',
    completedHooks: '已完成 Hooks',
    missingHooks: '缺失 Hooks',
    unsupportedHooks: '未知 Hooks',
    noHookPolicy: '未声明生命周期 Hook',
    targetPaths: '目标路径',
    loadedLocalRules: '局部规则',
    profileContextFiles: 'Profile 上下文',
    contextBudget: '上下文预算',
    contextBudgetWarnings: '预算警告',
    contextBudgetGate: '上下文预算 Gate',
    gateAction: 'Gate 动作',
    gateReason: 'Gate 原因',
    gateDecision: '人工决策',
    ignoredTargetPaths: '忽略路径',
    runtimeBriefing: '运行 Briefing',
    runtimeTelemetry: '运行遥测',
    tokenUsage: 'Token 用量',
    contextMode: '上下文模式',
    toolHints: '工具提示',
    toolPolicyWarnings: '工具策略告警',
    disallowedRuntimeTools: '越权工具',
    missingRequiredTools: '缺失必备工具',
    execPolicyWarning: 'Exec 策略',
    execPriorityWarning: 'Exec 优先级',
    generatedArtifacts: '生成资产',
    handoffMissing: '交付缺口',
    noRuntimeTelemetry: '暂无运行遥测',
    handoffContract: '交付合同',
    handoffRepair: '交付补交',
    repairTarget: '补交目标',
    repairTasks: '补交节点',
    repairedBlockers: '已补交缺口',
    openBlockers: '待处理缺口',
    missingArtifacts: '缺失项',
    upstreamHandoffs: '上游 Handoff',
    noHandoffs: '无上游 handoff',
    handoffValidation: '合同校验',
    evidenceChecks: '证据检查',
    validationOk: '已满足',
    validationMissing: '缺失',
    sourceArtifact: '来源资产',
    unresolvedSkills: '未解析 Skills',
    unresolvedTools: '被拒绝工具',
    noSkills: '未绑定 skill',
    noTools: '未声明工具白名单',
    noToolPolicy: '未声明工具策略',
    noRoute: '未声明执行路由',
    noTargetPaths: '未声明目标路径',
    noLocalRules: '未加载局部规则',
    noProfileContext: '未声明 profile 上下文文件',
    noIgnoredTargets: '无忽略路径',
    noBriefing: '未声明运行 briefing',
    noContract: '未声明交付合同',
    noLogs: '暂无日志输出',
    noArtifacts: '无生成的资产文件',
    previewArtifact: '预览资产',
    close: '关闭',
    download: '下载',
    noNode: '选择子任务查看执行详情',
    loadingArtifact: '正在加载资产内容...',
    failedLoadArtifact: '资产加载失败',
    rollback: '回滚状态',
  },
  en: {
    title: 'Task Execution Details',
    taskGoal: 'Task Goal',
    executionStatus: 'Status',
    workerId: 'Worker Daemon',
    duration: 'Duration',
    retryCount: 'Retries',
    skills: 'Skills Required',
    constraints: 'Constraints',
    logsTitle: 'Execution Logs',
    artifactsTitle: 'Generated Artifacts',
    errorTitle: 'Error Details',
    copySuccess: 'Copied!',
    copyLogs: 'Copy Logs',
    copyError: 'Copy Error',
    capabilityTitle: 'Capability Contract',
    capabilityContract: 'Execution Contract',
    contractType: 'Contract Type',
    contractReady: 'Ready',
    contractWarnings: 'Contract Warnings',
    capabilityBinding: 'Capability Binding',
    capabilitySnapshot: 'Capability Snapshot',
    profileSource: 'Profile Source',
    bindingReason: 'Binding Reason',
    skillBindings: 'Skill Sources',
    toolBindings: 'Tool Sources',
    routeBinding: 'Route Binding',
    handoffBinding: 'Handoff Binding',
    noCapabilityBinding: 'No capability binding rationale',
    noCapabilityContract: 'No execution contract',
    noCapabilitySnapshot: 'No capability snapshot reference',
    agentProfile: 'Subagent Profile',
    activeSkills: 'Active Skills',
    allowedTools: 'Allowed Tools',
    toolPolicy: 'Tool Policy',
    preferredTools: 'Preferred Order',
    toolGuidance: 'Guidance',
    executionRoute: 'Execution Route',
    routeRuntime: 'Runtime',
    workerPool: 'Worker Lane',
    isolationMode: 'Isolation',
    handoffMode: 'Handoff Mode',
    modelPolicy: 'Model Policy',
    requestedModel: 'Requested',
    effectiveModel: 'Effective',
    modelPolicySource: 'Policy Source',
    modelProvider: 'Provider',
    modelName: 'Model',
    reasoningEffort: 'Reasoning Effort',
    noModelPolicy: 'No model policy declared',
    hookPolicy: 'Lifecycle Hooks',
    requiredHooks: 'Required Hooks',
    optionalHooks: 'Optional Hooks',
    completedHooks: 'Completed Hooks',
    missingHooks: 'Missing Hooks',
    unsupportedHooks: 'Unsupported Hooks',
    noHookPolicy: 'No lifecycle hooks declared',
    targetPaths: 'Target Paths',
    loadedLocalRules: 'Local Rules',
    profileContextFiles: 'Profile Context',
    contextBudget: 'Context Budget',
    contextBudgetWarnings: 'Budget Warnings',
    contextBudgetGate: 'Context Budget Gate',
    gateAction: 'Gate Action',
    gateReason: 'Gate Reason',
    gateDecision: 'Human Decision',
    ignoredTargetPaths: 'Ignored Paths',
    runtimeBriefing: 'Runtime Briefing',
    runtimeTelemetry: 'Runtime Telemetry',
    tokenUsage: 'Token Usage',
    contextMode: 'Context Mode',
    toolHints: 'Tool Hints',
    toolPolicyWarnings: 'Tool Policy Warnings',
    disallowedRuntimeTools: 'Disallowed Tools',
    missingRequiredTools: 'Missing Required Tools',
    execPolicyWarning: 'Exec Policy',
    execPriorityWarning: 'Exec Priority',
    generatedArtifacts: 'Generated Artifacts',
    handoffMissing: 'Handoff Missing',
    noRuntimeTelemetry: 'No runtime telemetry',
    handoffContract: 'Handoff Contract',
    handoffRepair: 'Handoff Repair',
    repairTarget: 'Repair Target',
    repairTasks: 'Repair Tasks',
    repairedBlockers: 'Repaired Blockers',
    openBlockers: 'Open Blockers',
    missingArtifacts: 'Missing',
    upstreamHandoffs: 'Upstream Handoffs',
    noHandoffs: 'No upstream handoffs',
    handoffValidation: 'Contract Check',
    evidenceChecks: 'Evidence Checks',
    validationOk: 'Satisfied',
    validationMissing: 'Missing',
    sourceArtifact: 'Source Artifact',
    unresolvedSkills: 'Unresolved Skills',
    unresolvedTools: 'Rejected Tools',
    noSkills: 'No skills bound',
    noTools: 'No tool whitelist declared',
    noToolPolicy: 'No tool policy declared',
    noRoute: 'No execution route declared',
    noTargetPaths: 'No target paths declared',
    noLocalRules: 'No local rules loaded',
    noProfileContext: 'No profile context files declared',
    noIgnoredTargets: 'No ignored paths',
    noBriefing: 'No runtime briefing declared',
    noContract: 'No handoff contract declared',
    noLogs: 'No logs output available',
    noArtifacts: 'No artifacts generated',
    previewArtifact: 'Preview Artifact',
    close: 'Close',
    download: 'Download',
    noNode: 'Select a task node to view execution details',
    loadingArtifact: 'Loading artifact content...',
    failedLoadArtifact: 'Failed to load artifact',
    rollback: 'Rollback State',
  }
};

export const NodeResultPanel: React.FC<NodeResultPanelProps> = ({
  nodeId,
  node,
  onClose,
  lang = 'zh',
}) => {
  const t = translations[lang];
  const [copiedLogs, setCopiedLogs] = useState(false);
  const [copiedError, setCopiedError] = useState(false);
  const [activeTab, setActiveTab] = useState<'logs' | 'artifacts' | 'capability' | 'details'>('logs');
  const [selectedArtifactPath, setSelectedArtifactPath] = useState<string | null>(null);
  const [artifactContent, setArtifactContent] = useState<string>('');
  const [artifactLoading, setArtifactLoading] = useState(false);

  useEffect(() => {
    // Reset selection and tab on node change
    setSelectedArtifactPath(null);
    setArtifactContent('');
    if (node?.status === 'FAILED') {
      setActiveTab('logs');
    } else {
      setActiveTab('logs');
    }
  }, [nodeId]);

  useEffect(() => {
    if (selectedArtifactPath) {
      fetchArtifactContent(selectedArtifactPath);
    } else {
      setArtifactContent('');
    }
  }, [selectedArtifactPath]);

  const fetchArtifactContent = async (path: string) => {
    setArtifactLoading(true);
    try {
      const res = await fetch(`/api/artifacts/content?path=${encodeURIComponent(path)}`);
      if (res.ok) {
        const text = await res.text();
        setArtifactContent(text);
      } else {
        setArtifactContent(`${t.failedLoadArtifact}: ${res.statusText}`);
      }
    } catch (e) {
      setArtifactContent(`${t.failedLoadArtifact}: ${e}`);
    } finally {
      setArtifactLoading(false);
    }
  };

  if (!node || !nodeId) return null;

  const result = node.result;
  const status = node.status;
  const shortId = nodeId.split(':').pop() || nodeId;
  const contextRefs = node.task.context_refs || {};
  const isRecord = (value: unknown): value is Record<string, any> => {
    return Boolean(value && typeof value === 'object' && !Array.isArray(value));
  };
  const agentProfile = node.task.agent_profile ||
    (typeof contextRefs.agent_profile === 'string' ? contextRefs.agent_profile : undefined);
  const activeSkills = node.task.skills?.length
    ? node.task.skills
    : Array.isArray(contextRefs.active_skills)
      ? contextRefs.active_skills
      : [];
  const allowedTools = node.task.required_tools?.length
    ? node.task.required_tools
    : Array.isArray(contextRefs.required_tools)
      ? contextRefs.required_tools
      : [];
  const executionRoute = isRecord(node.task.execution_route) && Object.keys(node.task.execution_route).length > 0
    ? node.task.execution_route
    : isRecord(contextRefs.execution_route)
      ? contextRefs.execution_route
      : {};
  const handoffContract = isRecord(node.task.handoff_contract) && Object.keys(node.task.handoff_contract).length > 0
    ? node.task.handoff_contract
    : isRecord(contextRefs.handoff_contract)
      ? contextRefs.handoff_contract
      : {};
  const unresolvedSkills = Array.isArray(contextRefs.unresolved_skills) ? contextRefs.unresolved_skills : [];
  const unresolvedTools = Array.isArray(contextRefs.unresolved_tools) ? contextRefs.unresolved_tools : [];
  const dependencyHandoffs = Array.isArray(contextRefs.dependency_handoffs)
    ? contextRefs.dependency_handoffs.filter(isRecord)
    : [];
  const dependencyHandoffSummaries = Array.isArray(contextRefs.dependency_handoff_summaries)
    ? contextRefs.dependency_handoff_summaries.filter(isRecord)
    : [];
  const upstreamHandoffItems = dependencyHandoffSummaries.length > 0
    ? dependencyHandoffSummaries
    : dependencyHandoffs;
  const dependencyHandoffValidation = isRecord(contextRefs.dependency_handoff_validation)
    ? contextRefs.dependency_handoff_validation
    : {};
  const repairedBlockers = Array.isArray(dependencyHandoffValidation.repaired_blockers)
    ? dependencyHandoffValidation.repaired_blockers.filter(isRecord)
    : [];
  const openHandoffBlockers = Array.isArray(dependencyHandoffValidation.blockers)
    ? dependencyHandoffValidation.blockers.filter(isRecord)
    : [];
  const handoffRepairFor = isRecord(contextRefs.handoff_repair_for) ? contextRefs.handoff_repair_for : {};
  const repairBlockers = Array.isArray(handoffRepairFor.blockers)
    ? handoffRepairFor.blockers.filter(isRecord)
    : [];
  const handoffRepairTaskIds = Array.isArray(contextRefs.handoff_repair_task_ids)
    ? contextRefs.handoff_repair_task_ids.map(String)
    : [];
  const showHandoffRepair = Object.keys(handoffRepairFor).length > 0 ||
    repairBlockers.length > 0 ||
    handoffRepairTaskIds.length > 0 ||
    repairedBlockers.length > 0 ||
    openHandoffBlockers.length > 0;
  const targetPaths = Array.isArray(contextRefs.target_paths) ? contextRefs.target_paths : [];
  const contextManifest = isRecord(contextRefs.context_manifest) ? contextRefs.context_manifest : {};
  const contextInjections = isRecord(contextManifest.context_injections) ? contextManifest.context_injections : {};
  const capabilityContract = isRecord(node.task.capability_contract)
    ? node.task.capability_contract
    : isRecord(contextRefs.capability_contract)
      ? contextRefs.capability_contract
      : isRecord(contextInjections.capability_contract)
        ? contextInjections.capability_contract
        : {};
  const modelPolicy = isRecord(contextRefs.model_policy)
    ? contextRefs.model_policy
    : isRecord(contextInjections.model_policy)
      ? contextInjections.model_policy
      : isRecord(capabilityContract.model_policy)
        ? capabilityContract.model_policy
        : {};
  const hookPolicy = isRecord(contextRefs.hook_policy)
    ? contextRefs.hook_policy
    : isRecord(contextInjections.hook_policy)
      ? contextInjections.hook_policy
      : isRecord(capabilityContract.hook_policy)
        ? capabilityContract.hook_policy
        : {};
  const capabilityBinding = isRecord(contextRefs.capability_binding)
    ? contextRefs.capability_binding
    : isRecord(contextInjections.capability_binding)
      ? contextInjections.capability_binding
      : {};
  const capabilitySnapshotRef = isRecord(contextRefs.capability_snapshot_ref)
    ? contextRefs.capability_snapshot_ref
    : isRecord(contextInjections.capability_snapshot_ref)
      ? contextInjections.capability_snapshot_ref
      : {};
  const bindingProfile = isRecord(capabilityBinding.profile) ? capabilityBinding.profile : {};
  const skillBindingItems = Array.isArray(capabilityBinding.skill_bindings)
    ? capabilityBinding.skill_bindings.filter(isRecord)
    : [];
  const toolBindingItems = Array.isArray(capabilityBinding.tool_bindings)
    ? capabilityBinding.tool_bindings.filter(isRecord)
    : [];
  const routeBinding = isRecord(capabilityBinding.route_binding) ? capabilityBinding.route_binding : {};
  const handoffBinding = isRecord(capabilityBinding.handoff_binding) ? capabilityBinding.handoff_binding : {};
  const toolPolicy = isRecord(contextRefs.tool_policy)
    ? contextRefs.tool_policy
    : isRecord(contextInjections.tool_policy)
      ? contextInjections.tool_policy
      : {};
  const preferredTools = Array.isArray(toolPolicy.preferred_tools)
    ? toolPolicy.preferred_tools.map(String)
    : [];
  const toolGuidance = Array.isArray(toolPolicy.guidance)
    ? toolPolicy.guidance.map(String)
    : [];
  const contextBudget = isRecord(contextManifest.context_budget) ? contextManifest.context_budget : {};
  const contextBudgetGate = isRecord(contextRefs.context_budget_gate) ? contextRefs.context_budget_gate : {};
  const contextBudgetGateDecision = isRecord(contextRefs.context_budget_gate_decision)
    ? contextRefs.context_budget_gate_decision
    : {};
  const loadedLocalRules = Array.isArray(contextManifest.local_rule_files) ? contextManifest.local_rule_files : [];
  const ignoredTargetPaths = Array.isArray(contextManifest.ignored_target_paths) ? contextManifest.ignored_target_paths : [];
  const profileContextFiles = Array.isArray(contextInjections.profile_context_files)
    ? contextInjections.profile_context_files.map(String)
    : [];
  const budgetWarnings = Array.isArray(contextBudget.warnings)
    ? contextBudget.warnings.filter(isRecord)
    : [];
  const budgetGateWarnings = Array.isArray(contextBudgetGate.warnings)
    ? contextBudgetGate.warnings.filter(isRecord)
    : [];
  const showContextBudgetGate = Object.keys(contextBudgetGate).length > 0 ||
    Object.keys(contextBudgetGateDecision).length > 0;
  const budgetEntries = [
    ['Skills', contextBudget.active_skill_count],
    ['Tools', contextBudget.required_tool_count],
    ['Profile ctx', contextBudget.profile_context_file_count],
    ['Local rules', contextBudget.local_rule_file_count],
    ['Targets', contextBudget.target_path_count],
    ['Static chars', contextBudget.estimated_static_chars],
  ].filter(([, value]) => value !== undefined && value !== null);
  const profileBriefing = typeof contextRefs.profile_briefing === 'string' ? contextRefs.profile_briefing : '';
  const handoffContractText = Object.keys(handoffContract).length > 0
    ? JSON.stringify(handoffContract, null, 2)
    : '';
  const executionTelemetry = isRecord(result?.execution_telemetry) ? result.execution_telemetry : {};
  const telemetryContext = isRecord(executionTelemetry.context) ? executionTelemetry.context : {};
  const telemetryUsage = isRecord(executionTelemetry.usage) ? executionTelemetry.usage : {};
  const telemetryArtifacts = isRecord(executionTelemetry.artifacts) ? executionTelemetry.artifacts : {};
  const telemetryHandoff = isRecord(executionTelemetry.handoff) ? executionTelemetry.handoff : {};
  const telemetryToolAvailability = isRecord(executionTelemetry.tool_availability) ? executionTelemetry.tool_availability : {};
  const telemetryModelPolicy = isRecord(executionTelemetry.model_policy) ? executionTelemetry.model_policy : {};
  const telemetryRequestedModel = isRecord(telemetryModelPolicy.requested) ? telemetryModelPolicy.requested : {};
  const telemetryEffectiveModel = isRecord(telemetryModelPolicy.effective) ? telemetryModelPolicy.effective : {};
  const requestedModelPolicy = Object.keys(telemetryRequestedModel).length > 0 ? telemetryRequestedModel : modelPolicy;
  const telemetryHooks = isRecord(executionTelemetry.hooks) ? executionTelemetry.hooks : {};
  const requiredHooks = Array.isArray(hookPolicy.required_hooks) ? hookPolicy.required_hooks.map(String) : [];
  const optionalHooks = Array.isArray(hookPolicy.optional_hooks) ? hookPolicy.optional_hooks.map(String) : [];
  const completedHooks = Array.isArray(telemetryHooks.completed_hooks) ? telemetryHooks.completed_hooks.map(String) : [];
  const missingHooks = Array.isArray(telemetryHooks.missing_required_hooks) ? telemetryHooks.missing_required_hooks.map(String) : [];
  const unsupportedHooks = Array.isArray(telemetryHooks.unsupported_required_hooks) ? telemetryHooks.unsupported_required_hooks.map(String) : [];
  const missingRequiredTools = Array.isArray(telemetryToolAvailability.missing_required_tools)
    ? telemetryToolAvailability.missing_required_tools.map(String)
    : [];
  const telemetryToolNames = Array.isArray(executionTelemetry.tool_names)
    ? executionTelemetry.tool_names.map(String)
    : [];
  const telemetryToolHints = Array.isArray(executionTelemetry.tool_hints)
    ? executionTelemetry.tool_hints.map(String)
    : [];
  const hasRuntimeTelemetry = Object.keys(executionTelemetry).length > 0;
  const execPolicy = isRecord(toolPolicy.exec_policy) ? toolPolicy.exec_policy : {};
  const disallowedRuntimeTools = telemetryToolNames.filter((toolName) => allowedTools.length > 0 && !allowedTools.includes(toolName));
  const execUsed = telemetryToolNames.includes('exec');
  const execPolicyWarning = execUsed && execPolicy.allowed === false;
  const preferredDedicatedTools = preferredTools.filter((toolName) => toolName !== 'exec' && allowedTools.includes(toolName));
  const firstExecIndex = telemetryToolNames.indexOf('exec');
  const execPriorityWarning = firstExecIndex >= 0 &&
    preferredDedicatedTools.length > 0 &&
    !preferredDedicatedTools.some((toolName) => telemetryToolNames.slice(0, firstExecIndex).includes(toolName));
  const hasToolPolicyWarnings = disallowedRuntimeTools.length > 0 || missingRequiredTools.length > 0 || execPolicyWarning || execPriorityWarning;

  const handleCopyLogs = () => {
    if (!result?.logs) return;
    navigator.clipboard.writeText(result.logs);
    setCopiedLogs(true);
    setTimeout(() => setCopiedLogs(false), 2000);
  };

  const handleCopyError = () => {
    if (!result?.error) return;
    navigator.clipboard.writeText(result.error);
    setCopiedError(true);
    setTimeout(() => setCopiedError(false), 2000);
  };

  // Color schemes based on node status
  const getStatusColor = (s: string) => {
    switch (s) {
      case 'SUCCESS':
        return {
          bg: 'bg-emerald-950/40 border-emerald-500/30 text-emerald-400',
          badge: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
          shadow: 'shadow-[0_0_15px_rgba(16,185,129,0.15)]',
        };
      case 'FAILED':
        return {
          bg: 'bg-rose-950/40 border-rose-500/30 text-rose-400',
          badge: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
          shadow: 'shadow-[0_0_15px_rgba(239,68,68,0.15)]',
        };
      case 'RUNNING':
        return {
          bg: 'bg-blue-950/40 border-blue-500/30 text-blue-400',
          badge: 'bg-blue-500/20 text-blue-300 border-blue-500/40 animate-pulse',
          shadow: 'shadow-[0_0_15px_rgba(59,130,246,0.15)]',
        };
      case 'SUSPENDED':
        return {
          bg: 'bg-amber-950/40 border-amber-500/30 text-amber-400',
          badge: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
          shadow: 'shadow-[0_0_15px_rgba(245,158,11,0.15)]',
        };
      default:
        return {
          bg: 'bg-slate-900/60 border-slate-700 text-slate-400',
          badge: 'bg-slate-800 text-slate-400 border-slate-700',
          shadow: '',
        };
    }
  };

  const colors = getStatusColor(status);
  const artifactsList = React.useMemo(() => {
    const list = result?.artifacts || [];
    return list.filter((art) => {
      const lower = art.path.toLowerCase();
      return !lower.includes('.venv/') && !lower.includes('.venv\\') &&
             !lower.includes('/.venv/') && !lower.includes('\\.venv\\');
    });
  }, [result]);

  const renderDiff = (diffText: string) => {
    const lines = diffText.split('\n');
    return (
      <div className="font-mono text-xs leading-relaxed overflow-x-auto whitespace-pre bg-slate-950 p-3 rounded-lg border border-slate-900">
        {lines.map((line, idx) => {
          let bg = 'hover:bg-slate-900/40';
          let text = 'text-slate-350';

          if (line.startsWith('+') && !line.startsWith('+++')) {
            bg = 'bg-emerald-950/30 text-emerald-300 border-l-2 border-emerald-500/60 px-1';
          } else if (line.startsWith('-') && !line.startsWith('---')) {
            bg = 'bg-rose-950/30 text-rose-300 border-l-2 border-rose-500/60 px-1';
          } else if (line.startsWith('@@')) {
            bg = 'bg-blue-950/20 text-blue-400/80 italic font-semibold';
          } else if (line.startsWith('diff --git') || line.startsWith('index ')) {
            bg = 'bg-slate-900/80 text-slate-400 font-semibold';
          }

          return (
            <div key={idx} className={`min-h-[1.5rem] px-2 py-0.5 border-b border-slate-900/20 ${bg} ${text}`}>
              {line}
            </div>
          );
        })}
      </div>
    );
  };

  const getFileName = (path: string) => {
    return path.split('/').pop() || path;
  };

  const renderChips = (items: string[], emptyText: string, className: string) => {
    if (items.length === 0) {
      return (
        <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
          {emptyText}
        </div>
      );
    }

    return (
      <div className="flex flex-wrap gap-1.5">
        {items.map((item, i) => (
          <span key={`${item}-${i}`} className={`px-2 py-1 rounded border text-[10px] font-mono ${className}`}>
            {item}
          </span>
        ))}
      </div>
    );
  };

  const renderBindingItems = (items: Record<string, any>[], emptyText: string) => {
    if (items.length === 0) {
      return (
        <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
          {emptyText}
        </div>
      );
    }

    return (
      <div className="space-y-1.5">
        {items.slice(0, 8).map((item, index) => (
          <div key={`${item.name || index}-${index}`} className="flex items-start justify-between gap-3 text-[10px] font-mono">
            <span className="text-slate-300 break-all">{String(item.name || '')}</span>
            <span className="text-cyan-300 text-right break-all">{String(item.source || '')}</span>
          </div>
        ))}
      </div>
    );
  };

  return (
    <div className={`fixed top-0 right-0 h-screen w-[480px] md:w-[600px] lg:w-[700px] z-50 theme-drawer border-l border-cyber-border shadow-2xl flex flex-col transition-all duration-300 backdrop-blur-md`}>
      {/* Panel Header */}
      <div className={`px-6 py-4 border-b border-cyber-border flex items-center justify-between ${colors.bg} ${colors.shadow}`}>
        <div className="flex items-center gap-3 min-w-0">
          <div className={`p-1.5 rounded-lg border ${colors.badge}`}>
            <Terminal className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <h2 className="font-extrabold text-sm text-cyber-text tracking-wide truncate max-w-[280px]" title={nodeId}>
              {shortId}
            </h2>
            <div className="flex items-center gap-2 mt-0.5">
              <span className={`text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border uppercase ${colors.badge}`}>
                {status}
              </span>
              {result && (
                <span className="text-[10px] text-slate-500 font-mono flex items-center gap-1">
                  <Clock className="w-3 h-3" /> {(result.duration_ms / 1000).toFixed(2)}s
                </span>
              )}
              {result?.execution_telemetry?.checkpoint_created && (
                <button
                  onClick={async () => {
                    if (window.confirm(lang === 'zh' ? '确定要回滚此任务所作的工作区修改吗？' : 'Are you sure you want to rollback workspace changes for this task?')) {
                      try {
                        const res = await fetch(`/api/dag/rollback/${node?.task.task_id}`, { method: 'POST' });
                        if (res.ok) {
                          alert(lang === 'zh' ? '回滚成功！' : 'Rollback successful!');
                        } else {
                          const err = await res.json();
                          alert(err.detail || 'Rollback failed');
                        }
                      } catch (e) {
                        console.error('Rollback failed', e);
                      }
                    }
                  }}
                  className="ml-2 px-1.5 py-0.5 rounded border border-rose-500/30 bg-rose-950/40 text-rose-300 hover:bg-rose-900/60 transition-colors text-[10px] flex items-center gap-1"
                >
                  <RefreshCw className="w-3 h-3" />
                  {t.rollback}
                </button>
              )}
            </div>
          </div>
        </div>
        <button 
          onClick={onClose}
          className="p-1.5 hover:bg-slate-900 rounded-md transition text-slate-400 hover:text-cyber-text border border-transparent hover:border-slate-800"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-cyber-border bg-slate-950/60 font-mono text-xs">
        <button
          onClick={() => setActiveTab('logs')}
          className={`flex-1 py-3 text-center border-b-2 font-semibold transition ${
            activeTab === 'logs'
              ? 'border-blue-500 text-blue-400 bg-blue-950/10'
              : 'border-transparent text-slate-500 hover:text-slate-350'
          }`}
        >
          {t.logsTitle}
        </button>
        <button
          onClick={() => setActiveTab('artifacts')}
          className={`flex-1 py-3 text-center border-b-2 font-semibold transition relative ${
            activeTab === 'artifacts'
              ? 'border-blue-500 text-blue-400 bg-blue-950/10'
              : 'border-transparent text-slate-500 hover:text-slate-350'
          }`}
        >
          {t.artifactsTitle}
          {artifactsList.length > 0 && (
            <span className="absolute top-2.5 right-4 px-1 rounded-sm bg-blue-600 text-[8px] text-white font-bold">
              {artifactsList.length}
            </span>
          )}
        </button>
        <button
          onClick={() => setActiveTab('capability')}
          className={`flex-1 py-3 text-center border-b-2 font-semibold transition ${
            activeTab === 'capability'
              ? 'border-blue-500 text-blue-400 bg-blue-950/10'
              : 'border-transparent text-slate-500 hover:text-slate-350'
          }`}
        >
          {t.capabilityTitle}
        </button>
        <button
          onClick={() => setActiveTab('details')}
          className={`flex-1 py-3 text-center border-b-2 font-semibold transition ${
            activeTab === 'details'
              ? 'border-blue-500 text-blue-400 bg-blue-950/10'
              : 'border-transparent text-slate-500 hover:text-slate-350'
          }`}
        >
          {lang === 'zh' ? '运行参数' : 'Parameters'}
        </button>
      </div>

      {/* Panel Content (Scrollable) */}
      <div className="flex-1 overflow-y-auto p-6 space-y-5 theme-main">
        {/* Goal Description (always visible at top of tabs for context) */}
        <div className="p-4 rounded-lg bg-slate-950 border border-cyber-border">
          <h3 className="text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono mb-2">
            {t.taskGoal}
          </h3>
          <p className="text-slate-300 text-xs leading-relaxed whitespace-pre-wrap select-text font-sans">
            {node.task.goal}
          </p>
        </div>

        {activeTab === 'logs' && (
          <div className="space-y-4">
            {/* Error Message if Failed */}
            {status === 'FAILED' && result?.error && (
              <div className="rounded-lg bg-rose-950/20 border border-rose-500/30 overflow-hidden">
                <div className="bg-rose-950/40 px-4 py-2 border-b border-rose-500/20 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-rose-400 font-mono text-xs font-bold">
                    <ShieldAlert className="w-4 h-4" /> {t.errorTitle}
                  </div>
                  <button
                    onClick={handleCopyError}
                    className="flex items-center gap-1.5 text-[10px] font-mono text-rose-300/80 hover:text-rose-200 transition"
                  >
                    {copiedError ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                    {copiedError ? t.copySuccess : t.copyError}
                  </button>
                </div>
                <div className="p-4 font-mono text-xs text-rose-350 select-text overflow-x-auto break-all whitespace-pre-wrap max-h-48 overflow-y-auto">
                  {result.error}
                </div>
              </div>
            )}

            {/* Standard Terminal Output Logs */}
            <div className="rounded-lg bg-slate-950 border border-cyber-border flex flex-col min-h-[300px]">
              <div className="px-4 py-2.5 border-b border-cyber-border bg-slate-950/90 flex items-center justify-between text-xs font-mono">
                <div className="flex items-center gap-2 text-slate-400">
                  <Terminal className="w-3.5 h-3.5 text-blue-400" />
                  <span>CONSOLE OUTPUT</span>
                </div>
                {result?.logs && (
                  <button
                    onClick={handleCopyLogs}
                    className="flex items-center gap-1.5 text-[10px] text-slate-400 hover:text-blue-400 transition"
                  >
                    {copiedLogs ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                    {copiedLogs ? t.copySuccess : t.copyLogs}
                  </button>
                )}
              </div>
              
              <div className="flex-1 p-4 font-mono text-xs text-slate-350 leading-relaxed overflow-x-auto select-text whitespace-pre bg-black/40 min-h-[250px] max-h-[500px]">
                {result?.logs ? (
                  result.logs
                ) : (
                  <div className="h-full flex items-center justify-center italic text-slate-650">
                    {t.noLogs}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === 'artifacts' && (
          <div className="space-y-4">
            <h3 className="text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono">
              {t.artifactsTitle}
            </h3>

            {artifactsList.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-650 italic font-mono border border-dashed border-slate-800 rounded-lg bg-slate-950/20">
                {t.noArtifacts}
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-2">
                {artifactsList.map((art) => (
                  <div 
                    key={art.id} 
                    className={`p-3.5 rounded-lg border transition-all ${
                      selectedArtifactPath === art.path 
                        ? 'bg-blue-950/10 border-blue-500/80 shadow-md' 
                        : 'bg-slate-950 border-cyber-border hover:border-slate-700/80'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex items-start gap-2.5 min-w-0">
                        <div className="p-2 rounded bg-slate-900 border border-slate-800 mt-0.5">
                          <FileText className="w-4 h-4 text-emerald-400" />
                        </div>
                        <div className="min-w-0 font-mono">
                          <div className="text-xs font-bold text-slate-200 truncate" title={getFileName(art.path)}>
                            {getFileName(art.path)}
                          </div>
                          <div className="text-[9px] text-slate-500/80 truncate mt-0.5" title={art.path}>
                            {art.path}
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          onClick={() => setSelectedArtifactPath(selectedArtifactPath === art.path ? null : art.path)}
                          className={`px-2 py-1 rounded text-[10px] font-mono font-bold flex items-center gap-1 transition ${
                            selectedArtifactPath === art.path
                              ? 'bg-blue-600 text-white'
                              : 'bg-slate-900 hover:bg-slate-800 text-slate-350 border border-slate-850'
                          }`}
                        >
                          <BookOpen className="w-3 h-3" />
                          {t.previewArtifact}
                        </button>
                        <a
                          href={`/api/artifacts/content?path=${encodeURIComponent(art.path)}`}
                          download={getFileName(art.path)}
                          className="p-1 bg-slate-900 hover:bg-slate-800 text-slate-400 hover:text-cyber-text border border-slate-800 rounded"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </a>
                      </div>
                    </div>

                    {/* Preview window embedded */}
                    {selectedArtifactPath === art.path && (
                      <div className="mt-4 border-t border-slate-850 pt-4">
                        {artifactLoading ? (
                          <div className="py-8 flex items-center justify-center gap-2 text-xs font-mono text-slate-500">
                            <RefreshCw className="w-4 h-4 animate-spin text-blue-500" />
                            <span>{t.loadingArtifact}</span>
                          </div>
                        ) : art.type === 'code_patch' ? (
                          renderDiff(artifactContent)
                        ) : (
                          <pre className="font-mono text-[11px] text-slate-300 p-3 leading-relaxed whitespace-pre-wrap select-text bg-black/60 rounded-lg border border-slate-900 max-h-[300px] overflow-y-auto">
                            {artifactContent}
                          </pre>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'capability' && (
          <div className="space-y-4">
            <h3 className="text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono">
              {t.capabilityTitle}
            </h3>

            <div className="rounded-lg bg-slate-950 border border-cyber-border divide-y divide-cyber-border font-mono text-xs">
              <div className="p-3 flex justify-between gap-4">
                <span className="text-slate-550">{t.agentProfile}</span>
                <span className="text-cyan-300 text-right font-semibold select-all break-all">
                  {agentProfile || (lang === 'zh' ? '未指定' : 'Unspecified')}
                </span>
              </div>
              <div className="p-3 flex justify-between gap-4">
                <span className="text-slate-550">Task ID</span>
                <span className="text-slate-350 text-right select-all break-all">{node.task.task_id}</span>
              </div>
              {result?.worker_id && (
                <div className="p-3 flex justify-between gap-4">
                  <span className="text-slate-550">{t.workerId}</span>
                  <span className="text-blue-450 font-bold flex items-center gap-1">
                    <Cpu className="w-3.5 h-3.5" /> {result.worker_id}
                  </span>
                </div>
              )}
              <div className="p-3 flex justify-between gap-4">
                <span className="text-slate-550">{t.workerPool}</span>
                <span className="text-blue-300 text-right font-semibold select-all break-all">
                  {typeof executionRoute.worker_pool === 'string' ? executionRoute.worker_pool : t.noRoute}
                </span>
              </div>
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono flex items-center gap-1.5">
                <Cpu className="w-3 h-3 text-emerald-400" /> {t.runtimeTelemetry}
              </h4>
              {hasRuntimeTelemetry ? (
                <div className="rounded-lg bg-slate-950 border border-cyber-border p-3 space-y-3 font-mono text-xs">
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                    {[
                      [t.contextMode, telemetryContext.skill_context_mode || executionTelemetry.context_mode],
                      [t.tokenUsage, telemetryUsage.total_tokens],
                      ['Prompt', telemetryUsage.prompt_tokens],
                      ['Completion', telemetryUsage.completion_tokens],
                      [t.generatedArtifacts, telemetryArtifacts.generated_count],
                      [t.handoffMissing, telemetryHandoff.missing_count],
                    ].filter(([, value]) => value !== undefined && value !== null && String(value).length > 0).map(([label, value]) => (
                      <div key={label}>
                        <div className="text-[9px] uppercase text-slate-600">{label}</div>
                        <div className="text-emerald-300 break-all">{String(value)}</div>
                      </div>
                    ))}
                  </div>
                  {telemetryToolNames.length > 0 && (
                    <div className="space-y-2">
                      <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.toolHints}</div>
                      {renderChips(
                        telemetryToolNames,
                        '',
                        'bg-emerald-950/10 border-emerald-500/20 text-emerald-300'
                      )}
                    </div>
                  )}
                  {telemetryToolHints.length > 0 && (
                    <pre className="font-mono text-[10px] text-slate-300 p-2 leading-relaxed whitespace-pre-wrap select-text bg-black/40 rounded border border-slate-900 max-h-[140px] overflow-y-auto">
                      {telemetryToolHints.slice(0, 6).join('\n')}
                    </pre>
                  )}
                  {hasToolPolicyWarnings && (
                    <div className="space-y-2 rounded border border-amber-500/20 bg-amber-950/10 p-2">
                      <div className="text-[9px] font-bold uppercase tracking-widest text-amber-300">
                        {t.toolPolicyWarnings}
                      </div>
                      {disallowedRuntimeTools.length > 0 && (
                        <div className="space-y-1">
                          <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.disallowedRuntimeTools}</div>
                          {renderChips(
                            disallowedRuntimeTools,
                            '',
                            'bg-amber-950/20 border-amber-500/30 text-amber-300'
                          )}
                        </div>
                      )}
                      {missingRequiredTools.length > 0 && (
                        <div className="space-y-1">
                          <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.missingRequiredTools}</div>
                          {renderChips(
                            missingRequiredTools,
                            '',
                            'bg-rose-950/20 border-rose-500/30 text-rose-300'
                          )}
                        </div>
                      )}
                      {execPolicyWarning && (
                        <div className="font-mono text-[10px] text-amber-200">
                          {t.execPolicyWarning}: exec
                        </div>
                      )}
                      {execPriorityWarning && (
                        <div className="font-mono text-[10px] text-amber-200">
                          {t.execPriorityWarning}: {preferredDedicatedTools.slice(0, 4).join(', ')}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ) : (
                <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
                  {t.noRuntimeTelemetry}
                </div>
              )}
            </div>

            {Object.keys(executionRoute).length > 0 && (
              <div className="rounded-lg bg-slate-950 border border-cyber-border divide-y divide-cyber-border font-mono text-xs">
                <div className="px-3 py-2 text-[10px] font-bold text-slate-500 uppercase tracking-widest">
                  {t.executionRoute}
                </div>
                <div className="p-3 grid grid-cols-2 gap-3">
                  <div>
                    <div className="text-[9px] uppercase text-slate-600">{t.routeRuntime}</div>
                    <div className="text-slate-300 break-all">{String(executionRoute.runtime || 'nanomate')}</div>
                  </div>
                  <div>
                    <div className="text-[9px] uppercase text-slate-600">{t.workerPool}</div>
                    <div className="text-blue-300 break-all">{String(executionRoute.worker_pool || 'default')}</div>
                  </div>
                  <div>
                    <div className="text-[9px] uppercase text-slate-600">{t.isolationMode}</div>
                    <div className="text-cyan-300 break-all">{String(executionRoute.isolation || 'task_session')}</div>
                  </div>
                  <div>
                    <div className="text-[9px] uppercase text-slate-600">{t.handoffMode}</div>
                    <div className="text-emerald-300 break-all">{String(executionRoute.handoff_mode || 'artifact_contract')}</div>
                  </div>
                </div>
              </div>
            )}

            {(Object.keys(requestedModelPolicy).length > 0 || Object.keys(telemetryEffectiveModel).length > 0) && (
              <div className="rounded-lg bg-slate-950 border border-cyber-border divide-y divide-cyber-border font-mono text-xs">
                <div className="px-3 py-2 text-[10px] font-bold text-slate-500 uppercase tracking-widest">
                  {t.modelPolicy}
                </div>
                <div className="p-3 grid grid-cols-2 gap-3">
                  {[
                    [t.modelPolicySource, requestedModelPolicy.source || 'worker_default'],
                    [t.modelProvider, requestedModelPolicy.provider || telemetryEffectiveModel.provider || 'default'],
                    [t.modelName, requestedModelPolicy.model || telemetryEffectiveModel.model || 'default'],
                    [t.reasoningEffort, requestedModelPolicy.reasoning_effort || telemetryEffectiveModel.reasoning_effort],
                  ].filter(([, value]) => value !== undefined && value !== null && String(value).length > 0).map(([label, value]) => (
                    <div key={label}>
                      <div className="text-[9px] uppercase text-slate-600">{label}</div>
                      <div className="text-violet-300 break-all">{String(value)}</div>
                    </div>
                  ))}
                </div>
                {Object.keys(telemetryEffectiveModel).length > 0 && (
                  <div className="p-3">
                    <div className="text-[9px] uppercase tracking-widest text-slate-600 mb-1">{t.effectiveModel}</div>
                    <div className="text-[10px] leading-relaxed text-slate-300 break-all">
                      {[
                        telemetryEffectiveModel.provider ? `${t.modelProvider}=${telemetryEffectiveModel.provider}` : '',
                        telemetryEffectiveModel.model ? `${t.modelName}=${telemetryEffectiveModel.model}` : '',
                        telemetryEffectiveModel.reasoning_effort ? `${t.reasoningEffort}=${telemetryEffectiveModel.reasoning_effort}` : '',
                      ].filter(Boolean).join(', ') || t.noModelPolicy}
                    </div>
                  </div>
                )}
              </div>
            )}

            {(Object.keys(hookPolicy).length > 0 || Object.keys(telemetryHooks).length > 0) && (
              <div className="rounded-lg bg-slate-950 border border-cyber-border p-3 space-y-3 font-mono text-xs">
                <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest">
                  {t.hookPolicy}
                </div>
                <div className="grid grid-cols-2 gap-3">
                  {[
                    ['Mode', telemetryHooks.mode || hookPolicy.mode || 'audit'],
                    ['Source', telemetryHooks.source || hookPolicy.source || 'registry_default'],
                    ['OK', Object.keys(telemetryHooks).length > 0 ? String(telemetryHooks.ok !== false) : undefined],
                  ].filter(([, value]) => value !== undefined && value !== null && String(value).length > 0).map(([label, value]) => (
                    <div key={label}>
                      <div className="text-[9px] uppercase text-slate-600">{label}</div>
                      <div className="text-teal-300 break-all">{String(value)}</div>
                    </div>
                  ))}
                </div>
                {requiredHooks.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.requiredHooks}</div>
                    {renderChips(requiredHooks, '', 'bg-teal-950/10 border-teal-500/20 text-teal-300')}
                  </div>
                )}
                {optionalHooks.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.optionalHooks}</div>
                    {renderChips(optionalHooks, '', 'bg-slate-950 border-slate-700 text-slate-300')}
                  </div>
                )}
                {completedHooks.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.completedHooks}</div>
                    {renderChips(completedHooks, '', 'bg-emerald-950/10 border-emerald-500/20 text-emerald-300')}
                  </div>
                )}
                {(missingHooks.length > 0 || unsupportedHooks.length > 0) && (
                  <div className="space-y-2 rounded border border-amber-500/20 bg-amber-950/10 p-2">
                    {missingHooks.length > 0 && (
                      <div className="space-y-1">
                        <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.missingHooks}</div>
                        {renderChips(missingHooks, '', 'bg-rose-950/20 border-rose-500/30 text-rose-300')}
                      </div>
                    )}
                    {unsupportedHooks.length > 0 && (
                      <div className="space-y-1">
                        <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.unsupportedHooks}</div>
                        {renderChips(unsupportedHooks, '', 'bg-amber-950/20 border-amber-500/30 text-amber-300')}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                {t.capabilityContract}
              </h4>
              {Object.keys(capabilityContract).length > 0 ? (
                <div className="rounded-lg bg-slate-950 border border-cyber-border divide-y divide-cyber-border font-mono text-xs">
                  {[
                    [t.contractType, capabilityContract.contract_type],
                    [t.contractReady, capabilityContract.ready === false ? 'false' : 'true'],
                    [t.agentProfile, capabilityContract.agent_profile],
                    [t.workerPool, capabilityContract.worker_pool],
                  ].filter(([, value]) => value !== undefined && value !== null && String(value).length > 0).map(([label, value]) => (
                    <div key={label} className="p-3 flex justify-between gap-4">
                      <span className="text-slate-550">{label}</span>
                      <span className="text-cyan-300 text-right break-all">{String(value)}</span>
                    </div>
                  ))}
                  {Array.isArray(capabilityContract.warnings) && capabilityContract.warnings.length > 0 && (
                    <div className="p-3">
                      <div className="text-[9px] uppercase text-slate-600 mb-1">{t.contractWarnings}</div>
                      <pre className="text-[10px] leading-relaxed text-amber-300 whitespace-pre-wrap break-words">
                        {JSON.stringify(capabilityContract.warnings, null, 2)}
                      </pre>
                    </div>
                  )}
                </div>
              ) : (
                <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
                  {t.noCapabilityContract}
                </div>
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                {t.capabilityBinding}
              </h4>
              {Object.keys(capabilityBinding).length > 0 ? (
                <div className="rounded-lg bg-slate-950 border border-cyber-border p-3 space-y-3 font-mono text-xs">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <div className="text-[9px] uppercase text-slate-600">{t.profileSource}</div>
                      <div className="text-cyan-300 break-all">{String(bindingProfile.source || 'unknown')}</div>
                    </div>
                    <div>
                      <div className="text-[9px] uppercase text-slate-600">{t.workerPool}</div>
                      <div className="text-blue-300 break-all">{String(routeBinding.worker_pool || executionRoute.worker_pool || 'default')}</div>
                    </div>
                  </div>
                  {bindingProfile.reason && (
                    <div>
                      <div className="text-[9px] uppercase text-slate-600 mb-1">{t.bindingReason}</div>
                      <div className="text-[10px] leading-relaxed text-slate-300">{String(bindingProfile.reason)}</div>
                    </div>
                  )}
                  <div>
                    <div className="text-[9px] uppercase text-slate-600 mb-1">{t.skillBindings}</div>
                    {renderBindingItems(skillBindingItems, t.noSkills)}
                  </div>
                  <div>
                    <div className="text-[9px] uppercase text-slate-600 mb-1">{t.toolBindings}</div>
                    {renderBindingItems(toolBindingItems, t.noTools)}
                  </div>
                  {Object.keys(handoffBinding).length > 0 && (
                    <div className="flex items-start justify-between gap-3 text-[10px]">
                      <span className="text-slate-600 uppercase">{t.handoffBinding}</span>
                      <span className="text-emerald-300 text-right break-all">{String(handoffBinding.source || '')}</span>
                    </div>
                  )}
                </div>
              ) : (
                <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
                  {t.noCapabilityBinding}
                </div>
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                {t.capabilitySnapshot}
              </h4>
              {Object.keys(capabilitySnapshotRef).length > 0 ? (
                <div className="rounded-lg bg-slate-950 border border-cyber-border divide-y divide-cyber-border font-mono text-xs">
                  {[
                    ['Snapshot', capabilitySnapshotRef.snapshot_sha256],
                    ['Catalog', capabilitySnapshotRef.planner_catalog_sha256],
                    ['Config', capabilitySnapshotRef.config_sha256],
                  ].filter(([, value]) => value).map(([label, value]) => (
                    <div key={label} className="p-3 flex justify-between gap-4">
                      <span className="text-slate-550">{label}</span>
                      <span className="text-blue-300 text-right select-all break-all">{String(value)}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
                  {t.noCapabilitySnapshot}
                </div>
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono flex items-center gap-1.5">
                <BookOpen className="w-3 h-3 text-emerald-400" /> {t.activeSkills}
              </h4>
              {renderChips(
                activeSkills,
                t.noSkills,
                'bg-emerald-950/10 border-emerald-500/20 text-emerald-300'
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono flex items-center gap-1.5">
                <Wrench className="w-3 h-3 text-blue-400" /> {t.allowedTools}
              </h4>
              {renderChips(
                allowedTools,
                t.noTools,
                'bg-blue-950/10 border-blue-500/20 text-blue-300'
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono flex items-center gap-1.5">
                <Wrench className="w-3 h-3 text-cyan-400" /> {t.toolPolicy}
              </h4>
              {Object.keys(toolPolicy).length > 0 ? (
                <div className="rounded-lg bg-slate-950 border border-cyber-border p-3 space-y-3 font-mono text-xs">
                  {preferredTools.length > 0 && (
                    <div className="space-y-2">
                      <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.preferredTools}</div>
                      {renderChips(
                        preferredTools,
                        '',
                        'bg-cyan-950/10 border-cyan-500/20 text-cyan-300'
                      )}
                    </div>
                  )}
                  {toolGuidance.length > 0 && (
                    <div className="space-y-1">
                      <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.toolGuidance}</div>
                      {toolGuidance.slice(0, 6).map((item, index) => (
                        <div key={`${item}-${index}`} className="text-[10px] leading-relaxed text-slate-300">
                          {item}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
                  {t.noToolPolicy}
                </div>
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                {t.targetPaths}
              </h4>
              {renderChips(
                targetPaths,
                t.noTargetPaths,
                'bg-cyan-950/10 border-cyan-500/20 text-cyan-300'
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                {t.loadedLocalRules}
              </h4>
              {renderChips(
                loadedLocalRules,
                t.noLocalRules,
                'bg-violet-950/10 border-violet-500/20 text-violet-300'
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                {t.profileContextFiles}
              </h4>
              {renderChips(
                profileContextFiles,
                t.noProfileContext,
                'bg-fuchsia-950/10 border-fuchsia-500/20 text-fuchsia-300'
              )}
            </div>

            {budgetEntries.length > 0 && (
              <div className="rounded-lg bg-slate-950 border border-cyber-border divide-y divide-cyber-border font-mono text-xs">
                <div className="px-3 py-2 text-[10px] font-bold text-slate-500 uppercase tracking-widest">
                  {t.contextBudget}
                </div>
                <div className="p-3 grid grid-cols-2 sm:grid-cols-3 gap-3">
                  {budgetEntries.map(([label, value]) => (
                    <div key={label}>
                      <div className="text-[9px] uppercase text-slate-600">{label}</div>
                      <div className="text-slate-300 break-all">{String(value)}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {budgetWarnings.length > 0 && (
              <div className="space-y-2 rounded-lg border border-amber-500/20 bg-amber-950/10 p-3">
                <h4 className="text-[10px] font-bold text-amber-300 uppercase tracking-widest font-mono flex items-center gap-1.5">
                  <AlertTriangle className="w-3 h-3" /> {t.contextBudgetWarnings}
                </h4>
                <div className="space-y-1">
                  {budgetWarnings.map((warning, index) => (
                    <div key={`${warning.field || index}`} className="font-mono text-[10px] text-amber-200 break-all">
                      {String(warning.field || 'context')}: {String(warning.actual || 0)} / {String(warning.limit || 0)}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {showContextBudgetGate && (
              <div className="space-y-3 rounded-lg border border-cyan-500/20 bg-cyan-950/10 p-3">
                <h4 className="text-[10px] font-bold text-cyan-300 uppercase tracking-widest font-mono flex items-center gap-1.5">
                  <AlertTriangle className="w-3 h-3" /> {t.contextBudgetGate}
                </h4>
                <div className="grid grid-cols-2 gap-3 font-mono text-[10px]">
                  {contextBudgetGate.action && (
                    <div>
                      <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.gateAction}</div>
                      <div className="text-cyan-200 uppercase">{String(contextBudgetGate.action)}</div>
                    </div>
                  )}
                  {contextBudgetGate.warning_count !== undefined && (
                    <div>
                      <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.contextBudgetWarnings}</div>
                      <div className="text-cyan-200">{String(contextBudgetGate.warning_count)}</div>
                    </div>
                  )}
                  {contextBudgetGateDecision.decision && (
                    <div>
                      <div className="text-[9px] uppercase tracking-widest text-slate-600">{t.gateDecision}</div>
                      <div className="text-emerald-300">{String(contextBudgetGateDecision.decision)}</div>
                    </div>
                  )}
                </div>
                {(contextBudgetGate.reason || contextBudgetGateDecision.reason) && (
                  <div className="rounded border border-cyan-500/20 bg-black/20 px-3 py-2 font-mono text-[10px] leading-relaxed text-cyan-100">
                    <span className="text-slate-500">{t.gateReason}: </span>
                    {String(contextBudgetGate.reason || contextBudgetGateDecision.reason)}
                  </div>
                )}
                {budgetGateWarnings.length > 0 && (
                  <div className="space-y-1">
                    {budgetGateWarnings.map((warning, index) => (
                      <div key={`${warning.field || index}`} className="font-mono text-[10px] text-cyan-200 break-all">
                        {String(warning.field || 'context')}: {String(warning.actual || 0)} / {String(warning.limit || 0)}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {ignoredTargetPaths.length > 0 && (
              <div className="space-y-2 rounded-lg border border-amber-500/20 bg-amber-950/10 p-3">
                <h4 className="text-[10px] font-bold text-amber-300 uppercase tracking-widest font-mono flex items-center gap-1.5">
                  <AlertTriangle className="w-3 h-3" /> {t.ignoredTargetPaths}
                </h4>
                {renderChips(
                  ignoredTargetPaths,
                  t.noIgnoredTargets,
                  'bg-amber-950/20 border-amber-500/30 text-amber-300'
                )}
              </div>
            )}

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                {t.runtimeBriefing}
              </h4>
              {profileBriefing ? (
                <pre className="font-mono text-[11px] text-slate-300 p-3 leading-relaxed whitespace-pre-wrap select-text bg-black/60 rounded-lg border border-slate-900 max-h-[220px] overflow-y-auto">
                  {profileBriefing}
                </pre>
              ) : (
                <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
                  {t.noBriefing}
                </div>
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                {t.handoffContract}
              </h4>
              {handoffContractText ? (
                <pre className="font-mono text-[11px] text-slate-300 p-3 leading-relaxed whitespace-pre-wrap select-text bg-black/60 rounded-lg border border-slate-900 max-h-[260px] overflow-y-auto">
                  {handoffContractText}
                </pre>
              ) : (
                <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
                  {t.noContract}
                </div>
              )}
            </div>

            {showHandoffRepair && (
              <div className="space-y-3 rounded-lg border border-cyan-500/20 bg-cyan-950/10 p-3">
                <h4 className="text-[10px] font-bold text-cyan-300 uppercase tracking-widest font-mono flex items-center gap-1.5">
                  <Wrench className="w-3 h-3" /> {t.handoffRepair}
                </h4>

                {typeof handoffRepairFor.target_task_id === 'string' && (
                  <div className="flex items-start justify-between gap-3 rounded border border-cyan-500/20 bg-black/20 px-3 py-2 font-mono text-[10px]">
                    <span className="text-slate-500">{t.repairTarget}</span>
                    <span className="text-cyan-200 text-right break-all">{handoffRepairFor.target_task_id}</span>
                  </div>
                )}

                {handoffRepairTaskIds.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-[9px] font-bold uppercase tracking-widest text-slate-500 font-mono">
                      {t.repairTasks}
                    </div>
                    {renderChips(
                      handoffRepairTaskIds,
                      '',
                      'bg-cyan-950/20 border-cyan-500/30 text-cyan-300'
                    )}
                  </div>
                )}

                {repairBlockers.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-[9px] font-bold uppercase tracking-widest text-slate-500 font-mono">
                      {t.missingArtifacts}
                    </div>
                    {repairBlockers.map((blocker, i) => {
                      const sourceTask = String(blocker.source_task_id || `source-${i + 1}`);
                      const missing = Array.isArray(blocker.missing_artifacts)
                        ? blocker.missing_artifacts.map(String)
                        : [];
                      return (
                        <div key={`${sourceTask}-${i}`} className="rounded border border-cyan-500/20 bg-black/20 p-2">
                          <div className="mb-1 truncate text-[10px] font-mono font-bold text-cyan-200" title={sourceTask}>
                            {sourceTask}
                          </div>
                          {renderChips(
                            missing,
                            '',
                            'bg-cyan-950/20 border-cyan-500/30 text-cyan-300'
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}

                {repairedBlockers.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-[9px] font-bold uppercase tracking-widest text-emerald-300 font-mono">
                      {t.repairedBlockers}
                    </div>
                    {repairedBlockers.map((blocker, i) => {
                      const sourceTask = String(blocker.source_task_id || `source-${i + 1}`);
                      const repairTask = String(blocker.repair_task_id || '');
                      const missing = Array.isArray(blocker.missing_artifacts)
                        ? blocker.missing_artifacts.map(String)
                        : [];
                      return (
                        <div key={`${sourceTask}-${repairTask}-${i}`} className="rounded border border-emerald-500/20 bg-emerald-950/10 p-2">
                          <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
                            <span className="font-bold text-emerald-300">{sourceTask}</span>
                            {repairTask && (
                              <span className="rounded border border-emerald-500/20 bg-black/20 px-1.5 py-0.5 text-[9px] text-emerald-200">
                                {repairTask}
                              </span>
                            )}
                          </div>
                          <div className="mt-1">
                            {renderChips(
                              missing,
                              '',
                              'bg-emerald-950/20 border-emerald-500/30 text-emerald-300'
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {openHandoffBlockers.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-[9px] font-bold uppercase tracking-widest text-amber-300 font-mono">
                      {t.openBlockers}
                    </div>
                    {openHandoffBlockers.map((blocker, i) => {
                      const sourceTask = String(blocker.source_task_id || `source-${i + 1}`);
                      const missing = Array.isArray(blocker.missing_artifacts)
                        ? blocker.missing_artifacts.map(String)
                        : [];
                      return (
                        <div key={`${sourceTask}-open-${i}`} className="rounded border border-amber-500/20 bg-amber-950/10 p-2">
                          <div className="mb-1 truncate text-[10px] font-mono font-bold text-amber-300" title={sourceTask}>
                            {sourceTask}
                          </div>
                          {renderChips(
                            missing,
                            '',
                            'bg-amber-950/20 border-amber-500/30 text-amber-300'
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            <div className="space-y-2">
              <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                {t.upstreamHandoffs}
              </h4>
              {upstreamHandoffItems.length > 0 ? (
                <div className="space-y-2">
                  {upstreamHandoffItems.map((handoff, i) => {
                    const sourceTask = String(handoff.source_task_id || handoff.task_id || `handoff-${i + 1}`);
                    const profile = String(handoff.agent_profile || 'unknown_profile');
                    const handoffStatus = String(handoff.status || 'UNKNOWN');
                    const excerpt = typeof handoff.response_excerpt === 'string' ? handoff.response_excerpt : '';
                    const sourceArtifact = typeof handoff.source_artifact_id === 'string' ? handoff.source_artifact_id : '';
                    const contract = isRecord(handoff.handoff_contract) ? handoff.handoff_contract : {};
                    const validation = isRecord(handoff.handoff_validation) ? handoff.handoff_validation : {};
                    const validationOk = validation.ok === true || handoff.handoff_ok === true;
                    const hasValidationSignal = Object.keys(validation).length > 0 || handoff.handoff_ok !== undefined;
                    const missingArtifacts = Array.isArray(validation.missing_artifacts)
                      ? validation.missing_artifacts.map(String)
                      : Array.isArray(handoff.missing_artifacts)
                        ? handoff.missing_artifacts.map(String)
                        : [];
                    const generatedArtifactCount = Number(handoff.generated_artifact_count || 0);
                    const validationChecks = Array.isArray(validation.checks)
                      ? validation.checks.filter(isRecord)
                      : [];
                    const summaryArtifactEvidence = isRecord(handoff.artifact_evidence)
                      ? handoff.artifact_evidence
                      : {};
                    return (
                      <div key={`${sourceTask}-${i}`} className="rounded-lg border border-emerald-500/20 bg-emerald-950/10 p-3 font-mono">
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <div className="truncate text-xs font-bold text-emerald-300" title={sourceTask}>
                              {sourceTask}
                            </div>
                            <div className="mt-0.5 flex flex-wrap gap-1.5 text-[9px]">
                              <span className="rounded border border-cyan-500/20 bg-cyan-950/10 px-1.5 py-0.5 text-cyan-300">
                                {profile}
                              </span>
                              <span className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-slate-300">
                                {handoffStatus}
                              </span>
                              {hasValidationSignal && (
                                <span className={`rounded border px-1.5 py-0.5 ${
                                  validationOk
                                    ? 'border-emerald-500/20 bg-emerald-950/20 text-emerald-300'
                                    : 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                                }`}>
                                  {t.handoffValidation}: {validationOk ? t.validationOk : t.validationMissing}
                                </span>
                              )}
                              {generatedArtifactCount > 0 && (
                                <span className="rounded border border-emerald-500/20 bg-emerald-950/20 px-1.5 py-0.5 text-emerald-300">
                                  artifacts: {generatedArtifactCount}
                                </span>
                              )}
                            </div>
                          </div>
                        </div>
                        {excerpt && (
                          <p className="mt-2 text-[11px] leading-relaxed text-slate-300 whitespace-pre-wrap">
                            {excerpt}
                          </p>
                        )}
                        {Object.keys(contract).length > 0 && (
                          <pre className="mt-2 max-h-28 overflow-y-auto rounded border border-slate-900 bg-black/40 p-2 text-[10px] text-slate-350 whitespace-pre-wrap">
                            {JSON.stringify(contract, null, 2)}
                          </pre>
                        )}
                        {missingArtifacts.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {missingArtifacts.map((item) => (
                              <span key={item} className="rounded border border-amber-500/30 bg-amber-950/20 px-1.5 py-0.5 text-[9px] text-amber-300">
                                {item}
                              </span>
                            ))}
                          </div>
                        )}
                        {validationChecks.length > 0 && (
                          <div className="mt-3 space-y-1.5">
                            <div className="text-[9px] font-bold uppercase tracking-widest text-slate-500">
                              {t.evidenceChecks}
                            </div>
                            {validationChecks.map((check, checkIndex) => {
                              const checkName = String(check.name || `check-${checkIndex + 1}`);
                              const requiredTypes = Array.isArray(check.required_evidence_types)
                                ? check.required_evidence_types.map(String)
                                : [];
                              const evidence = Array.isArray(check.evidence)
                                ? check.evidence.filter(isRecord)
                                : [];
                              const satisfied = check.satisfied === true;
                              return (
                                <div key={`${sourceTask}-${checkName}-${checkIndex}`} className="rounded border border-slate-800 bg-black/20 p-2">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="truncate text-[10px] font-bold text-slate-300" title={checkName}>
                                      {checkName}
                                    </span>
                                    <span className={`rounded border px-1.5 py-0.5 text-[9px] ${
                                      satisfied
                                        ? 'border-emerald-500/20 bg-emerald-950/20 text-emerald-300'
                                        : 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                                    }`}>
                                      {satisfied ? t.validationOk : t.validationMissing}
                                    </span>
                                  </div>
                                  {requiredTypes.length > 0 && (
                                    <div className="mt-1">
                                      {renderChips(
                                        requiredTypes,
                                        '',
                                        'bg-cyan-950/10 border-cyan-500/20 text-cyan-300'
                                      )}
                                    </div>
                                  )}
                                  {evidence.length > 0 && (
                                    <div className="mt-1 space-y-1">
                                      {evidence.map((item, evidenceIndex) => {
                                        const evidenceType = String(item.type || 'evidence');
                                        const evidencePath = typeof item.path === 'string' ? item.path : '';
                                        return (
                                          <div key={`${evidenceType}-${evidenceIndex}`} className="truncate text-[9px] text-slate-500" title={evidencePath || evidenceType}>
                                            {evidenceType}{evidencePath ? ` · ${evidencePath}` : ''}
                                          </div>
                                        );
                                      })}
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}
                        {validationChecks.length === 0 && Object.keys(summaryArtifactEvidence).length > 0 && (
                          <div className="mt-3 space-y-1.5">
                            <div className="text-[9px] font-bold uppercase tracking-widest text-slate-500">
                              {t.evidenceChecks}
                            </div>
                            {Object.entries(summaryArtifactEvidence).slice(0, 6).map(([artifactName, evidenceItems]) => {
                              const evidence = Array.isArray(evidenceItems)
                                ? evidenceItems.filter(isRecord)
                                : [];
                              return (
                                <div key={`${sourceTask}-${artifactName}`} className="rounded border border-slate-800 bg-black/20 p-2">
                                  <div className="truncate text-[10px] font-bold text-slate-300" title={artifactName}>
                                    {artifactName}
                                  </div>
                                  {evidence.length > 0 && (
                                    <div className="mt-1 space-y-1">
                                      {evidence.map((item, evidenceIndex) => {
                                        const evidenceType = String(item.type || 'evidence');
                                        const evidencePath = typeof item.path === 'string' ? item.path : '';
                                        return (
                                          <div key={`${evidenceType}-${evidenceIndex}`} className="truncate text-[9px] text-slate-500" title={evidencePath || evidenceType}>
                                            {evidenceType}{evidencePath ? ` · ${evidencePath}` : ''}
                                          </div>
                                        );
                                      })}
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}
                        {sourceArtifact && (
                          <div className="mt-2 truncate text-[9px] text-slate-600" title={sourceArtifact}>
                            {t.sourceArtifact}: {sourceArtifact}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="px-3 py-2 rounded border border-dashed border-slate-800 bg-slate-950/40 text-[10px] font-mono text-slate-600 italic">
                  {t.noHandoffs}
                </div>
              )}
            </div>

            {(unresolvedSkills.length > 0 || unresolvedTools.length > 0) && (
              <div className="space-y-3 rounded-lg border border-amber-500/20 bg-amber-950/10 p-3">
                {unresolvedSkills.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-[10px] font-bold text-amber-300 uppercase tracking-widest font-mono flex items-center gap-1.5">
                      <AlertTriangle className="w-3 h-3" /> {t.unresolvedSkills}
                    </h4>
                    {renderChips(
                      unresolvedSkills,
                      '',
                      'bg-amber-950/20 border-amber-500/30 text-amber-300'
                    )}
                  </div>
                )}
                {unresolvedTools.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-[10px] font-bold text-amber-300 uppercase tracking-widest font-mono flex items-center gap-1.5">
                      <AlertTriangle className="w-3 h-3" /> {t.unresolvedTools}
                    </h4>
                    {renderChips(
                      unresolvedTools,
                      '',
                      'bg-amber-950/20 border-amber-500/30 text-amber-300'
                    )}
                  </div>
                )}
              </div>
            )}

            {node.task.constraints && node.task.constraints.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[10px] font-bold text-slate-550 uppercase tracking-widest font-mono flex items-center gap-1 text-amber-500/80">
                  <AlertTriangle className="w-3 h-3" /> {t.constraints}
                </h4>
                {renderChips(
                  node.task.constraints,
                  '',
                  'bg-amber-950/10 border-amber-500/20 text-amber-300'
                )}
              </div>
            )}
          </div>
        )}

        {activeTab === 'details' && (
          <div className="space-y-4">
            <h3 className="text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono">
              {lang === 'zh' ? '节点详细运行参数' : 'Node Parameters'}
            </h3>

            <div className="rounded-lg bg-slate-950 border border-cyber-border divide-y divide-cyber-border font-mono text-xs">
              <div className="p-3 flex justify-between gap-4">
                <span className="text-slate-550">Task ID</span>
                <span className="text-slate-300 text-right select-all break-all">{node.task.task_id}</span>
              </div>
              {result?.worker_id && (
                <div className="p-3 flex justify-between gap-4">
                  <span className="text-slate-550">{t.workerId}</span>
                  <span className="text-blue-450 font-bold flex items-center gap-1">
                    <Cpu className="w-3.5 h-3.5" /> {result.worker_id}
                  </span>
                </div>
              )}
              {node.retry_count !== undefined && (
                <div className="p-3 flex justify-between gap-4">
                  <span className="text-slate-550">{t.retryCount}</span>
                  <span className={`font-semibold ${node.retry_count > 0 ? 'text-amber-450' : 'text-slate-400'}`}>
                    {node.retry_count}
                  </span>
                </div>
              )}
              {node.task.timeout_ms && (
                <div className="p-3 flex justify-between gap-4">
                  <span className="text-slate-550">{lang === 'zh' ? '超时设置' : 'Timeout'}</span>
                  <span className="text-slate-450">{(node.task.timeout_ms / 1000).toFixed(0)}s</span>
                </div>
              )}
              {node.task.artifacts_out && (
                <div className="p-3 flex justify-between gap-4">
                  <span className="text-slate-550">{lang === 'zh' ? '产物路径' : 'Artifacts Out'}</span>
                  <span className="text-slate-450 truncate select-all max-w-[280px]" title={node.task.artifacts_out}>
                    {node.task.artifacts_out}
                  </span>
                </div>
              )}
            </div>

            {/* Skills Requirement list */}
            {node.task.skills && node.task.skills.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                  {t.skills}
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {node.task.skills.map((s, i) => (
                    <span key={i} className="px-2 py-1 rounded bg-slate-900 border border-slate-800 text-[10px] font-mono text-slate-350">
                      {s}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Safety limits list */}
            {node.task.constraints && node.task.constraints.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[10px] font-bold text-slate-550 uppercase tracking-widest font-mono flex items-center gap-1 text-amber-500/80">
                  <AlertTriangle className="w-3 h-3" /> {t.constraints}
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {node.task.constraints.map((c, i) => (
                    <span key={i} className="px-2 py-1 rounded bg-amber-950/10 border border-amber-500/20 text-[10px] font-mono text-amber-300">
                      {c}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Dependencies */}
            {node.dependencies && node.dependencies.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-widest font-mono">
                  {lang === 'zh' ? '上游依赖任务' : 'Dependencies'}
                </h4>
                <div className="space-y-1">
                  {node.dependencies.map((dep, i) => (
                    <div key={i} className="flex items-center gap-2 px-3 py-1.5 bg-slate-950 border border-slate-900 rounded font-mono text-[10px] text-slate-400">
                      <span className="w-1.5 h-1.5 rounded-full bg-slate-650" />
                      <span className="truncate">{dep.split(':').pop() || dep}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
