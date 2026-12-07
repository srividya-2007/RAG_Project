import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Lock,
  Shield,
  ShieldAlert,
  Users,
} from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { api, getApiErrorMessage, tokenStorage } from '../services/api';
import { useToast } from '../context/ToastContext';
import { SecurityEventItem } from '../types';
import { Badge, Button, Card, StatCard } from '../components/ui';
import { ActivityLineChart, ChartCard } from '../components/charts/AnalyticsCharts';

interface ActiveSessionItem {
  id: string;
  user_email: string;
  user_name: string;
  ip_address?: string;
  user_agent?: string;
  last_used_at: string;
}

export const SecurityDashboardPage: React.FC = () => {
  const { addToast } = useToast();
  const [loading, setLoading] = useState(true);
  const [summary, setSummary] = useState({
    total_login_attempts: 0,
    successful_logins: 0,
    failed_login_attempts: 0,
    suspicious_activities: 0,
    active_sessions: 0,
    blocked_requests: 0,
  });
  const [events, setEvents] = useState<SecurityEventItem[]>([]);
  const [sessions, setSessions] = useState<ActiveSessionItem[]>([]);
  const [timeline, setTimeline] = useState<Array<Record<string, unknown>>>([]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [dashRes, sessRes, timeRes] = await Promise.all([
        api.get('/security/dashboard'),
        api.get<ActiveSessionItem[]>('/security/sessions'),
        api.get('/analytics/security?days=30'),
      ]);
      setSummary(dashRes.data.summary);
      setEvents(dashRes.data.recent_events);
      setSessions(sessRes.data);
      setTimeline(timeRes.data.timeline || []);
    } catch (err) {
      addToast({ type: 'error', title: 'Security load error', message: getApiErrorMessage(err) });
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  // Live security WebSocket stream
  useEffect(() => {
    const token = tokenStorage.getAccess();
    if (!token) return;
    const configured = import.meta.env.VITE_WS_BASE_URL;
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const base = configured || `${proto}//${window.location.host}/ws`;
    const ws = new WebSocket(`${base}/security?token=${encodeURIComponent(token)}`);
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === 'security_event' && msg.event) {
          setEvents((prev) => [msg.event, ...prev.slice(0, 49)]);
        }
      } catch {
        // ignore
      }
    };
    return () => ws.close();
  }, []);

  const updateReview = async (id: string, review_status: string) => {
    try {
      await api.put(`/security/events/${id}/review`, { review_status });
      addToast({ type: 'success', title: 'Review status updated' });
      loadAll();
    } catch (err) {
      addToast({ type: 'error', title: 'Update failed', message: getApiErrorMessage(err) });
    }
  };

  const terminateSession = async (id: string) => {
    try {
      await api.delete(`/security/sessions/${id}`);
      addToast({ type: 'info', title: 'Session terminated' });
      loadAll();
    } catch (err) {
      addToast({ type: 'error', title: 'Failed', message: getApiErrorMessage(err) });
    }
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Security Monitoring Dashboard</h1>
            <p className="text-sm text-slate-500">
              Real-time authentication telemetry, suspicious activity review, session control, and blocked requests.
            </p>
          </div>
          <Button variant="outline" onClick={loadAll}>
            Refresh Telemetry
          </Button>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <StatCard
            loading={loading}
            label="Total Login Attempts"
            value={summary.total_login_attempts}
            sublabel={`${summary.successful_logins} successful • ${summary.failed_login_attempts} failed`}
            icon={<Activity className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Suspicious / Needs Review"
            value={summary.suspicious_activities}
            sublabel="Flagged for human verification"
            icon={<ShieldAlert className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Blocked Requests"
            value={summary.blocked_requests}
            sublabel={`${summary.active_sessions} active user sessions`}
            icon={<Lock className="h-5 w-5" />}
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard
            loading={loading}
            label="Successful Logins"
            value={summary.successful_logins}
            icon={<CheckCircle2 className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Failed Login Attempts"
            value={summary.failed_login_attempts}
            icon={<AlertTriangle className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Active Sessions"
            value={summary.active_sessions}
            icon={<Users className="h-5 w-5" />}
          />
        </div>

        <ChartCard
          title="Security Events Timeline"
          loading={loading}
          empty={timeline.length === 0}
        >
          <ActivityLineChart
            data={timeline}
            xKey="date"
            series={[
              { key: 'successful_logins', label: 'Successful Logins', color: '#16A34A' },
              { key: 'failed_logins', label: 'Failed Logins', color: '#D97706' },
              { key: 'suspicious', label: 'Requires Review', color: '#0284C7' },
              { key: 'blocked', label: 'Blocked Requests', color: '#DC2626' },
            ]}
          />
        </ChartCard>

        {/* Recent Security Events */}
        <Card className="p-5">
          <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Shield className="h-4 w-4 text-[#16A34A]" /> Recent Security Events (Live Stream)
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Event</th>
                  <th className="py-2 pr-4">Severity</th>
                  <th className="py-2 pr-4">Review Status</th>
                  <th className="py-2 pr-4">Description</th>
                  <th className="py-2 pr-4">IP / Endpoint</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.map((e) => (
                  <tr key={e.id}>
                    <td className="py-2.5 pr-4 font-semibold text-slate-900">{e.event_type}</td>
                    <td className="py-2.5 pr-4">
                      <Badge
                        tone={
                          e.severity === 'critical' || e.severity === 'high'
                            ? 'red'
                            : e.severity === 'medium'
                              ? 'amber'
                              : 'slate'
                        }
                      >
                        {e.severity}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-4">
                      <Badge
                        tone={
                          e.review_status === 'confirmed_benign'
                            ? 'green'
                            : e.review_status === 'confirmed_incident'
                              ? 'red'
                              : 'amber'
                        }
                      >
                        {e.review_status}
                      </Badge>
                    </td>
                    <td className="max-w-md py-2.5 pr-4 text-slate-600">{e.description}</td>
                    <td className="py-2.5 pr-4 font-mono text-[11px] text-slate-500">
                      {e.ip_address || '—'} {e.endpoint || ''}
                    </td>
                    <td className="py-2.5 text-right">
                      <select
                        value={e.review_status}
                        onChange={(ev) => updateReview(e.id, ev.target.value)}
                        className="rounded-md border border-slate-300 bg-white px-2 py-1 text-[11px]"
                      >
                        <option value="requires_review">Requires Review</option>
                        <option value="suspicious">Suspicious</option>
                        <option value="confirmed_benign">Confirmed Benign</option>
                        <option value="confirmed_incident">Confirmed Incident</option>
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        {/* Active Sessions */}
        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">
            Active User Sessions ({sessions.length})
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-4">User</th>
                  <th className="py-2 pr-4">IP Address</th>
                  <th className="py-2 pr-4">Last Used</th>
                  <th className="py-2 text-right">Control</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sessions.map((s) => (
                  <tr key={s.id}>
                    <td className="py-2.5 pr-4">
                      <span className="font-semibold text-slate-900">{s.user_name}</span>{' '}
                      <span className="text-slate-500">({s.user_email})</span>
                    </td>
                    <td className="py-2.5 pr-4 font-mono">{s.ip_address || 'unknown'}</td>
                    <td className="py-2.5 pr-4 text-slate-500">
                      {new Date(s.last_used_at).toLocaleString()}
                    </td>
                    <td className="py-2.5 text-right">
                      <Button size="sm" variant="danger" onClick={() => terminateSession(s.id)}>
                        Terminate
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </DashboardLayout>
  );
};
