import React, { useCallback, useEffect, useState } from 'react';
import { Plus, Send, UserPlus, Users, X } from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { api, getApiErrorMessage } from '../services/api';
import { useToast } from '../context/ToastContext';
import { Badge, Button, Card, EmptyState, Modal, Skeleton } from '../components/ui';

interface TeamInfo {
  id: string;
  name: string;
  description?: string;
  members: Array<{
    user_id: string;
    full_name: string;
    email: string;
    primary_role: string;
    role_in_team: string;
  }>;
}

interface OrgMember {
  id: string;
  full_name: string;
  email: string;
  primary_role: string;
}

export const TeamManagementPage: React.FC = () => {
  const { addToast } = useToast();
  const [teams, setTeams] = useState<TeamInfo[]>([]);
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [loading, setLoading] = useState(true);

  const [showCreate, setShowCreate] = useState(false);
  const [teamName, setTeamName] = useState('');
  const [teamDesc, setTeamDesc] = useState('');

  const [assignTeam, setAssignTeam] = useState<TeamInfo | null>(null);
  const [assigneeId, setAssigneeId] = useState('');
  const [taskTitle, setTaskTitle] = useState('');
  const [taskQuery, setTaskQuery] = useState('');
  const [runNow, setRunNow] = useState(true);

  const [addMemberTeam, setAddMemberTeam] = useState<TeamInfo | null>(null);
  const [selectedUserId, setSelectedUserId] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [tRes, mRes] = await Promise.all([
        api.get<TeamInfo[]>('/teams'),
        api.get<OrgMember[]>('/teams/org-members'),
      ]);
      setTeams(tRes.data);
      setMembers(mRes.data);
    } catch (err) {
      addToast({ type: 'error', title: 'Load failed', message: getApiErrorMessage(err) });
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateTeam = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/teams', { name: teamName, description: teamDesc });
      setTeamName('');
      setTeamDesc('');
      setShowCreate(false);
      addToast({ type: 'success', title: 'Team created' });
      loadData();
    } catch (err) {
      addToast({ type: 'error', title: 'Failed', message: getApiErrorMessage(err) });
    }
  };

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!addMemberTeam || !selectedUserId) return;
    try {
      await api.post(`/teams/${addMemberTeam.id}/members`, {
        user_id: selectedUserId,
        role_in_team: 'researcher',
      });
      setAddMemberTeam(null);
      setSelectedUserId('');
      addToast({ type: 'success', title: 'Member added to team' });
      loadData();
    } catch (err) {
      addToast({ type: 'error', title: 'Failed', message: getApiErrorMessage(err) });
    }
  };

  const handleRemoveMember = async (teamId: string, userId: string) => {
    try {
      await api.delete(`/teams/${teamId}/members/${userId}`);
      addToast({ type: 'info', title: 'Member removed' });
      loadData();
    } catch (err) {
      addToast({ type: 'error', title: 'Failed', message: getApiErrorMessage(err) });
    }
  };

  const handleAssignTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignTeam || !assigneeId) return;
    try {
      await api.post(`/teams/${assignTeam.id}/assign-task?run_immediately=${runNow}`, {
        assignee_id: assigneeId,
        title: taskTitle,
        query: taskQuery,
        mode: 'deep',
      });
      setAssignTeam(null);
      setTaskTitle('');
      setTaskQuery('');
      addToast({ type: 'success', title: 'Research task assigned & member notified' });
    } catch (err) {
      addToast({ type: 'error', title: 'Assignment failed', message: getApiErrorMessage(err) });
    }
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Team Management</h1>
            <p className="text-sm text-slate-500">
              Organize research squads, manage members, and assign multi-agent research tasks.
            </p>
          </div>
          <Button onClick={() => setShowCreate(true)}>
            <Plus className="h-4 w-4" /> Create Team
          </Button>
        </div>

        {loading ? (
          <Skeleton className="h-48 w-full" />
        ) : teams.length === 0 ? (
          <EmptyState
            title="No research teams yet"
            description="Create a team to collaborate on documents, assign research tasks, and review reports."
            action={<Button onClick={() => setShowCreate(true)}>Create Team</Button>}
          />
        ) : (
          <div className="grid gap-6 md:grid-cols-2">
            {teams.map((t) => (
              <Card key={t.id} className="p-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
                      <Users className="h-4 w-4 text-[#16A34A]" /> {t.name}
                    </h2>
                    {t.description && (
                      <p className="mt-1 text-xs text-slate-500">{t.description}</p>
                    )}
                  </div>
                  <div className="flex gap-1.5">
                    <Button size="sm" variant="outline" onClick={() => setAddMemberTeam(t)}>
                      <UserPlus className="h-3.5 w-3.5" /> Add
                    </Button>
                    <Button size="sm" onClick={() => setAssignTeam(t)}>
                      <Send className="h-3.5 w-3.5" /> Assign
                    </Button>
                  </div>
                </div>

                <div className="mt-4 space-y-2">
                  {t.members.map((m) => (
                    <div
                      key={m.user_id}
                      className="flex items-center justify-between rounded-lg border border-slate-100 bg-[#F8FAFC] px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-semibold text-slate-800">{m.full_name}</span>{' '}
                        <span className="text-slate-400">({m.email})</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone="green">{m.primary_role}</Badge>
                        <button
                          onClick={() => handleRemoveMember(t.id, m.user_id)}
                          className="text-slate-400 hover:text-red-600"
                          title="Remove member"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            ))}
          </div>
        )}

        <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Research Team">
          <form onSubmit={handleCreateTeam} className="space-y-3">
            <input
              type="text"
              required
              value={teamName}
              onChange={(e) => setTeamName(e.target.value)}
              placeholder="Team Name (e.g., AI Governance Squad)"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <textarea
              rows={2}
              value={teamDesc}
              onChange={(e) => setTeamDesc(e.target.value)}
              placeholder="Team focus area"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <Button type="submit" className="w-full">
              Create Team
            </Button>
          </form>
        </Modal>

        <Modal
          open={Boolean(addMemberTeam)}
          onClose={() => setAddMemberTeam(null)}
          title={`Add Member to ${addMemberTeam?.name || ''}`}
        >
          <form onSubmit={handleAddMember} className="space-y-3">
            <select
              required
              value={selectedUserId}
              onChange={(e) => setSelectedUserId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">Select organization user...</option>
              {members.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.full_name} ({m.primary_role})
                </option>
              ))}
            </select>
            <Button type="submit" className="w-full">
              Add to Team
            </Button>
          </form>
        </Modal>

        <Modal
          open={Boolean(assignTeam)}
          onClose={() => setAssignTeam(null)}
          title={`Assign Research Task (${assignTeam?.name || ''})`}
        >
          <form onSubmit={handleAssignTask} className="space-y-3">
            <select
              required
              value={assigneeId}
              onChange={(e) => setAssigneeId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">Select assignee...</option>
              {members.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.full_name} ({m.email})
                </option>
              ))}
            </select>
            <input
              type="text"
              required
              value={taskTitle}
              onChange={(e) => setTaskTitle(e.target.value)}
              placeholder="Task Title"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <textarea
              rows={3}
              required
              value={taskQuery}
              onChange={(e) => setTaskQuery(e.target.value)}
              placeholder="Detailed research prompt..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <label className="flex items-center gap-2 text-xs text-slate-600">
              <input
                type="checkbox"
                checked={runNow}
                onChange={(e) => setRunNow(e.target.checked)}
                className="rounded text-[#16A34A]"
              />
              Start LangGraph multi-agent workflow immediately
            </label>
            <Button type="submit" className="w-full">
              Assign Task
            </Button>
          </form>
        </Modal>
      </div>
    </DashboardLayout>
  );
};
