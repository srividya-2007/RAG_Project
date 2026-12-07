import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  Bot,
  Clock,
  Cpu,
  Database,
  FileText,
  Server,
  Shield,
  Users,
} from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { useWebSocket } from '../context/WebSocketContext';
import { api } from '../services/api';
import { Badge, Button, Card, StatCard } from '../components/ui';
import {
  ActivityLineChart,
  ChartCard,
  ComparisonBarChart,
} from '../components/charts/AnalyticsCharts';

export const AdminDashboard: React.FC = () => {
  const { lastAnalyticsTick } = useWebSocket();
  const [days, setDays] = useState(30);
  const [loading, setLoading] = useState(true);

  const [platform, setPlatform] = useState<{
    kpis: Record<string, number>;
    series: Array<Record<string, unknown>>;
  }>({ kpis: {}, series: [] });
  const [secTimeline, setSecTimeline] = useState<Array<Record<string, unknown>>>([]);
  const [health, setHealth] = useState<Record<string, any> | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [platRes, secRes, healthRes] = await Promise.all([
        api.get(`/analytics/platform?days=${days}`),
        api.get(`/analytics/security?days=${days}`),
        api.get('/admin/system-health'),
      ]);
      setPlatform(platRes.data);
      setSecTimeline(secRes.data.timeline || []);
      setHealth(healthRes.data);
    } catch {
      // handled
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    loadData();
  }, [loadData, lastAnalyticsTick]);

  const k = platform.kpis;

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Administrator Control Center</h1>
            <p className="text-sm text-slate-500">
              Platform-wide telemetry, token consumption, infrastructure health, and security posture.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
            >
              <option value={7}>Last 7 Days</option>
              <option value={30}>Last 30 Days</option>
              <option value={90}>Last 90 Days</option>
            </select>
            <Link to="/security">
              <Button variant="outline">
                <Shield className="h-4 w-4" /> Security Center
              </Button>
            </Link>
            <Link to="/admin">
              <Button>Manage Users &amp; Audits</Button>
            </Link>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            loading={loading}
            label="Total / Active Users"
            value={`${k.active_users ?? 0} / ${k.total_users ?? 0}`}
            sublabel={`${k.active_sessions ?? 0} active sessions`}
            icon={<Users className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Queries & Agent Runs"
            value={k.total_research_queries ?? 0}
            sublabel={`${k.total_agent_executions ?? 0} agent step runs`}
            icon={<Bot className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="API Requests / Failed"
            value={`${k.total_api_requests ?? 0} / ${k.failed_api_requests ?? 0}`}
            sublabel={`Avg latency ${k.avg_response_time_ms ?? 0} ms`}
            icon={<Activity className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Tokens & Documents"
            value={k.total_tokens_consumed ?? 0}
            sublabel={`${k.total_documents ?? 0} indexed documents`}
            icon={<Cpu className="h-5 w-5" />}
          />
        </div>

        {/* System Health Cards */}
        {health && (
          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-[#14532D]">
                <Server className="h-4 w-4 text-[#16A34A]" /> Infrastructure &amp; Vector Store Health
              </h2>
              <Badge tone="green">
                <Clock className="h-3 w-3" /> Uptime: {health.uptime_seconds}s
              </Badge>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
              <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-3">
                <p className="font-semibold text-slate-700">Database ({health.database?.dialect})</p>
                <Badge tone={health.database?.status === 'healthy' ? 'green' : 'red'} className="mt-1">
                  {health.database?.status}
                </Badge>
              </div>
              <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-3">
                <p className="font-semibold text-slate-700">ChromaDB Vector Store</p>
                <Badge tone={health.vector_store?.status === 'healthy' ? 'green' : 'red'} className="mt-1">
                  {health.vector_store?.mode} • {health.vector_store?.total_vectors ?? 0} vectors
                </Badge>
              </div>
              <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-3">
                <p className="font-semibold text-slate-700">Redis Coordination</p>
                <Badge tone={health.redis?.status === 'healthy' ? 'green' : 'slate'} className="mt-1">
                  {health.redis?.mode}
                </Badge>
              </div>
              <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-3">
                <p className="font-semibold text-slate-700">LLM / Search Providers</p>
                <Badge tone={health.ai_status?.llm_configured ? 'green' : 'amber'} className="mt-1">
                  {health.ai_status?.llm_configured ? 'LLM Connected' : 'Dev Extractive Mode'}
                </Badge>
              </div>
            </div>
          </Card>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <ChartCard
            title="API Traffic & Failed Requests"
            loading={loading}
            empty={platform.series.length === 0}
          >
            <ActivityLineChart
              data={platform.series}
              xKey="date"
              series={[
                { key: 'requests', label: 'Total Requests', color: '#16A34A' },
                { key: 'failed_requests', label: 'Failed (>=400)', color: '#DC2626' },
              ]}
            />
          </ChartCard>

          <ChartCard
            title="Average API Response Time (ms)"
            loading={loading}
            empty={platform.series.length === 0}
          >
            <ActivityLineChart
              data={platform.series}
              xKey="date"
              series={[{ key: 'avg_response_time_ms', label: 'Latency (ms)', color: '#14532D' }]}
            />
          </ChartCard>

          <ChartCard
            title="Token Consumption Over Time"
            loading={loading}
            empty={platform.series.length === 0}
          >
            <ComparisonBarChart
              data={platform.series}
              xKey="date"
              bars={[{ key: 'tokens', label: 'Tokens', color: '#16A34A' }]}
            />
          </ChartCard>

          <ChartCard
            title="Security Events Timeline"
            loading={loading}
            empty={secTimeline.length === 0}
          >
            <ActivityLineChart
              data={secTimeline}
              xKey="date"
              series={[
                { key: 'successful_logins', label: 'Logins OK', color: '#16A34A' },
                { key: 'failed_logins', label: 'Failed Logins', color: '#D97706' },
                { key: 'blocked', label: 'Blocked', color: '#DC2626' },
              ]}
            />
          </ChartCard>
        </div>
      </div>
    </DashboardLayout>
  );
};
