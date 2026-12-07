import React, { useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Loader2,
  RefreshCw,
  SkipForward,
  StopCircle,
  XCircle,
} from 'lucide-react';
import { AgentExecutionItem, ResearchTaskItem } from '../../types';
import { Badge, Button, Card, cn } from '../ui';

const EXPECTED_PIPELINE = [
  'Supervisor Agent',
  'Memory Agent (Retrieve)',
  'Web Research Agent',
  'Document Retrieval Agent',
  'Analysis Agent',
  'Fact-Checking Agent',
  'Report Generation Agent',
  'Memory Agent (Persist)',
];

export const LiveAgentWorkflowPanel: React.FC<{
  task: ResearchTaskItem | null;
  onCancel?: (taskId: string) => void;
}> = ({ task, onCancel }) => {
  const [expanded, setExpanded] = useState(true);
  const [selectedStep, setSelectedStep] = useState<AgentExecutionItem | null>(null);

  if (!task) return null;

  const execMap = new Map(task.agent_executions.map((e) => [e.agent_name, e]));
  const steps = EXPECTED_PIPELINE.map((name, idx) => {
    const existing = execMap.get(name);
    return (
      existing || {
        id: `placeholder-${idx}`,
        task_id: task.id,
        agent_name: name,
        step_order: idx + 1,
        status: task.status === 'cancelled' ? 'cancelled' : 'queued',
        retry_count: 0,
        input_summary: '',
        output_summary: '',
        structured_output_json: {},
        tokens_used: 0,
        duration_ms: 0,
        error_message: null,
      }
    );
  }) as AgentExecutionItem[];

  const statusIcon = (st: string) => {
    switch (st) {
      case 'completed':
        return <CheckCircle2 className="h-4 w-4 text-[#16A34A]" />;
      case 'running':
        return <Loader2 className="h-4 w-4 animate-spin text-[#16A34A]" />;
      case 'retrying':
        return <RefreshCw className="h-4 w-4 animate-spin text-amber-600" />;
      case 'failed':
        return <AlertCircle className="h-4 w-4 text-red-600" />;
      case 'cancelled':
        return <XCircle className="h-4 w-4 text-slate-500" />;
      case 'skipped':
        return <SkipForward className="h-4 w-4 text-slate-400" />;
      default:
        return <Clock className="h-4 w-4 text-slate-300" />;
    }
  };

  return (
    <Card className="overflow-hidden border-emerald-200/80">
      <div
        onClick={() => setExpanded((v) => !v)}
        className="flex cursor-pointer flex-wrap items-center justify-between gap-3 bg-[#ECFDF5]/60 px-4 py-3"
      >
        <div className="flex items-center gap-3">
          <span className="text-xs font-bold uppercase tracking-wider text-[#14532D]">
            Live LangGraph Execution Pipeline
          </span>
          <Badge
            tone={
              task.status === 'completed'
                ? 'green'
                : task.status === 'failed'
                  ? 'red'
                  : task.status === 'running'
                    ? 'blue'
                    : 'slate'
            }
          >
            {task.status.toUpperCase()} ({task.progress_percent}%)
          </Badge>
          <Badge tone="slate">
            {task.execution_mode === 'llm' ? 'LLM Mode' : 'Dev Extractive Mode'}
          </Badge>
        </div>

        <div className="flex items-center gap-2">
          {(task.status === 'running' || task.status === 'pending') && onCancel && (
            <Button
              size="sm"
              variant="danger"
              onClick={(e) => {
                e.stopPropagation();
                onCancel(task.id);
              }}
            >
              <StopCircle className="h-3.5 w-3.5" /> Cancel
            </Button>
          )}
          {expanded ? (
            <ChevronUp className="h-4 w-4 text-slate-500" />
          ) : (
            <ChevronDown className="h-4 w-4 text-slate-500" />
          )}
        </div>
      </div>

      {/* Progress Bar */}
      <div className="h-1.5 w-full bg-slate-100">
        <div
          className="h-full bg-[#16A34A] transition-all duration-300"
          style={{ width: `${Math.min(100, Math.max(4, task.progress_percent))}%` }}
        />
      </div>

      {expanded && (
        <div className="p-4">
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {steps.map((step) => (
              <button
                key={step.agent_name}
                type="button"
                onClick={() => setSelectedStep(selectedStep?.agent_name === step.agent_name ? null : step)}
                className={cn(
                  'flex flex-col rounded-xl border p-3 text-left transition-colors',
                  step.status === 'running'
                    ? 'border-[#16A34A] bg-[#ECFDF5]/60'
                    : step.status === 'completed'
                      ? 'border-emerald-200 bg-white hover:bg-slate-50'
                      : 'border-slate-200 bg-slate-50/70'
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-900">{step.agent_name}</span>
                  {statusIcon(step.status)}
                </div>
                <p className="mt-1 line-clamp-2 text-[11px] text-slate-500">
                  {step.error_message || step.output_summary || `Waiting (${step.status})`}
                </p>
                <div className="mt-2 flex items-center justify-between text-[10px] text-slate-400">
                  <span>{step.duration_ms ? `${step.duration_ms} ms` : '—'}</span>
                  {step.retry_count > 0 && <span className="text-amber-600">Retries: {step.retry_count}</span>}
                </div>
              </button>
            ))}
          </div>

          {selectedStep && (
            <div className="mt-3 rounded-xl border border-slate-200 bg-[#F8FAFC] p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[#14532D]">{selectedStep.agent_name} Details</span>
                <span className="text-slate-500">
                  Tokens: {selectedStep.tokens_used} • Duration: {selectedStep.duration_ms} ms
                </span>
              </div>
              {selectedStep.input_summary && (
                <p className="mt-1 text-slate-600">
                  <strong>Input:</strong> {selectedStep.input_summary}
                </p>
              )}
              {selectedStep.output_summary && (
                <p className="mt-1 text-slate-700">
                  <strong>Output:</strong> {selectedStep.output_summary}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </Card>
  );
};
