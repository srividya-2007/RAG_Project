export type RoleName = 'research_analyst' | 'researcher' | 'team_manager' | 'administrator';

export type ResearchMode = 'quick' | 'deep' | 'document' | 'comparative' | 'fact_verification';

export interface User {
  id: string;
  organization_id: string;
  organization_name?: string | null;
  full_name: string;
  email: string;
  is_active: boolean;
  is_verified: boolean;
  memory_consent: boolean;
  roles: string[];
  primary_role: RoleName;
  permissions: string[];
  last_login_at?: string | null;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_minutes: number;
  csrf_token: string;
  user: User;
}

export interface DocumentItem {
  id: string;
  organization_id: string;
  uploaded_by: string;
  team_id?: string | null;
  title: string;
  original_filename: string;
  file_type: string;
  file_size_bytes: number;
  page_count: number;
  chunk_count: number;
  access_count: number;
  status: 'processing' | 'indexed' | 'failed';
  access_scope: 'private' | 'team' | 'organization';
  summary?: string | null;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentSearchHit {
  chunk_id: string;
  document_id: string;
  document_title: string;
  filename: string;
  page_number?: number | null;
  section_title?: string | null;
  excerpt: string;
  relevance_score: number;
  vector_score: number;
  lexical_score: number;
}

export interface DocumentSearchResponse {
  query: string;
  hits: DocumentSearchHit[];
  grounded_answer?: string | null;
  answer_mode: string;
  sufficient_evidence: boolean;
  retrieval_metrics: {
    accessible_documents: number;
    vector_candidates: number;
    lexical_candidates: number;
    returned_hits: number;
    mean_relevance: number;
    max_relevance: number;
    sufficient_evidence: boolean;
  };
}

export interface AgentExecutionItem {
  id: string;
  task_id: string;
  agent_name: string;
  step_order: number;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'retrying' | 'skipped' | 'cancelled';
  retry_count: number;
  input_summary?: string | null;
  output_summary?: string | null;
  structured_output_json: Record<string, unknown>;
  tokens_used: number;
  duration_ms: number;
  error_message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface CitationItem {
  source_type: 'document' | 'web';
  document_id?: string | null;
  title: string;
  url?: string | null;
  page_or_section?: string | null;
  excerpt: string;
  relevance_score: number;
  publication_date?: string | null;
  verification_status: string;
}

export interface ResearchTaskItem {
  id: string;
  user_id: string;
  organization_id: string;
  conversation_id?: string | null;
  assigned_by?: string | null;
  team_id?: string | null;
  title: string;
  query: string;
  category: string;
  mode: ResearchMode;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';
  execution_mode: 'llm' | 'development_extractive';
  current_agent?: string | null;
  progress_percent: number;
  total_tokens: number;
  duration_ms: number;
  confidence_score: number;
  verification_status: string;
  verification_summary_json: {
    overall_status?: string;
    confidence_score?: number;
    claims?: Array<{
      claim: string;
      status: string;
      supporting_sources?: string[];
      notes?: string;
    }>;
  };
  result_summary?: string | null;
  citations_json: CitationItem[];
  attached_document_ids: string[];
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
  agent_executions: AgentExecutionItem[];
}

export interface ConversationItem {
  id: string;
  title: string;
  mode: string;
  memory_enabled: boolean;
  is_saved: boolean;
  created_at: string;
  updated_at: string;
  messages: Array<{
    id: string;
    conversation_id: string;
    task_id?: string | null;
    role: string;
    content: string;
    citations_json: CitationItem[];
    verification_json: Record<string, unknown>;
    created_at: string;
  }>;
}

export interface ReportSource {
  id: string;
  report_id: string;
  source_type: 'document' | 'web';
  document_id?: string | null;
  title: string;
  url?: string | null;
  page_or_section?: string | null;
  excerpt: string;
  relevance_score: number;
  publication_date?: string | null;
  verification_status: string;
}

export interface ReportItem {
  id: string;
  user_id: string;
  organization_id: string;
  team_id?: string | null;
  research_task_id?: string | null;
  title: string;
  executive_summary: string;
  research_question: string;
  methodology: string;
  key_findings_json: string[];
  analysis_text: string;
  verified_claims_json: Array<{ claim: string; status: string; notes?: string }>;
  limitations: string;
  conclusion: string;
  status: 'draft' | 'pending_review' | 'approved' | 'rejected';
  quality_score: number;
  reviewed_by?: string | null;
  review_notes?: string | null;
  created_at: string;
  updated_at: string;
  sources: ReportSource[];
}

export interface NotificationItem {
  id: string;
  category: string;
  title: string;
  message: string;
  severity: 'info' | 'success' | 'warning' | 'error';
  link?: string | null;
  is_read: boolean;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface SecurityEventItem {
  id: string;
  user_id?: string | null;
  event_type: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  review_status: 'requires_review' | 'suspicious' | 'confirmed_benign' | 'confirmed_incident';
  description: string;
  ip_address?: string | null;
  endpoint?: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface MissingEnvVarItem {
  component: string;
  provider: string;
  required_env_var: string;
  configured: boolean;
  impact: string;
}

export interface AIStatusSummary {
  ai: {
    llm_provider: string;
    llm_model: string;
    llm_configured: boolean;
    web_search_provider: string;
    web_search_configured: boolean;
    allow_dev_extractive_mode: boolean;
  };
  missing_env_vars: MissingEnvVarItem[];
}
