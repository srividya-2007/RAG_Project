import React from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Sliders } from 'lucide-react';
import { AIStatusSummary } from '../../types';
import { Badge } from '../ui';

export const ConfigurationBanner: React.FC<{ status: AIStatusSummary | null }> = ({ status }) => {
  if (!status) return null;
  const { ai, missing_env_vars } = status;

  if (ai.llm_configured && ai.web_search_configured) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-[#ECFDF5] px-4 py-2.5 text-xs text-[#14532D]">
        <div className="flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-[#16A34A]" />
          <span>
            External AI Ready: <strong>{ai.llm_provider}</strong> ({ai.llm_model}) &amp;{' '}
            <strong>{ai.web_search_provider}</strong> search connected.
          </span>
        </div>
        <Link to="/configuration" className="font-semibold text-[#16A34A] hover:underline">
          Settings
        </Link>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-amber-200 bg-amber-50/80 p-3.5 text-xs text-amber-900">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">
              External AI Key(s) Not Configured — Running Transparent Development Extractive Mode
            </p>
            <p className="mt-0.5 text-amber-800">
              Document uploads, ChromaDB hybrid RAG retrieval, LangGraph workflow orchestration,
              reports, and analytics run locally. No fake LLM or web search outputs are ever
              generated.
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {missing_env_vars
                .filter((m) => m.component !== 'Email Delivery (SMTP)')
                .map((m) => (
                  <Badge key={m.component} tone="amber">
                    {m.component}: set {m.required_env_var}
                  </Badge>
                ))}
            </div>
          </div>
        </div>
        <Link
          to="/configuration"
          className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100/50"
        >
          <Sliders className="h-3.5 w-3.5" /> View Configuration Guide
        </Link>
      </div>
    </div>
  );
};
