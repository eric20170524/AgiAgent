import React, { useState, useEffect } from 'react';
import { useLanguage } from '../contexts/LanguageContext';
import { api } from '../services/api';
import { 
  User as UserIcon, Lock, Users, Shield, 
  CheckCircle2, XCircle, RefreshCw, Loader2,
  AlertCircle, ChevronRight, Key, UserCheck, UserX, Cpu, MessageSquare
} from 'lucide-react';
import { ProvidersTab } from '../components/ProvidersTab';
import { AuditTab } from '../components/AuditTab';
import { UploadPackageTab } from '../components/UploadPackageTab';

const Settings: React.FC = () => {
  const { t } = useLanguage();
  const [activeTab, setActiveTab] = useState<'account' | 'admin' | 'providers' | 'audit' | 'packages'>('account');
  const [currentUser, setCurrentUser] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  
  // Account state
  const [isEditingName, setIsEditingName] = useState(false);
  const [newName, setNewName] = useState('');
  const [nameStatus, setNameStatus] = useState<{ type: 'success' | 'error', message: string } | null>(null);
  const [nameLoading, setNameLoading] = useState(false);

  const [oldPassword, setOldPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [passwordStatus, setPasswordStatus] = useState<{ type: 'success' | 'error', message: string } | null>(null);
  const [passwordLoading, setPasswordLoading] = useState(false);

  // Admin state
  const [users, setUsers] = useState<any[]>([]);
  const [adminLoading, setAdminLoading] = useState(false);
  const [adminActionLoading, setAdminActionLoading] = useState<string | null>(null);

  useEffect(() => {
    fetchMe();
  }, []);

  const fetchMe = async () => {
    try {
      const me = await api.getMe();
      setCurrentUser(me);
      setNewName(me.fullName || '');
      if (me.role === 'admin') {
        fetchUsers();
      }
    } catch (err) {
      console.error('Failed to fetch user info', err);
    } finally {
      setLoading(false);
    }
  };

  const fetchUsers = async () => {
    setAdminLoading(true);
    try {
      const data = await api.listUsers(); // Need to add this to api.ts
      setUsers(data);
    } catch (err) {
      console.error('Failed to fetch users', err);
    } finally {
      setAdminLoading(false);
    }
  };

  const handleUpdateName = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newName === currentUser.fullName) {
      setIsEditingName(false);
      return;
    }

    setNameLoading(true);
    setNameStatus(null);
    try {
      const updatedUser = await api.updateMe({ fullName: newName });
      setCurrentUser(updatedUser);
      setNameStatus({ type: 'success', message: t('updateSuccess') });
      setIsEditingName(false);
    } catch (err: any) {
      setNameStatus({ type: 'error', message: err.message || t('updateFailed') });
    } finally {
      setNameLoading(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPasswordLoading(true);
    setPasswordStatus(null);
    try {
      await api.changePassword(oldPassword, newPassword); // Need to add to api.ts
      setPasswordStatus({ type: 'success', message: t('updateSuccess') });
      setOldPassword('');
      setNewPassword('');
    } catch (err: any) {
      setPasswordStatus({ type: 'error', message: err.message || t('updateFailed') });
    } finally {
      setPasswordLoading(false);
    }
  };

  const handleUserAction = async (userId: string, action: 'activate' | 'deactivate' | 'reset') => {
    setAdminActionLoading(`${userId}-${action}`);
    try {
      if (action === 'activate') await api.activateUser(userId);
      else if (action === 'deactivate') await api.deactivateUser(userId);
      else if (action === 'reset') {
        const newPass = prompt('Enter new password:');
        if (newPass) await api.resetUserPassword(userId, newPass);
        else return;
      }
      fetchUsers();
    } catch (err) {
      console.error(`User action ${action} failed`, err);
    } finally {
      setAdminActionLoading(null);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <Loader2 className="animate-spin text-indigo-600" size={32} />
      </div>
    );
  }

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="flex items-center gap-4 mb-8">
        <div className="w-12 h-12 bg-indigo-100 rounded-xl flex items-center justify-center text-indigo-600">
          <Shield size={24} />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{t('settings')}</h1>
          <p className="text-slate-500">{t('accountSettings')}</p>
        </div>
      </div>

      <div className="flex gap-8">
        {/* Sidebar Tabs */}
        <div className="w-64 flex flex-col gap-1">
          <button
            onClick={() => setActiveTab('account')}
            className={`flex items-center gap-3 px-4 py-3 rounded-xl text-sm font-medium transition-all ${
              activeTab === 'account' ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-100' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <UserIcon size={18} />
            {t('accountSettings')}
          </button>
          
          {currentUser?.role === 'admin' && (
            <>
            <button
              onClick={() => setActiveTab('admin')}
              className={`flex items-center gap-3 px-4 py-3 rounded-xl text-sm font-medium transition-all ${
                activeTab === 'admin' ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-100' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <Users size={18} />
              {t('userManagement')}
            </button>
            <button
              onClick={() => setActiveTab('providers')}
              className={`flex items-center gap-3 px-4 py-3 rounded-xl text-sm font-medium transition-all ${
                activeTab === 'providers' ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-100' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <Cpu size={18} />
              {t('llmProviders')}
            </button>
            <button
              onClick={() => setActiveTab('audit')}
              className={`flex items-center gap-3 px-4 py-3 rounded-xl text-sm font-medium transition-all ${
                activeTab === 'audit' ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-100' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <MessageSquare size={18} />
              {t('chatAudit')}
            </button>
            <button
              onClick={() => setActiveTab('packages')}
              className={`flex items-center gap-3 px-4 py-3 rounded-xl text-sm font-medium transition-all ${
                activeTab === 'packages' ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-100' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <Cpu size={18} />
              {t('uploadPackage')}
            </button>
            </>
          )}
        </div>

        {/* Content Area */}
        <div className="flex-1 bg-white rounded-3xl border border-slate-100 shadow-sm p-8">
          {activeTab === 'account' && (
            <div className="space-y-8">
              <section>
                <div className="flex items-center justify-between mb-6">
                  <h3 className="text-lg font-bold text-slate-900 flex items-center gap-2">
                    <UserIcon size={20} className="text-indigo-600" />
                    {t('fullName')}
                  </h3>
                  {!isEditingName && (
                    <button 
                      onClick={() => {
                        setIsEditingName(true);
                        setNameStatus(null);
                      }}
                      className="text-xs font-bold text-indigo-600 hover:text-indigo-700 bg-indigo-50 px-3 py-1.5 rounded-lg transition-colors"
                    >
                      {t('edit')}
                    </button>
                  )}
                </div>
                
                {nameStatus && (
                  <div className={`mb-6 p-4 rounded-xl flex items-center gap-3 text-sm font-medium ${
                    nameStatus.type === 'success' ? 'bg-green-50 text-green-700 border border-green-100' : 'bg-red-50 text-red-700 border border-red-100'
                  }`}>
                    {nameStatus.type === 'success' ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
                    {nameStatus.message}
                  </div>
                )}

                {isEditingName ? (
                  <form onSubmit={handleUpdateName} className="space-y-4 max-w-md">
                    <div className="space-y-1">
                      <label className="text-xs font-bold text-slate-500 uppercase ml-1">{t('fullName')}</label>
                      <input
                        type="text"
                        value={newName}
                        onChange={(e) => setNewName(e.target.value)}
                        className="w-full bg-slate-50 border border-slate-200 rounded-xl py-2.5 px-4 text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
                        placeholder="Enter unique account name"
                        required
                      />
                      <p className="text-[10px] text-slate-400 mt-1 ml-1">
                        * Account name must be unique and can only be changed once a month.
                      </p>
                    </div>
                    <div className="flex gap-3">
                      <button
                        type="submit"
                        disabled={nameLoading}
                        className="bg-indigo-600 hover:bg-indigo-700 text-white font-bold py-2 px-6 rounded-xl shadow-lg shadow-indigo-100 transition-all flex items-center gap-2 text-sm"
                      >
                        {nameLoading ? <Loader2 className="animate-spin" size={18} /> : t('save')}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setIsEditingName(false);
                          setNewName(currentUser.fullName || '');
                        }}
                        className="bg-slate-100 hover:bg-slate-200 text-slate-600 font-bold py-2 px-6 rounded-xl transition-all text-sm"
                      >
                        {t('cancel')}
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="bg-slate-50 rounded-2xl p-4 border border-slate-100 flex items-center justify-between">
                    <div>
                      <p className="text-sm font-bold text-slate-900">{currentUser?.fullName || 'N/A'}</p>
                      <p className="text-xs text-slate-500">{currentUser?.email || currentUser?.phone}</p>
                    </div>
                    <div className="px-3 py-1 bg-indigo-100 text-indigo-700 rounded-full text-[10px] font-bold uppercase tracking-wider">
                      {currentUser?.role}
                    </div>
                  </div>
                )}
              </section>

              <hr className="border-slate-100" />

              <section>
                <h3 className="text-lg font-bold text-slate-900 mb-6 flex items-center gap-2">
                  <Lock size={20} className="text-indigo-600" />
                  {t('changePassword')}
                </h3>
                
                {passwordStatus && (
                  <div className={`mb-6 p-4 rounded-xl flex items-center gap-3 text-sm font-medium ${
                    passwordStatus.type === 'success' ? 'bg-green-50 text-green-700 border border-green-100' : 'bg-red-50 text-red-700 border border-red-100'
                  }`}>
                    {passwordStatus.type === 'success' ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
                    {passwordStatus.message}
                  </div>
                )}

                <form onSubmit={handleChangePassword} className="space-y-4 max-w-md">
                  <div className="space-y-1">
                    <label className="text-xs font-bold text-slate-500 uppercase ml-1">{t('oldPassword')}</label>
                    <input
                      type="password"
                      value={oldPassword}
                      onChange={(e) => setOldPassword(e.target.value)}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl py-2.5 px-4 text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
                      required
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-bold text-slate-500 uppercase ml-1">{t('newPassword')}</label>
                    <input
                      type="password"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl py-2.5 px-4 text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
                      required
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={passwordLoading}
                    className="bg-indigo-600 hover:bg-indigo-700 text-white font-bold py-2.5 px-6 rounded-xl shadow-lg shadow-indigo-100 transition-all flex items-center gap-2"
                  >
                    {passwordLoading ? <Loader2 className="animate-spin" size={18} /> : t('save')}
                  </button>
                </form>
              </section>
            </div>
          )}
          {activeTab === 'admin' && (
            <div className="space-y-6">
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-lg font-bold text-slate-900">{t('userManagement')}</h3>
                <button 
                  onClick={fetchUsers}
                  disabled={adminLoading}
                  className="p-2 text-slate-400 hover:text-indigo-600 transition-colors"
                >
                  <RefreshCw size={20} className={adminLoading ? 'animate-spin' : ''} />
                </button>
              </div>

              {adminLoading ? (
                <div className="flex justify-center py-12">
                  <Loader2 className="animate-spin text-indigo-600" size={32} />
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead>
                      <tr className="text-left border-b border-slate-100">
                        <th className="pb-4 text-xs font-bold text-slate-400 uppercase tracking-wider">{t('tableName')}</th>
                        <th className="pb-4 text-xs font-bold text-slate-400 uppercase tracking-wider">{t('role')}</th>
                        <th className="pb-4 text-xs font-bold text-slate-400 uppercase tracking-wider">{t('status')}</th>
                        <th className="pb-4 text-xs font-bold text-slate-400 uppercase tracking-wider text-right">{t('tableAction')}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-50">
                      {users.map((user) => (
                        <tr key={user.id} className="group hover:bg-slate-50/50 transition-colors">
                          <td className="py-4">
                            <div className="font-bold text-slate-900">{user.fullName || 'No Name'}</div>
                            <div className="text-xs text-slate-500">{user.email || user.phone}</div>
                          </td>
                          <td className="py-4">
                            <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full uppercase tracking-tighter ${
                              user.role === 'admin' ? 'bg-purple-100 text-purple-700' : 'bg-slate-100 text-slate-600'
                            }`}>
                              {user.role}
                            </span>
                          </td>
                          <td className="py-4">
                            {user.isActive ? (
                              <span className="flex items-center gap-1.5 text-green-600 text-sm">
                                <CheckCircle2 size={14} />
                                {t('activate')}
                              </span>
                            ) : (
                              <span className="flex items-center gap-1.5 text-red-500 text-sm">
                                <XCircle size={14} />
                                {t('deactivate')}
                              </span>
                            )}
                          </td>
                          <td className="py-4 text-right">
                            <div className="flex items-center justify-end gap-2">
                              <button
                                onClick={() => handleUserAction(user.id, 'reset')}
                                className="p-2 text-slate-400 hover:text-amber-600 hover:bg-amber-50 rounded-lg transition-all"
                                title={t('resetPassword')}
                              >
                                <Key size={18} />
                              </button>
                              
                              {user.id !== currentUser.id && (
                                user.isActive ? (
                                  <button
                                    onClick={() => handleUserAction(user.id, 'deactivate')}
                                    disabled={adminActionLoading === `${user.id}-deactivate`}
                                    className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-all"
                                    title={t('deactivate')}
                                  >
                                    {adminActionLoading === `${user.id}-deactivate` ? <Loader2 className="animate-spin" size={18} /> : <UserX size={18} />}
                                  </button>
                                ) : (
                                  <button
                                    onClick={() => handleUserAction(user.id, 'activate')}
                                    disabled={adminActionLoading === `${user.id}-activate`}
                                    className="p-2 text-slate-400 hover:text-green-600 hover:bg-green-50 rounded-lg transition-all"
                                    title={t('activate')}
                                  >
                                    {adminActionLoading === `${user.id}-activate` ? <Loader2 className="animate-spin" size={18} /> : <UserCheck size={18} />}
                                  </button>
                                )
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
          {activeTab === 'providers' && (
            <ProvidersTab />
          )}
          {activeTab === 'audit' && (
            <AuditTab users={users} />
          )}
          {activeTab === 'packages' && (
            <UploadPackageTab />
          )}
        </div>
      </div>
    </div>
  );
};

export default Settings;
