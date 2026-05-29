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
  FolderOpen
} from 'lucide-react';

import { CustomNode } from './components/CustomNode';
import { HITLGate } from './components/HITLGate';
import { ArtifactExplorer } from './components/ArtifactExplorer';
import { NodeResultPanel } from './components/NodeResultPanel';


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
  }
};

interface DAGNode {
  task: {
    task_id: string;
    goal: string;
    skills: string[];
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
  };
  retry_count: number;
}

interface TaskDAG {
  dag_id: string;
  nodes: { [key: string]: DAGNode };
  project_id?: string;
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
}

interface WorkerHeartbeat {
  worker_id: string;
  task_id: string;
  timestamp: number;
  status: string;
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
  const [dags, setDags] = useState<DAGSummary[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectSortMode, setProjectSortMode] = useState<'name' | 'date'>('name');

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
  const [hitlRequests, setHitlRequests] = useState<HITLRequest[]>([]);
  const [goalInput, setGoalInput] = useState<string>('');
  const [activeTab, setActiveTab] = useState<'topology' | 'artifacts'>('topology');
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [refreshTrigger, setRefreshTrigger] = useState<number>(0);

  // Selected sub-process node for details panel
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  // Compute selectedNode from selectedDag dynamically to keep details updated during execution
  const selectedNode = selectedNodeId && selectedDag?.nodes[selectedNodeId]
    ? selectedDag.nodes[selectedNodeId]
    : null;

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
    if (['SUCCESS', 'FAILED', 'RUNNING', 'SUSPENDED'].includes(nodeStatus)) {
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

  // Handle periodic polling
  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 2000);
    return () => clearInterval(interval);
  }, [fetchData]);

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
        body: JSON.stringify({ goal: goalInput, project_id: activeProjectId }),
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

  const activeProject = projects.find(p => p.id === activeProjectId);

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
      
      {/* 1. Left Sidebar - Goal Input, Projects tree, Worker heartbeats */}
      <div className="w-80 flex flex-col h-full border-r border-cyber-border bg-cyber-panel/90 backdrop-blur-md select-none">
        
        {/* App Title */}
        <div className="px-6 py-5 border-b border-cyber-border flex items-center gap-2.5">
          <div className="p-1.5 rounded-lg bg-blue-600/10 border border-blue-500/30">
            <Activity className="w-5 h-5 text-blue-400 animate-pulse" />
          </div>
          <div>
            <h1 className="font-extrabold text-sm tracking-wide text-white uppercase">Agent-OS</h1>
            <p className="text-[10px] text-blue-500/80 font-mono font-bold uppercase tracking-wider">{t.consoleTitle}</p>
          </div>
        </div>

        {/* Goal Submission Form (Dispatches to active project) */}
        <div className="p-5 border-b border-cyber-border bg-slate-950/40">
          <form onSubmit={handleSubmitGoal} className="space-y-3">
            <label className="block text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono">
              {lang === 'zh' ? `初始化目标任务 (${activeProject?.name || '默认'})` : `Initialize Goal (${activeProject?.name || 'Default'})`}
            </label>
            <div className="relative">
              <textarea
                value={goalInput}
                onChange={(e) => setGoalInput(e.target.value)}
                placeholder={t.specifyInstructions}
                rows={3}
                disabled={submitting}
                className="w-full bg-slate-950 border border-cyber-border focus:border-blue-500 rounded p-2.5 text-xs text-slate-100 placeholder-slate-600 focus:outline-none focus:ring-1 focus:ring-blue-550 resize-none font-sans"
              />
            </div>
            <button
              type="submit"
              disabled={submitting || !goalInput.trim()}
              className="w-full flex items-center justify-center gap-1.5 py-2 px-3 rounded bg-blue-600 hover:bg-blue-500 disabled:bg-slate-800 disabled:text-slate-600 disabled:border-transparent text-xs font-semibold text-white transition-all shadow-[0_0_15px_rgba(59,130,246,0.15)]"
            >
              {submitting ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Play className="w-3.5 h-3.5 fill-current" />
              )}
              {submitting ? t.planningDag : t.dispatchGoal}
            </button>
          </form>
        </div>

        {/* Projects section title and controls */}
        <div className="px-5 py-4 border-b border-cyber-border flex items-center justify-between">
          <span className="text-xs font-bold text-slate-400 uppercase tracking-widest font-mono">{t.projects}</span>
          <div className="flex items-center gap-1.5 relative">
            <button 
              onClick={() => setProjectSortMode(prev => prev === 'name' ? 'date' : 'name')}
              title={projectSortMode === 'name' ? t.sortByAlphabet : t.sortByDate}
              className="p-1 rounded hover:bg-slate-800 text-slate-500 hover:text-slate-300"
            >
              <ArrowUpDown className="w-3.5 h-3.5" />
            </button>
            <button 
              onClick={() => setIsCreateDropdownOpen(prev => !prev)}
              className="p-1 rounded hover:bg-slate-800 text-slate-500 hover:text-slate-300"
            >
              <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/></svg>
            </button>
            {isCreateDropdownOpen && (
              <div className="absolute right-0 top-7 w-32 bg-slate-900 border border-slate-800 rounded shadow-lg z-50 py-1 font-mono text-[11px]">
                <button 
                  onClick={() => {
                    setIsCreateDropdownOpen(false);
                    setShowCreateModal(true);
                    handleSelectFolder();
                  }}
                  className="w-full text-left px-3 py-1.5 hover:bg-slate-855 text-slate-300 flex items-center gap-1.5"
                >
                  <span>📁</span> {t.newProject}
                </button>
                <button 
                  onClick={() => {
                    setIsCreateDropdownOpen(false);
                    setNewProjectPath(getQuickStartPath());
                    setShowCreateModal(true);
                  }}
                  className="w-full text-left px-3 py-1.5 hover:bg-slate-850 text-slate-300 flex items-center gap-1.5"
                >
                  <span>⚡</span> {t.quickStart}
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Tree of Projects and Runs */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {sortedProjects.length === 0 ? (
            <div className="text-center py-6 text-xs text-slate-650 font-mono italic">
              {t.noProjects}
            </div>
          ) : (
            <div className="space-y-3">
              {sortedProjects.map((proj) => {
                const projDags = dagsByProject[proj.id] || [];
                const isActiveProj = activeProjectId === proj.id;
                
                return (
                  <div key={proj.id} className="space-y-1">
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
                      className={`w-full flex items-center justify-between text-left p-2 rounded text-xs font-semibold font-mono transition ${
                        isActiveProj 
                          ? 'bg-slate-900/60 text-blue-400' 
                          : 'text-slate-400 hover:text-slate-200 hover:bg-slate-950/20'
                      }`}
                    >
                      <span className="truncate flex items-center gap-1.5">
                        <span className="text-[14px]">📁</span>
                        {proj.name}
                      </span>
                      {projDags.length > 0 && (
                        <span className="text-[9px] bg-slate-850 px-1 rounded text-slate-500 font-normal">
                          {projDags.length}
                        </span>
                      )}
                    </button>

                    {/* Conversations under active project */}
                    {isActiveProj && (
                      <div className="space-y-1.5 pl-2 border-l border-slate-900 ml-3 py-1">
                        {projDags.length === 0 ? (
                          <div className="pl-4 py-2 text-[10px] text-slate-600 font-mono italic">
                            {t.noConversations}
                          </div>
                        ) : (
                          projDags.map((d) => (
                            <button
                              key={d.dag_id}
                              onClick={() => {
                                setSelectedDagId(d.dag_id);
                              }}
                              className={`w-full text-left pl-3 pr-2 py-2 rounded text-[11px] flex flex-col gap-1 transition-all ${
                                selectedDagId === d.dag_id
                                  ? 'bg-[#0f172a]/80 border border-slate-800 text-white font-medium shadow-[0_2px_8px_rgba(0,0,0,0.2)]'
                                  : 'text-slate-555 hover:text-slate-350'
                              }`}
                            >
                              <div className="flex items-center justify-between font-mono text-[9px]">
                                <span className="truncate max-w-[100px] text-slate-400">{d.dag_id}</span>
                                <span className={`px-1.5 rounded text-[8px] uppercase font-bold ${getDagStatusColor(d.status)}`}>
                                  {d.status}
                                </span>
                              </div>
                              <span className="line-clamp-2 leading-snug text-slate-300 font-sans">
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

        {/* Worker Heartbeats */}
        <div className="p-4 border-t border-cyber-border bg-slate-950/60 font-mono">
          <h4 className="text-[9px] font-bold text-slate-500 uppercase tracking-widest mb-2 flex items-center gap-1">
            <Cpu className="w-3 h-3 text-blue-400" /> {t.activeWorkers}
          </h4>
          {workers.length === 0 ? (
            <p className="text-[10px] text-slate-600 italic">{t.noDaemons}</p>
          ) : (
            <div className="space-y-1.5 max-h-32 overflow-y-auto">
              {workers.map((w) => (
                <div key={w.worker_id} className="flex items-center justify-between text-[10px] text-slate-300 bg-slate-950 border border-slate-900 rounded p-1.5">
                  <span className="font-bold text-blue-400/90 truncate max-w-[120px]">{w.worker_id}</span>
                  <div className="flex items-center gap-1.5">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-ping" />
                    <span className="text-[9px] text-emerald-400 font-semibold">{w.status}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

      </div>

      {/* 2. Main Work Panel */}
      <div className="flex-1 flex flex-col h-full bg-[#04060b]">
        
        {/* Top Navbar */}
        <div className="h-16 border-b border-cyber-border px-6 flex items-center justify-between bg-cyber-panel/40 backdrop-blur-md relative z-30">
          
          {/* Active Project Dropdown Switcher */}
          <div className="flex items-center gap-6 relative">
            <div className="relative">
              <button 
                onClick={() => setIsDropdownOpen(prev => !prev)}
                className="flex items-center gap-1.5 text-xs font-bold font-mono text-slate-300 hover:text-white transition px-2.5 py-1.5 rounded bg-slate-900/50 border border-slate-900/50 hover:border-slate-700"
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
                <span className="text-blue-400 font-bold">{selectedDagId}</span>
              </div>
            )}
          </div>

          {/* Navigation & Language Toggle */}
          <div className="flex items-center gap-4">
            {/* Language Toggle Button */}
            <button
              onClick={() => setLang(prev => prev === 'zh' ? 'en' : 'zh')}
              className="px-2.5 py-1.5 rounded-md text-xs font-semibold font-mono border border-slate-700 bg-slate-900/60 text-slate-400 hover:text-slate-200 hover:border-slate-500 transition shadow-[0_0_10px_rgba(255,255,255,0.02)]"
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
                    className="bg-black/20"
                  >
                    <Background color="#1e293b" gap={24} size={1} />
                    <Controls className="!bg-slate-900 !border-slate-800 !text-slate-400 fill-current hover:!bg-slate-800" />
                    <MiniMap 
                      nodeColor={(n) => {
                        switch (n.data?.status) {
                          case 'SUCCESS': return '#10b981';
                          case 'FAILED': return '#ef4444';
                          case 'RUNNING': return '#3b82f6';
                          case 'SUSPENDED': return '#f59e0b';
                          default: return '#334155';
                        }
                      }}
                      maskColor="rgba(8, 12, 20, 0.7)"
                      className="!bg-slate-950 !border-slate-800"
                    />
                  </ReactFlow>
                </div>
              ) : (
                <div className="w-full h-full flex items-center justify-center flex-col gap-3 text-slate-500">
                  <Compass className="w-12 h-12 text-slate-800 animate-spin" />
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
              <Compass className="w-12 h-12 text-slate-800 animate-spin" />
              <span className="font-mono text-xs italic">{t.selectPrompt}</span>
            </div>
          )}

        </div>

      </div>

      {/* Floating HITL Security Gate Alert */}
      <HITLGate requests={hitlRequests} onRespond={handleHITLResponse} lang={lang} />

      {/* Node Execution Result Drawer */}
      <NodeResultPanel 
        nodeId={selectedNodeId} 
        node={selectedNode} 
        onClose={() => setSelectedNodeId(null)} 
        lang={lang} 
      />

      {/* 3. Create Project Modal Dialog */}
      {showCreateModal && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 animate-fade-in">
          <div className="w-[480px] bg-[#0b0f19] border border-slate-850 rounded-xl shadow-2xl p-6 font-sans relative">
            <button 
              onClick={() => {
                setShowCreateModal(false);
                setNewProjectPath('');
              }}
              className="absolute right-4 top-4 text-slate-500 hover:text-slate-350 text-sm font-bold transition"
            >
              ✕
            </button>
            <h3 className="text-base font-bold text-slate-100 mb-4 tracking-wide">{t.createProject}</h3>
            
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
