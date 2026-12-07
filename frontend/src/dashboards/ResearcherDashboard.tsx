import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bookmark, FileText, FolderOpen, MessageSquare, NotebookPen, Plus, Trash2 } from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { useWebSocket } from '../context/WebSocketContext';
import { useToast } from '../context/ToastContext';
import { api, getApiErrorMessage } from '../services/api';
import { ConversationItem } from '../types';
import { Badge, Button, Card, StatCard } from '../components/ui';
import {
  ActivityLineChart,
  ChartCard,
  ComparisonBarChart,
  DistributionPieChart,
} from '../components/charts/AnalyticsCharts';

interface NoteItem {
  id: string;
  title: string;
  content: string;
  tags_json: string[];
  created_at: string;
}

export const ResearcherDashboard: React.FC = () => {
  const { lastAnalyticsTick } = useWebSocket();
  const { addToast } = useToast();

  const [days, setDays] = useState(30);
  const [loading, setLoading] = useState(true);
  const [overview, setOverview] = useState<Record<string, number>>({});
  const [researchData, setResearchData] = useState<{
    activity_series: Array<Record<string, unknown>>;
    document_stats: {
      total: number;
      by_type: Array<{ type: string; count: number }>;
      daily_uploads: Array<{ date: string; uploads: number }>;
      top_accessed: Array<{
        id: string;
        title: string;
        file_type: string;
        access_count: number;
        chunk_count: number;
      }>;
    };
  }>({
    activity_series: [],
    document_stats: { total: 0, by_type: [], daily_uploads: [], top_accessed: [] },
  });

  const [notes, setNotes] = useState<NoteItem[]>([]);
  const [savedConvs, setSavedConvs] = useState<ConversationItem[]>([]);
  const [noteTitle, setNoteTitle] = useState('');
  const [noteContent, setNoteContent] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [ov, res, notesRes, convRes] = await Promise.all([
        api.get(`/analytics/overview?days=${days}`),
        api.get(`/analytics/research?days=${days}`),
        api.get<NoteItem[]>('/research/notes/list'),
        api.get<ConversationItem[]>('/research/conversations/list?saved_only=true'),
      ]);
      setOverview(ov.data);
      setResearchData(res.data);
      setNotes(notesRes.data);
      setSavedConvs(convRes.data);
    } catch {
      // handled in UI
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    loadData();
  }, [loadData, lastAnalyticsTick]);

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!noteTitle.trim() || !noteContent.trim()) return;
    try {
      await api.post('/research/notes', { title: noteTitle, content: noteContent, tags: ['research'] });
      setNoteTitle('');
      setNoteContent('');
      addToast({ type: 'success', title: 'Research note saved' });
      loadData();
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to save note', message: getApiErrorMessage(err) });
    }
  };

  const handleDeleteNote = async (id: string) => {
    try {
      await api.delete(`/research/notes/${id}`);
      loadData();
    } catch {
      // ignore
    }
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Personal Researcher Workspace</h1>
            <p className="text-sm text-slate-500">
              Document knowledge base, RAG question answering, research notes, and saved threads.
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
            <Link to="/documents">
              <Button variant="outline">
                <FolderOpen className="h-4 w-4" /> Upload Docs
              </Button>
            </Link>
            <Link to="/workspace">
              <Button>Ask AI Workspace</Button>
            </Link>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            loading={loading}
            label="Documents Uploaded"
            value={overview.documents_uploaded ?? 0}
            icon={<FileText className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Questions Answered"
            value={overview.research_tasks_completed ?? 0}
            icon={<MessageSquare className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Retrieval Confidence"
            value={`${overview.avg_confidence_percent ?? 0}%`}
            icon={<Bookmark className="h-5 w-5" />}
          />
          <StatCard
            loading={loading}
            label="Research Notes"
            value={notes.length}
            icon={<NotebookPen className="h-5 w-5" />}
          />
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <ChartCard
            title="Research Activity"
            loading={loading}
            empty={researchData.activity_series.length === 0}
          >
            <ActivityLineChart
              data={researchData.activity_series}
              xKey="date"
              series={[{ key: 'queries', label: 'Questions', color: '#16A34A' }]}
            />
          </ChartCard>

          <ChartCard
            title="Document Upload Statistics"
            loading={loading}
            empty={researchData.document_stats.daily_uploads.length === 0}
          >
            <ComparisonBarChart
              data={researchData.document_stats.daily_uploads}
              xKey="date"
              bars={[{ key: 'uploads', label: 'Documents', color: '#16A34A' }]}
            />
          </ChartCard>

          <ChartCard
            title="Library Formats"
            loading={loading}
            empty={researchData.document_stats.by_type.length === 0}
          >
            <DistributionPieChart
              data={researchData.document_stats.by_type.map((d) => ({
                name: d.type,
                value: d.count,
              }))}
            />
          </ChartCard>
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          {/* Research Notes */}
          <Card className="p-5 lg:col-span-6">
            <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
              <NotebookPen className="h-4 w-4 text-[#16A34A]" /> Research Notes
            </h2>
            <form onSubmit={handleAddNote} className="mb-4 space-y-2.5">
              <input
                type="text"
                required
                value={noteTitle}
                onChange={(e) => setNoteTitle(e.target.value)}
                placeholder="Note title..."
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <textarea
                rows={2}
                required
                value={noteContent}
                onChange={(e) => setNoteContent(e.target.value)}
                placeholder="Capture insights, key quotes, or follow-up hypotheses..."
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <Button type="submit" size="sm">
                <Plus className="h-3.5 w-3.5" /> Save Note
              </Button>
            </form>
            <div className="max-h-60 space-y-2 overflow-y-auto">
              {notes.map((n) => (
                <div key={n.id} className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-900">{n.title}</span>
                    <button
                      onClick={() => handleDeleteNote(n.id)}
                      className="text-slate-400 hover:text-red-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <p className="mt-1 whitespace-pre-wrap text-slate-600">{n.content}</p>
                </div>
              ))}
            </div>
          </Card>

          {/* Most Frequently Accessed Docs + Saved Conversations */}
          <div className="space-y-6 lg:col-span-6">
            <Card className="p-5">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">
                Most Frequently Accessed Documents
              </h2>
              {researchData.document_stats.top_accessed.length === 0 ? (
                <p className="text-xs text-slate-400">Upload and query documents to track usage.</p>
              ) : (
                <div className="space-y-2">
                  {researchData.document_stats.top_accessed.map((d) => (
                    <div
                      key={d.id}
                      className="flex items-center justify-between rounded-lg border border-slate-100 bg-[#F8FAFC] px-3 py-2 text-xs"
                    >
                      <span className="font-medium text-slate-800">{d.title}</span>
                      <Badge tone="green">{d.access_count} retrievals</Badge>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-5">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">Saved Conversations</h2>
              {savedConvs.length === 0 ? (
                <p className="text-xs text-slate-400">
                  Bookmark conversations in the AI Workspace to keep quick access here.
                </p>
              ) : (
                <div className="space-y-2">
                  {savedConvs.map((c) => (
                    <Link
                      key={c.id}
                      to="/workspace"
                      className="block rounded-lg border border-slate-100 bg-[#ECFDF5]/50 px-3 py-2 text-xs font-medium text-[#14532D] hover:bg-[#ECFDF5]"
                    >
                      {c.title}
                    </Link>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};
