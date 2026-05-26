import React, { useEffect, useState } from 'react';
import { HashRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Dashboard from './pages/Dashboard';
import AgentEditor from './pages/Editor/AgentEditor';
import HumansPage from './pages/Humans/HumansPage';
import NanoMates from './pages/NanoMates';
import Inbox from './pages/Inbox';
import { Users, Box, Calendar, Mail, Globe, Video, PenTool, Code, ShoppingCart, Cpu, Menu, Hexagon } from 'lucide-react';
import Tools from './pages/Tools';
import VisitorCard from './pages/VisitorCard';
import Login from './pages/Auth/Login';
import Register from './pages/Auth/Register';
import Settings from './pages/Settings';
import AgentOSConsole from './components/AgentOSConsole';
import { LanguageProvider, useLanguage } from './contexts/LanguageContext';

// Private Route Wrapper
const PrivateRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const token = localStorage.getItem('agentmate_token');
  const location = useLocation();

  if (!token) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
};

// Placeholder components for routes not fully implemented in this demo
const PlaceholderPage = ({ title, icon: Icon }: { title: string, icon: any }) => {
  const { t } = useLanguage();
  return (
    <div className="flex flex-col items-center justify-center h-full text-slate-400">
      <div className="w-16 h-16 bg-slate-100 rounded-2xl flex items-center justify-center mb-4">
          <Icon size={32} />
      </div>
      <h2 className="text-xl font-bold text-slate-600">{title}</h2>
      <p className="mt-2">{t('comingSoon')}</p>
    </div>
  );
};

const MainLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const { t } = useLanguage();

  return (
    <div className="flex h-screen bg-slate-50 font-sans text-slate-900 overflow-hidden">
      <Sidebar isOpen={isSidebarOpen} onClose={() => setIsSidebarOpen(false)} />
      
      <div className="flex-1 flex flex-col h-full overflow-hidden relative">
        {/* Mobile Header */}
        <header className="md:hidden flex items-center justify-between px-4 py-3 bg-white border-b border-slate-200 shrink-0 z-30">
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 bg-gradient-to-br from-indigo-500 to-purple-600 rounded flex items-center justify-center text-white">
              <Hexagon size={16} fill="currentColor" />
            </div>
            <span className="text-lg font-bold text-slate-800 tracking-tight">{t('appName')}</span>
          </div>
          <button 
            onClick={() => setIsSidebarOpen(true)}
            className="p-2 text-slate-500 hover:bg-slate-100 rounded-lg transition-colors"
          >
            <Menu size={24} />
          </button>
        </header>

        <main className="flex-1 overflow-y-auto h-full relative p-4 md:p-0">
          {children}
        </main>
      </div>
      
      <AgentOSConsole />
    </div>
  );
};

const AppContent: React.FC = () => {
  const { t } = useLanguage();
  return (
    <HashRouter>
      <Routes>
        {/* Auth Routes */}
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />

        {/* Routes with Sidebar (Protected) */}
        <Route path="/" element={<PrivateRoute><MainLayout><Dashboard /></MainLayout></PrivateRoute>} />

        {/* Updated Avatars Route */}
        <Route path="/avatars" element={<PrivateRoute><MainLayout><HumansPage /></MainLayout></PrivateRoute>} />

        {/* Tools Route (Temporarily hidden)
        <Route path="/tools" element={<PrivateRoute><MainLayout><Tools /></MainLayout></PrivateRoute>} />
        */}

        {/* NanoMates Route */}
        <Route path="/nanomates" element={<PrivateRoute><MainLayout><NanoMates /></MainLayout></PrivateRoute>} />

        {/* Inbox Route */}
        <Route path="/inbox" element={<PrivateRoute><MainLayout><Inbox /></MainLayout></PrivateRoute>} />

        <Route path="/settings" element={<PrivateRoute><MainLayout><Settings /></MainLayout></PrivateRoute>} />

        {/* App Routes */}
        <Route path="/apps/calendar" element={<PrivateRoute><MainLayout><PlaceholderPage title="Calendar" icon={Calendar} /></MainLayout></PrivateRoute>} />
        <Route path="/apps/email" element={<PrivateRoute><MainLayout><PlaceholderPage title="Email" icon={Mail} /></MainLayout></PrivateRoute>} />
        <Route path="/apps/browser" element={<PrivateRoute><MainLayout><PlaceholderPage title="Browser" icon={Globe} /></MainLayout></PrivateRoute>} />
        <Route path="/apps/video-generator" element={<PrivateRoute><MainLayout><PlaceholderPage title="Video Generator" icon={Video} /></MainLayout></PrivateRoute>} />
        <Route path="/apps/logo-generator" element={<PrivateRoute><MainLayout><PlaceholderPage title="Logo Generator" icon={PenTool} /></MainLayout></PrivateRoute>} />
        <Route path="/apps/app-generator" element={<PrivateRoute><MainLayout><PlaceholderPage title="App Generator" icon={Code} /></MainLayout></PrivateRoute>} />
        <Route path="/apps/ecommerce-generator" element={<PrivateRoute><MainLayout><PlaceholderPage title="Ecommerce Generator" icon={ShoppingCart} /></MainLayout></PrivateRoute>} />

        {/* Editor Route (Full Screen, Protected) */}
        <Route path="/create" element={<PrivateRoute><AgentEditor /></PrivateRoute>} />

        {/* Visitor Card Route (Full Screen, No Sidebar, PUBLIC) */}
        <Route path="/card/:agentId" element={<VisitorCard />} />
      </Routes>
    </HashRouter>
  );
}


const App: React.FC = () => {
  return (
    <LanguageProvider>
      <AppContent />
    </LanguageProvider>
  );
};

export default App;
