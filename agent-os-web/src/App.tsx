import React, { useState, useEffect, useCallback } from 'react';
import ReactFlow, { 
  Background, 
  Controls, 
  MiniMap, 
  useNodesState, 
  useEdgesState, 
  MarkerType 
} from 'reactflow';
import { 
  Activity, 
  Cpu, 
  Play, 
  Loader2, 
  FileCode, 
  Compass, 
  Network,
  ArrowUpDown,
  FolderOpen,
  BookOpen,
  Wrench,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Sun,
  Moon,
  Scale,
} from 'lucide-react';

import { CustomNode } from './components/CustomNode';
import { HITLGate } from './components/HITLGate';
import { ArtifactExplorer } from './components/ArtifactExplorer';
import { NodeResultPanel } from './components/NodeResultPanel';
import { DesignJudgePanel } from './components/DesignJudgePanel';


// Register custom node type
const nodeTypes = {
  customNode: CustomNode,
};

const translations = {
  zh: {
    consoleTitle: '无重力控制台',
    initGoal: '初始化目标任务',
    specifyInstructions: '指定执行指令...',
    planningDag: '规划 DAG 中...',
    dispatchGoal: '发送目标任务',
    executionLogs: '执行日志与运行记录',
    noRecentExecutions: '无最近执行记录',
    tasks: '任务',
    active: '执行中',
    failures: '失败',
    activeWorkers: '在线 Worker 节点',
    workerPool: '能力 Lane',
    currentTask: '当前任务',
    idleWorker: '空闲待命',
    noDaemons: '无活动 Worker 守护进程',
    activeDag: '当前 DAG：',
    topologyFlow: '拓扑流程',
    artifactsDiffs: '生成资产与 Diff',
    selectPrompt: '选择或触发执行以查看拓扑图',
    projects: '项目空间',
    switchWorkspace: '切换工作空间',
    createProject: '创建项目',
    selectFolders: '选择文件夹',
    directoryPath: '文件夹路径：',
    newProject: '新建项目',
    quickStart: '快速启动',
    noProjects: '未配置任何项目',
    noConversations: '暂无运行记录',
    cancel: '取消',
    create: '创建',
    skip: '跳过',
    sortByAlphabet: '按名称排序 (A-Z)',
    sortByDate: '按时间排序 (最新优先)',
    capabilityCatalog: '能力目录',
    planningTrace: '规划审计',
    planningAttempts: '尝试',
    planningRepair: '修复',
    planningRepairNone: '无',
    planningRepairOk: '成功',
    planningRepairFailed: '失败',
    qualityRepair: '质量修复',
    capabilityRepair: '能力修复',
    capabilitySnapshot: '快照',
    snapshotDrift: '快照漂移',
    contractWarnings: '合同告警',
    capabilityAudit: '能力审计',
    runtimeTelemetry: '运行遥测',
    toolPolicyWarnings: '工具告警',
    modelPolicyWarnings: '模型告警',
    hookPolicyWarnings: 'Hook 告警',
    budgetWarnings: '预算告警',
    patternWarnings: 'Pattern 告警',
    handoffGates: '交接阻塞',
    schedulerWaits: '调度等待',
    rejectedCapabilities: '过滤能力',
    capabilityProfiles: 'Profiles',
    capabilitySkills: 'Skills',
    capabilityTools: 'Tools',
    capabilityPatterns: 'Patterns',
    qualityGate: 'Quality Gate',
    capabilityGate: 'Capability Gate',
    contextBudgetGate: 'Context Gate',
    labelIssues: '标签问题',
    laneHealth: 'Lane Health',
    laneOnline: '在线',
    laneCovered: '兼容覆盖',
    laneOffline: '离线',
    noCapabilities: '能力目录未加载',
    capabilityOk: 'OK',
    capabilityWarnings: 'Warnings',
    expandSection: '展开',
    collapseSection: '收起',
    systemStatus: '系统状态',
    themeLight: '切换到白天模式',
    themeDark: '切换到黑夜模式',
    designJudge: '方案评审',
  },
  en: {
    consoleTitle: 'Antigravity Console',
    initGoal: 'Initialize Target Goal',
    specifyInstructions: 'Specify execution instructions...',
    planningDag: 'Planning DAG...',
    dispatchGoal: 'Dispatch Goal',
    executionLogs: 'Execution Logs & Runs',
    noRecentExecutions: 'No recent executions',
    tasks: 'Tasks',
    active: 'Active',
    failures: 'Failures',
    activeWorkers: 'Active Worker Nodes',
    workerPool: 'Worker Lane',
    currentTask: 'Current Task',
    idleWorker: 'Idle',
    noDaemons: 'No daemons active',
    activeDag: 'Active DAG:',
    topologyFlow: 'Topology Flow',
    artifactsDiffs: 'Artifacts & Diffs',
    selectPrompt: 'Select or trigger an execution to view topology',
    projects: 'Projects',
    switchWorkspace: 'Switch Workspace',
    createProject: 'Create Project',
    selectFolders: 'Select folder(s)',
    directoryPath: 'Directory Path:',
    newProject: 'New Project',
    quickStart: 'Quick Start',
    noProjects: 'No projects configured',
    noConversations: 'No conversations yet',
    cancel: 'Cancel',
    create: 'Create',
    skip: 'Skip',
    sortByAlphabet: 'Sort by Name (A-Z)',
    sortByDate: 'Sort by Time (Newest)',
    capabilityCatalog: 'Capability Catalog',
    planningTrace: 'Planning Trace',
    planningAttempts: 'Attempts',
    planningRepair: 'Repair',
    planningRepairNone: 'None',
    planningRepairOk: 'Succeeded',
    planningRepairFailed: 'Failed',
    qualityRepair: 'Quality Repair',
    capabilityRepair: 'Capability Repair',
    capabilitySnapshot: 'Snapshot',
    snapshotDrift: 'Snapshot Drift',
    contractWarnings: 'Contract Warnings',
    capabilityAudit: 'Capability Audit',
    runtimeTelemetry: 'Runtime Telemetry',
    toolPolicyWarnings: 'Tool Warnings',
    modelPolicyWarnings: 'Model Warnings',
    hookPolicyWarnings: 'Hook Warnings',
    budgetWarnings: 'Budget Warnings',
    patternWarnings: 'Pattern Warnings',
    handoffGates: 'Handoff Gates',
    schedulerWaits: 'Scheduler Waits',
    rejectedCapabilities: 'Rejected',
    capabilityProfiles: 'Profiles',
    capabilitySkills: 'Skills',
    capabilityTools: 'Tools',
    capabilityPatterns: 'Patterns',
    qualityGate: 'Quality Gate',
    capabilityGate: 'Capability Gate',
    contextBudgetGate: 'Context Gate',
    labelIssues: 'Label Issues',
    laneHealth: 'Lane Health',
    laneOnline: 'Online',
    laneCovered: 'Covered',
    laneOffline: 'Offline',
    noCapabilities: 'Capability catalog not loaded',
    capabilityOk: 'OK',
    capabilityWarnings: 'Warnings',
    expandSection: 'Expand',
    collapseSection: 'Collapse',
    systemStatus: 'System Status',
    themeLight: 'Switch to light mode',
    themeDark: 'Switch to dark mode',
    designJudge: 'Design Judge',
  }
};

type ThemeMode = 'light' | 'dark';

function getInitialTheme(): ThemeMode {
  if (typeof window === 'undefined') return 'dark';
  try {
    const stored = localStorage.getItem('agent-os-theme');
    if (stored === 'light' || stored === 'dark') return stored;
    if (window.matchMedia('(prefers-color-scheme: light)').matches) return 'light';
  } catch {
    /* ignore */
  }
  return 'dark';
}

interface DAGNode {
  task: {
    task_id: string;
    goal: string;
    context_refs?: Record<string, any>;
    agent_profile?: string;
    skills: string[];
    required_tools?: string[];
    execution_route?: Record<string, any>;
    handoff_contract?: Record<string, any>;
    constraints: string[];
    timeout_ms: number;
    artifacts_out: string;
  };
  dependencies: string[];
  status: 'PENDING' | 'RUNNING' | 'SUCCESS' | 'FAILED' | 'CANCELLED' | 'SUSPENDED';
  result?: {
    task_id: string;
    worker_id: string;
    status: string;
    logs: string;
    error?: string;
    duration_ms: number;
    artifacts: any[];
    execution_telemetry?: Record<string, any>;
  };
  retry_count: number;
}

interface TaskDAG {
  dag_id: string;
  nodes: { [key: string]: DAGNode };
  project_id?: string;
  planning_trace?: Record<string, any>;
  capability_audit?: Record<string, any>;
}

interface DAGSummary {
  dag_id: string;
  goal: string;
  status: 'PENDING' | 'RUNNING' | 'SUCCESS' | 'FAILED' | 'COMPLETED_WITH_WARNINGS' | 'SUSPENDED';
  nodes_count: number;
  progress: {
    success: number;
    failed: number;
    running: number;
    suspended?: number;
    pending: number;
  };
  project_id?: string;
  capability_snapshot?: {
    available?: boolean;
    drifted?: boolean;
    drift_count?: number;
  };
}

