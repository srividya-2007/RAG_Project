import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Bookmark,
  CheckCircle2,
  Copy,
  FilePlus2,
  FileText,
  History,
  Paperclip,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { api, getApiErrorMessage } from '../services/api';
import { useWebSocket } from '../context/WebSocketContext';
import { useToast } from '../context/ToastContext';
import {
  AIStatusSummary,
  ConversationItem,
  DocumentItem,
  ResearchMode,
  ResearchTaskItem,
} from '../types';
import { Badge, Button, Card, EmptyState, cn } from '../components/ui';
import { ConfigurationBanner } from '../components/agents/ConfigurationBanner';
import { LiveAgentWorkflowPanel } from '../components/agents/LiveAgentWorkflowPanel';

const MODES: Array<{ id: ResearchMode; label: string; desc: string }> = [
  { id: 'quick', label: 'Quick Research', desc: 'Fast RAG + optional search' },
  { id: 'deep', label: 'Deep Research', desc: 'Parallel web + docs + full report' },
  { id: 'document', label: 'Document Research', desc: 'Strict ChromaDB document RAG' },
  { id: 'comparative', label: 'Comparative Analysis', desc: 'Multi-source pattern & contrast' },
  { id: 'fact_verification', label: 'Fact Verification', desc: 'Claim-by-claim evidence check' },
];

