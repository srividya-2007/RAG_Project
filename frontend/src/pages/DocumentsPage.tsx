import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Eye, FileText, Search, Trash2, Upload } from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { api, getApiErrorMessage } from '../services/api';
import { useToast } from '../context/ToastContext';
import { DocumentItem, DocumentSearchResponse } from '../types';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Modal,
  Skeleton,
} from '../components/ui';

interface DocDetail extends DocumentItem {
  chunks: Array<{
    id: string;
    chunk_index: number;
    page_number?: number | null;
    section_title?: string | null;
    full_content: string;
    token_count: number;
  }>;
}

export const DocumentsPage: React.FC = () => {
  const [params] = useSearchParams();
  const { addToast } = useToast();

  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);

  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [accessScope, setAccessScope] = useState<'private' | 'team' | 'organization'>('private');

  const [ragQuery, setRagQuery] = useState(params.get('q') || '');
  const [searching, setSearching] = useState(false);
  const [searchResult, setSearchResult] = useState<DocumentSearchResponse | null>(null);

  const [inspectDoc, setInspectDoc] = useState<DocDetail | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DocumentItem | null>(null);

  const loadDocs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get<DocumentItem[]>('/documents');
      setDocs(res.data);
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to load documents', message: getApiErrorMessage(err) });
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadDocs();
  }, [loadDocs]);

  const runRagSearch = useCallback(
    async (q: string) => {
      if (q.trim().length < 2) return;
      setSearching(true);
      try {
        const res = await api.post<DocumentSearchResponse>('/documents/search', {
          query: q.trim(),
          top_k: 6,
          use_hybrid: true,
          answer_question: true,
        });
        setSearchResult(res.data);
      } catch (err) {
        addToast({ type: 'error', title: 'RAG search failed', message: getApiErrorMessage(err) });
      } finally {
        setSearching(false);
      }
    },
    [addToast]
  );

  useEffect(() => {
    const qParam = params.get('q');
    if (qParam) {
      setRagQuery(qParam);
      runRagSearch(qParam);
    }
  }, [params, runRagSearch]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    const form = new FormData();
    form.append('file', file);
    if (title.trim()) form.append('title', title.trim());
    form.append('access_scope', accessScope);

    try {
      await api.post('/documents/upload', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setFile(null);
      setTitle('');
      addToast({ type: 'success', title: 'Document indexed into ChromaDB' });
      loadDocs();
    } catch (err) {
      addToast({ type: 'error', title: 'Upload failed', message: getApiErrorMessage(err) });
    } finally {
      setUploading(false);
    }
  };

  const handleInspect = async (docId: string) => {
    try {
      const res = await api.get<DocDetail>(`/documents/${docId}`);
      setInspectDoc(res.data);
    } catch (err) {
      addToast({ type: 'error', title: 'Unable to load chunks', message: getApiErrorMessage(err) });
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/documents/${deleteTarget.id}`);
      addToast({ type: 'info', title: 'Document deleted from PostgreSQL & ChromaDB' });
      setDeleteTarget(null);
      loadDocs();
    } catch (err) {
      addToast({ type: 'error', title: 'Delete failed', message: getApiErrorMessage(err) });
    }
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Document Library & Hybrid RAG</h1>
          <p className="text-sm text-slate-500">
            Upload PDF, DOCX, TXT, or CSV documents into ChromaDB and run hybrid semantic + BM25 Q&amp;A.
          </p>
        </div>

        {/* Upload + Semantic RAG Grid */}
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="p-5 lg:col-span-5">
            <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
              <Upload className="h-4 w-4 text-[#16A34A]" /> Upload Document
            </h2>
            <form onSubmit={handleUpload} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Document Title (Optional)
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Q4 Security Compliance Audit"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Access Scope
                  </label>
                  <select
                    value={accessScope}
                    onChange={(e) =>
                      setAccessScope(e.target.value as 'private' | 'team' | 'organization')
                    }
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="private">Private (Only Me)</option>
                    <option value="organization">Organization-Wide</option>
                    <option value="team">Team Shared</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    File (.pdf, .docx, .txt, .csv)
                  </label>
                  <input
                    type="file"
                    required
                    accept=".pdf,.docx,.txt,.csv"
                    onChange={(e) => setFile(e.target.files?.[0] || null)}
                    className="w-full text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-[#ECFDF5] file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-[#14532D]"
                  />
                </div>
              </div>
              <Button type="submit" loading={uploading} disabled={!file} className="w-full">
                Extract, Embed &amp; Index Document
              </Button>
            </form>
          </Card>

          <Card className="p-5 lg:col-span-7">
            <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
              <Search className="h-4 w-4 text-[#16A34A]" /> Semantic RAG Search &amp; Question Answering
            </h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                runRagSearch(ragQuery);
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={ragQuery}
                onChange={(e) => setRagQuery(e.target.value)}
                placeholder="Ask a question across your indexed documents..."
                className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none"
              />
              <Button type="submit" loading={searching}>
                Search &amp; Answer
              </Button>
            </form>

            {searchResult && (
              <div className="mt-4 space-y-3">
                <div className="rounded-xl border border-emerald-200 bg-[#ECFDF5]/60 p-4">
                  <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase tracking-wide text-[#14532D]">
                      Grounded Answer ({searchResult.answer_mode})
                    </span>
                    <div className="flex gap-2 text-[11px]">
                      <Badge tone={searchResult.sufficient_evidence ? 'green' : 'amber'}>
                        {searchResult.sufficient_evidence ? 'Evidence Found' : 'Insufficient Evidence'}
                      </Badge>
                      <Badge tone="slate">
                        Max Score: {searchResult.retrieval_metrics.max_relevance.toFixed(2)}
                      </Badge>
                    </div>
                  </div>
                  <p className="whitespace-pre-wrap text-xs leading-relaxed text-slate-800">
                    {searchResult.grounded_answer}
                  </p>
                </div>

                {searchResult.hits.length > 0 && (
                  <div className="max-h-60 space-y-2 overflow-y-auto">
                    {searchResult.hits.map((h) => (
                      <div
                        key={h.chunk_id}
                        className="rounded-lg border border-slate-200 bg-white p-3 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900">
                            {h.filename} (
                            {h.page_number ? `Page ${h.page_number}` : h.section_title || 'Section'})
                          </span>
                          <Badge tone="green">Relevance {h.relevance_score.toFixed(2)}</Badge>
                        </div>
                        <p className="mt-1 text-slate-600">{h.excerpt}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>

        {/* Document Library Table */}
        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold text-slate-900">
            Indexed Documents ({docs.length})
          </h2>
          {loading ? (
            <Skeleton className="h-40 w-full" />
          ) : docs.length === 0 ? (
            <EmptyState
              title="No documents uploaded yet"
              description="Upload PDF, DOCX, TXT, or CSV files above to build your ChromaDB vector knowledge base."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 pr-4">Title &amp; File</th>
                    <th className="py-2 pr-4">Type</th>
                    <th className="py-2 pr-4">Chunks / Pages</th>
                    <th className="py-2 pr-4">Scope</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">Accesses</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {docs.map((d) => (
                    <tr key={d.id}>
                      <td className="py-3 pr-4">
                        <div className="flex items-center gap-2 font-semibold text-slate-900">
                          <FileText className="h-4 w-4 text-[#16A34A]" />
                          {d.title}
                        </div>
                        <p className="text-[11px] text-slate-400">{d.original_filename}</p>
                      </td>
                      <td className="py-3 pr-4 uppercase">{d.file_type}</td>
                      <td className="py-3 pr-4">
                        {d.chunk_count} chunks • {d.page_count} pg
                      </td>
                      <td className="py-3 pr-4">
                        <Badge tone="slate">{d.access_scope}</Badge>
                      </td>
                      <td className="py-3 pr-4">
                        <Badge
                          tone={
                            d.status === 'indexed'
                              ? 'green'
                              : d.status === 'failed'
                                ? 'red'
                                : 'amber'
                          }
                        >
                          {d.status}
                        </Badge>
                      </td>
                      <td className="py-3 pr-4">{d.access_count}</td>
                      <td className="py-3 text-right">
                        <div className="inline-flex gap-1.5">
                          <Button size="sm" variant="outline" onClick={() => handleInspect(d.id)}>
                            <Eye className="h-3.5 w-3.5" /> Chunks
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setDeleteTarget(d)}
                            className="text-red-600 hover:bg-red-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Modal
          open={Boolean(inspectDoc)}
          onClose={() => setInspectDoc(null)}
          title={inspectDoc ? `Extracted Chunks: ${inspectDoc.title}` : ''}
          maxWidth="max-w-2xl"
        >
          {inspectDoc && (
            <div className="space-y-3">
              {inspectDoc.chunks.map((c) => (
                <div key={c.id} className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-3 text-xs">
                  <div className="mb-1 flex items-center justify-between font-semibold text-[#14532D]">
                    <span>
                      Chunk #{c.chunk_index + 1} •{' '}
                      {c.page_number ? `Page ${c.page_number}` : c.section_title || 'Section'}
                    </span>
                    <span className="text-slate-400">~{c.token_count} tokens</span>
                  </div>
                  <p className="whitespace-pre-wrap text-slate-700">{c.full_content}</p>
                </div>
              ))}
            </div>
          )}
        </Modal>

        <Modal
          open={Boolean(deleteTarget)}
          onClose={() => setDeleteTarget(null)}
          title="Confirm Document Deletion"
        >
          <p className="text-sm text-slate-600">
            Delete <strong>{deleteTarget?.title}</strong>? This permanently removes the file,
            PostgreSQL metadata, and all ChromaDB vector embeddings.
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={handleDelete}>
              Delete Document
            </Button>
          </div>
        </Modal>
      </div>
    </DashboardLayout>
  );
};
