import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Key, Server, Sliders } from 'lucide-react';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { api, getApiErrorMessage } from '../services/api';
import { AIStatusSummary } from '../types';
import { Badge, Button, Card, Skeleton } from '../components/ui';

export const ConfigurationPage: React.FC = () => {
  const { hasRole } = useAuth();
  const { addToast } = useToast();
  const isAdmin = hasRole('administrator');

  const [loading, setLoading] = useState(true);
  const [status, setStatus] = useState<AIStatusSummary | null>(null);

  const [llmProvider, setLlmProvider] = useState('openai');
  const [llmModel, setLlmModel] = useState('gpt-4o-mini');
  const [searchProvider, setSearchProvider] = useState('tavily');
  const [allowDev, setAllowDev] = useState(true);
  const [chunkSize, setChunkSize] = useState(750);
  const [chunkOverlap, setChunkOverlap] = useState(120);
  const [saving, setSaving] = useState(false);

  const [testResult, setTestResult] = useState<string | null>(null);

  const loadConfig = useCallback(async () => {
    setLoading(true);
    try {
      const endpoint = isAdmin ? '/admin/config' : '/system/ai-status';
      const res = await api.get(endpoint);
      setStatus(res.data);
      if (res.data.ai) {
        setLlmProvider(res.data.ai.llm_provider);
        setLlmModel(res.data.ai.llm_model);
        setSearchProvider(res.data.ai.web_search_provider);
        setAllowDev(res.data.ai.allow_dev_extractive_mode);
      }
      if (res.data.rag) {
        setChunkSize(res.data.rag.chunk_size || 750);
        setChunkOverlap(res.data.rag.chunk_overlap || 120);
      }
    } catch (err) {
      addToast({ type: 'error', title: 'Config fetch failed', message: getApiErrorMessage(err) });
    } finally {
      setLoading(false);
    }
  }, [isAdmin, addToast]);

  useEffect(() => {
    loadConfig();
  }, [loadConfig]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isAdmin) return;
    setSaving(true);
    try {
      await api.put('/admin/config', {
        llm_provider: llmProvider,
        llm_model: llmModel,
        web_search_provider: searchProvider,
        allow_dev_extractive_mode: allowDev,
        chunk_size: chunkSize,
        chunk_overlap: chunkOverlap,
      });
      addToast({ type: 'success', title: 'Configuration updated' });
      loadConfig();
    } catch (err) {
      addToast({ type: 'error', title: 'Save failed', message: getApiErrorMessage(err) });
    } finally {
      setSaving(false);
    }
  };

  const runTest = async (kind: 'llm' | 'search') => {
    try {
      const res = await api.post(`/admin/config/test-${kind}`);
      setTestResult(JSON.stringify(res.data, null, 2));
      addToast({
        type: res.data.ok ? 'success' : 'warning',
        title: res.data.ok ? `${kind.toUpperCase()} Connected` : `${kind.toUpperCase()} Not Ready`,
        message: res.data.error || res.data.reply,
      });
    } catch (err) {
      addToast({ type: 'error', title: 'Connectivity check failed', message: getApiErrorMessage(err) });
    }
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            AI Providers &amp; Environment Configuration
          </h1>
          <p className="text-sm text-slate-500">
            API secrets remain strictly in server-side environment variables and are never exposed to
            the browser.
          </p>
        </div>

        {loading ? (
          <Skeleton className="h-52 w-full" />
        ) : (
          <>
            {/* Missing / Active Env Vars Diagnostic */}
            <Card className="p-6">
              <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
                <Key className="h-4 w-4 text-[#16A34A]" /> Environment Variable Readiness
              </h2>
              <div className="grid gap-3 md:grid-cols-2">
                <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-900">
                      LLM Provider ({status?.ai.llm_provider})
                    </span>
                    <Badge tone={status?.ai.llm_configured ? 'green' : 'amber'}>
                      {status?.ai.llm_configured ? (
                        <>
                          <CheckCircle2 className="h-3 w-3" /> Key Configured
                        </>
                      ) : (
                        <>
                          <AlertTriangle className="h-3 w-3" /> Key Missing
                        </>
                      )}
                    </Badge>
                  </div>
                  <p className="mt-1.5 text-slate-600">
                    Active model: <code>{status?.ai.llm_model}</code>. Set{' '}
                    <code>OPENAI_API_KEY</code>, <code>GEMINI_API_KEY</code>,{' '}
                    <code>ANTHROPIC_API_KEY</code>, or{' '}
                    <code>OPENAI_COMPATIBLE_API_KEY</code> + <code>OPENAI_COMPATIBLE_BASE_URL</code>{' '}
                    in <code>.env</code>.
                  </p>
                </div>

                <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-900">
                      Web Search ({status?.ai.web_search_provider})
                    </span>
                    <Badge tone={status?.ai.web_search_configured ? 'green' : 'amber'}>
                      {status?.ai.web_search_configured ? 'Key Configured' : 'Key Missing'}
                    </Badge>
                  </div>
                  <p className="mt-1.5 text-slate-600">
                    Set <code>TAVILY_API_KEY</code>, <code>SERPER_API_KEY</code>, or{' '}
                    <code>BRAVE_SEARCH_API_KEY</code> in server environment variables.
                  </p>
                </div>
              </div>

              {status && status.missing_env_vars.length > 0 && (
                <div className="mt-4 space-y-2">
                  {status.missing_env_vars.map((m) => (
                    <div
                      key={m.component}
                      className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-900"
                    >
                      <p className="font-semibold">
                        {m.component} — Required env var: <code>{m.required_env_var}</code>
                      </p>
                      <p className="mt-0.5 text-amber-800">{m.impact}</p>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            {/* Admin Editable Runtime Provider / RAG Tuning */}
            <Card className="p-6">
              <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-[#14532D]">
                <Sliders className="h-4 w-4 text-[#16A34A]" /> Runtime Provider &amp; RAG Pipeline
                Settings
              </h2>
              <form onSubmit={handleSave} className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-3">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      LLM Provider
                    </label>
                    <select
                      disabled={!isAdmin}
                      value={llmProvider}
                      onChange={(e) => setLlmProvider(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm disabled:bg-slate-50"
                    >
                      <option value="openai">OpenAI</option>
                      <option value="gemini">Google Gemini</option>
                      <option value="anthropic">Anthropic Claude</option>
                      <option value="openai_compatible">OpenAI-Compatible</option>
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Model Name
                    </label>
                    <input
                      type="text"
                      disabled={!isAdmin}
                      value={llmModel}
                      onChange={(e) => setLlmModel(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Web Search Provider
                    </label>
                    <select
                      disabled={!isAdmin}
                      value={searchProvider}
                      onChange={(e) => setSearchProvider(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm disabled:bg-slate-50"
                    >
                      <option value="tavily">Tavily Search</option>
                      <option value="serper">Serper Google</option>
                      <option value="brave">Brave Search</option>
                    </select>
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      RAG Chunk Size (chars)
                    </label>
                    <input
                      type="number"
                      min={200}
                      max={2000}
                      disabled={!isAdmin}
                      value={chunkSize}
                      onChange={(e) => setChunkSize(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      RAG Chunk Overlap (chars)
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={400}
                      disabled={!isAdmin}
                      value={chunkOverlap}
                      onChange={(e) => setChunkOverlap(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                    />
                  </div>
                </div>

                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    disabled={!isAdmin}
                    checked={allowDev}
                    onChange={(e) => setAllowDev(e.target.checked)}
                    className="rounded text-[#16A34A]"
                  />
                  Allow Development Extractive Mode (runs ChromaDB RAG &amp; workflow orchestration
                  transparently without synthetic LLM text when keys are absent)
                </label>

                {isAdmin ? (
                  <div className="flex flex-wrap gap-2">
                    <Button type="submit" loading={saving}>
                      Save Configuration
                    </Button>
                    <Button type="button" variant="outline" onClick={() => runTest('llm')}>
                      <Server className="h-3.5 w-3.5" /> Test LLM Connection
                    </Button>
                    <Button type="button" variant="outline" onClick={() => runTest('search')}>
                      <Server className="h-3.5 w-3.5" /> Test Search Connection
                    </Button>
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">
                    Read-only view. Contact a platform Administrator to modify provider settings.
                  </p>
                )}

                {testResult && (
                  <pre className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-800">
                    {testResult}
                  </pre>
                )}
              </form>
            </Card>
          </>
        )}
      </div>
    </DashboardLayout>
  );
};
