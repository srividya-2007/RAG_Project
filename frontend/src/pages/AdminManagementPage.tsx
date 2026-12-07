import React, { useCallback, useEffect, useState } from 'react';
import { ShieldPlus, UserCog } from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { api, getApiErrorMessage } from '../services/api';
import { useToast } from '../context/ToastContext';
import { User } from '../types';
import { Badge, Button, Card, Modal, Skeleton } from '../components/ui';

interface AuditRow {
  id: string;
  user_id?: string | null;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  ip_address?: string | null;
  status_code: number;
  created_at: string;
}

export const AdminManagementPage: React.FC = () => {
  const { addToast } = useToast();
  const [users, setUsers] = useState<User[]>([]);
  const [audits, setAudits] = useState<AuditRow[]>([]);
  const [loading, setLoading] = useState(true);

  const [showProvision, setShowProvision] = useState(false);
  const [adminName, setAdminName] = useState('');
  const [adminEmail, setAdminEmail] = useState('');
  const [adminPassword, setAdminPassword] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [uRes, aRes] = await Promise.all([
        api.get<User[]>('/admin/users'),
        api.get<AuditRow[]>('/admin/audit-logs?limit=80'),
      ]);
      setUsers(uRes.data);
      setAudits(aRes.data);
    } catch (err) {
      addToast({ type: 'error', title: 'Admin fetch failed', message: getApiErrorMessage(err) });
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const toggleStatus = async (u: User) => {
    try {
      await api.put(`/admin/users/${u.id}/status`, { is_active: !u.is_active });
      addToast({
        type: 'success',
        title: u.is_active ? 'Account deactivated' : 'Account activated',
      });
      loadData();
    } catch (err) {
      addToast({ type: 'error', title: 'Action failed', message: getApiErrorMessage(err) });
    }
  };

  const changeRole = async (userId: string, role_name: string) => {
    try {
      await api.put(`/admin/users/${userId}/role`, { role_name });
      addToast({ type: 'success', title: 'User role updated' });
      loadData();
    } catch (err) {
      addToast({ type: 'error', title: 'Role update failed', message: getApiErrorMessage(err) });
    }
  };

  const handleProvisionAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/admin/users/provision-admin', {
        full_name: adminName,
        email: adminEmail,
        password: adminPassword,
      });
      setShowProvision(false);
      setAdminName('');
      setAdminEmail('');
      setAdminPassword('');
      addToast({ type: 'success', title: 'Administrator provisioned securely' });
      loadData();
    } catch (err) {
      addToast({ type: 'error', title: 'Provisioning failed', message: getApiErrorMessage(err) });
    }
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Platform User &amp; Audit Administration</h1>
            <p className="text-sm text-slate-500">
              Manage user activation, role assignments, secure administrator provisioning, and audit trails.
            </p>
          </div>
          <Button onClick={() => setShowProvision(true)}>
            <ShieldPlus className="h-4 w-4" /> Provision Administrator
          </Button>
        </div>

        <Card className="p-5">
          <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
            <UserCog className="h-4 w-4 text-[#16A34A]" /> Registered Users ({users.length})
          </h2>
          {loading ? (
            <Skeleton className="h-44 w-full" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 pr-4">User</th>
                    <th className="py-2 pr-4">Organization</th>
                    <th className="py-2 pr-4">Role</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 text-right">Controls</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="py-2.5 pr-4">
                        <p className="font-semibold text-slate-900">{u.full_name}</p>
                        <p className="text-[11px] text-slate-400">{u.email}</p>
                      </td>
                      <td className="py-2.5 pr-4 text-slate-600">
                        {u.organization_name || 'Default'}
                      </td>
                      <td className="py-2.5 pr-4">
                        <select
                          value={u.primary_role}
                          onChange={(e) => changeRole(u.id, e.target.value)}
                          className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs"
                        >
                          <option value="research_analyst">Research Analyst</option>
                          <option value="researcher">Researcher</option>
                          <option value="team_manager">Team Manager</option>
                          <option value="administrator">Administrator</option>
                        </select>
                      </td>
                      <td className="py-2.5 pr-4">
                        <Badge tone={u.is_active ? 'green' : 'red'}>
                          {u.is_active ? 'Active' : 'Deactivated'}
                        </Badge>
                      </td>
                      <td className="py-2.5 text-right">
                        <Button
                          size="sm"
                          variant={u.is_active ? 'outline' : 'primary'}
                          onClick={() => toggleStatus(u)}
                        >
                          {u.is_active ? 'Deactivate' : 'Activate'}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">System Audit Trail</h2>
          <div className="max-h-96 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Timestamp</th>
                  <th className="py-2 pr-4">Action</th>
                  <th className="py-2 pr-4">Resource</th>
                  <th className="py-2 pr-4">IP</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {audits.map((a) => (
                  <tr key={a.id}>
                    <td className="py-2 pr-4 text-slate-500">
                      {new Date(a.created_at).toLocaleString()}
                    </td>
                    <td className="py-2 pr-4 font-semibold text-slate-900">{a.action}</td>
                    <td className="py-2 pr-4 text-slate-600">
                      {a.resource_type} {a.resource_id ? `(${a.resource_id.slice(0, 8)}...)` : ''}
                    </td>
                    <td className="py-2 pr-4 font-mono">{a.ip_address || '—'}</td>
                    <td className="py-2">
                      <Badge tone={a.status_code < 400 ? 'green' : 'red'}>{a.status_code}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Modal
          open={showProvision}
          onClose={() => setShowProvision(false)}
          title="Secure Administrator Provisioning"
        >
          <form onSubmit={handleProvisionAdmin} className="space-y-3">
            <p className="text-xs text-slate-500">
              Only authenticated Administrators can provision another Administrator account. Minimum
              12-character password required.
            </p>
            <input
              type="text"
              required
              value={adminName}
              onChange={(e) => setAdminName(e.target.value)}
              placeholder="Full Name"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="email"
              required
              value={adminEmail}
              onChange={(e) => setAdminEmail(e.target.value)}
              placeholder="admin@organization.org"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="password"
              required
              minLength={12}
              value={adminPassword}
              onChange={(e) => setAdminPassword(e.target.value)}
              placeholder="Password (min 12 chars)"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <Button type="submit" className="w-full">
              Provision Admin Account
            </Button>
          </form>
        </Modal>
      </div>
    </DashboardLayout>
  );
};
