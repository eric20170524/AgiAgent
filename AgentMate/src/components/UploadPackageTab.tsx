import React, { useState, useRef, useEffect } from 'react';
import { useLanguage } from '../contexts/LanguageContext';
import { api } from '../services/api';
import { UploadCloud, CheckCircle2, AlertCircle, Loader2, Trash2, Check, FileCode, Package } from 'lucide-react';
import { NanoMatePackage } from '../types';

// Helper to get an icon based on module type
const getModuleIcon = (type: string) => {
  switch (type) {
    case 'script': return <FileCode size={14} className="mr-1 inline-block" />;
    case 'bencao_graph': return <Package size={14} className="mr-1 inline-block" />;
    case 'nanomate':
    default:
      return <Package size={14} className="mr-1 inline-block" />;
  }
};

const getModuleLabel = (type: string) => {
  switch (type) {
    case 'bencao_graph': return 'Bencao Graph';
    case 'script': return 'Startup Script';
    case 'nanomate':
    default:
      return 'NanoMate Client';
  }
};

export const UploadPackageTab: React.FC = () => {
  const { t } = useLanguage();
  const [platform, setPlatform] = useState('windows');
  const [version, setVersion] = useState('');
  const [moduleType, setModuleType] = useState('nanomate');
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [status, setStatus] = useState<{ type: 'success' | 'error', message: string } | null>(null);
  const [packages, setPackages] = useState<NanoMatePackage[]>([]);
  const [loadingPackages, setLoadingPackages] = useState(true);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const fetchPackages = async () => {
    try {
      setLoadingPackages(true);
      const data = await api.getNanoMatePackages(undefined, true);
      setPackages(data.filter((pkg) => !['agentmate', 'agent_os'].includes(pkg.moduleType)));
    } catch (err: any) {
      console.error('Failed to load packages', err);
    } finally {
      setLoadingPackages(false);
    }
  };

  useEffect(() => {
    fetchPackages();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setStatus({ type: 'error', message: 'Please select a file.' });
      return;
    }
    if (moduleType !== 'script' && !version) {
      setStatus({ type: 'error', message: 'Please enter version.' });
      return;
    }
    
    setLoading(true);
    setStatus(null);
    setProgress(0);

    // Using XMLHttpRequest to get real upload progress
    const token = localStorage.getItem('agentmate_token');
    const formData = new FormData();
    formData.append('platform', platform);
    
    if (moduleType === 'script') {
        formData.append('version', 'script');
        formData.append('module_type', 'script');
    } else {
        formData.append('version', version);
        formData.append('module_type', moduleType);
    }
    formData.append('file', file);

    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api-agentMate/v1/nanomates/packages', true);
    if (token) {
        xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        const percentComplete = Math.round((event.loaded / event.total) * 100);
        setProgress(percentComplete);
      }
    };

    xhr.onload = () => {
      setLoading(false);
      if (xhr.status >= 200 && xhr.status < 300) {
        setStatus({ type: 'success', message: t('uploadSuccess') || 'Upload successful' });
        setVersion('');
        setFile(null);
        if (fileInputRef.current) {
          fileInputRef.current.value = '';
        }
        setTimeout(() => setProgress(0), 1000);
        fetchPackages();
      } else {
        let errorMsg = 'Upload failed';
        try {
          const errorData = JSON.parse(xhr.responseText);
          errorMsg = errorData.detail || errorMsg;
        } catch (e) {
          errorMsg = xhr.statusText || errorMsg;
        }
        setStatus({ type: 'error', message: errorMsg });
        setProgress(0);
      }
    };

    xhr.onerror = () => {
      setLoading(false);
      setStatus({ type: 'error', message: 'Network error occurred during upload' });
      setProgress(0);
    };

    xhr.send(formData);
  };

  const handleEnable = async (pkg: NanoMatePackage) => {
    if (pkg.isEnabled) return;
    
    try {
      await api.enableNanoMatePackage(pkg.id);
      setStatus({ type: 'success', message: t('enableSuccess') || 'Enabled successfully' });
      fetchPackages();
    } catch (err: any) {
      setStatus({ type: 'error', message: err.message || 'Failed to enable package' });
    }
  };

  const handleDelete = async (pkg: NanoMatePackage) => {
    if (!window.confirm(t('confirmDelete') || 'Are you sure you want to delete this?')) return;
    
    try {
      await api.deleteNanoMatePackage(pkg.id);
      setStatus({ type: 'success', message: t('deleteSuccess') || 'Deleted successfully' });
      fetchPackages();
    } catch (err: any) {
      setStatus({ type: 'error', message: err.message || 'Failed to delete package' });
    }
  };

  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleString();
  };

  return (
    <div className="space-y-8">
      {/* Upload Section */}
      <div className="space-y-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <UploadCloud size={20} className="text-indigo-600" />
            {t('uploadPackage') || 'Upload Package'}
          </h3>
        </div>

        {status && (
          <div className={`mb-6 p-4 rounded-xl flex items-center gap-3 text-sm font-medium ${
            status.type === 'success' ? 'bg-green-50 text-green-700 border border-green-100' : 'bg-red-50 text-red-700 border border-red-100'
          }`}>
            {status.type === 'success' ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
            {status.message}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4 max-w-md bg-slate-50 p-6 rounded-2xl border border-slate-100">
          
          <div className="space-y-1">
            <label className="text-xs font-bold text-slate-500 uppercase ml-1">{t('moduleType') || 'Module Type'}</label>
            <select
              value={moduleType}
              onChange={(e) => setModuleType(e.target.value)}
              className="w-full bg-white border border-slate-200 rounded-xl py-2.5 px-4 text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
            >
              <option value="nanomate">NanoMate Client</option>
              <option value="bencao_graph">Bencao Graph</option>
              <option value="script">Startup Script (.py, .sh, .bat)</option>
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-bold text-slate-500 uppercase ml-1">{t('platform') || 'Platform'}</label>
            <select
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
              className="w-full bg-white border border-slate-200 rounded-xl py-2.5 px-4 text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
            >
              <option value="windows">{t('windowsVersion') || 'Windows'}</option>
              <option value="mac">{t('macVersion') || 'macOS'}</option>
            </select>
          </div>
          
          {moduleType !== 'script' && (
            <div className="space-y-1">
              <label className="text-xs font-bold text-slate-500 uppercase ml-1">{t('clientVersion') || 'Version'}</label>
              <input
                type="text"
                value={version}
                onChange={(e) => setVersion(e.target.value)}
                placeholder="e.g. v1.0.0"
                className="w-full bg-white border border-slate-200 rounded-xl py-2.5 px-4 text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
                required={moduleType !== 'script'}
              />
            </div>
          )}
          
          <div className="space-y-1">
            <label className="text-xs font-bold text-slate-500 uppercase ml-1">{t('fileToUpload') || 'File to Upload'}</label>
            <input
              type="file"
              ref={fileInputRef}
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="w-full bg-white border border-slate-200 rounded-xl py-2 px-4 text-sm text-slate-900 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100 transition-all"
              required
            />
          </div>

          {loading && (
            <div className="w-full bg-slate-200 rounded-full h-2.5 mt-2 overflow-hidden">
              <div 
                className="bg-indigo-600 h-2.5 rounded-full transition-all duration-300 ease-out" 
                style={{ width: `${progress}%` }}
              ></div>
              <div className="text-right text-xs text-slate-500 mt-1">{progress}%</div>
            </div>
          )}

          <button
            type="submit"
            disabled={loading || !file || (moduleType !== 'script' && !version)}
            className="w-full mt-4 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-bold py-2.5 px-6 rounded-xl shadow-lg shadow-indigo-100 transition-all flex items-center justify-center gap-2"
          >
            {loading ? (
              <>
                <Loader2 className="animate-spin" size={18} />
                {t('uploading') || 'Uploading...'}
              </>
            ) : (
              <>
                <UploadCloud size={18} />
                {t('uploadPackage') || 'Upload'}
              </>
            )}
          </button>
        </form>
      </div>

      {/* Version Management Section */}
      <div className="pt-6 border-t border-slate-200">
        <h3 className="text-lg font-bold text-slate-900 mb-4 flex items-center gap-2">
          {t('versionManagement') || 'Version Management'}
        </h3>
        
        {loadingPackages ? (
          <div className="flex justify-center p-8">
            <Loader2 className="animate-spin text-indigo-600" size={24} />
          </div>
        ) : packages.length === 0 ? (
          <div className="text-center p-8 bg-slate-50 rounded-2xl border border-slate-100 text-slate-500">
            No packages uploaded yet.
          </div>
        ) : (
          <div className="overflow-x-auto bg-white border border-slate-200 rounded-xl shadow-sm">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-sm">
                  <th className="p-4 font-semibold">{t('moduleType') || 'Module'}</th>
                  <th className="p-4 font-semibold">{t('platform') || 'Platform'}</th>
                  <th className="p-4 font-semibold">{t('version') || 'Version'}</th>
                  <th className="p-4 font-semibold">{t('status') || 'Status'}</th>
                  <th className="p-4 font-semibold">{t('uploadTime') || 'Upload Time'}</th>
                  <th className="p-4 font-semibold text-right">{t('action') || 'Action'}</th>
                </tr>
              </thead>
              <tbody className="text-sm divide-y divide-slate-100">
                {packages.map((pkg) => (
                  <tr key={pkg.id} className="hover:bg-slate-50 transition-colors">
                    <td className="p-4 font-medium text-slate-900">
                      <span className="inline-flex items-center px-2 py-1 rounded-md bg-slate-100 text-slate-700 text-xs font-semibold uppercase tracking-wider">
                        {getModuleIcon(pkg.moduleType || 'nanomate')}
                        {getModuleLabel(pkg.moduleType || 'nanomate')}
                      </span>
                    </td>
                    <td className="p-4 font-medium text-slate-900 capitalize">
                      {pkg.platform}
                    </td>
                    <td className="p-4 text-slate-700">
                      {pkg.version === 'script' ? '-' : pkg.version}
                    </td>
                    <td className="p-4">
                      {pkg.isEnabled ? (
                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-green-100 text-green-700">
                          <Check size={14} />
                          {t('enabled') || 'Enabled'}
                        </span>
                      ) : (
                        <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium bg-slate-100 text-slate-600">
                          Disabled
                        </span>
                      )}
                    </td>
                    <td className="p-4 text-slate-500">
                      {formatDate(pkg.createdAt)}
                    </td>
                    <td className="p-4 text-right space-x-2 whitespace-nowrap">
                      {!pkg.isEnabled && (
                        <button
                          onClick={() => handleEnable(pkg)}
                          className="text-indigo-600 hover:text-indigo-700 font-medium px-3 py-1.5 rounded-lg hover:bg-indigo-50 transition-colors"
                        >
                          {t('enable') || 'Enable'}
                        </button>
                      )}
                      <button
                        onClick={() => handleDelete(pkg)}
                        disabled={pkg.isEnabled}
                        className={`font-medium px-3 py-1.5 rounded-lg transition-colors flex items-center gap-1 inline-flex ${
                          pkg.isEnabled 
                            ? 'text-slate-400 cursor-not-allowed' 
                            : 'text-red-600 hover:text-red-700 hover:bg-red-50'
                        }`}
                        title={pkg.isEnabled ? "Cannot delete enabled package" : ""}
                      >
                        <Trash2 size={14} />
                        {t('delete') || 'Delete'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
