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
  Layers, 
  Network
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

export default function App() {
  // State variables
  const [lang, setLang] = useState<'zh' | 'en'>('zh');
  const t = translations[lang];
  const [dags, setDags] = useState<DAGSummary[]>([]);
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
  const onNodeClick = useCallback((event: React.MouseEvent, node: any) => {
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


  // Fetch lists of DAGs, heartbeats, and HITL requests
  const fetchData = useCallback(async () => {
    try {
      // 1. Fetch DAG summaries
      const dagsRes = await fetch('http://localhost:18080/api/dags');
      if (dagsRes.ok) {
        const dagsData = await dagsRes.json();
        setDags(dagsData);
        if (dagsData.length > 0 && !selectedDagId) {
          setSelectedDagId(dagsData[0].dag_id);
        }
      }

      // 2. Fetch worker heartbeats
      const workersRes = await fetch('http://localhost:18080/api/workers/heartbeats');
      if (workersRes.ok) {
        const workersData = await workersRes.json();
        setWorkers(workersData);
      }

      // 3. Fetch pending HITL
      const hitlRes = await fetch('http://localhost:18080/api/hitl/pending');
      if (hitlRes.ok) {
        const hitlData = await hitlRes.json();
        setHitlRequests(hitlData);
      }
    } catch (e) {
      console.error("API connection failed", e);
    }
  }, [selectedDagId]);

  // Fetch detailed status of the selected DAG
  const fetchSelectedDagStatus = useCallback(async () => {
    if (!selectedDagId) return;
    try {
      const res = await fetch(`http://localhost:18080/api/dag/status/${selectedDagId}`);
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

  // Submit Goal
  const handleSubmitGoal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalInput.trim()) return;
    setSubmitting(true);
    try {
      const res = await fetch('http://localhost:18080/api/dag/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ goal: goalInput }),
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

  // Respond to HITL Gate
  const handleHITLResponse = async (taskId: string, decision: 'approve' | 'reject') => {
    try {
      const res = await fetch('http://localhost:18080/api/hitl/respond', {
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

  return (
    <div className="flex h-screen w-screen bg-cyber-bg text-cyber-text font-sans overflow-hidden">
      
      {/* 1. Left Sidebar - Controls, Runs List, Worker heartbeats */}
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

        {/* Goal Submission Form */}
        <div className="p-5 border-b border-cyber-border bg-slate-950/40">
          <form onSubmit={handleSubmitGoal} className="space-y-3">
            <label className="block text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono">
              {t.initGoal}
            </label>
            <div className="relative">
              <textarea
                value={goalInput}
                onChange={(e) => setGoalInput(e.target.value)}
                placeholder={t.specifyInstructions}
                rows={3}
                disabled={submitting}
                className="w-full bg-slate-950 border border-cyber-border focus:border-blue-500 rounded p-2.5 text-xs text-slate-100 placeholder-slate-600 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none font-sans"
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

        {/* DAG Execution Runs List */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          <h3 className="text-[10px] font-bold text-slate-400 uppercase tracking-widest font-mono mb-2">
            {t.executionLogs}
          </h3>
          
          {dags.length === 0 ? (
            <div className="text-center py-6 text-xs text-slate-600 font-mono italic">
              {t.noRecentExecutions}
            </div>
          ) : (
            <div className="space-y-2">
              {dags.map((d) => (
                <button
                  key={d.dag_id}
                  onClick={() => setSelectedDagId(d.dag_id)}
                  className={`w-full text-left p-3 rounded border transition-all text-xs flex flex-col gap-2 ${
                    selectedDagId === d.dag_id
                      ? 'bg-slate-900/90 border-blue-500 shadow-[inset_0_0_10px_rgba(59,130,246,0.1)]'
                      : 'bg-slate-950/30 border-cyber-border hover:bg-slate-900/40 text-slate-400 hover:text-slate-300'
                  }`}
                >
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="font-semibold text-slate-300 truncate max-w-[120px]">{d.dag_id}</span>
                    <span className={`px-1.5 py-0.5 rounded border text-[9px] uppercase font-bold ${getDagStatusColor(d.status)}`}>
                      {d.status}
                    </span>
                  </div>
                  
                  <p className="text-slate-300 line-clamp-2 leading-relaxed text-[11px] font-sans">
                    {d.goal}
                  </p>

                  <div className="flex items-center gap-3 text-[10px] font-mono text-slate-500">
                    <span className="flex items-center gap-1">
                      <Layers className="w-3 h-3" /> {lang === 'zh' ? `${d.nodes_count} 个${t.tasks}` : `${d.nodes_count} ${t.tasks}`}
                    </span>
                    {d.progress.running > 0 && (
                      <span className="text-blue-400 animate-pulse">
                        {d.progress.running} {lang === 'zh' ? t.active : 'Active'}
                      </span>
                    )}
                    {d.progress.failed > 0 && (
                      <span className="text-rose-400">
                        {d.progress.failed} {lang === 'zh' ? t.failures : 'Failures'}
                      </span>
                    )}
                  </div>
                </button>
              ))}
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
        <div className="h-16 border-b border-cyber-border px-6 flex items-center justify-between bg-cyber-panel/40 backdrop-blur-md">
          <div className="flex items-center gap-6">
            <div className="flex gap-1.5 font-mono text-xs">
              <span className="text-slate-500">{t.activeDag}</span>
              <span className="text-blue-400 font-bold">{selectedDagId || 'N/A'}</span>
            </div>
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
          </div>
        </div>

        {/* Dynamic Workspace Container */}
        <div className="flex-1 relative overflow-hidden">
          {activeTab === 'topology' ? (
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

    </div>
  );
}

