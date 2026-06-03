import React, { useState } from 'react';
import { Fingerprint, KeyRound, Copy, Check, AlertCircle, CheckCircle2, Globe } from 'lucide-react';
import { useI18n } from '../i18n';
import { licenseApi } from '../services/nanobotService';

interface LicenseActivationScreenProps {
  machineCode: string;
  onActivated: () => void;
}

export const LicenseActivationScreen: React.FC<LicenseActivationScreenProps> = ({
  machineCode,
  onActivated,
}) => {
  const { t, locale, setLocale } = useI18n();
  const [licenseCode, setLicenseCode] = useState('');
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const handleCopyMachineCode = async () => {
    try {
      await navigator.clipboard.writeText(machineCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy machine code', err);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const formatted = licenseCode.replace(/-/g, '').trim().toUpperCase();
    
    if (formatted.length < 16) {
      setError(t('license.invalidCode'));
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const response = await licenseApi.activate(formatted);
      if (response.ok) {
        setSuccess(true);
        setTimeout(() => {
          onActivated();
        }, 1500);
      } else {
        setError(response.message || 'Activation failed');
      }
    } catch (err: any) {
      console.error('Activation request error:', err);
      setError(err.message || t('license.networkError'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col items-center justify-center min-h-screen w-screen bg-gradient-to-br from-slate-900 via-slate-950 to-indigo-950 text-slate-100 p-6 select-none relative overflow-hidden">
      {/* Background Decorative Glows */}
      <div className="absolute top-[-10%] left-[-10%] w-[50%] h-[50%] rounded-full bg-indigo-500/10 blur-[120px] pointer-events-none" />
      <div className="absolute bottom-[-10%] right-[-10%] w-[50%] h-[50%] rounded-full bg-violet-600/10 blur-[120px] pointer-events-none" />

      {/* Language Switcher */}
      <div className="absolute top-6 right-6">
        <button
          onClick={() => setLocale(locale === 'zh' ? 'en' : 'zh')}
          className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium rounded-full bg-white/5 hover:bg-white/10 border border-white/10 transition-colors duration-200 cursor-pointer"
        >
          <Globe className="w-4 h-4 text-indigo-400" />
          <span>{locale === 'zh' ? 'English' : '中文'}</span>
        </button>
      </div>

      {/* Main Activation Card */}
      <div className="w-full max-w-lg backdrop-blur-md bg-slate-900/40 border border-slate-800/80 shadow-2xl rounded-2xl p-8 relative z-10 transition-all duration-300">
        
        {/* Header Icon */}
        <div className="flex justify-center mb-6">
          <div className="relative">
            <div className="absolute -inset-1 rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 opacity-75 blur-sm animate-pulse" />
            <div className="relative flex items-center justify-center w-16 h-16 rounded-full bg-slate-950 border border-indigo-500/30">
              <KeyRound className="w-8 h-8 text-indigo-400" />
            </div>
          </div>
        </div>

        {/* Title */}
        <div className="text-center mb-8">
          <h1 className="text-2xl font-bold bg-gradient-to-r from-white via-slate-100 to-slate-300 bg-clip-text text-transparent">
            {t('license.title')}
          </h1>
          <p className="text-sm text-slate-400 mt-2">
            {t('license.subtitle')}
          </p>
        </div>

        {success ? (
          /* Success State */
          <div className="flex flex-col items-center justify-center py-8 space-y-4">
            <div className="flex items-center justify-center w-16 h-16 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
              <CheckCircle2 className="w-10 h-10 animate-bounce" />
            </div>
            <p className="text-lg font-semibold text-emerald-400">{t('license.success')}</p>
          </div>
        ) : (
          /* Activation Form */
          <form onSubmit={handleSubmit} className="space-y-6">
            
            {/* Machine Code Field */}
            <div className="space-y-2">
              <label className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                <Fingerprint className="w-3.5 h-3.5 text-indigo-400" />
                {t('license.machineCode')}
              </label>
              
              <div className="flex items-center justify-between gap-3 bg-slate-950/80 border border-slate-800 rounded-xl px-4 py-3 font-mono text-sm text-indigo-300 select-text">
                <span className="truncate pr-2">{machineCode}</span>
                <button
                  type="button"
                  onClick={handleCopyMachineCode}
                  className="flex-shrink-0 p-1.5 rounded-lg hover:bg-white/5 border border-transparent hover:border-slate-800 text-slate-400 hover:text-slate-200 transition-all duration-200 cursor-pointer"
                  title="Copy Machine Code"
                >
                  {copied ? (
                    <Check className="w-4 h-4 text-emerald-400" />
                  ) : (
                    <Copy className="w-4 h-4" />
                  )}
                </button>
              </div>
            </div>

            {/* License Code Input */}
            <div className="space-y-2">
              <label htmlFor="licenseKey" className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                {t('license.title')} Key
              </label>
              <input
                id="licenseKey"
                type="text"
                autoComplete="off"
                placeholder={t('license.placeholder')}
                value={licenseCode}
                onChange={(e) => setLicenseCode(e.target.value)}
                disabled={loading}
                className="w-full bg-slate-950/40 border border-slate-800 focus:border-indigo-500/80 focus:ring-1 focus:ring-indigo-500/50 rounded-xl px-4 py-3 text-center text-lg font-mono text-white placeholder-slate-600 focus:outline-none transition-all duration-300"
              />
            </div>

            {/* Error Message */}
            {error && (
              <div className="flex items-start gap-2.5 bg-rose-500/10 border border-rose-500/20 text-rose-400 rounded-xl p-3.5 text-sm">
                <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {/* Submit Button */}
            <button
              type="submit"
              disabled={loading}
              className="w-full flex items-center justify-center py-3.5 px-4 rounded-xl font-semibold bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-600/40 text-white shadow-lg shadow-indigo-600/25 hover:shadow-indigo-500/30 transition-all duration-200 active:scale-[0.98] disabled:scale-100 disabled:pointer-events-none cursor-pointer"
            >
              {loading ? (
                <div className="flex items-center gap-2">
                  <svg className="animate-spin h-5 w-5 text-white" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                  </svg>
                  <span>{t('license.activating')}</span>
                </div>
              ) : (
                <span>{t('license.activateBtn')}</span>
              )}
            </button>

            {/* Help / Footer Text */}
            <p className="text-center text-xs text-slate-500">
              {t('license.helpText')}
            </p>
          </form>
        )}
      </div>
    </div>
  );
};
