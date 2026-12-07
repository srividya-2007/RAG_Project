import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Download,
  Edit3,
  FileText,
  Plus,
  Share2,
  Trash2,
} from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { api, getApiErrorMessage } from '../services/api';
import { ReportItem } from '../types';
import { Badge, Button, Card, EmptyState, Modal, Skeleton } from '../components/ui';

export const ReportsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();

  const [reports, setReports] = useState<ReportItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<ReportItem | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newQuestion, setNewQuestion] = useState('');
  const [newSummary, setNewSummary] = useState('');
  const [newConclusion, setNewConclusion] = useState('');

  const [editTitleModal, setEditTitleModal] = useState<ReportItem | null>(null);
  const [editedTitle, setEditedTitle] = useState('');
  const [deleteTarget, setDeleteTarget] = useState<ReportItem | null>(null);

  const [shareTarget, setShareTarget] = useState<ReportItem | null>(null);
  const [orgMembers, setOrgMembers] = useState<Array<{ id: string; full_name: string; email: string }>>([]);
  const [shareUserId, setShareUserId] = useState('');

  const loadReports = useCallback(async () => {
    setLoading(true);
    try {
      const [repRes, memRes] = await Promise.all([
        api.get<ReportItem[]>('/reports'),
        api.get('/teams/org-members'),
      ]);
      setReports(repRes.data);
      setOrgMembers(memRes.data);
      if (repRes.data.length > 0 && !selected) {
        setSelected(repRes.data[0]);
      }
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to load reports', message: getApiErrorMessage(err) });
    } finally {
      setLoading(false);
    }
  }, [addToast, selected]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.post<ReportItem>('/reports', {
        title: newTitle,
        research_question: newQuestion,
        executive_summary: newSummary,
        conclusion: newConclusion,
      });
      setShowCreate(false);
      setNewTitle('');
      setNewQuestion('');
      setNewSummary('');
      setNewConclusion('');
      setSelected(res.data);
      addToast({ type: 'success', title: 'Report created' });
      loadReports();
    } catch (err) {
      addToast({ type: 'error', title: 'Create failed', message: getApiErrorMessage(err) });
    }
  };

  const handleRename = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editTitleModal) return;
    try {
      const res = await api.put<ReportItem>(`/reports/${editTitleModal.id}`, {
        title: editedTitle,
      });
      setEditTitleModal(null);
      setSelected(res.data);
      addToast({ type: 'success', title: 'Report title updated' });
      loadReports();
    } catch (err) {
      addToast({ type: 'error', title: 'Update failed', message: getApiErrorMessage(err) });
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/reports/${deleteTarget.id}`);
      if (selected?.id === deleteTarget.id) setSelected(null);
      setDeleteTarget(null);
      addToast({ type: 'info', title: 'Report deleted' });
      loadReports();
    } catch (err) {
      addToast({ type: 'error', title: 'Delete failed', message: getApiErrorMessage(err) });
    }
  };

  const handleDownload = async (report: ReportItem, format: 'pdf' | 'docx') => {
    try {
      const res = await api.get(`/reports/${report.id}/export?format=${format}`, {
        responseType: 'blob',
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${report.title.replace(/[^a-z0-9]+/gi, '_')}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      addToast({ type: 'error', title: 'Export failed', message: getApiErrorMessage(err) });
    }
  };

  const handleShare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!shareTarget || !shareUserId) return;
    try {
      await api.post(`/reports/${shareTarget.id}/share`, {
        shared_with_user_id: shareUserId,
        permission: 'view',
      });
      setShareTarget(null);
      addToast({ type: 'success', title: 'Report shared with team member' });
    } catch (err) {
      addToast({ type: 'error', title: 'Share failed', message: getApiErrorMessage(err) });
    }
  };

  const handleApprove = async (report: ReportItem, decision: 'approved' | 'rejected') => {
    try {
      const res = await api.post<ReportItem>(`/reports/${report.id}/review`, {
        decision,
        review_notes: `Reviewed via Reports Center (${decision})`,
      });
      setSelected(res.data);
      addToast({ type: 'success', title: `Report ${decision}` });
      loadReports();
    } catch (err) {
      addToast({ type: 'error', title: 'Review failed', message: getApiErrorMessage(err) });
    }
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Research Reports</h1>
            <p className="text-sm text-slate-500">
              Review structured reports, share with authorized team members, and export PDF or DOCX.
            </p>
          </div>
          <Button onClick={() => setShowCreate(true)}>
            <Plus className="h-4 w-4" /> New Report
          </Button>
        </div>

        {loading ? (
          <Skeleton className="h-64 w-full" />
        ) : reports.length === 0 ? (
          <EmptyState
            title="No reports yet"
            description="Generate a report automatically from Deep Research or create a structured report here."
            action={<Button onClick={() => setShowCreate(true)}>Create First Report</Button>}
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="p-4 lg:col-span-4">
              <h2 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-500">
                Available Reports ({reports.length})
              </h2>
              <div className="space-y-2">
                {reports.map((r) => (
                  <button
                    key={r.id}
                    onClick={() => setSelected(r)}
                    className={`w-full rounded-xl border p-3 text-left text-xs transition-colors ${
                      selected?.id === r.id
                        ? 'border-[#16A34A] bg-[#ECFDF5]'
                        : 'border-slate-200 bg-white hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-semibold text-slate-900">{r.title}</span>
                      <Badge
                        tone={
                          r.status === 'approved'
                            ? 'green'
                            : r.status === 'rejected'
                              ? 'red'
                              : 'slate'
                        }
                      >
                        {r.status}
                      </Badge>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-400">
                      {new Date(r.created_at).toLocaleDateString()} • {r.sources.length} source(s)
                    </p>
                  </button>
                ))}
              </div>
            </Card>

            {selected && (
              <Card className="p-6 lg:col-span-8">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <FileText className="h-5 w-5 text-[#16A34A]" />
                      <h2 className="text-lg font-bold text-slate-900">{selected.title}</h2>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <Badge tone={selected.status === 'approved' ? 'green' : 'slate'}>
                        Status: {selected.status}
                      </Badge>
                      <Badge tone="green">Quality: {selected.quality_score.toFixed(1)}/100</Badge>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setEditTitleModal(selected);
                        setEditedTitle(selected.title);
                      }}
                    >
                      <Edit3 className="h-3.5 w-3.5" /> Edit Title
                    </Button>
                    {hasPermission('reports:share') && (
                      <Button size="sm" variant="outline" onClick={() => setShareTarget(selected)}>
                        <Share2 className="h-3.5 w-3.5" /> Share
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => handleDownload(selected, 'pdf')}
                    >
                      <Download className="h-3.5 w-3.5" /> PDF
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => handleDownload(selected, 'docx')}
                    >
                      <Download className="h-3.5 w-3.5" /> DOCX
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-red-600"
                      onClick={() => setDeleteTarget(selected)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>

                {hasPermission('reports:approve') && selected.status !== 'approved' && (
                  <div className="mt-4 flex items-center justify-between rounded-xl border border-emerald-200 bg-[#ECFDF5]/60 p-3 text-xs">
                    <span className="font-medium text-[#14532D]">
                      Manager / Admin Review Required
                    </span>
                    <div className="flex gap-2">
                      <Button size="sm" onClick={() => handleApprove(selected, 'approved')}>
                        <CheckCircle2 className="h-3.5 w-3.5" /> Approve Report
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleApprove(selected, 'rejected')}
                      >
                        Request Revision
                      </Button>
                    </div>
                  </div>
                )}

                <div className="mt-5 space-y-4 text-sm">
                  {selected.research_question && (
                    <div>
                      <h3 className="text-xs font-bold uppercase text-[#14532D]">Research Question</h3>
                      <p className="mt-1 text-slate-700">{selected.research_question}</p>
                    </div>
                  )}
                  {selected.executive_summary && (
                    <div>
                      <h3 className="text-xs font-bold uppercase text-[#14532D]">Executive Summary</h3>
                      <p className="mt-1 whitespace-pre-wrap text-slate-700">
                        {selected.executive_summary}
                      </p>
                    </div>
                  )}
                  {selected.methodology && (
                    <div>
                      <h3 className="text-xs font-bold uppercase text-[#14532D]">Methodology</h3>
                      <p className="mt-1 text-slate-700">{selected.methodology}</p>
                    </div>
                  )}
                  {selected.key_findings_json.length > 0 && (
                    <div>
                      <h3 className="text-xs font-bold uppercase text-[#14532D]">Key Findings</h3>
                      <ul className="mt-1 list-disc space-y-1 pl-5 text-slate-700">
                        {selected.key_findings_json.map((f, i) => (
                          <li key={i}>{String(f)}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {selected.analysis_text && (
                    <div>
                      <h3 className="text-xs font-bold uppercase text-[#14532D]">Analysis</h3>
                      <p className="mt-1 text-slate-700">{selected.analysis_text}</p>
                    </div>
                  )}
                  {selected.limitations && (
                    <div>
                      <h3 className="text-xs font-bold uppercase text-[#14532D]">Limitations</h3>
                      <p className="mt-1 text-slate-700">{selected.limitations}</p>
                    </div>
                  )}
                  {selected.conclusion && (
                    <div>
                      <h3 className="text-xs font-bold uppercase text-[#14532D]">Conclusion</h3>
                      <p className="mt-1 text-slate-700">{selected.conclusion}</p>
                    </div>
                  )}
                  {selected.sources.length > 0 && (
                    <div>
                      <h3 className="text-xs font-bold uppercase text-[#14532D]">
                        References ({selected.sources.length})
                      </h3>
                      <div className="mt-2 space-y-2">
                        {selected.sources.map((src) => (
                          <div
                            key={src.id}
                            className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-2.5 text-xs"
                          >
                            <span className="font-semibold text-slate-900">{src.title}</span>{' '}
                            <span className="text-slate-500">
                              ({src.url || src.page_or_section || src.source_type})
                            </span>
                            {src.excerpt && <p className="mt-1 text-slate-600">{src.excerpt}</p>}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </Card>
            )}
          </div>
        )}

        <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Research Report">
          <form onSubmit={handleCreate} className="space-y-3">
            <input
              type="text"
              required
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Report Title"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              value={newQuestion}
              onChange={(e) => setNewQuestion(e.target.value)}
              placeholder="Research Question"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <textarea
              rows={3}
              value={newSummary}
              onChange={(e) => setNewSummary(e.target.value)}
              placeholder="Executive Summary"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <textarea
              rows={2}
              value={newConclusion}
              onChange={(e) => setNewConclusion(e.target.value)}
              placeholder="Conclusion"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <Button type="submit" className="w-full">
              Save Report
            </Button>
          </form>
        </Modal>

        <Modal
          open={Boolean(editTitleModal)}
          onClose={() => setEditTitleModal(null)}
          title="Edit Report Title"
        >
          <form onSubmit={handleRename} className="space-y-3">
            <input
              type="text"
              required
              value={editedTitle}
              onChange={(e) => setEditedTitle(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <Button type="submit" className="w-full">
              Update Title
            </Button>
          </form>
        </Modal>

        <Modal
          open={Boolean(shareTarget)}
          onClose={() => setShareTarget(null)}
          title="Share Report"
        >
          <form onSubmit={handleShare} className="space-y-3">
            <label className="block text-xs font-semibold text-slate-700">
              Select Organization Member
            </label>
            <select
              required
              value={shareUserId}
              onChange={(e) => setShareUserId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">Choose member...</option>
              {orgMembers.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.full_name} ({m.email})
                </option>
              ))}
            </select>
            <Button type="submit" className="w-full">
              Grant View Access
            </Button>
          </form>
        </Modal>

        <Modal
          open={Boolean(deleteTarget)}
          onClose={() => setDeleteTarget(null)}
          title="Delete Report?"
        >
          <p className="text-sm text-slate-600">
            Permanently delete report <strong>{deleteTarget?.title}</strong>?
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={handleDelete}>
              Confirm Delete
            </Button>
          </div>
        </Modal>
      </div>
    </DashboardLayout>
  );
};