export const ResearchWorkspacePage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialTaskId = searchParams.get('task');
  const { subscribeTaskUpdates } = useWebSocket();
  const { addToast } = useToast();

  const [aiStatus, setAiStatus] = useState<AIStatusSummary | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [activeConversation, setActiveConversation] = useState<ConversationItem | null>(null);
  const [activeTask, setActiveTask] = useState<ResearchTaskItem | null>(null);

  const [query, setQuery] = useState('');
  const [mode, setMode] = useState<ResearchMode>('deep');
  const [category, setCategory] = useState('general');
  const [attachedDocs, setAttachedDocs] = useState<string[]>([]);
  const [useMemory, setUseMemory] = useState(true);
  const [generateReport, setGenerateReport] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [showAttachments, setShowAttachments] = useState(false);

  const loadWorkspaceContext = useCallback(async () => {
    try {
      const [statusRes, docsRes, convRes] = await Promise.all([
        api.get<AIStatusSummary>('/system/ai-status'),
        api.get<DocumentItem[]>('/documents'),
        api.get<ConversationItem[]>('/research/conversations/list'),
      ]);
      setAiStatus(statusRes.data);
      setDocuments(docsRes.data.filter((d) => d.status === 'indexed'));
      setConversations(convRes.data);
    } catch {
      // ignore
    }
  }, []);

  const fetchTaskStatus = useCallback(async (taskId: string) => {
    try {
      const res = await api.get<ResearchTaskItem>(`/agents/status/${taskId}`);
      setActiveTask(res.data);
      if (['completed', 'failed', 'cancelled'].includes(res.data.status)) {
        const convRes = await api.get<ConversationItem[]>('/research/conversations/list');
        setConversations(convRes.data);
        if (res.data.conversation_id) {
          const found = convRes.data.find((c) => c.id === res.data.conversation_id);
          if (found) setActiveConversation(found);
        }
      }
      return res.data;
    } catch {
      return null;
    }
  }, []);

  useEffect(() => {
    loadWorkspaceContext();
  }, [loadWorkspaceContext]);

  useEffect(() => {
    if (initialTaskId) {
      fetchTaskStatus(initialTaskId);
    }
  }, [initialTaskId, fetchTaskStatus]);

  // Live WebSocket + fallback polling while active task is running
  useEffect(() => {
    if (!activeTask || ['completed', 'failed', 'cancelled'].includes(activeTask.status)) {
      return;
    }
    const unsub = subscribeTaskUpdates(activeTask.id, () => {
      fetchTaskStatus(activeTask.id);
    });
    const timer = setInterval(() => {
      fetchTaskStatus(activeTask.id);
    }, 1800);

    return () => {
      unsub();
      clearInterval(timer);
    };
  }, [activeTask, subscribeTaskUpdates, fetchTaskStatus]);

  const handleSubmitQuery = async (e?: React.FormEvent, overrideQuery?: string) => {
    e?.preventDefault();
    const q = (overrideQuery ?? query).trim();
    if (q.length < 3) return;
    setSubmitting(true);
    try {
      const res = await api.post<ResearchTaskItem>('/research/query', {
        query: q,
        mode,
        category,
        conversation_id: activeConversation?.id || null,
        document_ids: attachedDocs,
        use_memory: useMemory,
        generate_report: generateReport,
      });
      setActiveTask(res.data);
      if (!overrideQuery) setQuery('');
      addToast({ type: 'info', title: 'Multi-agent workflow started', message: `Mode: ${mode}` });
    } catch (err) {
      addToast({ type: 'error', title: 'Query failed', message: getApiErrorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelTask = async (taskId: string) => {
    try {
      await api.post(`/agents/cancel/${taskId}`);
      addToast({ type: 'warning', title: 'Cancellation requested' });
      fetchTaskStatus(taskId);
    } catch (err) {
      addToast({ type: 'error', title: 'Cancel failed', message: getApiErrorMessage(err) });
    }
  };

  const toggleSaveConversation = async (conv: ConversationItem) => {
    try {
      await api.put(`/research/conversations/${conv.id}/save?is_saved=${!conv.is_saved}`);
      setActiveConversation({ ...conv, is_saved: !conv.is_saved });
      loadWorkspaceContext();
      addToast({ type: 'success', title: conv.is_saved ? 'Removed from saved' : 'Conversation saved' });
    } catch (err) {
      addToast({ type: 'error', title: 'Failed', message: getApiErrorMessage(err) });
    }
  };

  const handleCreateReportFromTask = async () => {
    if (!activeTask) return;
    try {
      const res = await api.post('/reports', {
        title: `Report: ${activeTask.title}`,
        research_task_id: activeTask.id,
        research_question: activeTask.query,
        executive_summary: activeTask.result_summary || '',
        methodology: `LangGraph ${activeTask.mode} multi-agent workflow`,
      });
      addToast({ type: 'success', title: 'Report saved', message: 'Available in Research Reports.' });
      return res.data;
    } catch (err) {
      addToast({ type: 'error', title: 'Report creation failed', message: getApiErrorMessage(err) });
    }
  };

  const copyText = (txt: string) => {
    navigator.clipboard.writeText(txt);
    addToast({ type: 'success', title: 'Copied to clipboard' });
  };

  return (
    <DashboardLayout>
      <div className="space-y-4">
        <ConfigurationBanner status={aiStatus} />

        <div className="grid gap-5 lg:grid-cols-12">
          {/* Left: Conversation History */}
          <Card className="flex flex-col p-4 lg:col-span-3">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-600">
                <History className="h-4 w-4 text-[#16A34A]" /> Conversations
              </div>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  setActiveConversation(null);
                  setActiveTask(null);
                }}
              >
                New
              </Button>
            </div>
            <div className="max-h-[600px] flex-1 space-y-2 overflow-y-auto">
              {conversations.length === 0 ? (
                <p className="py-8 text-center text-xs text-slate-400">
                  No conversations yet. Submit a research query to start.
                </p>
              ) : (
                conversations.map((c) => (
                  <button
                    key={c.id}
                    onClick={() => setActiveConversation(c)}
                    className={cn(
                      'w-full rounded-lg border p-2.5 text-left text-xs transition-colors',
                      activeConversation?.id === c.id
                        ? 'border-[#16A34A] bg-[#ECFDF5] text-[#14532D]'
                        : 'border-slate-100 bg-white hover:bg-slate-50'
                    )}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="truncate font-semibold">{c.title}</span>
                      {c.is_saved && <Bookmark className="h-3 w-3 shrink-0 text-[#16A34A]" />}
                    </div>
                    <p className="mt-0.5 text-[10px] text-slate-400">
                      {c.mode} • {c.messages.length} msg(s)
                    </p>
                  </button>
                ))
              )}
            </div>
          </Card>

          {/* Center & Right: Active Research Thread & Live Agent Pipeline */}
          <div className="space-y-4 lg:col-span-9">
            <LiveAgentWorkflowPanel task={activeTask} onCancel={handleCancelTask} />

            {/* Research Mode Selector & Input Card */}
            <Card className="p-5">
              <div className="mb-3 flex flex-wrap gap-2">
                {MODES.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setMode(m.id)}
                    className={cn(
                      'rounded-lg border px-3 py-1.5 text-left text-xs transition-colors',
                      mode === m.id
                        ? 'border-[#16A34A] bg-[#ECFDF5] font-semibold text-[#14532D]'
                        : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                    )}
                  >
                    <div>{m.label}</div>
                  </button>
                ))}
              </div>

              <form onSubmit={handleSubmitQuery} className="space-y-3">
                <textarea
                  rows={3}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Ask a complex research question, compare documents, or request claim verification..."
                  className="w-full rounded-xl border border-slate-300 p-3 text-sm focus:border-[#16A34A] focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />

                {showAttachments && (
                  <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-3">
                    <p className="mb-2 text-xs font-semibold text-slate-700">
                      Scope retrieval to specific indexed documents (leave unchecked to search all accessible):
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {documents.length === 0 ? (
                        <span className="text-xs text-slate-400">No indexed documents yet.</span>
                      ) : (
                        documents.map((doc) => {
                          const selected = attachedDocs.includes(doc.id);
                          return (
                            <button
                              key={doc.id}
                              type="button"
                              onClick={() =>
                                setAttachedDocs((prev) =>
                                  selected ? prev.filter((id) => id !== doc.id) : [...prev, doc.id]
                                )
                              }
                              className={cn(
                                'rounded-full border px-3 py-1 text-xs',
                                selected
                                  ? 'border-[#16A34A] bg-[#16A34A] text-white'
                                  : 'border-slate-300 bg-white text-slate-700'
                              )}
                            >
                              {doc.title} ({doc.file_type})
                            </button>
                          );
                        })
                      )}
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setShowAttachments((v) => !v)}
                    >
                      <Paperclip className="h-3.5 w-3.5" />
                      Attach Docs {attachedDocs.length > 0 ? `(${attachedDocs.length})` : ''}
                    </Button>
                    <select
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="general">General Research</option>
                      <option value="market_intelligence">Market Intelligence</option>
                      <option value="technical_audit">Technical Audit</option>
                      <option value="financial_analysis">Financial Analysis</option>
                      <option value="policy_compliance">Policy & Compliance</option>
                    </select>
                    <label className="flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={useMemory}
                        onChange={(e) => setUseMemory(e.target.checked)}
                        className="rounded text-[#16A34A]"
                      />
                      Use Memory
                    </label>
                    <label className="flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={generateReport}
                        onChange={(e) => setGenerateReport(e.target.checked)}
                        className="rounded text-[#16A34A]"
                      />
                      Auto-Create Report
                    </label>
                  </div>

                  <Button type="submit" loading={submitting}>
                    <Send className="h-4 w-4" /> Run Multi-Agent Research
                  </Button>
                </div>
              </form>
            </Card>

            {/* Conversation Messages / Latest Task Result */}
            {activeConversation ? (
              <Card className="p-5">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div>
                    <h2 className="text-sm font-bold text-slate-900">{activeConversation.title}</h2>
                    <p className="text-xs text-slate-400">Mode: {activeConversation.mode}</p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => toggleSaveConversation(activeConversation)}
                  >
                    <Bookmark className="h-3.5 w-3.5" />
                    {activeConversation.is_saved ? 'Saved' : 'Save Research'}
                  </Button>
                </div>

                <div className="space-y-4">
                  {activeConversation.messages.map((m) => (
                    <div
                      key={m.id}
                      className={cn(
                        'rounded-xl border p-4',
                        m.role === 'user'
                          ? 'border-emerald-200 bg-[#ECFDF5]/60'
                          : 'border-slate-200 bg-white'
                      )}
                    >
                      <div className="mb-2 flex items-center justify-between text-xs">
                        <Badge tone={m.role === 'user' ? 'darkGreen' : 'green'}>
                          {m.role === 'user' ? 'Research Query' : 'Multi-Agent Response'}
                        </Badge>
                        {m.role === 'assistant' && (
                          <div className="flex items-center gap-2">
                            <button
                              onClick={() => copyText(m.content)}
                              className="inline-flex items-center gap-1 text-slate-500 hover:text-[#16A34A]"
                            >
                              <Copy className="h-3.5 w-3.5" /> Copy
                            </button>
                            {activeTask && (
                              <>
                                <button
                                  onClick={() => handleSubmitQuery(undefined, activeTask.query)}
                                  className="inline-flex items-center gap-1 text-slate-500 hover:text-[#16A34A]"
                                >
                                  <RefreshCw className="h-3.5 w-3.5" /> Regenerate
                                </button>
                                <button
                                  onClick={handleCreateReportFromTask}
                                  className="inline-flex items-center gap-1 text-[#16A34A] font-medium hover:underline"
                                >
                                  <FilePlus2 className="h-3.5 w-3.5" /> Save as Report
                                </button>
                              </>
                            )}
                          </div>
                        )}
                      </div>
                      <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800">
                        {m.content}
                      </div>

                      {m.citations_json && m.citations_json.length > 0 && (
                        <div className="mt-4 border-t border-slate-100 pt-3">
                          <p className="mb-2 text-xs font-semibold text-[#14532D]">
                            Source Citations ({m.citations_json.length})
                          </p>
                          <div className="grid gap-2 sm:grid-cols-2">
                            {m.citations_json.map((c, idx) => (
                              <div
                                key={idx}
                                className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-2.5 text-xs"
                              >
                                <div className="flex items-center justify-between gap-2">
                                  <span className="inline-flex items-center gap-1 font-semibold text-slate-900">
                                    <FileText className="h-3.5 w-3.5 text-[#16A34A]" />
                                    {c.title}
                                  </span>
                                  <Badge tone="green">Score {Number(c.relevance_score || 0).toFixed(2)}</Badge>
                                </div>
                                <p className="mt-0.5 text-[11px] text-slate-500">
                                  {c.url || c.page_or_section || c.source_type}
                                </p>
                                <p className="mt-1 line-clamp-3 text-[11px] text-slate-600">
                                  {c.excerpt}
                                </p>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </Card>
            ) : activeTask && activeTask.status === 'completed' ? (
              <Card className="p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-[#16A34A]" />
                    <h3 className="text-sm font-bold text-slate-900">{activeTask.title}</h3>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone="green">
                      <ShieldCheck className="h-3 w-3" /> {activeTask.verification_status}
                    </Badge>
                    <Button size="sm" variant="secondary" onClick={handleCreateReportFromTask}>
                      <FilePlus2 className="h-3.5 w-3.5" /> Export to Report
                    </Button>
                  </div>
                </div>
                <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800">
                  {activeTask.result_summary}
                </div>
                {activeTask.verification_summary_json?.claims &&
                  activeTask.verification_summary_json.claims.length > 0 && (
                    <div className="mt-4 rounded-xl border border-emerald-200 bg-[#ECFDF5]/50 p-3">
                      <p className="mb-2 text-xs font-semibold text-[#14532D]">
                        Fact-Checking Agent Verification
                      </p>
                      <div className="space-y-1.5">
                        {activeTask.verification_summary_json.claims.map((cl, i) => (
                          <div key={i} className="flex items-start gap-2 text-xs">
                            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#16A34A]" />
                            <div>
                              <span className="font-semibold uppercase text-[#14532D]">
                                [{cl.status}]
                              </span>{' '}
                              <span className="text-slate-700">{cl.claim}</span>
                              {cl.notes && <p className="text-[11px] text-slate-500">{cl.notes}</p>}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
              </Card>
            ) : !activeTask ? (
              <EmptyState
                title="AI Multi-Agent Research Workspace"
                description="Select a research mode above, attach indexed documents if desired, and launch a LangGraph multi-agent investigation with live execution tracking and verified citations."
              />
            ) : null}
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};
