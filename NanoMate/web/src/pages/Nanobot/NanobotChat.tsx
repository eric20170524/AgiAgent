import React, { useState, useEffect } from 'react';
import { WorkspaceExplorer } from './components/WorkspaceExplorer';
import { EngineeringTaskPanel } from './components/EngineeringTaskPanel';
import { NativeTerminal } from './NativeTerminal';

const NanobotChat: React.FC = () => {
  // Right Panel state
  const [panelWidth, setPanelWidth] = useState(400);
  const [isResizing, setIsResizing] = useState(false);
  const [activeRightTab, setActiveRightTab] = useState<'workspace' | 'engineering'>('engineering');

  const handleMouseDown = () => setIsResizing(true);

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      if (!isResizing) return;
      const newWidth = window.innerWidth - e.clientX;
      const maxWidth = Math.max(800, window.innerWidth * 0.6);
      setPanelWidth(Math.min(maxWidth, Math.max(300, newWidth)));
    };

    const handleMouseUp = () => setIsResizing(false);

    if (isResizing) {
      document.body.style.userSelect = 'none';
      document.addEventListener('mousemove', handleMouseMove);
      document.addEventListener('mouseup', handleMouseUp);
    }

    return () => {
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isResizing]);

  // Tab switching events from other parts of the app
  useEffect(() => {
    const handleSwitch = () => {
      setActiveRightTab('engineering');
    };
    window.addEventListener('open-engineering-panel', handleSwitch);
    return () => window.removeEventListener('open-engineering-panel', handleSwitch);
  }, []);

  return (
    <div className="flex-1 flex flex-row min-h-0 bg-white relative overflow-hidden h-full">
      {/* ===== Center: Main Terminal/Chat Area ===== */}
      <div className="flex-1 flex flex-col min-w-0 h-full p-4 pl-6">
        <NativeTerminal className="shadow-[0_8px_30px_rgb(0,0,0,0.12)] border border-slate-200/50" />
      </div>

      {/* ===== Right: Preview Panel ===== */}
      <div 
        className="hidden lg:flex border-l border-slate-200 bg-slate-50 relative shadow-[-10px_0_20px_-5px_rgba(0,0,0,0.03)] h-full"
        style={{ width: `${panelWidth}px` }}
      >
        {/* Resize Handle */}
        <div
          className="absolute left-0 top-0 bottom-0 w-1.5 cursor-col-resize hover:bg-indigo-400 active:bg-indigo-600 transition-colors z-10 -translate-x-1/2"
          onMouseDown={handleMouseDown}
        />
        
        <div className="flex flex-col h-full w-full bg-white">
          {/* Tab switches */}
          <div className="flex border-b border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-500">
            <button 
              onClick={() => setActiveRightTab('engineering')}
              className={`flex-1 py-3 text-center border-b-2 transition-all ${
                activeRightTab === 'engineering' 
                  ? 'border-indigo-600 text-indigo-600 bg-white font-bold shadow-sm' 
                  : 'border-transparent hover:text-slate-700 hover:bg-slate-100'
              }`}
            >
              Engineering Tasks
            </button>
            <button 
              onClick={() => setActiveRightTab('workspace')}
              className={`flex-1 py-3 text-center border-b-2 transition-all ${
                activeRightTab === 'workspace' 
                  ? 'border-indigo-600 text-indigo-600 bg-white font-bold shadow-sm' 
                  : 'border-transparent hover:text-slate-700 hover:bg-slate-100'
              }`}
            >
              Workspace Explorer
            </button>
          </div>

          <div className="flex-1 min-h-0 relative h-full">
            <div className={`h-full ${activeRightTab === 'engineering' ? 'block' : 'hidden'}`}>
              <EngineeringTaskPanel />
            </div>
            <div className={`h-full ${activeRightTab === 'workspace' ? 'block' : 'hidden'}`}>
              <WorkspaceExplorer />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default NanobotChat;
