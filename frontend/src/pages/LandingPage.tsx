import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Database,
  FileCheck2,
  Lock,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { Button, Card } from '../components/ui';
import { getDashboardRouteForRole } from '../routes/ProtectedRoute';

export const LandingPage: React.FC = () => {
  const { user } = useAuth();

  const capabilities = [
    {
      icon: <Bot className="h-5 w-5 text-[#16A34A]" />,
      title: '7-Agent LangGraph Orchestration',
      desc: 'Supervisor, Web Research, Document Retrieval, Analysis, Fact-Checking, Report Generation, and Memory agents executing with conditional routing and live WebSocket telemetry.',
    },
    {
      icon: <Database className="h-5 w-5 text-[#16A34A]" />,
      title: 'Hybrid ChromaDB + BM25 RAG',
      desc: 'Upload PDF, DOCX, TXT, and CSV files with page/section citations, dense Sentence-Transformers embeddings, Reciprocal Rank Fusion, and strict org isolation.',
    },
    {
      icon: <ShieldCheck className="h-5 w-5 text-[#16A34A]" />,
      title: 'Enterprise RBAC & Security Center',
      desc: 'Argon2id hashing, rotating JWT refresh tokens, lockout protection, rate limiting, audit trails, and live suspicious-activity monitoring.',
    },
    {
      icon: <FileCheck2 className="h-5 w-5 text-[#16A34A]" />,
      title: 'Fact-Checked Reports & Exports',
      desc: 'Automated executive summaries, methodology, verified claims, limitations, team review approvals, and clean PDF / DOCX exports.',
    },
  ];

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900">
      {/* Header */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#16A34A] font-bold text-white">
              R
            </div>
            <span className="text-lg font-bold tracking-tight text-[#14532D]">ResearchIQ</span>
          </div>
          <div className="flex items-center gap-3">
            {user ? (
              <Link to={getDashboardRouteForRole(user.primary_role)}>
                <Button>
                  Open Dashboard <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="ghost">Sign In</Button>
                </Link>
                <Link to="/signup">
                  <Button>Get Started</Button>
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:py-24">
        <div className="mx-auto max-w-3xl text-center">
          <span className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-[#ECFDF5] px-3.5 py-1 text-xs font-semibold text-[#14532D]">
            <CheckCircle2 className="h-3.5 w-3.5 text-[#16A34A]" /> Multi-Agent Research & Intelligence Platform
          </span>
          <h1 className="mt-5 text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
            Citation-Grounded Research Intelligence Powered by{' '}
            <span className="text-[#16A34A]">LangGraph & ChromaDB</span>
          </h1>
          <p className="mt-5 text-base leading-relaxed text-slate-600 sm:text-lg">
            Orchestrate specialized research agents across internal document libraries and live web
            sources, verify every claim against retrieved evidence, and export audited reports with
            role-based governance.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link to="/signup">
              <Button size="lg">
                Create Research Account <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link to="/login">
              <Button size="lg" variant="outline">
                Sign In to Workspace
              </Button>
            </Link>
          </div>
        </div>

        {/* Feature Grid */}
        <div className="mt-16 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {capabilities.map((cap) => (
            <Card key={cap.title} className="p-6">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#ECFDF5]">
                {cap.icon}
              </div>
              <h3 className="mt-4 text-sm font-semibold text-slate-900">{cap.title}</h3>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">{cap.desc}</p>
            </Card>
          ))}
        </div>

        {/* Architecture Band */}
        <Card className="mt-12 border-emerald-200/80 bg-white p-8">
          <div className="grid gap-8 lg:grid-cols-3">
            <div className="flex items-start gap-3">
              <Search className="mt-1 h-5 w-5 shrink-0 text-[#16A34A]" />
              <div>
                <h4 className="text-sm font-semibold text-[#14532D]">Role-Tailored Workspaces</h4>
                <p className="mt-1 text-xs text-slate-600">
                  Dedicated dashboards and backend-enforced permissions for Research Analysts,
                  Researchers, Team Managers, and Administrators.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3">
              <Bot className="mt-1 h-5 w-5 shrink-0 text-[#16A34A]" />
              <div>
                <h4 className="text-sm font-semibold text-[#14532D]">Live Workflow Telemetry</h4>
                <p className="mt-1 text-xs text-slate-600">
                  Watch agent states, step latencies, retries, and real-time analytics charts stream
                  via WebSockets directly from PostgreSQL events.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3">
              <Lock className="mt-1 h-5 w-5 shrink-0 text-[#16A34A]" />
              <div>
                <h4 className="text-sm font-semibold text-[#14532D]">Zero Secret Leakage</h4>
                <p className="mt-1 text-xs text-slate-600">
                  API credentials stay strictly in server environment variables, with transparent
                  diagnostics and Development Extractive RAG mode when external keys are omitted.
                </p>
              </div>
            </div>
          </div>
        </Card>
      </section>
    </div>
  );
};