interface WorkerHeartbeat {
  worker_id: string;
  task_id?: string | null;
  timestamp: number;
  status: string;
  worker_pool?: string;
}

interface WorkerLaneHealth {
  worker_pool: string;
  profiles: string[];
  online_workers: number;
  idle_workers: number;
  running_workers: number;
  compatible_workers: number;
  status: 'online' | 'covered_by_wildcard' | 'offline';
  workers: WorkerHeartbeat[];
}

interface CapabilityProfile {
  name: string;
  description: string;
  default_skills: string[];
  required_tools: string[];
  execution_route: Record<string, any>;
  model_policy?: Record<string, any>;
  hook_policy?: Record<string, any>;
  context_budget_policy?: Record<string, number>;
  handoff_contract: Record<string, any>;
  planning_template?: Record<string, any>;
  infer_keywords: string[];
  context_files: string[];
  runtime_briefing?: string;
}

interface CapabilityCatalog {
  profiles: CapabilityProfile[];
  dag_patterns: Array<Record<string, any>>;
  planning_quality_gate?: Record<string, any>;
  capability_label_gate?: Record<string, any>;
  context_budget_gate?: Record<string, any>;
  skills: Array<{
    name: string;
    description: string;
    path?: string;
  }>;
  allowed_tools: string[];
  blocked_tools: string[];
  config_path: string;
  diagnostics: {
    ok: boolean;
    warning_count: number;
    missing_skills: Array<{ profile: string; skill: string }>;
    blocked_tools: Array<{ profile: string; tool: string }>;
    unknown_tools: Array<{ profile: string; tool: string }>;
    missing_context_files: Array<{ profile: string; path: string }>;
    invalid_context_files: Array<{ profile: string; path: string }>;
    invalid_execution_routes: Array<{ profile: string; field: string }>;
    invalid_model_policies?: Array<{ profile: string; field: string; reason?: string }>;
    invalid_hook_policies?: Array<{ profile: string; field: string; reason?: string }>;
    invalid_context_budget_policies?: Array<{ profile: string; field: string }>;
    invalid_context_budget_gates?: Array<{ scope: string; field: string }>;
    invalid_dag_patterns?: Array<{ pattern: string; profile: string }>;
    invalid_planning_quality_gates?: Array<{ scope: string; field: string }>;
    invalid_capability_label_gates?: Array<{ scope: string; field: string }>;
    profiles_without_active_skills: string[];
  };
}

interface HITLRequest {
  task_id: string;
  worker_id: string;
  reason: string;
  command: string;
  timestamp: string;
}

interface Project {
  id: string;
  name: string;
  path: string;
  created_at: number;
}

