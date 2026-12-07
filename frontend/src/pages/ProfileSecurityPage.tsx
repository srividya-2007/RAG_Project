import React, { useEffect, useState } from 'react';
import { KeyRound, Laptop, ShieldCheck, UserCheck } from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { api, getApiErrorMessage } from '../services/api';
import { Badge, Button, Card, Skeleton } from '../components/ui';

interface SessionRow {
  id: string;
  ip_address?: string;
  user_agent?: string;
  is_active: boolean;
  is_current: boolean;
  revoked_reason?: string;
  last_used_at: string;
}

interface LoginHistoryRow {
  id: string;
  event_type: string;
  severity: string;
  description: string;
  ip_address?: string;
  created_at: string;
}

export const ProfileSecurityPage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const { addToast } = useToast();

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [memoryConsent, setMemoryConsent] = useState(user?.memory_consent ?? true);
  const [savingProfile, setSavingProfile] = useState(false);

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [changingPw, setChangingPw] = useState(false);

  const [sessions, setSessions] = useState<SessionRow[]>([]);
  const [history, setHistory] = useState<LoginHistoryRow[]>([]);
  const [loadingData, setLoadingData] = useState(true);

  const loadSecurityData = async () => {
    setLoadingData(true);
    try {
      const [sessRes, histRes] = await Promise.all([
        api.get<SessionRow[]>('/users/me/sessions'),
        api.get<LoginHistoryRow[]>('/users/me/login-history'),
      ]);
      setSessions(sessRes.data);
      setHistory(histRes.data);
    } catch {
      // ignore
    } finally {
      setLoadingData(false);
    }
  };

  useEffect(() => {
    loadSecurityData();
  }, []);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      await api.put('/users/me', { full_name: fullName, memory_consent: memoryConsent });
      await refreshUser();
      addToast({ type: 'success', title: 'Profile preferences saved' });
    } catch (err) {
      addToast({ type: 'error', title: 'Update failed', message: getApiErrorMessage(err) });
    } finally {
      setSavingProfile(false);
    }
  };

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setChangingPw(true);
    try {
      await api.post('/users/me/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      addToast({ type: 'success', title: 'Password updated securely' });
    } catch (err) {
      addToast({ type: 'error', title: 'Password change failed', message: getApiErrorMessage(err) });
    } finally {
      setChangingPw(false);
    }
  };

  const revokeSession = async (id: string) => {
    try {
      await api.delete(`/users/me/sessions/${id}`);
      addToast({ type: 'info', title: 'Session revoked' });
      loadSecurityData();
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to revoke session', message: getApiErrorMessage(err) });
    }
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Profile & Security Settings</h1>
          <p className="text-sm text-slate-500">
            Manage account details, AI memory consent, password rotation, and active sessions.
          </p>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="p-6">
            <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
              <UserCheck className="h-4 w-4 text-[#16A34A]" /> Account & Memory Consent
            </div>
            <form onSubmit={handleSaveProfile} className="space-y-4">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Full Name</label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Email</label>
                <input
                  type="text"
                  disabled
                  value={user?.email || ''}
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-500"
                />
              </div>
              <label className="flex items-start gap-2.5 rounded-lg border border-emerald-200 bg-[#ECFDF5]/60 p-3 text-xs text-[#14532D]">
                <input
                  type="checkbox"
                  checked={memoryConsent}
                  onChange={(e) => setMemoryConsent(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded text-[#16A34A]"
                />
                <span>
                  Enable persistent Memory Agent storage (isolated strictly to your user account and
                  organization).
                </span>
              </label>
              <Button type="submit" loading={savingProfile}>
                Save Preferences
              </Button>
            </form>
          </Card>

          <Card className="p-6">
            <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
              <KeyRound className="h-4 w-4 text-[#16A34A]" /> Update Password
            </div>
            <form onSubmit={handlePasswordChange} className="space-y-4">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Current Password
                </label>
                <input
                  type="password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">New Password</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Confirm New Password
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <Button type="submit" loading={changingPw}>
                Change Password
              </Button>
            </form>
          </Card>
        </div>

        {/* Active Sessions */}
        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
            <Laptop className="h-4 w-4 text-[#16A34A]" /> Active & Recent Sessions
          </div>
          {loadingData ? (
            <Skeleton className="h-32 w-full" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">IP Address</th>
                    <th className="py-2 pr-4">Client</th>
                    <th className="py-2 pr-4">Last Used</th>
                    <th className="py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sessions.map((s) => (
                    <tr key={s.id}>
                      <td className="py-2.5 pr-4">
                        <Badge tone={s.is_active ? 'green' : 'slate'}>
                          {s.is_current ? 'Current Session' : s.is_active ? 'Active' : s.revoked_reason || 'Revoked'}
                        </Badge>
                      </td>
                      <td className="py-2.5 pr-4 font-mono">{s.ip_address || 'unknown'}</td>
                      <td className="max-w-xs truncate py-2.5 pr-4 text-slate-600">
                        {s.user_agent || 'API Client'}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-500">
                        {new Date(s.last_used_at).toLocaleString()}
                      </td>
                      <td className="py-2.5 text-right">
                        {s.is_active && !s.is_current && (
                          <Button size="sm" variant="outline" onClick={() => revokeSession(s.id)}>
                            Revoke
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        {/* Login History */}
        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
            <ShieldCheck className="h-4 w-4 text-[#16A34A]" /> Recent Authentication History
          </div>
          <div className="space-y-2">
            {history.map((h) => (
              <div
                key={h.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-100 bg-[#F8FAFC] px-3 py-2 text-xs"
              >
                <div className="flex items-center gap-2">
                  <Badge tone={h.event_type === 'login_success' ? 'green' : 'red'}>
                    {h.event_type}
                  </Badge>
                  <span className="text-slate-700">{h.description}</span>
                </div>
                <span className="text-slate-400">
                  {h.ip_address || 'local'} • {new Date(h.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </DashboardLayout>
  );
};
