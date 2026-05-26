import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import KnowledgeBaseChat from './components/KnowledgeBaseChat';
import KnowledgeBaseManager from './components/KnowledgeBaseManager';

const KnowledgeBase: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'chat' | 'manager'>('chat');
  const [isServiceRunning, setIsServiceRunning] = useState<boolean>(false);
  const [isServiceLoading, setIsServiceLoading] = useState<boolean>(true);
  const [dynamicPort, setDynamicPort] = useState<number>(18010);
  const isStartingServiceRef = useRef(false);
  const startFailSafeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const getBacaoApiUrl = () => `http://127.0.0.1:${dynamicPort}/api/v1`;

  const clearStartFailSafeTimer = () => {
    if (startFailSafeTimerRef.current) {
      clearTimeout(startFailSafeTimerRef.current);
      startFailSafeTimerRef.current = null;
    }
  };

  const checkServiceStatus = async (forceStopLoading = false, port = dynamicPort) => {
    const win = window as any;
    const hasPywebview = !!(win.pywebview && win.pywebview.api);

    if (hasPywebview && win.pywebview.api.get_bencao_status) {
      try {
        const res = await win.pywebview.api.get_bencao_status();
        if (res && res.status === 'success') {
          if (res.running && res.port) {
            // Subprocess is running. Let's verify if the HTTP server is responsive.
            try {
              await axios.get(`http://127.0.0.1:${res.port}/health`, { timeout: 2000 });
              setDynamicPort(res.port);
              isStartingServiceRef.current = false;
              clearStartFailSafeTimer();
              setIsServiceRunning(true);
              setIsServiceLoading(false);
            } catch (e) {
              // Subprocess is alive, but HTTP server didn't respond. This might be a transient state or lockup.
              if (!isStartingServiceRef.current) {
                setIsServiceRunning(false);
                if (forceStopLoading) {
                  setIsServiceLoading(false);
                }
              }
            }
          } else {
            // Subprocess is not running. Do NOT perform any HTTP /health check to avoid console error noise.
            setIsServiceRunning(false);
            if (forceStopLoading && !isStartingServiceRef.current) {
              setIsServiceLoading(false);
            }
          }
        }
      } catch (err) {
        console.error('Failed to query bencao status from pywebview', err);
        if (forceStopLoading) setIsServiceLoading(false);
      }
    } else {
      // Web-only dev fallback (no pywebview context)
      try {
        await axios.get(`http://127.0.0.1:${port}/health`, { timeout: 2000 });
        isStartingServiceRef.current = false;
        clearStartFailSafeTimer();
        setIsServiceRunning(true);
        setIsServiceLoading(false);
      } catch (e) {
        setIsServiceRunning(false);
        if (forceStopLoading && !isStartingServiceRef.current) {
          setIsServiceLoading(false);
        }
      }
    }
  };

  const pollServiceUntilRunning = (port: number, retriesLeft: number, delayMs: number) => {
    setTimeout(async () => {
      try {
        await axios.get(`http://127.0.0.1:${port}/health`, { timeout: 1500 });
        isStartingServiceRef.current = false;
        clearStartFailSafeTimer();
        setIsServiceRunning(true);
        setIsServiceLoading(false);
      } catch (e) {
        if (retriesLeft > 0 && isStartingServiceRef.current) {
          pollServiceUntilRunning(port, retriesLeft - 1, delayMs);
        } else if (retriesLeft <= 0) {
          isStartingServiceRef.current = false;
          clearStartFailSafeTimer();
          setIsServiceLoading(false);
          setIsServiceRunning(false);
        }
      }
    }, delayMs);
  };

  useEffect(() => {
    checkServiceStatus(!isStartingServiceRef.current, dynamicPort); // Unlock only when not in an active startup flow
    const interval = setInterval(() => checkServiceStatus(false, dynamicPort), 15000);
    return () => clearInterval(interval);
  }, [dynamicPort]);

  useEffect(() => {
    return () => clearStartFailSafeTimer();
  }, []);

  const handleStartService = async () => {
    // Prevent double-clicking before React disables the button
    if (isServiceLoading || isServiceRunning) return;
    
    isStartingServiceRef.current = true;
    setIsServiceLoading(true);
    clearStartFailSafeTimer();
    startFailSafeTimerRef.current = setTimeout(() => {
      isStartingServiceRef.current = false;
      setIsServiceLoading(false);
      startFailSafeTimerRef.current = null;
    }, 15000);

    try {
      const win = window as any;
      if (win.pywebview && win.pywebview.api && win.pywebview.api.start_bencao_graph) {
        const res = await win.pywebview.api.start_bencao_graph();
        if (res.status === 'success' && res.port) {
          setDynamicPort(res.port);
          // Poll the returned port directly using fast-polling for snappy transition
          pollServiceUntilRunning(res.port, 6, 2000);
        } else {
          isStartingServiceRef.current = false;
          clearStartFailSafeTimer();
          setIsServiceLoading(false);
        }
      } else {
        setDynamicPort(18010);
        pollServiceUntilRunning(18010, 6, 2000);
      }
    } catch (e) {
      console.error('Failed to start service', e);
      isStartingServiceRef.current = false;
      clearStartFailSafeTimer();
      setIsServiceLoading(false);
    }
  };

  const handleStopService = async () => {
    setIsServiceLoading(true);
    try {
      const win = window as any;
      if (win.pywebview && win.pywebview.api && win.pywebview.api.stop_bencao_graph) {
        await win.pywebview.api.stop_bencao_graph();
        setIsServiceRunning(false);
        setIsServiceLoading(false);
      }
    } catch (e) {
      console.error('Failed to stop service', e);
      setIsServiceLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-white relative">
        <div className="flex border-b border-slate-200 bg-slate-50 px-4">
            <button
                onClick={() => setActiveTab('chat')}
                className={`py-3 px-6 text-sm font-medium border-b-2 transition-colors ${
                    activeTab === 'chat' 
                    ? 'border-indigo-600 text-indigo-600' 
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                }`}
            >
                智能问答 (Graph-RAG)
            </button>
            <button
                onClick={() => setActiveTab('manager')}
                className={`py-3 px-6 text-sm font-medium border-b-2 transition-colors ${
                    activeTab === 'manager' 
                    ? 'border-indigo-600 text-indigo-600' 
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                }`}
            >
                文档管理 (Personal DB)
            </button>
        </div>

        <div className="flex-1 overflow-hidden">
            <div className={`h-full min-h-0 ${activeTab === 'chat' ? 'block' : 'hidden'}`}>
                <KnowledgeBaseChat 
                    isServiceRunning={isServiceRunning}
                    isServiceLoading={isServiceLoading}
                    dynamicPort={dynamicPort}
                    handleStartService={handleStartService}
                    handleStopService={handleStopService}
                />
            </div>
            <div className={`h-full min-h-0 ${activeTab === 'manager' ? 'block' : 'hidden'}`}>
                <KnowledgeBaseManager 
                    bencaoApiUrl={getBacaoApiUrl()}
                    isServiceRunning={isServiceRunning}
                />
            </div>
        </div>
    </div>
  );
};

export default KnowledgeBase;