export default function App() {
  // State variables
  const [lang, setLang] = useState<'zh' | 'en'>('zh');
  const t = translations[lang];
  const [theme, setTheme] = useState<ThemeMode>(getInitialTheme);
  const [dags, setDags] = useState<DAGSummary[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectSortMode, setProjectSortMode] = useState<'name' | 'date'>('name');

  // Persist theme + apply to document root
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try {
      localStorage.setItem('agent-os-theme', theme);
    } catch {
      /* ignore */
    }
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  }, []);

  // Sort projects based on sort mode
  const sortedProjects = React.useMemo(() => {
    const list = [...projects];
    if (projectSortMode === 'name') {
      list.sort((a, b) => a.name.localeCompare(b.name));
    } else {
      list.sort((a, b) => b.created_at - a.created_at);
    }
    return list;
  }, [projects, projectSortMode]);

  const [activeProjectId, setActiveProjectId] = useState<string>('');
  const [showCreateModal, setShowCreateModal] = useState<boolean>(false);
  const [newProjectPath, setNewProjectPath] = useState<string>('');
  const [isDropdownOpen, setIsDropdownOpen] = useState<boolean>(false);
  const [isCreateDropdownOpen, setIsCreateDropdownOpen] = useState<boolean>(false);

  // Platform detection & folder picker helper logic
  const isWindows = React.useMemo(() => {
    if (typeof window === 'undefined') return false;
    return (navigator.platform?.toLowerCase().includes('win') || 
            navigator.userAgent?.toLowerCase().includes('win'));
  }, []);

  const getFallbackDefaultPath = React.useCallback(() => {
    if (projects.length > 0) {
      const firstProjPath = projects[0].path;
      if (isWindows) {
        const parts = firstProjPath.split(/[\\/]/);
        parts.pop();
        const parent = parts.join('\\');
        return parent ? `${parent}\\` : 'C:\\';
      } else {
        const parts = firstProjPath.split('/');
        parts.pop();
        const parent = parts.join('/');
        return parent ? `${parent}/` : '/';
      }
    }
    return isWindows ? 'C:\\Projects\\' : '/Users/lm/pyProj/';
  }, [projects, isWindows]);

  const getQuickStartPath = React.useCallback(() => {
    const base = getFallbackDefaultPath();
    return `${base}clever-turing`;
  }, [getFallbackDefaultPath]);

  const handleSelectFolder = React.useCallback(async () => {
    const win = window as any;
    if (win.pywebview && win.pywebview.api && win.pywebview.api.select_project_directory) {
      try {
        const res = await win.pywebview.api.select_project_directory();
        if (res && res.status === 'success' && res.path) {
          setNewProjectPath(res.path);
          return;
        }
      } catch (err) {
        console.error("Native folder dialog error:", err);
      }
    }
    // Fallback if not inside pywebview or cancelled
    setNewProjectPath(getFallbackDefaultPath());
  }, [getFallbackDefaultPath]);

  const [selectedDagId, setSelectedDagId] = useState<string | null>(null);
  const [selectedDag, setSelectedDag] = useState<TaskDAG | null>(null);
  const [workers, setWorkers] = useState<WorkerHeartbeat[]>([]);
  const [workerLanes, setWorkerLanes] = useState<WorkerLaneHealth[]>([]);
  const [hitlRequests, setHitlRequests] = useState<HITLRequest[]>([]);
  const [isInteractive, setIsInteractive] = useState<boolean>(false);

  const [capabilities, setCapabilities] = useState<CapabilityCatalog | null>(null);
  const [goalInput, setGoalInput] = useState<string>('');
  const [activeTab, setActiveTab] = useState<'topology' | 'artifacts'>('topology');
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [refreshTrigger, setRefreshTrigger] = useState<number>(0);
  // Sidebar bottom panels: collapsed by default so Projects tree has room
  const [capabilityExpanded, setCapabilityExpanded] = useState(false);
  const [workersExpanded, setWorkersExpanded] = useState(false);
  const [showDesignJudge, setShowDesignJudge] = useState(false);

  // Selected sub-process node for details panel
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  // Compute selectedNode from selectedDag dynamically to keep details updated during execution
  const selectedNode = selectedNodeId && selectedDag?.nodes[selectedNodeId]
    ? selectedDag.nodes[selectedNodeId]
    : null;
  const selectedPlanningTrace = selectedDag?.planning_trace && typeof selectedDag.planning_trace === 'object'
    ? selectedDag.planning_trace
    : null;
  const selectedCapabilityAudit = selectedDag?.capability_audit && typeof selectedDag.capability_audit === 'object'
    ? selectedDag.capability_audit
    : null;
  const planningAttemptsCount = Array.isArray(selectedPlanningTrace?.attempts)
    ? selectedPlanningTrace.attempts.length
    : 0;
  const recommendedPatternCount = Array.isArray(selectedPlanningTrace?.recommended_dag_patterns)
    ? selectedPlanningTrace.recommended_dag_patterns.length
    : 0;
  const capabilitySnapshotId = typeof selectedPlanningTrace?.capability_contract_snapshot?.snapshot_sha256 === 'string'
    ? selectedPlanningTrace.capability_contract_snapshot.snapshot_sha256
    : '';
  const planningRepairLabel = selectedPlanningTrace?.repair_attempted
    ? selectedPlanningTrace.repair_succeeded
      ? t.planningRepairOk
      : t.planningRepairFailed
    : t.planningRepairNone;
  const qualityRepairLabel = selectedPlanningTrace?.quality_repair_attempted
    ? selectedPlanningTrace.quality_repair_accepted
      ? t.planningRepairOk
      : selectedPlanningTrace.quality_repair_succeeded
        ? (lang === 'zh' ? '未采用' : 'Rejected')
        : t.planningRepairFailed
    : t.planningRepairNone;
  const capabilityRepairLabel = selectedPlanningTrace?.capability_repair_attempted
    ? selectedPlanningTrace.capability_repair_accepted
      ? t.planningRepairOk
      : selectedPlanningTrace.capability_repair_succeeded
        ? (lang === 'zh' ? '未采用' : 'Rejected')
        : t.planningRepairFailed
    : t.planningRepairNone;
  const auditProfileCount = selectedCapabilityAudit?.profiles && typeof selectedCapabilityAudit.profiles === 'object'
    ? Object.keys(selectedCapabilityAudit.profiles).length
    : 0;
  const auditLaneCount = selectedCapabilityAudit?.worker_pools && typeof selectedCapabilityAudit.worker_pools === 'object'
    ? Object.keys(selectedCapabilityAudit.worker_pools).length
    : 0;
  const auditBudgetWarningCount = Number(selectedCapabilityAudit?.context_budget?.warning_count || 0);
  const auditContextBudgetGateCount = Number(selectedCapabilityAudit?.context_budget?.gate_node_count || 0);
  const auditPatternWarningCount = Number(
    selectedCapabilityAudit?.planning_quality?.pattern_warning_count ||
    selectedPlanningTrace?.pattern_quality?.warning_count ||
    0
  );
  const auditSnapshotDrift = selectedCapabilityAudit?.capability_snapshot && typeof selectedCapabilityAudit.capability_snapshot === 'object'
    ? selectedCapabilityAudit.capability_snapshot
    : null;
  const auditSnapshotDriftCount = Number(auditSnapshotDrift?.drift_count || 0);
  const auditSnapshotDrifted = Boolean(auditSnapshotDrift?.drifted);
  const auditContractWarningCount = Number(selectedCapabilityAudit?.capability_contracts?.warning_count || 0);
  const auditToolPolicyWarningCount =
    Number(selectedCapabilityAudit?.tool_policy?.runtime_compliance?.warning_node_count || 0) +
    Number(selectedCapabilityAudit?.tool_policy?.runtime_availability?.warning_node_count || 0);
  const auditModelPolicyWarningCount = Number(
    selectedCapabilityAudit?.model_policy?.runtime_consistency?.mismatch_node_count || 0
  );
  const auditHookPolicyWarningCount =
    Number(selectedCapabilityAudit?.hook_policy?.runtime?.warning_node_count || 0) +
    Number(selectedCapabilityAudit?.hook_policy?.gate_node_count || 0);
  const auditCapabilityLabelIssueCount = Number(selectedCapabilityAudit?.capability_label_quality?.issue_count || 0);
  const auditHandoffBlockerCount = Number(selectedCapabilityAudit?.handoffs?.blocker_count || 0);
  const auditRuntimeTelemetry = selectedCapabilityAudit?.runtime_telemetry && typeof selectedCapabilityAudit.runtime_telemetry === 'object'
    ? selectedCapabilityAudit.runtime_telemetry
    : null;
  const auditRuntimeNodeCount = Number(auditRuntimeTelemetry?.node_count || 0);
  const auditRuntimeTokenCount = Number(auditRuntimeTelemetry?.usage?.total_tokens || 0);
  const auditSchedulerWaitCount = Array.isArray(selectedCapabilityAudit?.scheduler_waits)
    ? selectedCapabilityAudit.scheduler_waits.length
    : 0;
  const auditRejectedCapabilityCount =
    Number(selectedCapabilityAudit?.rejected_capabilities?.skill_count || 0) +
    Number(selectedCapabilityAudit?.rejected_capabilities?.tool_count || 0);

  // ReactFlow state
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);

  // Clear selected node when changing DAG
  useEffect(() => {
    setSelectedNodeId(null);
  }, [selectedDagId]);

  // Handle clicking on DAG nodes to show execution results
  const onNodeClick = useCallback((_event: React.MouseEvent, node: any) => {
    const nodeStatus = node.data?.status;
    if (['SUCCESS', 'FAILED', 'RUNNING', 'SUSPENDED'].includes(nodeStatus) || node.data?.scheduler_wait_reason) {
      setSelectedNodeId(node.id);
    }
  }, []);

  // Helper to compute node depths recursively (to avoid cycles getting stuck)
  const getDepDepths = useCallback((
    nodesMap: { [key: string]: DAGNode }, 
    nodeId: string, 
    visited = new Set<string>()
  ): number => {
    if (visited.has(nodeId)) return 0;
    visited.add(nodeId);
    
    const node = nodesMap[nodeId];
    if (!node || !node.dependencies || node.dependencies.length === 0) {
      return 0;
    }
    
    let maxDepth = 0;
    for (const dep of node.dependencies) {
      maxDepth = Math.max(maxDepth, getDepDepths(nodesMap, dep, visited));
    }
    return maxDepth + 1;
  }, []);

  // Convert TaskDAG into ReactFlow Nodes & Edges with layout
  const updateFlowGraph = useCallback((dag: TaskDAG) => {
    const rfNodes: any[] = [];
    const rfEdges: any[] = [];
    const nodesMap = dag.nodes;
    
    // Calculate depth for all nodes
    const depths: { [key: string]: number } = {};
    for (const nodeId of Object.keys(nodesMap)) {
      depths[nodeId] = getDepDepths(nodesMap, nodeId);
    }
    
    // Group nodes by depth
    const depthGroups: { [key: number]: string[] } = {};
    for (const [nodeId, depth] of Object.entries(depths)) {
      if (!depthGroups[depth]) depthGroups[depth] = [];
      depthGroups[depth].push(nodeId);
    }
    
    // Create ReactFlow nodes and edges
    for (const [depthStr, nodeIds] of Object.entries(depthGroups)) {
      const depth = parseInt(depthStr);
      const rowY = depth * 220 + 80;
      
      nodeIds.forEach((nodeId, idx) => {
        const nodeData = nodesMap[nodeId];
        const contextRefs = nodeData.task.context_refs || {};
        const activeSkills = nodeData.task.skills?.length
          ? nodeData.task.skills
          : Array.isArray(contextRefs.active_skills)
            ? contextRefs.active_skills
            : [];
        const requiredTools = nodeData.task.required_tools?.length
          ? nodeData.task.required_tools
          : Array.isArray(contextRefs.required_tools)
            ? contextRefs.required_tools
            : [];
        const agentProfile = nodeData.task.agent_profile ||
          (typeof contextRefs.agent_profile === 'string' ? contextRefs.agent_profile : undefined);
        const executionRoute = nodeData.task.execution_route && Object.keys(nodeData.task.execution_route).length > 0
          ? nodeData.task.execution_route
          : contextRefs.execution_route && typeof contextRefs.execution_route === 'object'
            ? contextRefs.execution_route
            : undefined;
        const schedulerWaitReason = typeof contextRefs.scheduler_wait_reason === 'string'
          ? contextRefs.scheduler_wait_reason
          : undefined;
        const schedulerWaitType = typeof contextRefs.scheduler_wait_type === 'string'
          ? contextRefs.scheduler_wait_type
          : undefined;
        const handoffRepairFor = contextRefs.handoff_repair_for &&
          typeof contextRefs.handoff_repair_for === 'object' &&
          !Array.isArray(contextRefs.handoff_repair_for)
            ? contextRefs.handoff_repair_for
            : undefined;
        const repairBlockers = handoffRepairFor && Array.isArray(handoffRepairFor.blockers)
          ? handoffRepairFor.blockers
          : [];
        const handoffRepairMissing = Array.from(new Set(
          repairBlockers.reduce((items: string[], blocker: any) => {
            if (blocker && Array.isArray(blocker.missing_artifacts)) {
              items.push(...blocker.missing_artifacts.map(String));
            }
            return items;
          }, [])
        ));
        const dependencyHandoffValidation = contextRefs.dependency_handoff_validation &&
          typeof contextRefs.dependency_handoff_validation === 'object' &&
          !Array.isArray(contextRefs.dependency_handoff_validation)
            ? contextRefs.dependency_handoff_validation
            : {};
        const repairedBlockersCount = Array.isArray(dependencyHandoffValidation.repaired_blockers)
          ? dependencyHandoffValidation.repaired_blockers.length
          : 0;
        const handoffRepairTaskIds = Array.isArray(contextRefs.handoff_repair_task_ids)
          ? contextRefs.handoff_repair_task_ids.map(String)
          : [];
        // Center-aligned spacing
        const posX = idx * 360 + 50;
        
        rfNodes.push({
          id: nodeId,
          type: 'customNode',
          position: { x: posX, y: rowY },
          data: {
            label: nodeId.split(':').pop() || nodeId,
            goal: nodeData.task.goal,
            status: nodeData.status,
            retry_count: nodeData.retry_count,
            duration_ms: nodeData.result?.duration_ms,
            error: nodeData.result?.error,
            agent_profile: agentProfile,
            skills: activeSkills,
            required_tools: requiredTools,
            execution_route: executionRoute,
            scheduler_wait_reason: schedulerWaitReason,
            scheduler_wait_type: schedulerWaitType,
            is_handoff_repair: Boolean(handoffRepairFor),
            handoff_repair_target: handoffRepairFor?.target_task_id ? String(handoffRepairFor.target_task_id) : undefined,
            handoff_repair_missing: handoffRepairMissing,
            repaired_blockers_count: repairedBlockersCount,
            handoff_repair_task_ids: handoffRepairTaskIds,
            lang: lang,
            nodeData: nodeData,
          }
        });
        
        // Add connections
        if (nodeData.dependencies) {
          nodeData.dependencies.forEach((depId) => {
            const depNode = nodesMap[depId];
            const isAnimated = depNode?.status === 'SUCCESS' && nodeData.status === 'RUNNING';
            let strokeColor = '#1e293b'; // slate-800
            
            if (depNode?.status === 'SUCCESS' && nodeData.status === 'SUCCESS') {
              strokeColor = '#10b981'; // emerald-500
            } else if (nodeData.status === 'FAILED' && depNode?.status === 'SUCCESS') {
              strokeColor = '#ef4444'; // rose-500
            } else if (nodeData.status === 'RUNNING') {
              strokeColor = '#3b82f6'; // blue-500
            } else if (nodeData.status === 'SUSPENDED') {
              strokeColor = '#f59e0b'; // amber-500
            }

            rfEdges.push({
              id: `edge-${depId}-${nodeId}`,
              source: depId,
              target: nodeId,
              animated: isAnimated || nodeData.status === 'RUNNING',
              style: { 
                stroke: strokeColor, 
                strokeWidth: 2,
              },
              markerEnd: {
                type: MarkerType.ArrowClosed,
                width: 16,
                height: 16,
                color: strokeColor,
              },
            });
          });
        }
      });
    }
    
    setNodes(rfNodes);
    setEdges(rfEdges);
  }, [lang, setNodes, setEdges, getDepDepths]);


  // Fetch lists of Projects, DAGs, heartbeats, and HITL requests
  const fetchData = useCallback(async () => {
    try {
      // 1. Fetch Projects
      const projRes = await fetch('/api/projects');
      if (projRes.ok) {
        const projData = await projRes.json();
        setProjects(projData);
        if (projData.length > 0 && !activeProjectId) {
          const agiAgentProj = projData.find((p: Project) => p.name === 'AgiAgent');
          setActiveProjectId(agiAgentProj ? agiAgentProj.id : projData[0].id);
        }
      }

      // 2. Fetch DAG summaries
      const dagsRes = await fetch('/api/dags');
      if (dagsRes.ok) {
        const dagsData = await dagsRes.json();
        setDags(dagsData);
      }

      // 3. Fetch worker heartbeats
      const workersRes = await fetch('/api/workers/heartbeats');
      if (workersRes.ok) {
        const workersData = await workersRes.json();
        setWorkers(workersData);
      }

      const lanesRes = await fetch('/api/workers/lanes');
      if (lanesRes.ok) {
        const lanesData = await lanesRes.json();
        setWorkerLanes(lanesData);
      }

      // 4. Fetch pending HITL
      const hitlRes = await fetch('/api/hitl/pending');
      if (hitlRes.ok) {
        const hitlData = await hitlRes.json();
        setHitlRequests(hitlData);
      }
    } catch (e) {
      console.error("API connection failed", e);
    }
  }, [activeProjectId]);

  // Fetch detailed status of the selected DAG
  const fetchSelectedDagStatus = useCallback(async () => {
    if (!selectedDagId) return;
    try {
      const res = await fetch(`/api/dag/status/${selectedDagId}`);
      if (res.ok) {
        const dagData: TaskDAG = await res.json();
        setSelectedDag(dagData);
      }
    } catch (e) {
      console.error("Failed to fetch selected DAG status", e);
    }
  }, [selectedDagId]);

  const fetchCapabilities = useCallback(async () => {
    try {
      const res = await fetch('/api/capabilities');
      if (res.ok) {
        const data: CapabilityCatalog = await res.json();
        setCapabilities(data);
      }
    } catch (e) {
      console.error("Failed to fetch capability catalog", e);
    }
  }, []);

  // Handle periodic polling
  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 2000);
    return () => clearInterval(interval);
  }, [fetchData]);

  useEffect(() => {
    fetchCapabilities();
  }, [fetchCapabilities]);

  useEffect(() => {
    fetchSelectedDagStatus();
    const interval = setInterval(fetchSelectedDagStatus, 1500);
    return () => clearInterval(interval);
  }, [fetchSelectedDagStatus]);

  useEffect(() => {
    if (selectedDag) {
      updateFlowGraph(selectedDag);
    }
  }, [selectedDag, lang, updateFlowGraph]);

  // Auto-select the first DAG of the active project when switching projects if no DAG is selected
  useEffect(() => {
    if (activeProjectId && dags.length > 0 && !selectedDagId) {
      const projDags = dags.filter(d => (d.project_id || 'proj_home') === activeProjectId);
      if (projDags.length > 0) {
        setSelectedDagId(projDags[0].dag_id);
      }
    }
  }, [activeProjectId, dags, selectedDagId]);

  // Submit Goal
  const handleSubmitGoal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalInput.trim()) return;
    setSubmitting(true);
    try {
      const res = await fetch('/api/dag/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ goal: goalInput, project_id: activeProjectId, interactive: isInteractive }),
      });
      if (res.ok) {
        const data = await res.json();
        setGoalInput('');
        setSelectedDagId(data.dag_id);
        fetchData();
      }
    } catch (e) {
      console.error("Failed to submit goal", e);
    } finally {
      setSubmitting(false);
    }
  };

  // Create Project
  const handleCreateProject = async () => {
    if (!newProjectPath.trim()) return;
    try {
      const res = await fetch('/api/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: newProjectPath }),
      });
      if (res.ok) {
        const newProj = await res.json();
        setProjects(prev => [...prev, newProj]);
        setActiveProjectId(newProj.id);
        setSelectedDagId(null);
        setNewProjectPath('');
        setShowCreateModal(false);
        fetchData();
      } else {
        const err = await res.json();
        alert(err.detail || "Failed to create project");
      }
    } catch (e) {
      console.error("Failed to create project", e);
    }
  };

  // Respond to HITL Gate
  const handleHITLResponse = async (taskId: string, decision: string) => {
    try {
      const res = await fetch('/api/hitl/respond', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_id: taskId, decision }),
      });
      if (res.ok) {
        // Trigger rapid polling update
        setTimeout(() => {
          fetchData();
          fetchSelectedDagStatus();
          setRefreshTrigger(prev => prev + 1);
        }, 500);
      }
    } catch (e) {
      console.error("Failed to send HITL response", e);
    }
  };

  const getDagStatusColor = (status: string) => {
    switch (status) {
      case 'SUCCESS':
        return 'text-emerald-400 border-emerald-500/20 bg-emerald-950/20';
      case 'FAILED':
        return 'text-rose-400 border-rose-500/20 bg-rose-950/20';
      case 'RUNNING':
        return 'text-blue-400 border-blue-500/20 bg-blue-950/20 shadow-[0_0_10px_rgba(59,130,246,0.1)]';
      case 'SUSPENDED':
        return 'text-amber-400 border-amber-500/30 bg-amber-950/20 shadow-[0_0_10px_rgba(245,158,11,0.15)] animate-pulse';
      default:
        return 'text-slate-400 border-slate-700 bg-slate-900/40';
    }
  };

  const getLaneStatusMeta = (status: WorkerLaneHealth['status']) => {
    switch (status) {
      case 'online':
        return {
          label: t.laneOnline,
          className: 'border-emerald-500/20 bg-emerald-950/10 text-emerald-300',
        };
      case 'covered_by_wildcard':
        return {
          label: t.laneCovered,
          className: 'border-cyan-500/20 bg-cyan-950/10 text-cyan-300',
        };
      default:
        return {
          label: t.laneOffline,
          className: 'border-amber-500/30 bg-amber-950/20 text-amber-300',
        };
    }
  };

  const activeProject = projects.find(p => p.id === activeProjectId);
  const workersByPool = React.useMemo(() => {
    const groups = new Map<string, WorkerHeartbeat[]>();
    for (const worker of workers) {
      const pool = worker.worker_pool || '*';
      const group = groups.get(pool) || [];
      group.push(worker);
      groups.set(pool, group);
    }
    return Array.from(groups.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [workers]);
  const capabilityDiagnosticSummary = React.useMemo(() => {
    if (!capabilities?.diagnostics) return '';
    const diagnostics = capabilities.diagnostics;
    const lines = [
      ...diagnostics.missing_skills.map((item) => `${item.profile}: missing skill ${item.skill}`),
      ...diagnostics.unknown_tools.map((item) => `${item.profile}: unknown tool ${item.tool}`),
      ...diagnostics.blocked_tools.map((item) => `${item.profile}: blocked tool ${item.tool}`),
      ...diagnostics.missing_context_files.map((item) => `${item.profile}: missing context ${item.path}`),
      ...diagnostics.invalid_context_files.map((item) => `${item.profile}: invalid context ${item.path}`),
      ...diagnostics.invalid_execution_routes.map((item) => `${item.profile}: invalid route ${item.field}`),
      ...(diagnostics.invalid_model_policies || []).map((item) => `${item.profile}: invalid model policy ${item.field}${item.reason ? ` (${item.reason})` : ''}`),
      ...(diagnostics.invalid_hook_policies || []).map((item) => `${item.profile}: invalid hook policy ${item.field}${item.reason ? ` (${item.reason})` : ''}`),
      ...(diagnostics.invalid_context_budget_policies || []).map((item) => `${item.profile}: invalid context budget ${item.field}`),
      ...(diagnostics.invalid_context_budget_gates || []).map((item) => `${item.scope}: invalid context gate ${item.field}`),
      ...(diagnostics.invalid_capability_label_gates || []).map((item) => `${item.scope}: invalid capability gate ${item.field}`),
      ...diagnostics.profiles_without_active_skills.map((name) => `${name}: no active default skills`),
    ];
    return lines.slice(0, 6).join('\n');
  }, [capabilities]);

  // Group DAGs by project_id
  const dagsByProject = React.useMemo(() => {
    const groups: { [key: string]: DAGSummary[] } = {};
    dags.forEach((d) => {
      const pid = d.project_id || 'proj_home';
      if (!groups[pid]) {
        groups[pid] = [];
      }
      groups[pid].push(d);
    });
    return groups;
  }, [dags]);

  return (
    <div className="flex h-screen w-screen bg-cyber-bg text-cyber-text font-sans overflow-hidden">
      
      {/* 1. Left Sidebar - Goal Input, Projects tree, collapsible system panels */}
      <div className="w-72 flex flex-col h-full border-r border-cyber-border bg-cyber-panel/90 backdrop-blur-md select-none shrink-0">
        
        {/* App Title - compact */}
        <div className="px-3 py-2.5 border-b border-cyber-border flex items-center gap-2 shrink-0">
          <div className="p-1 rounded-md bg-blue-600/10 border border-blue-500/30">
            <Activity className="w-4 h-4 text-blue-400 animate-pulse" />
          </div>
          <div className="min-w-0">
            <h1 className="font-extrabold text-xs tracking-wide text-cyber-text uppercase leading-tight">Agent-OS</h1>
            <p className="text-[9px] text-blue-500/80 font-mono font-bold uppercase tracking-wider truncate">{t.consoleTitle}</p>
          </div>
        </div>

        {/* Goal Submission Form - compact */}
        <div className="px-3 py-2.5 border-b border-cyber-border bg-slate-950/40 shrink-0">
          <form onSubmit={handleSubmitGoal} className="space-y-2">
            <label className="block text-[9px] font-bold text-slate-400 uppercase tracking-widest font-mono truncate">
              {lang === 'zh' ? `目标 · ${activeProject?.name || '默认'}` : `Goal · ${activeProject?.name || 'Default'}`}
            </label>
            <textarea
              value={goalInput}
              onChange={(e) => setGoalInput(e.target.value)}
              placeholder={t.specifyInstructions}
              rows={2}
              disabled={submitting}
              className="w-full bg-slate-950 border border-cyber-border focus:border-blue-500 rounded p-2 text-[11px] text-slate-100 placeholder-slate-600 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none font-sans leading-snug"
            />
            <div className="flex items-center gap-1.5">
              <input
                type="checkbox"
                id="interactive-mode"
                checked={isInteractive}
                onChange={(e) => setIsInteractive(e.target.checked)}
                className="w-3 h-3 text-blue-500 rounded border-slate-700 bg-slate-900 focus:ring-blue-500 focus:ring-offset-slate-950"
              />
              <label htmlFor="interactive-mode" className="text-[9px] text-slate-400 font-mono truncate">
                {lang === 'zh' ? '交互式计划' : 'Interactive Plan'}
              </label>
            </div>
            <button
              type="submit"
              disabled={submitting || !goalInput.trim()}
              className="w-full flex items-center justify-center gap-1.5 py-1.5 px-2 rounded bg-blue-600 hover:bg-blue-500 disabled:bg-slate-800 disabled:text-slate-600 disabled:border-transparent text-[11px] font-semibold text-white transition-all shadow-[0_0_12px_rgba(59,130,246,0.12)]"
            >
              {submitting ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Play className="w-3 h-3 fill-current" />
              )}
              {submitting ? t.planningDag : t.dispatchGoal}
            </button>
          </form>
        </div>

        {/* Projects section title and controls */}
        <div className="px-3 py-2 border-b border-cyber-border flex items-center justify-between shrink-0">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono">{t.projects}</span>
          <div className="flex items-center gap-1 relative">
            <button 
              onClick={() => setProjectSortMode(prev => prev === 'name' ? 'date' : 'name')}
              title={projectSortMode === 'name' ? t.sortByAlphabet : t.sortByDate}
              className="p-1 rounded hover:bg-slate-800 text-slate-500 hover:text-slate-300"
            >
              <ArrowUpDown className="w-3 h-3" />
            </button>
            <button 
              onClick={() => setIsCreateDropdownOpen(prev => !prev)}
              className="p-1 rounded hover:bg-slate-800 text-slate-500 hover:text-slate-300"
            >
              <svg className="w-3 h-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/></svg>
            </button>
            {isCreateDropdownOpen && (
              <div className="absolute right-0 top-6 w-32 bg-slate-900 border border-slate-800 rounded shadow-lg z-50 py-1 font-mono text-[11px]">
                <button 
                  onClick={() => {
                    setIsCreateDropdownOpen(false);
                    setShowCreateModal(true);
                    handleSelectFolder();
                  }}
                  className="w-full text-left px-3 py-1.5 hover:bg-slate-800 text-slate-300 flex items-center gap-1.5"
                >
                  <span>📁</span> {t.newProject}
                </button>
                <button 
                  onClick={() => {
                    setIsCreateDropdownOpen(false);
                    setNewProjectPath(getQuickStartPath());
                    setShowCreateModal(true);
                  }}
                  className="w-full text-left px-3 py-1.5 hover:bg-slate-800 text-slate-300 flex items-center gap-1.5"
                >
                  <span>⚡</span> {t.quickStart}
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Tree of Projects and Runs — primary flex region */}
        <div className="flex-1 min-h-0 overflow-y-auto px-2 py-2 space-y-2">
          {sortedProjects.length === 0 ? (
            <div className="text-center py-4 text-[11px] text-slate-600 font-mono italic">
              {t.noProjects}
            </div>
          ) : (
            <div className="space-y-1.5">
              {sortedProjects.map((proj) => {
                const projDags = dagsByProject[proj.id] || [];
                const isActiveProj = activeProjectId === proj.id;
                
                return (
                  <div key={proj.id} className="space-y-0.5">
                    {/* Project Folder Header */}
                    <button
                      onClick={() => {
                        setActiveProjectId(proj.id);
                        if (projDags.length > 0) {
                          setSelectedDagId(projDags[0].dag_id);
                        } else {
                          setSelectedDagId(null);
                        }
                      }}
                      className={`w-full flex items-center justify-between text-left px-2 py-1.5 rounded text-[11px] font-semibold font-mono transition ${
                        isActiveProj 
                          ? 'bg-slate-900/60 text-blue-400' 
                          : 'text-slate-400 hover:text-slate-200 hover:bg-slate-950/20'
                      }`}
                    >
                      <span className="truncate flex items-center gap-1.5 min-w-0">
                        <span className="text-[12px] shrink-0">📁</span>
                        <span className="truncate">{proj.name}</span>
                      </span>
                      {projDags.length > 0 && (
                        <span className="text-[9px] bg-slate-800/80 px-1 rounded text-slate-500 font-normal shrink-0 ml-1">
                          {projDags.length}
                        </span>
                      )}
                    </button>

                    {/* Conversations under active project */}
                    {isActiveProj && (
                      <div className="space-y-0.5 pl-1.5 border-l border-slate-800/80 ml-2.5 py-0.5">
                        {projDags.length === 0 ? (
                          <div className="pl-2 py-1.5 text-[10px] text-slate-600 font-mono italic">
                            {t.noConversations}
                          </div>
                        ) : (
                          projDags.map((d) => (
                            <button
                              key={d.dag_id}
                              onClick={() => {
                                setSelectedDagId(d.dag_id);
                              }}
                              className={`w-full text-left pl-2 pr-1.5 py-1.5 rounded text-[11px] flex flex-col gap-0.5 transition-all ${
                                selectedDagId === d.dag_id
                                  ? 'bg-slate-900/80 border border-slate-800 text-cyber-text font-medium shadow-[0_2px_8px_rgba(0,0,0,0.12)]'
                                  : 'text-slate-500 hover:text-slate-300 border border-transparent'
                              }`}
                            >
                              <div className="flex items-center justify-between font-mono text-[9px] gap-1">
                                <span className="truncate min-w-0 text-slate-400">{d.dag_id}</span>
                                <span className={`px-1 rounded text-[8px] uppercase font-bold shrink-0 ${getDagStatusColor(d.status)}`}>
                                  {d.status}
                                </span>
                              </div>
                              <span className="line-clamp-1 leading-snug text-slate-300 font-sans text-[10px]">
                                {d.goal}
                              </span>
                            </button>
                          ))
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Bottom system panels — collapsible, summary always visible */}
        <div className="shrink-0 border-t border-cyber-border bg-slate-950/60 font-mono">
          {/* Capability Catalog (collapsed by default) */}
          <div className="border-b border-cyber-border/60">
            <button
              type="button"
              onClick={() => setCapabilityExpanded((v) => !v)}
              title={capabilityExpanded ? t.collapseSection : t.expandSection}
              className="w-full px-3 py-1.5 flex items-center justify-between gap-2 hover:bg-slate-900/40 transition-colors"
            >
              <div className="flex items-center gap-1.5 min-w-0">
                {capabilityExpanded
                  ? <ChevronDown className="w-3 h-3 text-slate-500 shrink-0" />
                  : <ChevronRight className="w-3 h-3 text-slate-500 shrink-0" />}
                <BookOpen className="w-3 h-3 text-emerald-400 shrink-0" />
                <span className="text-[9px] font-bold text-slate-500 uppercase tracking-widest truncate">
                  {t.capabilityCatalog}
                </span>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                {capabilities && !capabilityExpanded && (
                  <span className="text-[9px] text-slate-500 tabular-nums">
                    {capabilities.profiles.length}P · {capabilities.skills.length}S · {capabilities.allowed_tools.length}T
                  </span>
                )}
                {capabilities?.diagnostics && (
                  <span
                    title={capabilityDiagnosticSummary}
                    className={`px-1 py-0.5 rounded border text-[8px] font-bold uppercase flex items-center gap-0.5 ${
                      capabilities.diagnostics.ok
                        ? 'border-emerald-500/20 bg-emerald-950/10 text-emerald-300'
                        : 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    }`}
                  >
                    {!capabilities.diagnostics.ok && <AlertTriangle className="w-2.5 h-2.5" />}
                    {capabilities.diagnostics.ok
                      ? t.capabilityOk
                      : capabilities.diagnostics.warning_count}
                  </span>
                )}
              </div>
            </button>
            {capabilityExpanded && (
              <div className="px-3 pb-2.5 max-h-48 overflow-y-auto">
                {capabilities ? (
                  <div className="space-y-2">
                    {/* Compact metric row */}
                    <div className="grid grid-cols-4 gap-1">
                      <div className="rounded border border-emerald-500/20 bg-emerald-950/10 px-1.5 py-1 text-center">
                        <div className="text-[8px] text-slate-500 truncate">{t.capabilityProfiles}</div>
                        <div className="text-[11px] font-bold text-emerald-300">{capabilities.profiles.length}</div>
                      </div>
                      <div className="rounded border border-blue-500/20 bg-blue-950/10 px-1.5 py-1 text-center">
                        <div className="text-[8px] text-slate-500 truncate">{t.capabilitySkills}</div>
                        <div className="text-[11px] font-bold text-blue-300">{capabilities.skills.length}</div>
                      </div>
                      <div className="rounded border border-cyan-500/20 bg-cyan-950/10 px-1.5 py-1 text-center">
                        <div className="text-[8px] text-slate-500 truncate flex items-center justify-center gap-0.5">
                          <Wrench className="w-2 h-2" /> {t.capabilityTools}
                        </div>
                        <div className="text-[11px] font-bold text-cyan-300">{capabilities.allowed_tools.length}</div>
                      </div>
                      <div className="rounded border border-violet-500/20 bg-violet-950/10 px-1.5 py-1 text-center">
                        <div className="text-[8px] text-slate-500 truncate flex items-center justify-center gap-0.5">
                          <Network className="w-2 h-2" /> {t.capabilityPatterns}
                        </div>
                        <div className="text-[11px] font-bold text-violet-300">{capabilities.dag_patterns?.length || 0}</div>
                      </div>
                    </div>
                    {/* Gate modes as compact chips */}
                    <div className="flex flex-wrap gap-1">
                      <span className="px-1.5 py-0.5 rounded border border-amber-500/20 bg-amber-950/10 text-[8px] text-amber-300 uppercase">
                        Q:{String(capabilities.planning_quality_gate?.mode || 'warn')}
                      </span>
                      <span className="px-1.5 py-0.5 rounded border border-rose-500/20 bg-rose-950/10 text-[8px] text-rose-300 uppercase">
                        C:{String(capabilities.capability_label_gate?.mode || 'warn')}
                      </span>
                      <span className="px-1.5 py-0.5 rounded border border-cyan-500/20 bg-cyan-950/10 text-[8px] text-cyan-300 uppercase">
                        B:{String(capabilities.context_budget_gate?.mode || 'warn')}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1 max-h-14 overflow-y-auto">
                      {capabilities.profiles.slice(0, 8).map((profile) => (
                        <span
                          key={profile.name}
                          title={`${profile.description}\nRoute: ${profile.execution_route.worker_pool || 'default'}\nModel: ${profile.model_policy?.provider || 'default'}/${profile.model_policy?.model || 'default'}\nHooks: ${(profile.hook_policy?.required_hooks || []).join(', ') || 'default'}\nSkills: ${profile.default_skills.join(', ')}\nTemplate: ${profile.planning_template ? 'yes' : 'no'}\nContext: ${profile.context_files.join(', ') || 'none'}`}
                          className="px-1.5 py-0.5 rounded border border-slate-800 bg-slate-950 text-[9px] text-slate-400"
                        >
                          {profile.name}
                        </span>
                      ))}
                    </div>
                    {workerLanes.length > 0 && (
                      <div className="space-y-1">
                        <div className="text-[8px] font-bold uppercase tracking-widest text-slate-500">
                          {t.laneHealth}
                        </div>
                        <div className="grid grid-cols-1 gap-1 max-h-20 overflow-y-auto">
                          {workerLanes.slice(0, 6).map((lane) => {
                            const meta = getLaneStatusMeta(lane.status);
                            return (
                              <div key={lane.worker_pool} className="flex items-center justify-between gap-2 rounded border border-slate-900 bg-slate-950 px-1.5 py-1">
                                <div className="min-w-0">
                                  <div className="truncate text-[9px] font-bold text-cyan-300" title={lane.worker_pool}>
                                    {lane.worker_pool}
                                  </div>
                                </div>
                                <div className="flex items-center gap-1 shrink-0">
                                  <span className="text-[8px] text-slate-500">
                                    {lane.online_workers || lane.compatible_workers}
                                  </span>
                                  <span className={`rounded border px-1 py-0.5 text-[7px] font-bold uppercase ${meta.className}`}>
                                    {meta.label}
                                  </span>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="text-[10px] text-slate-600 italic py-1">{t.noCapabilities}</p>
                )}
              </div>
            )}
          </div>

          {/* Worker Heartbeats (collapsed by default) */}
          <div>
            <button
              type="button"
              onClick={() => setWorkersExpanded((v) => !v)}
              title={workersExpanded ? t.collapseSection : t.expandSection}
              className="w-full px-3 py-1.5 flex items-center justify-between gap-2 hover:bg-slate-900/40 transition-colors"
            >
              <div className="flex items-center gap-1.5 min-w-0">
                {workersExpanded
                  ? <ChevronDown className="w-3 h-3 text-slate-500 shrink-0" />
                  : <ChevronRight className="w-3 h-3 text-slate-500 shrink-0" />}
                <Cpu className="w-3 h-3 text-blue-400 shrink-0" />
                <span className="text-[9px] font-bold text-slate-500 uppercase tracking-widest truncate">
                  {t.activeWorkers}
                </span>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                {workers.length > 0 && (
                  <>
                    <span className={`w-1.5 h-1.5 rounded-full ${
                      workers.some((w) => w.status !== 'IDLE') ? 'bg-emerald-500 animate-pulse' : 'bg-cyan-500'
                    }`} />
                    <span className="text-[9px] text-slate-400 tabular-nums">
                      {workers.length}
                      {workers.some((w) => w.status !== 'IDLE') && (
                        <span className="text-emerald-400 ml-0.5">
                          · {workers.filter((w) => w.status !== 'IDLE').length} busy
                        </span>
                      )}
                    </span>
                  </>
                )}
                {workers.length === 0 && (
                  <span className="text-[9px] text-slate-600">0</span>
                )}
              </div>
            </button>
            {workersExpanded && (
              <div className="px-3 pb-2.5 max-h-36 overflow-y-auto">
                {workers.length === 0 ? (
                  <p className="text-[10px] text-slate-600 italic py-1">{t.noDaemons}</p>
                ) : (
                  <div className="space-y-1.5">
                    {workersByPool.map(([pool, poolWorkers]) => (
                      <div key={pool} className="rounded border border-slate-900 bg-slate-950/70">
                        <div className="flex items-center justify-between border-b border-slate-900 px-1.5 py-0.5">
                          <span className="text-[8px] uppercase tracking-widest text-slate-500">{t.workerPool}</span>
                          <span className="max-w-[140px] truncate text-[9px] font-bold text-cyan-300" title={pool}>
                            {pool}
                          </span>
                        </div>
                        <div className="space-y-0.5 p-1">
                          {poolWorkers.map((w) => (
                            <div key={w.worker_id} className="flex items-center justify-between gap-1.5 text-[10px] text-slate-300">
                              <div className="min-w-0">
                                <div className="font-bold text-blue-400/90 truncate" title={w.worker_id}>{w.worker_id}</div>
                                <div className="text-[8px] text-slate-600 truncate" title={w.task_id || t.idleWorker}>
                                  {w.task_id ? `${t.currentTask}: ${w.task_id}` : t.idleWorker}
                                </div>
                              </div>
                              <div className="flex items-center gap-1 shrink-0">
                                <span className={`w-1.5 h-1.5 rounded-full ${w.status === 'IDLE' ? 'bg-cyan-500' : 'bg-emerald-500 animate-ping'}`} />
                                <span className={`text-[8px] font-semibold ${w.status === 'IDLE' ? 'text-cyan-300' : 'text-emerald-400'}`}>{w.status}</span>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

      </div>

      {/* 2. Main Work Panel */}
      <div className="flex-1 flex flex-col h-full theme-main">
        
        {/* Top Navbar */}
        <div className="h-16 border-b border-cyber-border px-6 flex items-center justify-between bg-cyber-panel/40 backdrop-blur-md relative z-30">
          
          {/* Active Project Dropdown Switcher */}
          <div className="flex items-center gap-6 relative">
            <div className="relative">
              <button 
                onClick={() => setIsDropdownOpen(prev => !prev)}
                className="flex items-center gap-1.5 text-xs font-bold font-mono text-slate-300 hover:text-cyber-text transition px-2.5 py-1.5 rounded bg-slate-900/50 border border-slate-900/50 hover:border-slate-700"
              >
                <span>📁</span> {activeProject?.name || t.switchWorkspace} 
                <span className="text-[9px] text-slate-500 scale-90 font-normal">▼</span>
              </button>
              
              {isDropdownOpen && (
                <div className="absolute left-0 top-10 w-72 bg-slate-950 border border-slate-800 rounded-lg shadow-2xl z-50 py-1 font-mono text-xs overflow-hidden">
                  <div className="px-3 py-1.5 text-[9px] text-slate-500 uppercase tracking-widest border-b border-slate-900 bg-slate-900/10">
                    {t.switchWorkspace}
                  </div>
                  <div className="max-h-60 overflow-y-auto">
                    {sortedProjects.map((proj) => {
                      const isActive = activeProjectId === proj.id;
                      return (
                        <button
                          key={proj.id}
                          onClick={() => {
                            setActiveProjectId(proj.id);
                            setIsDropdownOpen(false);
                            const pDags = dagsByProject[proj.id] || [];
                            if (pDags.length > 0) {
                              setSelectedDagId(pDags[0].dag_id);
                            } else {
                              setSelectedDagId(null);
                            }
                          }}
                          className={`w-full text-left px-4 py-2.5 hover:bg-slate-900 flex flex-col gap-0.5 border-b border-slate-800/40 last:border-0 text-slate-300 transition-all ${
                            isActive ? 'bg-slate-900/40 text-blue-400 font-bold' : ''
                          }`}
                        >
                          <span className="font-semibold text-xs flex items-center gap-1">
                            <span>📁</span> {proj.name}
                          </span>
                          <span className="text-[10px] text-slate-500 truncate pl-4">{proj.path}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {selectedDagId && (
              <div className="flex gap-1.5 font-mono text-xs border-l border-slate-900 pl-4 h-6 items-center">
                <span className="text-slate-500">{t.activeDag}</span>
                <span className="text-blue-400 font-bold mr-2">{selectedDagId}</span>
                
                {(() => {
                  const sDag = dags.find(d => d.dag_id === selectedDagId);
                  if (sDag && sDag.status === 'PENDING') {
                    return (
                      <button
                        onClick={async () => {
                          try {
                            const res = await fetch(`/api/dag/${selectedDagId}/approve`, { method: 'POST' });
                            if (res.ok) fetchData();
                          } catch (e) {
                            console.error('Approve failed', e);
                          }
                        }}
                        className="px-2 py-0.5 rounded border border-blue-500/30 bg-blue-600/20 text-blue-300 hover:bg-blue-600/40 transition-colors text-[10px]"
                      >
                        {lang === 'zh' ? '放行计划 (Approve)' : 'Approve Plan'}
                      </button>
                    );
                  }
                  return null;
                })()}
              </div>
            )}
            {selectedPlanningTrace && (
              <div className="hidden lg:flex h-6 items-center gap-1.5 rounded border border-slate-800 bg-slate-950/60 px-2 font-mono text-[10px] text-slate-400">
                <span className="font-bold uppercase tracking-widest text-slate-500">{t.planningTrace}</span>
                <span className="rounded border border-cyan-500/20 bg-cyan-950/10 px-1.5 py-0.5 text-cyan-300">
                  {t.planningAttempts}: {planningAttemptsCount}
                </span>
                <span className="rounded border border-violet-500/20 bg-violet-950/10 px-1.5 py-0.5 text-violet-300">
                  {t.capabilityPatterns}: {recommendedPatternCount}
                </span>
                {capabilitySnapshotId && (
                  <span className="rounded border border-blue-500/20 bg-blue-950/10 px-1.5 py-0.5 text-blue-300">
                    {t.capabilitySnapshot}: {capabilitySnapshotId.slice(0, 8)}
                  </span>
                )}
                <span className={`rounded border px-1.5 py-0.5 ${
                  selectedPlanningTrace.repair_attempted
                    ? selectedPlanningTrace.repair_succeeded
                      ? 'border-emerald-500/20 bg-emerald-950/10 text-emerald-300'
                      : 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.planningRepair}: {planningRepairLabel}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  selectedPlanningTrace.quality_repair_attempted
                    ? selectedPlanningTrace.quality_repair_accepted
                      ? 'border-emerald-500/20 bg-emerald-950/10 text-emerald-300'
                      : 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.qualityRepair}: {qualityRepairLabel}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  selectedPlanningTrace.capability_repair_attempted
                    ? selectedPlanningTrace.capability_repair_accepted
                      ? 'border-emerald-500/20 bg-emerald-950/10 text-emerald-300'
                      : 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.capabilityRepair}: {capabilityRepairLabel}
                </span>
              </div>
            )}
            {selectedCapabilityAudit && (
              <div className="hidden 2xl:flex h-6 items-center gap-1.5 rounded border border-slate-800 bg-slate-950/60 px-2 font-mono text-[10px] text-slate-400">
                <span className="font-bold uppercase tracking-widest text-slate-500">{t.capabilityAudit}</span>
                <span className="rounded border border-emerald-500/20 bg-emerald-950/10 px-1.5 py-0.5 text-emerald-300">
                  {t.capabilityProfiles}: {auditProfileCount}
                </span>
                <span className="rounded border border-cyan-500/20 bg-cyan-950/10 px-1.5 py-0.5 text-cyan-300">
                  {t.workerPool}: {auditLaneCount}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditBudgetWarningCount > 0 || auditContextBudgetGateCount > 0
                    ? 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.budgetWarnings}: {auditBudgetWarningCount}
                  {auditContextBudgetGateCount > 0 ? ` / ${t.contextBudgetGate}: ${auditContextBudgetGateCount}` : ''}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditPatternWarningCount > 0
                    ? 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.patternWarnings}: {auditPatternWarningCount}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditSnapshotDrifted
                    ? 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.snapshotDrift}: {auditSnapshotDriftCount}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditContractWarningCount > 0
                    ? 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.contractWarnings}: {auditContractWarningCount}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditToolPolicyWarningCount > 0
                    ? 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.toolPolicyWarnings}: {auditToolPolicyWarningCount}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditModelPolicyWarningCount > 0
                    ? 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.modelPolicyWarnings}: {auditModelPolicyWarningCount}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditHookPolicyWarningCount > 0
                    ? 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.hookPolicyWarnings}: {auditHookPolicyWarningCount}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditRuntimeNodeCount > 0
                    ? 'border-emerald-500/20 bg-emerald-950/10 text-emerald-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.runtimeTelemetry}: {auditRuntimeNodeCount}
                  {auditRuntimeTokenCount > 0 ? ` / ${auditRuntimeTokenCount}` : ''}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditCapabilityLabelIssueCount > 0
                    ? 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.labelIssues}: {auditCapabilityLabelIssueCount}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditRejectedCapabilityCount > 0
                    ? 'border-rose-500/30 bg-rose-950/20 text-rose-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.rejectedCapabilities}: {auditRejectedCapabilityCount}
                </span>
                <span className={`rounded border px-1.5 py-0.5 ${
                  auditHandoffBlockerCount > 0 || auditSchedulerWaitCount > 0
                    ? 'border-amber-500/30 bg-amber-950/20 text-amber-300'
                    : 'border-slate-700 bg-slate-900 text-slate-500'
                }`}>
                  {t.handoffGates}: {auditHandoffBlockerCount}
                  {auditSchedulerWaitCount > 0 ? ` / ${t.schedulerWaits}: ${auditSchedulerWaitCount}` : ''}
                </span>
              </div>
            )}
          </div>

          {/* Navigation, Design Judge, Theme & Language Toggle */}
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setShowDesignJudge(true)}
              title={t.designJudge}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-semibold font-mono border border-violet-500/30 bg-violet-950/20 text-violet-300 hover:text-violet-200 hover:border-violet-400/50 transition"
            >
              <Scale className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">{t.designJudge}</span>
            </button>

            {/* Theme Toggle */}
            <button
              type="button"
              onClick={toggleTheme}
              title={theme === 'dark' ? t.themeLight : t.themeDark}
              aria-label={theme === 'dark' ? t.themeLight : t.themeDark}
              className="p-1.5 rounded-md border border-slate-700 bg-slate-900/60 text-slate-400 hover:text-amber-400 hover:border-slate-500 transition"
            >
              {theme === 'dark' ? (
                <Sun className="w-3.5 h-3.5" />
              ) : (
                <Moon className="w-3.5 h-3.5" />
              )}
            </button>

            {/* Language Toggle Button */}
            <button
              onClick={() => setLang(prev => prev === 'zh' ? 'en' : 'zh')}
              className="px-2.5 py-1.5 rounded-md text-xs font-semibold font-mono border border-slate-700 bg-slate-900/60 text-slate-400 hover:text-slate-200 hover:border-slate-500 transition"
            >
              {lang === 'zh' ? 'EN' : '中文'}
            </button>

            {selectedDagId && (
              <div className="flex gap-2">
                <button
                  onClick={() => setActiveTab('topology')}
                  className={`flex items-center gap-1.5 py-1.5 px-3 rounded-md text-xs font-semibold tracking-wide transition border ${
                    activeTab === 'topology'
                      ? 'bg-blue-600/10 border-blue-500 text-blue-400'
                      : 'bg-transparent border-transparent text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <Network className="w-3.5 h-3.5" /> {t.topologyFlow}
                </button>
                <button
                  onClick={() => setActiveTab('artifacts')}
                  className={`flex items-center gap-1.5 py-1.5 px-3 rounded-md text-xs font-semibold tracking-wide transition border ${
                    activeTab === 'artifacts'
                      ? 'bg-blue-600/10 border-blue-500 text-blue-400'
                      : 'bg-transparent border-transparent text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <FileCode className="w-3.5 h-3.5" /> {t.artifactsDiffs}
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Dynamic Workspace Container */}
        <div className="flex-1 relative overflow-hidden flex flex-col justify-center">
          
          {selectedDagId ? (
            /* Execution Flow View State */
            activeTab === 'topology' ? (
              selectedDag ? (
                <div className="w-full h-full">
                  <ReactFlow
                    nodes={nodes}
                    edges={edges}
                    onNodesChange={onNodesChange}
                    onEdgesChange={onEdgesChange}
                    onNodeClick={onNodeClick}
                    nodeTypes={nodeTypes}
                    fitView
                    minZoom={0.2}
                    maxZoom={1.5}
                    className="theme-code-bg"
                  >
                    <Background color={theme === 'light' ? '#cbd5e1' : '#1e293b'} gap={24} size={1} />
                    <Controls className="!bg-slate-900 !border-slate-800 !text-slate-400 fill-current hover:!bg-slate-800" />
                    <MiniMap 
                      nodeColor={(n) => {
                        switch (n.data?.status) {
                          case 'SUCCESS': return '#10b981';
                          case 'FAILED': return '#ef4444';
                          case 'RUNNING': return '#3b82f6';
                          case 'SUSPENDED': return '#f59e0b';
                          default: return theme === 'light' ? '#94a3b8' : '#334155';
                        }
                      }}
                      maskColor={theme === 'light' ? 'rgba(248, 250, 252, 0.75)' : 'rgba(8, 12, 20, 0.7)'}
                      className="!bg-slate-950 !border-slate-800"
                    />
                  </ReactFlow>
                </div>
              ) : (
                <div className="w-full h-full flex items-center justify-center flex-col gap-3 text-slate-500">
                  <Compass className="w-12 h-12 text-slate-600 animate-spin" />
                  <span className="font-mono text-xs italic">{t.selectPrompt}</span>
                </div>
              )
            ) : (
              <div className="w-full h-full p-6">
                <ArtifactExplorer 
                  taskId={selectedDagId || undefined} 
                  refreshTrigger={refreshTrigger} 
                  lang={lang} 
                  dagNodes={selectedDag?.nodes}
                />
              </div>
            )
          ) : (
            /* Clean Center Placeholder State (Original) */
            <div className="w-full h-full flex items-center justify-center flex-col gap-3 text-slate-500">
              <Compass className="w-12 h-12 text-slate-600 animate-spin" />
              <span className="font-mono text-xs italic">{t.selectPrompt}</span>
            </div>
          )}

        </div>

      </div>

      {/* Floating HITL Security Gate Alert */}
      <HITLGate requests={hitlRequests} onRespond={handleHITLResponse} lang={lang} />

      {/* Design Judge drawer (LangGraph parallel proposals + judge) */}
      <DesignJudgePanel
        open={showDesignJudge}
        onClose={() => setShowDesignJudge(false)}
        lang={lang}
      />

      {/* Node Execution Result Drawer */}
      <NodeResultPanel 
        nodeId={selectedNodeId} 
        node={selectedNode} 
        onClose={() => setSelectedNodeId(null)} 
        lang={lang} 
      />

      {/* 3. Create Project Modal Dialog */}
      {showCreateModal && (
        <div className="fixed inset-0 theme-overlay backdrop-blur-sm flex items-center justify-center z-50 animate-fade-in">
          <div className="w-[480px] theme-modal border border-cyber-border rounded-xl shadow-2xl p-6 font-sans relative">
            <button 
              onClick={() => {
                setShowCreateModal(false);
                setNewProjectPath('');
              }}
              className="absolute right-4 top-4 text-slate-500 hover:text-slate-300 text-sm font-bold transition"
            >
              ✕
            </button>
            <h3 className="text-base font-bold text-cyber-text mb-4 tracking-wide">{t.createProject}</h3>
            
            <div className="space-y-4">
              <label className="block text-[10px] font-bold text-slate-450 uppercase tracking-widest font-mono">
                {t.selectFolders}
              </label>
              
              <div className="border border-dashed border-slate-800 hover:border-slate-700 bg-slate-950/30 rounded-lg p-5 flex flex-col items-center justify-center gap-3 transition">
                {newProjectPath ? (
                  <div className="w-full flex flex-col gap-2">
                    <span className="text-[10px] text-slate-500 font-mono">{t.directoryPath}</span>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={newProjectPath}
                        onChange={(e) => setNewProjectPath(e.target.value)}
                        placeholder={isWindows ? "e.g. C:\\Projects\\clever-turing" : "e.g. /Users/lm/pyProj/clever-turing"}
                        className="flex-1 bg-slate-900 border border-slate-850 focus:border-blue-500 rounded p-2 text-xs text-slate-205 focus:outline-none focus:ring-1 focus:ring-blue-550 font-mono"
                      />
                      <button
                        onClick={handleSelectFolder}
                        className="px-3 py-2 bg-slate-900 hover:bg-slate-800 border border-slate-850 hover:border-slate-700 rounded text-slate-300 transition-all flex items-center justify-center"
                        title={t.selectFolders}
                      >
                        <FolderOpen className="w-4 h-4 text-slate-400" />
                      </button>
                    </div>
                  </div>
                ) : (
                  <button 
                    onClick={handleSelectFolder}
                    className="px-4 py-2 border border-slate-800 rounded bg-slate-900 hover:bg-slate-800 text-xs font-semibold text-slate-300 flex items-center gap-1.5 transition"
                  >
                    <span>+</span> {t.newProject}
                  </button>
                )}
              </div>
            </div>
            
            <div className="flex justify-end gap-2.5 mt-6 font-mono text-[11px]">
              <button 
                onClick={() => {
                  setShowCreateModal(false);
                  setNewProjectPath('');
                }}
                className="px-4 py-2 rounded bg-slate-900 hover:bg-slate-850 border border-slate-800 text-slate-450 hover:text-slate-205 transition"
              >
                {t.cancel}
              </button>
              {newProjectPath ? (
                <button 
                  onClick={handleCreateProject}
                  className="px-4 py-2 rounded bg-blue-600 hover:bg-blue-500 text-white font-semibold transition shadow-lg shadow-blue-600/10"
                >
                  {t.create}
                </button>
              ) : (
                <button 
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 rounded bg-slate-900 hover:bg-slate-850 border border-slate-800 text-slate-450 hover:text-slate-205 transition"
                >
                  {t.skip}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
