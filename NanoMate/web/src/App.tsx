import React, { useState, useEffect } from 'react';
import { NanobotChat, NanobotDashboard, KnowledgeBase } from './pages/Nanobot';
import { Sidebar } from './components/Sidebar';
import { JsonlViewerModal } from './components/JsonlViewerModal';

const App: React.FC = () => {
  const [activePage, setActivePage] = useState<'chat' | 'dashboard' | 'knowledgeBase'>('chat');

  const [jsonlPath, setJsonlPath] = useState<string | null>(null);

  useEffect(() => {
    const handleOpenJsonl = (e: Event) => {
      const customEvent = e as CustomEvent;
      setJsonlPath(customEvent.detail.path);
    };
    window.addEventListener('open-jsonl', handleOpenJsonl);
    return () => window.removeEventListener('open-jsonl', handleOpenJsonl);
  }, []);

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
