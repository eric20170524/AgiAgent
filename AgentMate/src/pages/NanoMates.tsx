import React, { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import { Plus, Edit2, Trash2, Save, X, Cpu, HardDrive, Activity, Tag, ShieldCheck, Loader2, CheckCircle, XCircle, AlertCircle, RefreshCw, Terminal, Download, LayoutGrid, Package } from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';
import { useLanguage } from '../contexts/LanguageContext';
import { NanoMateDevice } from '../types';

export default function NanoMates() {
  const { t } = useLanguage();
  const [devices, setDevices] = useState<NanoMateDevice[]>([]);
  const [isEditing, setIsEditing] = useState<string | null>(null);
  const [newDevice, setNewDevice] = useState<any | null>(null);
  const [editForm, setEditForm] = useState<any>({});
  
  // Diagnostics state
  const [diagnosingId, setDiagnosingId] = useState<string | null>(null);
  const [diagnosticResult, setDiagnosticResult] = useState<Record<string, any>>({});
  const [showReportId, setShowReportId] = useState<string | null>(null);
  
  const [pairingModal, setPairingModal] = useState<{ open: boolean; deviceId: string | null; logs: string[]; status: string }>({
    open: false,
    deviceId: null,
    logs: [],
    status: 'pending'
  });

  const [pollInterval, setPollInterval] = useState<number | null>(null);
  const pendingStartTimeRef = useRef<number | null>(null);

  const [winPackage, setWinPackage] = useState<any>(null);
  const [macPackage, setMacPackage] = useState<any>(null);
  const [agentOsWinPackage, setAgentOsWinPackage] = useState<any>(null);
  const [agentOsMacPackage, setAgentOsMacPackage] = useState<any>(null);
  const [bencaoGraphWinPackage, setBencaoGraphWinPackage] = useState<any>(null);
  const [bencaoGraphMacPackage, setBencaoGraphMacPackage] = useState<any>(null);

  useEffect(() => {
    let interval: NodeJS.Timeout;
    if (pairingModal.open && pairingModal.deviceId && (pairingModal.status === 'pending' || pairingModal.status === 'waiting')) {
      interval = setInterval(async () => {
        try {
          const res = await api.getPairingStatus(pairingModal.deviceId!);
          setPairingModal(prev => ({
            ...prev,
            logs: res.logs || [],
            status: res.status || 'pending'
          }));
          if (res.status === 'success' || res.status === 'failed' || res.status === 'timeout') {
             clearInterval(interval);
             loadDevices();
          }
        } catch (e) {
          console.error(e);
        }
      }, 1500);
    }
    return () => clearInterval(interval);
  }, [pairingModal.open, pairingModal.deviceId, pairingModal.status]);

  useEffect(() => {
    loadDevices();
    loadPackages();
  }, []);

  const loadPackages = async () => {
    try {
      const packages = await api.getNanoMatePackages();
      const win = packages.find(p => p.moduleType === 'nanomate' && p.platform === 'windows');
      const mac = packages.find(p => p.moduleType === 'nanomate' && p.platform === 'mac');
      setWinPackage(win || null);
      setMacPackage(mac || null);

      const aoWin = packages.find(p => p.moduleType === 'agent_os' && p.platform === 'windows');
      const aoMac = packages.find(p => p.moduleType === 'agent_os' && p.platform === 'mac');
      setAgentOsWinPackage(aoWin || null);
      setAgentOsMacPackage(aoMac || null);

      const bgWin = packages.find(p => p.moduleType === 'bencao_graph' && p.platform === 'windows');
      const bgMac = packages.find(p => p.moduleType === 'bencao_graph' && p.platform === 'mac');
      setBencaoGraphWinPackage(bgWin || null);
      setBencaoGraphMacPackage(bgMac || null);
    } catch (e) {
      console.error('Failed to load packages', e);
    }
  };

  useEffect(() => {
    const hasPending = devices.some(d => d.pairingStatus === 'pending');
    if (hasPending) {
      if (!pendingStartTimeRef.current) {
        pendingStartTimeRef.current = Date.now();
      }
      const elapsed = Date.now() - pendingStartTimeRef.current;
      
      if (elapsed < 60000) {
        setPollInterval(5000); // 0-1 min: poll every 5s
      } else if (elapsed < 180000) {
        setPollInterval(15000); // 1-3 min: poll every 15s
      } else {
        setPollInterval(60000); // > 3 min: poll every 60s
      }
    } else {
      pendingStartTimeRef.current = null;
      setPollInterval(null);
    }
  }, [devices]);

  useEffect(() => {
    if (pollInterval === null) return;
    const intervalId = setInterval(() => {
      loadDevices();
    }, pollInterval);
    return () => clearInterval(intervalId);
  }, [pollInterval]);

  const loadDevices = async () => {
    try {
      const data = await api.getNanoMates();
      setDevices(data);
    } catch (error) {
      console.error('Failed to load NanoMates', error);
    }
  };

  const handleDelete = async (id: string) => {
    if (confirm(t('deleteConfirm'))) {
      await api.deleteNanoMate(id);
      loadDevices();
    }
  };

  const handleEdit = (device: NanoMateDevice) => {
    setIsEditing(device.id);
    setEditForm({
      ...device,
      pairingPin: '',
      tags: device.tags?.join(', ') || ''
    });
  };

  const handleSave = async () => {
    if (isEditing && editForm) {
      const tags = editForm.tags.split(',').map((s: string) => s.trim()).filter(Boolean);
      const newId = editForm.id.trim();

      if (newId !== isEditing) {
         if (confirm("修改 Device ID 将会导致重新创建设备记录并清空当前分身关联，是否继续？")) {
             await api.deleteNanoMate(isEditing);
             await api.createNanoMate({
                 id: newId,
                 deviceName: editForm.deviceName,
                 pairingPin: editForm.pairingPin,
                 tags
             });
             setPairingModal({ open: true, deviceId: newId, logs: [], status: 'pending' });
         } else {
             return;
         }
      } else {
         await api.updateNanoMate(isEditing, {
           deviceName: editForm.deviceName,
           tags
         });
         if (editForm.pairingPin && editForm.pairingPin.trim() !== '') {
             await api.repairNanoMate(isEditing, editForm.pairingPin);
             setPairingModal({ open: true, deviceId: isEditing, logs: [], status: 'pending' });
         }
      }
      setIsEditing(null);
      loadDevices();
    }
  };
  const handleCreate = async () => {
    if (newDevice && newDevice.deviceName && newDevice.id && newDevice.pairingPin) {
      const deviceId = newDevice.id.trim();
      const tags = newDevice.tags ? newDevice.tags.split(',').map((s: string) => s.trim()).filter(Boolean) : [];
      await api.createNanoMate({
        id: deviceId,
        deviceName: newDevice.deviceName,
        pairingPin: newDevice.pairingPin,
        tags
      });
      setPairingModal({ open: true, deviceId: deviceId, logs: [], status: 'pending' });
      setNewDevice(null);
      loadDevices();
    }
  };

  const handleDiagnose = async (id: string) => {
    setDiagnosingId(id);
    setShowReportId(id);
    try {
      const result = await api.probeNanoMate(id);
      setDiagnosticResult(prev => ({ ...prev, [id]: result }));
    } catch (error) {
      console.error('Failed to diagnose NanoMate', error);
      setDiagnosticResult(prev => ({ ...prev, [id]: { error: String(error) } }));
    } finally {
      setDiagnosingId(null);
      loadDevices(); // Refresh status
    }
  };

  const DiagnosticReport = ({ device, result, loading }: { device: NanoMateDevice, result: any, loading: boolean }) => {
    if (loading) {
      return (
        <div className="mt-4 p-4 bg-indigo-50 rounded-lg border border-indigo-100 flex items-center justify-center gap-3 animate-pulse">
          <Loader2 className="animate-spin text-indigo-600" size={20} />
          <span className="text-sm font-medium text-indigo-700">{t('diagnosing')}</span>
        </div>
      );
    }

    if (!result) return null;

    const isOnline = result.isOnline;
    const sysInfo = result.systemInfo || {};

    return (
      <motion.div 
        initial={{ opacity: 0, height: 0 }}
        animate={{ opacity: 1, height: 'auto' }}
        className="mt-4 p-4 bg-gray-50 rounded-lg border border-gray-200 space-y-3"
      >
        <div className="flex justify-between items-center">
          <h4 className="text-sm font-bold text-gray-700 flex items-center gap-2">
            <ShieldCheck size={16} className="text-indigo-600" />
            {t('diagnosticReport')}
          </h4>
          <button onClick={() => setShowReportId(null)} className="text-gray-400 hover:text-gray-600">
            <X size={14} />
          </button>
        </div>

        <div className="space-y-2">
          {/* Registry Check */}
          <div className="flex items-center justify-between text-xs">
            <span className="text-gray-500">{t('checkRegistry')}</span>
            <span className="flex items-center gap-1 text-green-600 font-medium">
              <CheckCircle size={12} /> {t('pass')}
            </span>
          </div>

          {/* MQTT Connectivity */}
          <div className="flex items-center justify-between text-xs">
            <span className="text-gray-500">{t('checkMQTT')}</span>
            {isOnline ? (
              <span className="flex items-center gap-1 text-green-600 font-medium">
                <CheckCircle size={12} /> {t('pass')} ({result.latencyMs}ms)
              </span>
            ) : (
              <span className="flex items-center gap-1 text-red-600 font-medium">
                <XCircle size={12} /> {t('fail')}
              </span>
            )}
          </div>

          {/* DID Mismatch Check */}
          {isOnline && result.reportedDeviceId && result.reportedDeviceId !== device.id && (
            <div className="p-2 bg-amber-50 border border-amber-100 rounded text-[10px] text-amber-700 space-y-1">
              <div className="flex items-center gap-1 font-bold">
                <AlertCircle size={10} />
                {t('didMismatchTitle') || 'Device ID Mismatch'}
              </div>
              <p>{t('didMismatchDesc') || 'The device reported a different ID than registered. This can happen after an update or if the config was changed.'}</p>
              <div className="font-mono bg-white/50 p-1 rounded">
                <span className="opacity-50">Current:</span> {result.reportedDeviceId}
              </div>
            </div>
          )}

          {/* System Status */}
          {isOnline && (
            <div className="pt-2 border-t border-gray-100 grid grid-cols-2 gap-y-2 gap-x-4">
              <div className="space-y-1">
                <p className="text-[10px] text-gray-400 uppercase">{t('osVersion')}</p>
                <p className="text-xs font-medium text-gray-700 truncate">{sysInfo.os} {sysInfo.osRelease}</p>
              </div>
              <div className="space-y-1">
                <p className="text-[10px] text-gray-400 uppercase">{t('cpuCores')}</p>
                <p className="text-xs font-medium text-gray-700">{sysInfo.cpuCount}</p>
              </div>
              <div className="space-y-1">
                <p className="text-[10px] text-gray-400 uppercase">{t('diskUsage')}</p>
                <p className="text-xs font-medium text-gray-700">{sysInfo.diskTotalGb - sysInfo.diskFreeGb} / {sysInfo.diskTotalGb} GB</p>
              </div>
              {sysInfo.loadAvg && (
                <div className="space-y-1">
                  <p className="text-[10px] text-gray-400 uppercase">{t('loadAvg')}</p>
                  <p className="text-xs font-medium text-gray-700">{sysInfo.loadAvg[0]?.toFixed(2)}</p>
                </div>
              )}
            </div>
          )}

          {!isOnline && (
            <div className="flex items-center gap-2 p-2 bg-red-50 text-red-700 rounded text-xs">
              <AlertCircle size={14} />
              {t('deviceOffline')}
            </div>
          )}
        </div>
        
        {isOnline && (
          <button 
            className="w-full mt-2 py-1.5 bg-white border border-indigo-200 text-indigo-600 text-xs font-medium rounded hover:bg-indigo-50 transition-colors flex items-center justify-center gap-2"
            onClick={async () => {
              try {
                await api.dispatchNanoMateTask(device.id, { intent: 'ping', payload: 'test' });
                alert(t('testTaskSent'));
              } catch (e) {
                alert('Failed to send test task: ' + e);
              }
            }}
          >
            <Terminal size={12} />
            {t('sendTestTask')}
          </button>
        )}
      </motion.div>
    );
  };

  return (
    <div className="p-8 max-w-7xl mx-auto">
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-3xl font-bold text-gray-900 flex items-center gap-3">
            <Cpu className="text-indigo-600" size={32} />
            {t('nanomatesTitle')}
          </h1>
          <p className="text-gray-500 mt-2">{t('nanomatesDesc')}</p>
        </div>
        <button
          onClick={() => setNewDevice({ id: '', pairingPin: '', deviceName: '', tags: '' })}
          className="flex items-center gap-2 bg-indigo-600 text-white px-4 py-2 rounded-lg hover:bg-indigo-700 transition-colors shadow-md shadow-indigo-200"
        >
          <Plus size={20} />
          {t('addDevice')}
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        {/* NanoMate Card */}
        <div className="bg-gradient-to-br from-indigo-50/60 to-purple-50/60 p-6 rounded-2xl border border-indigo-100 shadow-sm hover:shadow-md transition-all flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3 mb-3">
              <div className="p-2.5 bg-indigo-100 rounded-xl text-indigo-600 shadow-sm">
                <Cpu size={22} />
              </div>
              <div>
                <h3 className="font-bold text-slate-800 text-base">NanoMate Client</h3>
                <span className="text-[10px] bg-indigo-100/50 text-indigo-700 px-1.5 py-0.5 rounded border border-indigo-200/50 font-medium">端侧设备客户端</span>
              </div>
            </div>
            <p className="text-xs text-slate-500 mb-6 leading-relaxed">
              用于连接、监控和管理您的物理端侧硬件，并在本地设备上执行智能体指令。
            </p>
          </div>
          <div className="space-y-3">
            {/* Installers */}
            <div className="grid grid-cols-2 gap-2">
              {winPackage ? (
                <a
                  href={`${import.meta.env.BASE_URL.replace(/\/$/, '')}${winPackage.fileUrl}`}
                  download
                  className="flex flex-col items-center justify-center p-2.5 bg-white hover:bg-indigo-50 border border-slate-200 hover:border-indigo-300 rounded-xl transition-all shadow-sm"
                >
                  <span className="font-bold text-xs text-slate-700">Windows</span>
                  <span className="text-[9px] text-slate-400 mt-0.5">{winPackage.version}</span>
                </a>
              ) : (
                <div className="flex items-center justify-center p-2.5 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-[10px] text-slate-400">
                  Win 安装包未上传
                </div>
              )}
              {macPackage ? (
                <a
                  href={`${import.meta.env.BASE_URL.replace(/\/$/, '')}${macPackage.fileUrl}`}
                  download
                  className="flex flex-col items-center justify-center p-2.5 bg-white hover:bg-indigo-50 border border-slate-200 hover:border-indigo-300 rounded-xl transition-all shadow-sm"
                >
                  <span className="font-bold text-xs text-slate-700">macOS</span>
                  <span className="text-[9px] text-slate-400 mt-0.5">{macPackage.version}</span>
                </a>
              ) : (
                <div className="flex items-center justify-center p-2.5 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-[10px] text-slate-400">
                  macOS 安装包未上传
                </div>
              )}
            </div>
            {/* Startup Scripts */}
            <div className="grid grid-cols-2 gap-2 pt-2 border-t border-indigo-100/50">
              <a
                href={`${import.meta.env.BASE_URL.replace(/\/$/, '')}/api-agentMate/v1/static/downloads/start_win.bat`}
                download
                className="flex flex-col items-center justify-center p-2 bg-slate-50 hover:bg-indigo-50/30 border border-slate-100 hover:border-indigo-200 rounded-xl transition-all"
              >
                <span className="font-bold text-[10px] text-indigo-600">Win 启动脚本</span>
                <span className="text-[9px] text-slate-400 font-medium">.bat (源码启动)</span>
              </a>
              <a
                href={`${import.meta.env.BASE_URL.replace(/\/$/, '')}/api-agentMate/v1/static/downloads/start_mac.sh`}
                download
                className="flex flex-col items-center justify-center p-2 bg-slate-50 hover:bg-indigo-50/30 border border-slate-100 hover:border-indigo-200 rounded-xl transition-all"
              >
                <span className="font-bold text-[10px] text-indigo-600">Mac 启动脚本</span>
                <span className="text-[9px] text-slate-400 font-medium">.sh (源码启动)</span>
              </a>
            </div>
          </div>
        </div>

        {/* Agent OS Card */}
        <div className="bg-gradient-to-br from-indigo-50/60 to-purple-50/60 p-6 rounded-2xl border border-indigo-100 shadow-sm hover:shadow-md transition-all flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3 mb-3">
              <div className="p-2.5 bg-indigo-100 rounded-xl text-indigo-600 shadow-sm">
                <LayoutGrid size={22} />
              </div>
              <div>
                <h3 className="font-bold text-slate-800 text-base">Agent OS</h3>
                <span className="text-[10px] bg-indigo-100/50 text-indigo-700 px-1.5 py-0.5 rounded border border-indigo-200/50 font-medium">智能体操作系统</span>
              </div>
            </div>
            <p className="text-xs text-slate-500 mb-6 leading-relaxed">
              智能分身的核心运行环境，提供底层的系统级工具调用、进程托管和端侧控制中心。
            </p>
          </div>
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
              {agentOsWinPackage ? (
                <a
                  href={`${import.meta.env.BASE_URL.replace(/\/$/, '')}${agentOsWinPackage.fileUrl}`}
                  download
                  className="flex flex-col items-center justify-center p-2.5 bg-white hover:bg-indigo-50 border border-slate-200 hover:border-indigo-300 rounded-xl transition-all shadow-sm"
                >
                  <span className="font-bold text-xs text-slate-700">Windows</span>
                  <span className="text-[9px] text-slate-400 mt-0.5">{agentOsWinPackage.version}</span>
                </a>
              ) : (
                <div className="flex items-center justify-center p-2.5 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-[10px] text-slate-400">
                  Win 安装包未上传
                </div>
              )}
              {agentOsMacPackage ? (
                <a
                  href={`${import.meta.env.BASE_URL.replace(/\/$/, '')}${agentOsMacPackage.fileUrl}`}
                  download
                  className="flex flex-col items-center justify-center p-2.5 bg-white hover:bg-indigo-50 border border-slate-200 hover:border-indigo-300 rounded-xl transition-all shadow-sm"
                >
                  <span className="font-bold text-xs text-slate-700">macOS</span>
                  <span className="text-[9px] text-slate-400 mt-0.5">{agentOsMacPackage.version}</span>
                </a>
              ) : (
                <div className="flex items-center justify-center p-2.5 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-[10px] text-slate-400">
                  macOS 安装包未上传
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Bencao Graph Card */}
        <div className="bg-gradient-to-br from-indigo-50/60 to-purple-50/60 p-6 rounded-2xl border border-indigo-100 shadow-sm hover:shadow-md transition-all flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3 mb-3">
              <div className="p-2.5 bg-indigo-100 rounded-xl text-indigo-600 shadow-sm">
                <Package size={22} />
              </div>
              <div>
                <h3 className="font-bold text-slate-800 text-base">Bencao Graph</h3>
                <span className="text-[10px] bg-indigo-100/50 text-indigo-700 px-1.5 py-0.5 rounded border border-indigo-200/50 font-medium">知识图谱索引包</span>
              </div>
            </div>
            <p className="text-xs text-slate-500 mb-6 leading-relaxed">
              支持对大规模本地知识图谱的毫秒级索引与关系对齐，是构建企业级检索的核心。
            </p>
          </div>
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
              {bencaoGraphWinPackage ? (
                <a
                  href={`${import.meta.env.BASE_URL.replace(/\/$/, '')}${bencaoGraphWinPackage.fileUrl}`}
                  download
                  className="flex flex-col items-center justify-center p-2.5 bg-white hover:bg-indigo-50 border border-slate-200 hover:border-indigo-300 rounded-xl transition-all shadow-sm"
                >
                  <span className="font-bold text-xs text-slate-700">Windows</span>
                  <span className="text-[9px] text-slate-400 mt-0.5">{bencaoGraphWinPackage.version}</span>
                </a>
              ) : (
                <div className="flex items-center justify-center p-2.5 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-[10px] text-slate-400">
                  Win 安装包未上传
                </div>
              )}
              {bencaoGraphMacPackage ? (
                <a
                  href={`${import.meta.env.BASE_URL.replace(/\/$/, '')}${bencaoGraphMacPackage.fileUrl}`}
                  download
                  className="flex flex-col items-center justify-center p-2.5 bg-white hover:bg-indigo-50 border border-slate-200 hover:border-indigo-300 rounded-xl transition-all shadow-sm"
                >
                  <span className="font-bold text-xs text-slate-700">macOS</span>
                  <span className="text-[9px] text-slate-400 mt-0.5">{bencaoGraphMacPackage.version}</span>
                </a>
              ) : (
                <div className="flex items-center justify-center p-2.5 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-[10px] text-slate-400">
                  macOS 安装包未上传
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {newDevice && (
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white p-6 rounded-xl shadow-md mb-8 border border-indigo-100"
        >
          <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
            <HardDrive size={20} className="text-indigo-500" />
            {t('newDevice')}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <input
              placeholder={t('deviceIdInputPlaceholder')}
              className="border p-2 rounded-md focus:ring-2 focus:ring-indigo-500 outline-none"
              value={newDevice.id || ''}
              onChange={(e) => setNewDevice({ ...newDevice, id: e.target.value })}
            />
            <input
              placeholder={t('pairingPinPlaceholder')}
              className="border p-2 rounded-md focus:ring-2 focus:ring-indigo-500 outline-none"
              value={newDevice.pairingPin || ''}
              onChange={(e) => setNewDevice({ ...newDevice, pairingPin: e.target.value })}
              maxLength={6}
            />
            <input
              placeholder={t('deviceNamePlaceholder')}
              className="border p-2 rounded-md focus:ring-2 focus:ring-indigo-500 outline-none"
              value={newDevice.deviceName || ''}
              onChange={(e) => setNewDevice({ ...newDevice, deviceName: e.target.value })}
            />
            <input
              placeholder={t('tagsPlaceholder')}
              className="border p-2 rounded-md focus:ring-2 focus:ring-indigo-500 outline-none md:col-span-2"
              value={newDevice.tags || ''}
              onChange={(e) => setNewDevice({ ...newDevice, tags: e.target.value })}
            />
          </div>
          <div className="flex justify-end gap-2 mt-4">
            <button
              onClick={() => setNewDevice(null)}
              className="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded-md transition-colors"
            >
              {t('cancel')}
            </button>
            <button
              onClick={handleCreate}
              className="px-4 py-2 bg-indigo-600 text-white rounded-md hover:bg-indigo-700 transition-colors shadow-sm disabled:opacity-50"
              disabled={!newDevice.deviceName || !newDevice.id || !newDevice.pairingPin}
            >
              {t('create')}
            </button>
          </div>
        </motion.div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {devices.map((device) => (
          <motion.div
            key={device.id}
            layout
            className="bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:shadow-md transition-shadow relative overflow-hidden"
          >
            {isEditing === device.id ? (
              <div className="space-y-3 relative z-10">
                <input
                  className="w-full border p-2 rounded-md font-mono text-xs text-gray-600 focus:ring-2 focus:ring-indigo-500 outline-none"
                  value={editForm.id || ''}
                  onChange={(e) => setEditForm({ ...editForm, id: e.target.value })}
                  placeholder={t('deviceIdInputPlaceholder')}
                  title="修改 ID 会重新创建设备"
                />
                <input
                  className="w-full border p-2 rounded-md focus:ring-2 focus:ring-indigo-500 outline-none"
                  value={editForm.pairingPin || ''}
                  onChange={(e) => setEditForm({ ...editForm, pairingPin: e.target.value })}
                  placeholder="留空则不修改 PIN，输入新 PIN 重新配对"
                />
                <input
                  className="w-full border p-2 rounded-md font-bold focus:ring-2 focus:ring-indigo-500 outline-none"
                  value={editForm.deviceName}
                  onChange={(e) => setEditForm({ ...editForm, deviceName: e.target.value })}
                  placeholder={t('deviceNamePlaceholder')}
                />
                <input
                  className="w-full border p-2 rounded-md text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
                  value={editForm.tags}
                  onChange={(e) => setEditForm({ ...editForm, tags: e.target.value })}
                  placeholder={t('tagsPlaceholder')}
                />
                <div className="flex justify-end gap-2 mt-2">
                  <button onClick={() => setIsEditing(null)} className="p-2 text-gray-500 hover:bg-gray-100 rounded-full transition-colors">
                    <X size={18} />
                  </button>
                  <button onClick={handleSave} className="p-2 text-green-600 hover:bg-green-50 rounded-full transition-colors">
                    <Save size={18} />
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="flex justify-between items-start mb-4 relative z-10">
                  <div className="flex items-center gap-3">
                    <div className={`p-2 rounded-lg ${device.status === 'online' ? 'bg-green-100 text-green-600' : device.status === 'busy' ? 'bg-yellow-100 text-yellow-600' : 'bg-gray-100 text-gray-500'}`}>
                      <HardDrive size={24} />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-lg font-bold text-gray-900">{device.deviceName}</h3>
                        {device.ownerName && (
                          <span 
                            className="text-[10px] bg-gray-100 text-gray-600 px-1.5 py-0.5 rounded border border-gray-200 cursor-help"
                            title={`Owner: ${device.ownerName}`}
                          >
                            {device.ownerName.includes('@') ? device.ownerName.split('@')[0] : device.ownerName}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1 text-xs mt-1">
                        <Activity size={12} className={device.status === 'online' ? 'text-green-500' : device.status === 'busy' ? 'text-yellow-500' : 'text-gray-400'} />
                        <span className={`capitalize ${device.status === 'online' ? 'text-green-500' : device.status === 'busy' ? 'text-yellow-500' : 'text-gray-500'}`}>
                          {device.status === 'online' ? t('statusOnline') : device.status === 'busy' ? t('statusBusy') : t('statusOffline')}
                        </span>
                        {device.pairingStatus && (
                           <span className={`ml-2 px-1.5 py-0.5 rounded text-[10px] font-medium ${device.pairingStatus === 'paired' ? 'bg-indigo-50 text-indigo-600' : 'bg-orange-50 text-orange-600 animate-pulse'}`}>
                             {device.pairingStatus === 'paired' ? t('statusPaired') : t('statusPending')}
                           </span>
                        )}
                        {device.pairingStatus === 'pending' && (
                          <button
                            onClick={() => {
                                const pin = prompt("请输入设备的 配对码 (PIN):");
                                if (pin) {
                                    api.repairNanoMate(device.id, pin).then(() => {
                                        setPairingModal({ open: true, deviceId: device.id, logs: [], status: 'pending' });
                                    }).catch(e => alert(e));
                                }
                            }}
                            className="ml-2 px-1.5 py-0.5 bg-indigo-100 text-indigo-700 text-[10px] font-medium rounded hover:bg-indigo-200 transition-colors flex items-center gap-1"
                          >
                            <RefreshCw size={10} />
                            重新配对
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="flex gap-1">
                    <button
                      onClick={() => handleDiagnose(device.id)}
                      disabled={diagnosingId === device.id}
                      className={`p-1.5 rounded-md transition-colors ${diagnosingId === device.id ? 'text-indigo-400 bg-indigo-50' : 'text-gray-400 hover:text-indigo-600 hover:bg-indigo-50'}`}
                      title={t('diagnose')}
                    >
                      <RefreshCw size={16} className={diagnosingId === device.id ? 'animate-spin' : ''} />
                    </button>
                    <button
                      onClick={() => handleEdit(device)}
                      className="p-1.5 text-gray-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-md transition-colors"
                    >
                      <Edit2 size={16} />
                    </button>
                    <button
                      onClick={() => handleDelete(device.id)}
                      className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-md transition-colors"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>
                
                <div className="space-y-3 relative z-10">
                  <AnimatePresence>
                    {showReportId === device.id && (
                      <DiagnosticReport 
                        device={device} 
                        result={diagnosticResult[device.id]} 
                        loading={diagnosingId === device.id} 
                      />
                    )}
                  </AnimatePresence>

                  <div>
                    <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">{t('deviceId')}</p>
                    <code className="text-xs bg-gray-50 px-2 py-1 rounded text-gray-600 font-mono block truncate border border-gray-100">
                      {device.id}
                    </code>
                  </div>

                  <div>
                    <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">{t('tagsLabel')}</p>
                    <div className="flex flex-wrap gap-2">
                      {device.tags && device.tags.length > 0 ? (
                        device.tags.map((tag: string, idx: number) => (
                          <span key={idx} className="px-2 py-1 bg-green-50 text-green-700 rounded-md text-xs font-medium border border-green-100 flex items-center gap-1">
                            <Tag size={10} />
                            {tag}
                          </span>
                        ))
                      ) : (
                        <span className="text-sm text-gray-400 italic">{t('noTags')}</span>
                      )}
                    </div>
                  </div>
                </div>
                
                {/* Decorative background element */}
                <div className="absolute -bottom-6 -right-6 text-gray-50 opacity-50 pointer-events-none">
                  <Cpu size={120} />
                </div>
              </>
            )}
          </motion.div>
        ))}
        
        {devices.length === 0 && !newDevice && (
          <div className="col-span-full flex flex-col items-center justify-center py-16 text-gray-400 border-2 border-dashed border-gray-200 rounded-xl">
            <Cpu size={48} className="mb-4 text-gray-300" />
            <p className="text-lg font-medium text-gray-500">{t('noNanoMates')}</p>
            <p className="text-sm mt-1">{t('addDevicePrompt')}</p>
          </div>
        )}
      </div>
      {/* Pairing Diagnostic Modal */}
      <AnimatePresence>
        {pairingModal.open && (
          <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-white rounded-xl shadow-2xl max-w-lg w-full overflow-hidden"
            >
              <div className="p-4 border-b border-gray-100 flex justify-between items-center bg-gray-50">
                <h3 className="font-bold text-gray-800 flex items-center gap-2">
                  <RefreshCw className={pairingModal.status === 'pending' ? 'animate-spin text-indigo-600' : 'text-gray-500'} size={18} />
                  设备配对诊断 ({pairingModal.deviceId})
                </h3>
                <button onClick={() => setPairingModal(prev => ({...prev, open: false}))} className="text-gray-400 hover:text-gray-600 p-1">
                  <X size={18} />
                </button>
              </div>
              <div className="p-4 bg-gray-900 text-green-400 font-mono text-xs leading-relaxed h-64 overflow-y-auto shadow-inner">
                {pairingModal.logs.length === 0 ? (
                  <span className="text-gray-500">等待配对日志...</span>
                ) : (
                  pairingModal.logs.map((log, i) => (
                    <div key={i} className={`mb-1 ${log.includes('❌') ? 'text-red-400' : log.includes('✅') || log.includes('🎉') ? 'text-green-400' : 'text-gray-300'}`}>
                      {log}
                    </div>
                  ))
                )}
              </div>
              <div className="p-4 border-t border-gray-100 bg-gray-50 flex justify-between items-center">
                <div className="text-sm font-medium">
                  {pairingModal.status === 'pending' && <span className="text-indigo-600 animate-pulse">正在配对中，请确保设备已开机并在局域网内...</span>}
                  {pairingModal.status === 'success' && <span className="text-green-600 font-bold">✅ 配对成功！</span>}
                  {pairingModal.status === 'failed' && <span className="text-red-600 font-bold">❌ 配对失败，请检查密码。</span>}
                  {pairingModal.status === 'timeout' && <span className="text-orange-600 font-bold">⚠️ 请求超时或无响应。</span>}
                </div>
                <button
                   onClick={() => {
                     setPairingModal(prev => ({...prev, open: false}));
                     loadDevices();
                   }}
                   className="px-4 py-2 bg-indigo-600 text-white rounded-md text-sm font-medium hover:bg-indigo-700 transition-colors shadow-sm"
                >
                   关闭
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
