import React, { useEffect, useState, useCallback } from 'react';
import { Folder, File, ChevronRight, ChevronDown, RefreshCw, Box, Terminal, X } from 'lucide-react';
import { getWorkspaceTree } from '../../../services/nanobotService';
import { useI18n } from '../../../i18n';

interface FileNode {
  name: string;
  type: 'file' | 'directory';
  path: string;
  children?: FileNode[];
}

const TreeNode: React.FC<{ 
  node: FileNode; 
  level: number;
  onContextMenu: (e: React.MouseEvent, node: FileNode) => void;
}> = ({ node, level, onContextMenu }) => {
  const [isOpen, setIsOpen] = useState(false);
  const isDir = node.type === 'directory';

  const handleClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (isDir) {
      setIsOpen(!isOpen);
    } else {
      if (node.path.endsWith('.jsonl')) {
        window.dispatchEvent(new CustomEvent('open-jsonl', { detail: { path: node.path } }));
        return;
      }
      // @ts-ignore
      const win = window as any;
      if (win.pywebview && win.pywebview.api && win.pywebview.api.open_workspace_file) {
        win.pywebview.api.open_workspace_file(node.path).catch(console.error);
      } else {
        alert(`Cannot open file: ${node.path}`);
      }
    }
  };

  return (
    <div className="select-none">
      <div 
        className="flex items-center py-1.5 px-2 hover:bg-slate-200 cursor-pointer text-slate-700 transition-colors group"
        style={{ paddingLeft: `${level * 12 + 8}px` }}
        onClick={handleClick}
        onContextMenu={(e) => {
          e.preventDefault();
          e.stopPropagation();
          onContextMenu(e, node);
        }}
      >
        <span className="w-4 h-4 mr-1 flex-shrink-0 flex items-center justify-center text-slate-400 group-hover:text-slate-600">
          {isDir ? (isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />) : null}
        </span>
        <span className="mr-1.5 flex-shrink-0">
          {isDir ? (
            <Folder size={14} className={`${isOpen ? 'text-indigo-500 fill-indigo-100/50' : 'text-slate-400'} group-hover:text-indigo-600`} />
          ) : (
            <File size={14} className="text-slate-400 group-hover:text-slate-600" />
          )}
        </span>
        <span className="truncate text-xs leading-none mt-[1px]">{node.name}</span>
      </div>
      {isDir && isOpen && node.children && (
        <div>
          {node.children.map((child, idx) => (
            <TreeNode 
              key={`${child.path}-${idx}`} 
              node={child} 
              level={level + 1} 
              onContextMenu={onContextMenu}
            />
          ))}
        </div>
      )}
    </div>
  );
};

