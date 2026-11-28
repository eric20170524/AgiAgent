import React, { useState, useEffect } from 'react';
import { NanobotChat, NanobotDashboard } from './pages/Nanobot';
import { TribunalConsole } from './pages/Tribunal';
import { Sidebar } from './components/Sidebar';
import { JsonlViewerModal } from './components/JsonlViewerModal';
import { licenseApi } from './services/nanobotService';

const App: React.FC = () => {
  const [activePage, setActivePage] = useState<'chat' | 'dashboard' | 'tribunal'>('chat');
  const [externalTribunalCaseId, setExternalTribunalCaseId] = useState<string | null>(null);
  const [jsonlPath, setJsonlPath] = useState<string | null>(null);
  
  const [loadingLicense, setLoadingLicense] = useState(true);
  const [connectionError, setConnectionError] = useState<boolean>(false);

  const checkLicense = () => {
    setLoadingLicense(true);
    setConnectionError(false);
    licenseApi.getStatus()
      .then(() => {
        setConnectionError(false);
        setLoadingLicense(false);
      })
      .catch((err) => {
        console.error('Failed to check license status:', err);
        setConnectionError(true);
        setLoadingLicense(false);
      });
  };

  useEffect(() => {
    checkLicense();
    
    const handleOpenJsonl = (e: Event) => {
      const customEvent = e as CustomEvent;
      setJsonlPath(customEvent.detail.path);
    };
    const handleOpenTribunalCase = (e: Event) => {
      const customEvent = e as CustomEvent<{ caseId?: string }>;
      if (customEvent.detail?.caseId) {
        setExternalTribunalCaseId(customEvent.detail.caseId);
      }
      setActivePage('tribunal');
    };
    window.addEventListener('open-jsonl', handleOpenJsonl);
    window.addEventListener('open-tribunal-case', handleOpenTribunalCase);
    return () => {
      window.removeEventListener('open-jsonl', handleOpenJsonl);
      window.removeEventListener('open-tribunal-case', handleOpenTribunalCase);
    };
  }, []);

  if (loadingLicense) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen w-screen bg-slate-950 text-slate-100">
        <svg className="animate-spin h-10 w-10 text-indigo-500 mb-4" fill="none" viewBox="0 0 24 24">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
        </svg>
        <span className="text-sm text-slate-400 font-medium tracking-wide">Loading NanoMate...</span>
      </div>
    );
  }

  if (connectionError) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen w-screen bg-slate-950 text-slate-100 p-6 text-center select-none">
        <div className="w-full max-w-md backdrop-blur-md bg-slate-900/40 border border-slate-800/80 shadow-2xl rounded-2xl p-8 space-y-6">
          <div className="flex justify-center">
            <div className="flex items-center justify-center w-16 h-16 rounded-full bg-rose-500/10 border border-rose-500/20 text-rose-400">
              <svg className="h-8 w-8 animate-pulse" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            </div>
          </div>
          <div className="space-y-2">
            <h2 className="text-xl font-bold text-slate-100">无法连接到 NanoMate 后端</h2>
            <p className="text-sm text-slate-400 leading-relaxed">
              前端服务（Vite）无法连接至开发后端端口 (localhost:18000)。请确保后端服务已经启动。
            </p>
          </div>
          <button 
            onClick={checkLicense}
            className="w-full py-3 px-4 rounded-xl font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-lg transition-all active:scale-[0.98] cursor-pointer"
          >
            重试连接
          </button>
        </div>
      </div>
    );
  }



  return (
    <div className="flex flex-row h-screen w-screen bg-slate-50 overflow-hidden">
      {/* Left Sidebar */}
      <Sidebar 
         activePage={activePage} 
         setActivePage={setActivePage} 
      />
      
      {/* Main Content Area */}
      <main className="flex-1 relative overflow-hidden flex flex-col min-w-0">
        <div className={`flex-1 flex flex-col min-h-0 ${activePage === 'chat' ? 'flex' : 'hidden'}`}>
          <NanobotChat />
        </div>
        <div className={`flex-1 flex flex-col min-h-0 ${activePage === 'dashboard' ? 'flex' : 'hidden'}`}>
          <NanobotDashboard />
        </div>
        <div className={`flex-1 flex flex-col min-h-0 h-full w-full ${activePage === 'tribunal' ? 'flex' : 'hidden'}`}>
          <TribunalConsole
            externalCaseId={externalTribunalCaseId}
            onExternalCaseHandled={() => setExternalTribunalCaseId(null)}
          />
        </div>
      </main>
      

      {/* Session/JSONL Viewer Modal */}
      {jsonlPath && <JsonlViewerModal path={jsonlPath} onClose={() => setJsonlPath(null)} />}
    </div>
  );
};

export default App;
