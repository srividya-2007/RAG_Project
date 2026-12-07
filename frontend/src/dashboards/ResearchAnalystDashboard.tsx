import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, CheckCircle2, Clock, Database, FileText, Sparkles } from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { useWebSocket } from '../context/WebSocketContext';
import { api, getApiErrorMessage } from '../services/api';
import { ResearchTaskItem } from '../types';
import { Badge, Button, Card, ErrorState, StatCard } from '../components/ui';
import {
  ActivityLineChart,
  ChartCard,
  ComparisonBarChart,
  DistributionPieChart,
} from '../components/charts/AnalyticsCharts';

export const ResearchAnalystDashboard: React.FC = () => {
  const { lastAnalyticsTick } = useWebSocket();
  const [days, setDays] = useState(30);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [overview, setOverview] = useState<Record<string, number>>({});
  const [researchData, setResearchData] = useState<{
    activity_series: Array<Record<string, unknown>>;
    categories: Array<{ name: string; value: number }>;
    verification_statuses: Array<{ status: string; count: number }>;
  }>({ activity_series: [], categories: [], verification_statuses: [] });
  const [agentData, setAgentData] = useState<Array<Record<string, unknown>>>([]);
  const [recentTasks, setRecentTasks] = useState<ResearchTaskItem[]>([]);
  const [memories, setMemories] = useState<
    Array<{ id: string; key_topic: string; summary_content: string; created_at: string }>
  >([]);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, res, ag, hist, mem] = await Promise.all([
        api.get(`/analytics/overview?days=${days}`),
        api.get(`/analytics/research?days=${days}`),
        api.get(`/analytics/agents?days=${days}`),
        api.get<ResearchTaskItem[]>('/research/history?limit=8'),
        api.get('/research/memory/list'),
      ]);
      setOverview(ov.data);
      setResearchData(res.data);
      setAgentData(ag.data.agent_comparison || []);
      setRecentTasks(hist.data);
      setMemories(mem.data);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard, lastAnalyticsTick]);

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Research Analyst Dashboard</h1>
            <p className="text-sm text-slate-500">
              Multi-agent workflow telemetry, citation confidence trends, and research performance.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
            >
              <option value={7}>Last 7 Days</option>
              <option value={14}>Last 14 Days</option>
              <option value={30}>Last 30 Days</option>
              <option value={90}>Last 90 Days</option>
            </select>
            <Link to="/workspace">
              <Button>
                <Sparkles className="h-4 w-4" /> New Research
              </Button>
            </Link>
          </div>
        </div>

        {error && <ErrorState message={error} onRetry={loadDashboard} />}

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            loading={loading}
            label="Tasks Completed"
            value={overview.research_tasks_completed ?? 0}
            sublabel={`${overview.research_tasks_total ?? 0} total submitted`}
            icon={<CheckCircle2 className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Avg Research Duration"
            value={`${Math.round(overview.avg_duration_ms ?? 0)} ms`}
            sublabel="End-to-end workflow time"
            icon={<Clock className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Sources Retrieved"
            value={overview.sources_retrieved ?? 0}
            sublabel="Cited docs & web links"
            icon={<Database className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Avg Answer Confidence"
            value={`${overview.avg_confidence_percent ?? 0}%`}
            sublabel="Fact-checking agent score"
            icon={<Bot className="h-5 w-5" />}
          />
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <ChartCard
            title="Research Activity & Confidence Trends"
            subtitle="Daily completed queries and average verification confidence"
            loading={loading}
            empty={researchData.activity_series.length === 0}
          >
            <ActivityLineChart
              data={researchData.activity_series}
              xKey="date"
              series={[
                { key: 'queries', label: 'Queries', color: '#16A34A' },
                { key: 'completed', label: 'Completed', color: '#14532D' },
                { key: 'avg_confidence', label: 'Confidence %', color: '#0D9488' },
              ]}
            />
          </ChartCard>

          <ChartCard
            title="Agent Execution Statistics"
            subtitle="Executions and average latency (ms) per specialized agent"
            loading={loading}
            empty={agentData.length === 0}
          >
            <ComparisonBarChart
              data={agentData}
              xKey="agent_name"
              bars={[
                { key: 'executions', label: 'Executions', color: '#16A34A' },
                { key: 'avg_duration_ms', label: 'Avg Duration (ms)', color: '#14532D' },
              ]}
            />
          </ChartCard>

          <ChartCard
            title="Research Categories Distribution"
            loading={loading}
            empty={researchData.categories.length === 0}
          >
            <DistributionPieChart data={researchData.categories} />
          </ChartCard>

          <ChartCard
            title="Answer Verification Status"
            loading={loading}
            empty={researchData.verification_statuses.length === 0}
          >
            <ComparisonBarChart
              data={researchData.verification_statuses}
              xKey="status"
              bars={[{ key: 'count', label: 'Tasks', color: '#16A34A' }]}
            />
          </ChartCard>
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="p-5 lg:col-span-7">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Recent Research History</h2>
              <Link to="/reports" className="text-xs font-semibold text-[#16A34A] hover:underline">
                View Reports
              </Link>
            </div>
            <div className="space-y-2.5">
              {recentTasks.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">
                  No research queries executed yet.
                </p>
              ) : (
                recentTasks.map((t) => (
                  <Link
                    key={t.id}
                    to={`/workspace?task=${t.id}`}
                    className="flex items-center justify-between rounded-xl border border-slate-100 bg-[#F8FAFC] p-3 text-xs hover:border-emerald-200"
                  >
                    <div className="min-w-0 pr-3">
                      <p className="truncate font-semibold text-slate-900">{t.title}</p>
                      <p className="text-[11px] text-slate-500">
                        {t.mode} • {t.citations_json.length} citations • {t.duration_ms} ms
                      </p>
                    </div>
                    <Badge tone={t.status === 'completed' ? 'green' : 'slate'}>{t.status}</Badge>
                  </Link>
                ))
              )}
            </div>
          </Card>

          <Card className="p-5 lg:col-span-5">
            <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <FileText className="h-4 w-4 text-[#16A34A]" /> Isolated Conversation Memory
            </h2>
            <div className="space-y-2.5">
              {memories.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">
                  Memory records will appear as you complete research tasks.
                </p>
              ) : (
                memories.slice(0, 5).map((m) => (
                  <div
                    key={m.id}
                    className="rounded-lg border border-slate-200 bg-white p-3 text-xs"
                  >
                    <p className="font-semibold text-[#14532D]">{m.key_topic}</p>
                    <p className="mt-1 line-clamp-2 text-[11px] text-slate-600">
                      {m.summary_content}
                    </p>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      </div>
    </DashboardLayout>
  );
};
