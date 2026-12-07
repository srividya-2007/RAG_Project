import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, ClipboardList, FileCheck2, Users } from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { useWebSocket } from '../context/WebSocketContext';
import { useToast } from '../context/ToastContext';
import { api, getApiErrorMessage } from '../services/api';
import { ReportItem } from '../types';
import { Badge, Button, Card, StatCard } from '../components/ui';
import {
  ActivityLineChart,
  ChartCard,
  ComparisonBarChart,
} from '../components/charts/AnalyticsCharts';

export const TeamManagerDashboard: React.FC = () => {
  const { lastAnalyticsTick } = useWebSocket();
  const { addToast } = useToast();

  const [days, setDays] = useState(30);
  const [loading, setLoading] = useState(true);
  const [teamStats, setTeamStats] = useState<{
    tasks_completed: number;
    tasks_pending: number;
    tasks_failed: number;
    member_activity: Array<Record<string, unknown>>;
    report_quality_trends: Array<Record<string, unknown>>;
  }>({
    tasks_completed: 0,
    tasks_pending: 0,
    tasks_failed: 0,
    member_activity: [],
    report_quality_trends: [],
  });
  const [agentComparison, setAgentComparison] = useState<Array<Record<string, unknown>>>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [tmRes, agRes, repRes] = await Promise.all([
        api.get(`/analytics/team?days=${days}`),
        api.get(`/analytics/agents?days=${days}`),
        api.get<ReportItem[]>('/reports'),
      ]);
      setTeamStats(tmRes.data);
      setAgentComparison(agRes.data.agent_comparison || []);
      setReports(repRes.data);
    } catch {
      // handled
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    loadData();
  }, [loadData, lastAnalyticsTick]);

  const handleReview = async (reportId: string, decision: 'approved' | 'rejected') => {
    try {
      await api.post(`/reports/${reportId}/review`, { decision });
      addToast({ type: 'success', title: `Report ${decision}` });
      loadData();
    } catch (err) {
      addToast({ type: 'error', title: 'Review failed', message: getApiErrorMessage(err) });
    }
  };

  const pendingReports = reports.filter((r) => r.status === 'draft' || r.status === 'pending_review');

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Team Manager Dashboard</h1>
            <p className="text-sm text-slate-500">
              Team research productivity, report approvals, and multi-agent execution monitoring.
            </p>
          </div>
          <div className="flex gap-2">
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
            >
              <option value={7}>Last 7 Days</option>
              <option value={30}>Last 30 Days</option>
              <option value={90}>Last 90 Days</option>
            </select>
            <Link to="/teams">
              <Button>
                <Users className="h-4 w-4" /> Manage Teams &amp; Assign
              </Button>
            </Link>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            loading={loading}
            label="Tasks Completed"
            value={teamStats.tasks_completed}
            icon={<CheckCircle2 className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Tasks Pending"
            value={teamStats.tasks_pending}
            icon={<ClipboardList className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Active Members"
            value={teamStats.member_activity.length}
            icon={<Users className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Reports To Review"
            value={pendingReports.length}
            icon={<FileCheck2 className="h-5 w-5" />}
          />
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <ChartCard
            title="Individual Researcher Activity"
            subtitle="Completed tasks vs pending tasks and authored reports"
            loading={loading}
            empty={teamStats.member_activity.length === 0}
          >
            <ComparisonBarChart
              data={teamStats.member_activity}
              xKey="full_name"
              bars={[
                { key: 'tasks_completed', label: 'Completed', color: '#16A34A' },
                { key: 'tasks_pending', label: 'Pending', color: '#86EFAC' },
                { key: 'reports_count', label: 'Reports', color: '#14532D' },
              ]}
            />
          </ChartCard>

          <ChartCard
            title="Report Quality Trends"
            loading={loading}
            empty={teamStats.report_quality_trends.length === 0}
          >
            <ActivityLineChart
              data={teamStats.report_quality_trends}
              xKey="date"
              series={[{ key: 'avg_quality', label: 'Avg Quality Score', color: '#16A34A' }]}
            />
          </ChartCard>
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <ChartCard
              title="Team Agent Execution Performance"
              loading={loading}
              empty={agentComparison.length === 0}
            >
              <ComparisonBarChart
                data={agentComparison}
                xKey="agent_name"
                bars={[
                  { key: 'completed', label: 'Completed', color: '#16A34A' },
                  { key: 'failed', label: 'Failed', color: '#DC2626' },
                ]}
              />
            </ChartCard>
          </div>

          <Card className="p-5 lg:col-span-6">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">
              Pending Report Approvals ({pendingReports.length})
            </h2>
            {pendingReports.length === 0 ? (
              <p className="py-10 text-center text-xs text-slate-400">
                All submitted reports have been reviewed.
              </p>
            ) : (
              <div className="space-y-3">
                {pendingReports.slice(0, 5).map((r) => (
                  <div
                    key={r.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-[#F8FAFC] p-3 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-slate-900">{r.title}</p>
                      <Badge tone="slate" className="mt-1">
                        Quality: {r.quality_score.toFixed(1)}
                      </Badge>
                    </div>
                    <div className="flex gap-2">
                      <Button size="sm" onClick={() => handleReview(r.id, 'approved')}>
                        Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleReview(r.id, 'rejected')}
                      >
                        Reject
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </DashboardLayout>
  );
};
