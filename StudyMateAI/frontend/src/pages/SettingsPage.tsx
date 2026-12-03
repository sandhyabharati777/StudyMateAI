import React, { useState } from 'react';
import { User as UserIcon, KeyRound, Cpu, CheckCircle2, AlertTriangle, RefreshCw } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export function SettingsPage() {
  const { user, aiStatus, refreshUser, refreshAiStatus } = useAuth();
  const { showToast } = useToast();

  const [name, setName] = useState(user?.name || '');
  const [preferredLanguage, setPreferredLanguage] = useState<'English' | 'Hindi'>(
    user?.preferred_language === 'Hindi' ? 'Hindi' : 'English'
  );
  const [studyGoal, setStudyGoal] = useState(user?.study_goal || '');
  const [savingProfile, setSavingProfile] = useState(false);

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [savingPassword, setSavingPassword] = useState(false);
  const [checkingAi, setCheckingAi] = useState(false);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      await api.patch('/api/auth/me', {
        name,
        preferred_language: preferredLanguage,
        study_goal: studyGoal,
      });
      await refreshUser();
      showToast('Profile settings saved.', 'success');
    } catch (err: any) {
      showToast(err?.message || 'Could not update profile.', 'error');
    } finally {
      setSavingProfile(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingPassword(true);
    try {
      await api.post('/api/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      showToast('Password updated successfully.', 'success');
    } catch (err: any) {
      showToast(err?.message || 'Password update failed.', 'error');
    } finally {
      setSavingPassword(false);
    }
  };

  const handleVerifyAi = async () => {
    setCheckingAi(true);
    const status = await refreshAiStatus(true);
    setCheckingAi(false);
    if (status?.available) {
      showToast(status.message, 'success');
    } else {
      showToast(status?.message || 'Could not verify Gemini connection.', 'error');
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Settings</h1>
        <p className="mt-1 text-sm text-slate-500">
          Manage your student profile, account security, and Gemini AI configuration status.
        </p>
      </div>

      {/* AI Configuration Status */}
      <div className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs space-y-4">
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div className="flex items-center gap-2.5">
            <Cpu className="h-5 w-5 text-indigo-600" />
            <div>
              <h2 className="text-base font-semibold text-slate-900">Gemini AI Provider Status</h2>
              <p className="text-xs text-slate-500">
                Configured via backend environment variables (API key never exposed to browser)
              </p>
            </div>
          </div>

          <button
            onClick={handleVerifyAi}
            disabled={checkingAi}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${checkingAi ? 'animate-spin' : ''}`} />
            Verify Connection
          </button>
        </div>

        <div
          className={`rounded-xl border p-4 flex items-start gap-3 text-sm ${
            aiStatus?.configured
              ? 'border-emerald-200 bg-emerald-50/70 text-emerald-900'
              : 'border-amber-200 bg-amber-50/70 text-amber-900'
          }`}
        >
          {aiStatus?.configured ? (
            <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0 mt-0.5" />
          ) : (
            <AlertTriangle className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
          )}
          <div>
            <div className="font-semibold">
              Model: {aiStatus?.model || 'gemini-3.5-flash-lite'} ({aiStatus?.configured ? 'Key Configured' : 'Demo Mode Only'})
            </div>
            <p className="mt-1 text-xs">{aiStatus?.message}</p>
            {!aiStatus?.configured && (
              <p className="mt-2 text-xs">
                To enable real AI generation: copy <code className="bg-amber-100 px-1 rounded">.env.example</code> to{' '}
                <code className="bg-amber-100 px-1 rounded">StudyMateAI/.env</code>, set{' '}
                <code className="bg-amber-100 px-1 rounded">GEMINI_API_KEY=your_key</code>, and restart the backend.
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Profile Settings */}
      <form
        onSubmit={handleSaveProfile}
        className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs space-y-4"
      >
        <div className="flex items-center gap-2">
          <UserIcon className="h-4 w-4 text-indigo-600" />
          <h2 className="text-base font-semibold text-slate-900">Student Profile</h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">Full Name</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">Default Language</label>
            <select
              value={preferredLanguage}
              onChange={(e) => setPreferredLanguage(e.target.value as any)}
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm"
            >
              <option value="English">English</option>
              <option value="Hindi">Hindi</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1.5">Study Goal</label>
          <input
            type="text"
            required
            value={studyGoal}
            onChange={(e) => setStudyGoal(e.target.value)}
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
          />
        </div>

        <button
          type="submit"
          disabled={savingProfile}
          className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {savingProfile ? 'Saving...' : 'Save Profile'}
        </button>
      </form>

      {/* Password Change */}
      <form
        onSubmit={handleChangePassword}
        className="rounded-2xl bg-white p-6 border border-slate-200/80 shadow-xs space-y-4"
      >
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-indigo-600" />
          <h2 className="text-base font-semibold text-slate-900">Change Password</h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">Current Password</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">New Password</label>
            <input
              type="password"
              required
              minLength={6}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>
        </div>

        <button
          type="submit"
          disabled={savingPassword}
          className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
        >
          {savingPassword ? 'Updating...' : 'Update Password'}
        </button>
      </form>
    </div>
  );
}
