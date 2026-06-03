import React, { useState, useEffect } from 'react';
import { NanobotChat, NanobotDashboard, KnowledgeBase } from './pages/Nanobot';
import { Sidebar } from './components/Sidebar';
import { JsonlViewerModal } from './components/JsonlViewerModal';
import { licenseApi, LicenseStatus } from './services/nanobotService';
import { LicenseActivationScreen } from './components/LicenseActivationScreen';

const App: React.FC = () => {
  const [activePage, setActivePage] = useState<'chat' | 'dashboard' | 'knowledgeBase'>('chat');
  const [jsonlPath, setJsonlPath] = useState<string | null>(null);
  
  const [licenseStatus, setLicenseStatus] = useState<LicenseStatus | null>(null);
  const [loadingLicense, setLoadingLicense] = useState(true);

  const checkLicense = () => {
    setLoadingLicense(true);
    licenseApi.getStatus()
      .then((status) => {
        setLicenseStatus(status);
        setLoadingLicense(false);
      })
      .catch((err) => {
        console.error('Failed to check license status:', err);
        setLoadingLicense(false);
      });
  };

  useEffect(() => {
    checkLicense();
    
    const handleOpenJsonl = (e: Event) => {
      const customEvent = e as CustomEvent;
      setJsonlPath(customEvent.detail.path);
    };
    window.addEventListener('open-jsonl', handleOpenJsonl);
    return () => window.removeEventListener('open-jsonl', handleOpenJsonl);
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

  if (!licenseStatus || !licenseStatus.activated) {
    return (
      <LicenseActivationScreen
        machineCode={licenseStatus?.machine_code || 'UNKNOWN-DEVICE'}
        onActivated={checkLicense}
      />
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
        <div className={`flex-1 flex flex-col min-h-0 ${activePage === 'knowledgeBase' ? 'flex' : 'hidden'}`}>
          <KnowledgeBase />
        </div>
      </main>
      

      {/* Session/JSONL Viewer Modal */}
      {jsonlPath && <JsonlViewerModal path={jsonlPath} onClose={() => setJsonlPath(null)} />}
    </div>
  );
};

export default App;