export const WorkspaceExplorer: React.FC = () => {
  const { t } = useI18n();
  const [treeData, setTreeData] = useState<FileNode[]>([]);
  const [workspaceDir, setWorkspaceDir] = useState<string>('');
  const [loading, setLoading] = useState(true);

  // Custom Context Menu State
  const [contextMenu, setContextMenu] = useState<{
    visible: boolean;
    x: number;
    y: number;
    node: FileNode | null;
  }>({
    visible: false,
    x: 0,
    y: 0,
    node: null,
  });

  // Custom Command Execution Modal State
  const [commandModal, setCommandModal] = useState<{
    visible: boolean;
    node: FileNode | null;
  }>({
    visible: false,
    node: null,
  });

  const [commandText, setCommandText] = useState('');
  const [executing, setExecuting] = useState(false);

  // Toast notification state
  const [toast, setToast] = useState<{
    visible: boolean;
    message: string;
    type: 'success' | 'error' | 'info';
  }>({
    visible: false,
    message: '',
    type: 'info',
  });

  const fetchTree = useCallback(async () => {
    setLoading(true);
    try {
      const res = await getWorkspaceTree();
      setTreeData(res.tree || []);
      setWorkspaceDir(res.workspace_dir || '');
    } catch (e) {
      console.error('Failed to fetch workspace tree', e);
    } finally {
      setLoading(false);
    }
  }, []);

  const handleContextMenu = (e: React.MouseEvent, node: FileNode) => {
    e.preventDefault();
    setContextMenu({
      visible: true,
      x: e.clientX,
      y: e.clientY,
      node,
    });
  };

  const showToast = (message: string, type: 'success' | 'error' | 'info' = 'info') => {
    setToast({ visible: true, message, type });
  };

  useEffect(() => {
    fetchTree();
  }, [fetchTree]);

  // Global click listeners to close context menu
  useEffect(() => {
    const handleClose = () => {
      setContextMenu((prev) => (prev.visible ? { ...prev, visible: false } : prev));
    };
    window.addEventListener('click', handleClose);
    window.addEventListener('contextmenu', handleClose);
    return () => {
      window.removeEventListener('click', handleClose);
      window.removeEventListener('contextmenu', handleClose);
    };
  }, []);

  return (
    <div className="flex flex-col h-full bg-slate-50 w-full overflow-hidden border-l border-slate-200 relative">
      {/* Header */}
      <div className="flex-shrink-0 flex items-center justify-between p-3 border-b border-slate-200 bg-white">
        <div className="flex items-center gap-2 overflow-hidden">
          <Box size={16} className="text-indigo-600 flex-shrink-0" />
          <span className="text-sm font-semibold text-slate-800 truncate">
            {t('preview.files') || 'Workspace'}
          </span>
        </div>
        <button 
          onClick={fetchTree} 
          disabled={loading}
          className="p-1.5 rounded-md text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-colors disabled:opacity-50 flex-shrink-0"
          title={t('common.refresh') || 'Refresh'}
        >
          <RefreshCw size={14} className={loading ? "animate-spin text-indigo-500" : ""} />
        </button>
      </div>

      {/* Tree Content */}
      <div className="flex-1 overflow-y-auto overflow-x-hidden p-1 custom-scrollbar">
        {loading && treeData.length === 0 ? (
          <div className="flex flex-col justify-center items-center h-32 text-slate-400 space-y-3">
            <RefreshCw size={20} className="animate-spin text-indigo-400" />
            <span className="text-xs">{t('common.loading') || 'Loading...'}</span>
          </div>
        ) : treeData.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-32 text-slate-400 space-y-2">
             <div className="w-10 h-10 rounded-full bg-slate-100 flex items-center justify-center">
                <Folder size={20} className="text-slate-300" />
             </div>
             <span className="text-xs text-slate-500">{t('preview.empty') || 'Workspace is empty'}</span>
          </div>
        ) : (
          <div className="font-mono">
            {treeData.map((node, idx) => (
              <TreeNode 
                key={`${node.path}-${idx}`} 
                node={node} 
                level={0} 
                onContextMenu={handleContextMenu}
              />
            ))}
          </div>
        )}
      </div>

      {/* Footer / Status bar */}
      {workspaceDir && (
        <div className="flex-shrink-0 p-2 border-t border-slate-200 text-[10px] text-slate-400 bg-white truncate" title={workspaceDir}>
          {workspaceDir}
        </div>
      )}

      {/* Custom Context Menu */}
      {contextMenu.visible && contextMenu.node && (
        <div 
          className="fixed z-50 min-w-[180px] bg-white/95 backdrop-blur-md border border-slate-200/80 rounded-xl shadow-xl py-1.5 text-slate-700 animate-in fade-in zoom-in-95 duration-100 font-sans"
          style={{ 
            top: `${Math.min(contextMenu.y, window.innerHeight - 200)}px`, 
            left: `${Math.min(contextMenu.x, window.innerWidth - 200)}px` 
          }}
          onClick={(e) => e.stopPropagation()}
          onContextMenu={(e) => {
            e.preventDefault();
            e.stopPropagation();
          }}
        >
          <div className="px-3 py-1 text-[10px] font-semibold text-slate-400 border-b border-slate-100 truncate max-w-[220px]">
            {contextMenu.node.name}
          </div>

          {contextMenu.node.type === 'file' && (
            <button
              onClick={() => {
                const node = contextMenu.node;
                if (!node) return;
                setContextMenu({ visible: false, x: 0, y: 0, node: null });
                if (node.path.endsWith('.jsonl')) {
                  window.dispatchEvent(new CustomEvent('open-jsonl', { detail: { path: node.path } }));
                  return;
                }
                const win = window as any;
                if (win.pywebview?.api?.open_workspace_file) {
                  win.pywebview.api.open_workspace_file(node.path).catch(console.error);
                } else {
                  showToast(t('chat.onlyInDesktop'), 'error');
                }
              }}
              className="w-full text-left px-3 py-1.5 text-xs hover:bg-indigo-50 hover:text-indigo-600 transition-colors flex items-center gap-2"
            >
              <File size={13} className="text-slate-400" />
              {t('workspace.openFile')}
            </button>
          )}

          <button
            onClick={() => {
              const node = contextMenu.node;
              if (!node) return;
              setContextMenu({ visible: false, x: 0, y: 0, node: null });
              const win = window as any;
              if (win.pywebview?.api?.open_in_file_manager) {
                win.pywebview.api.open_in_file_manager(node.path)
                  .then((res: any) => {
                    if (res?.status === 'error') {
                      showToast(`${t('workspace.runCommandFailed')}${res.error}`, 'error');
                    }
                  })
                  .catch((err: any) => {
                    showToast(`${t('workspace.runCommandFailed')}${err}`, 'error');
                  });
              } else {
                showToast(t('chat.onlyInDesktop'), 'error');
              }
            }}
            className="w-full text-left px-3 py-1.5 text-xs hover:bg-indigo-50 hover:text-indigo-600 transition-colors flex items-center gap-2"
          >
            <Folder size={13} className="text-slate-400" />
            {t('workspace.openInFileManager')}
          </button>

          <button
            onClick={() => {
              const node = contextMenu.node;
              if (!node) return;
              setContextMenu({ visible: false, x: 0, y: 0, node: null });
              const win = window as any;
              if (win.pywebview?.api?.open_in_terminal) {
                win.pywebview.api.open_in_terminal(node.path)
                  .then((res: any) => {
                    if (res?.status === 'error') {
                      showToast(`${t('workspace.runCommandFailed')}${res.error}`, 'error');
                    }
                  })
                  .catch((err: any) => {
                    showToast(`${t('workspace.runCommandFailed')}${err}`, 'error');
                  });
              } else {
                showToast(t('chat.onlyInDesktop'), 'error');
              }
            }}
            className="w-full text-left px-3 py-1.5 text-xs hover:bg-indigo-50 hover:text-indigo-600 transition-colors flex items-center gap-2"
          >
            <Terminal size={13} className="text-slate-400" />
            {t('workspace.openInTerminal')}
          </button>

          <button
            onClick={() => {
              const node = contextMenu.node;
              if (!node) return;
              setContextMenu({ visible: false, x: 0, y: 0, node: null });
              setCommandModal({ visible: true, node });
              setCommandText('');
            }}
            className="w-full text-left px-3 py-1.5 text-xs hover:bg-indigo-50 hover:text-indigo-600 transition-colors flex items-center gap-2 border-t border-slate-100"
          >
            <Terminal size={13} className="text-indigo-500" />
            <span className="font-medium text-indigo-600">{t('workspace.runCommand')}</span>
          </button>
        </div>
      )}

      {/* Run Terminal Command Modal */}
      {commandModal.visible && commandModal.node && (
        <div 
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-200"
          onClick={() => setCommandModal({ visible: false, node: null })}
        >
          <div 
            className="w-full max-w-md bg-white border border-slate-200 rounded-2xl shadow-2xl overflow-hidden animate-in zoom-in-95 duration-200 font-sans"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between p-4 border-b border-slate-100 bg-slate-50/50">
              <div className="flex items-center gap-2">
                <div className="p-2 bg-indigo-50 rounded-lg text-indigo-600">
                  <Terminal size={16} />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-800">{t('workspace.runCommandTitle')}</h3>
                  <p className="text-[10px] text-slate-400 truncate max-w-[280px]" title={commandModal.node.path}>
                    {commandModal.node.name}
                  </p>
                </div>
              </div>
              <button 
                onClick={() => setCommandModal({ visible: false, node: null })}
                className="p-1 rounded-lg text-slate-400 hover:bg-slate-100 hover:text-slate-600 transition-colors"
              >
                <X size={16} />
              </button>
            </div>

            <form 
              onSubmit={(e) => {
                e.preventDefault();
                if (!commandText.trim() || !commandModal.node) return;
                
                const targetPath = commandModal.node.path;
                const cmd = commandText.trim();
                setExecuting(true);
                
                const win = window as any;
                if (win.pywebview?.api?.open_in_terminal) {
                  win.pywebview.api.open_in_terminal(targetPath, cmd)
                    .then((res: any) => {
                      setExecuting(false);
                      if (res?.status === 'success') {
                        showToast(t('workspace.runCommandSuccess'), 'success');
                        setCommandModal({ visible: false, node: null });
                      } else {
                        showToast(`${t('workspace.runCommandFailed')}${res.error || 'Unknown error'}`, 'error');
                      }
                    })
                    .catch((err: any) => {
                      setExecuting(false);
                      showToast(`${t('workspace.runCommandFailed')}${err}`, 'error');
                    });
                } else {
                  setExecuting(false);
                  showToast(t('chat.onlyInDesktop'), 'error');
                }
              }}
              className="p-4 space-y-4"
            >
              <div className="space-y-1.5">
                <label className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                  {t('tab.logs') || 'Command'}
                </label>
                <input
                  type="text"
                  required
                  value={commandText}
                  onChange={(e) => setCommandText(e.target.value)}
                  placeholder={t('workspace.runCommandPlaceholder')}
                  className="w-full text-xs font-mono px-3 py-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all text-slate-800"
                  autoFocus
                />
              </div>

              <div className="space-y-1.5">
                <span className="text-[10px] font-semibold text-slate-400">
                  {t('workspace.runCommandQuickSelect')}
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {['npm run dev', 'npm install', 'git status', 'git diff', 'pwd', 'dir', 'ls -la'].map((quickCmd) => (
                    <button
                      key={quickCmd}
                      type="button"
                      onClick={() => setCommandText(quickCmd)}
                      className="text-[10px] px-2.5 py-1 bg-slate-100 text-slate-600 rounded-lg hover:bg-indigo-50 hover:text-indigo-600 hover:border-indigo-100 border border-transparent transition-all font-mono"
                    >
                      {quickCmd}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setCommandModal({ visible: false, node: null })}
                  className="px-3.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-xl transition-colors"
                >
                  {t('workspace.runCommandCancel')}
                </button>
                <button
                  type="submit"
                  disabled={executing || !commandText.trim()}
                  className="px-4 py-1.5 text-xs font-medium text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 rounded-xl transition-all shadow-md shadow-indigo-500/10 hover:shadow-indigo-500/20 flex items-center gap-1.5"
                >
                  {executing && (
                    <RefreshCw size={12} className="animate-spin" />
                  )}
                  {t('workspace.runCommandBtn')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Dynamic Toast Alert */}
      {toast.visible && (
        <div className={`fixed bottom-12 right-4 z-50 flex items-center gap-2 px-3 py-2 rounded-xl shadow-lg border text-xs font-medium animate-in fade-in slide-in-from-bottom-4 duration-200 ${
          toast.type === 'success' 
            ? 'bg-emerald-50 border-emerald-100 text-emerald-800' 
            : toast.type === 'error' 
            ? 'bg-rose-50 border-rose-100 text-rose-800' 
            : 'bg-indigo-50 border-indigo-100 text-indigo-800'
        }`}>
          <span>{toast.message}</span>
        </div>
      )}
    </div>
  );
};
