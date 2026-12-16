import { fetchAdminApi, type ApiResponse } from "@/lib/apiClient";

export interface AgentStatusItem {
  agent_id?: string;
  key?: string;
  name: string;
  responsibility?: string;
  status: string;
  total_executions?: number;
  completed_executions?: number;
  failed_executions?: number;
  active_executions?: number;
  last_execution_at?: string | null;
}

export interface AgentExecutionItem {
  execution_id: string;
  event_id?: string;
  agent_id?: string;
  agent_name: string;
  workflow_id?: string | null;
  session_id?: string | null;
  business_id: string;
  parent_execution_id?: string | null;
  task_type?: string;
  status: string;
  started_at?: string | null;
  ended_at?: string | null;
  created_at?: string | null;
  duration_ms?: number | null;
  input_summary?: string | null;
  output_summary?: string | null;
  decision_taken?: string | null;
  next_node?: string | null;
  error_message?: string | null;
}

export interface LlmUsageRecord {
  id?: string | number;
  call_id?: string;
  agent?: string;
  agent_name?: string;
  provider?: string;
  model?: string;
  model_name?: string;
  workflow_id?: string;
  execution_id?: string | null;
  input_tokens?: number | null;
  prompt_tokens?: number | null;
  output_tokens?: number | null;
  completion_tokens?: number | null;
  total_tokens?: number | null;
  cost_usd?: number | null;
  recorded_cost?: number | null;
  latency_ms?: number | null;
  status?: string;
  error_category?: string | null;
  retry_count?: number;
  created_at?: string | null;
}

export interface LlmUsageResponse {
  total_invocations?: number;
  total_input_tokens?: number;
  total_output_tokens?: number;
  total_tokens?: number;
  total_cost_usd?: number | null;
  avg_latency_ms?: number | null;
  failed_calls?: number;
  failure_rate_pct?: number;
  by_provider?: Record<string, { calls: number; tokens: number; cost_usd: number | null }>;
  by_model?: Record<string, { calls: number; tokens: number; cost_usd: number | null }>;
  by_agent?: Record<string, { calls: number; tokens: number; cost_usd: number | null }>;
  sarvam_observability?: { configured: boolean; instrumented: boolean; note: string };
  records?: LlmUsageRecord[];
  items?: LlmUsageRecord[];
  total?: number;
  page?: number;
  page_size?: number;
}

export interface GlobalWorkflowItem {
  global_workflow_id: string;
  workflow_id?: string;
  workflow_type: string;
  business_id: string | null;
  business_name?: string;
  status: string;
  current_stage: string;
  active_agent: string | null;
  started_at?: string | null;
  ended_at?: string | null;
  duration_ms?: number | null;
  error_message?: string | null;
  participating_agents?: string[];
  completed_nodes?: string[];
  pending_clarification?: Record<string, unknown> | null;
  retry_count?: number;
  failed_stages?: string[];
  revision: number;
}

export interface AdminDashboardSummary {
  total_msmes: number;
  verified_profiles: number;
  scheme_eligible: number;
  pending_reviews: number;
  active_collections: number;
  completed_workflows: number;
  processing_workflows: number;
  awaiting_clarification_workflows: number;
  failed_workflows: number;
  total_executions: number;
  total_llm_calls: number;
  total_tokens: number;
  total_cost_usd: number | null;
  postgres_ok: boolean;
  gemini_configured: boolean;
  sarvam_configured: boolean;
}

export interface AdminBusinessListItem {
  user_id: string;
  business_id: string;
  name: string | null;
  owner_name: string | null;
  preferred_language: string;
  sector: string | null;
  collection_status: string;
  completion_pct: number;
  documents_count: number;
  workflow_count: number;
  evidence_node_count: number;
}

export interface ConversationListItem {
  conversation_id: string;
  user_id: string;
  status: string;
  current_intent: string | null;
  clarification_count: number;
  active_workflow_id: string | null;
  updated_at: string | null;
}

export interface ConversationTraceResponse {
  conversation: ConversationListItem;
  turns: Array<{
    turn_id: string;
    turn_index: number;
    role: string;
    content: string;
    intent: string | null;
    workflow_id: string | null;
    created_at: string | null;
  }>;
  workflows: Array<{
    workflow_id: string;
    turn_id: string | null;
    workflow_type: string;
    status: string;
    duration_ms: number | null;
  }>;
  agent_executions: AgentExecutionItem[];
  llm_calls: LlmUsageRecord[];
}

export interface AuditLogItem {
  event_id?: string;
  event_type?: string;
  actor_agent?: string;
  actor?: string;
  workflow_id?: string | null;
  resource?: string;
  severity?: string;
  outcome?: string;
  status?: string;
  created_at?: string | null;
  summary?: string;
  error_details?: string | null;
}

function withQuery(path: string, params?: Record<string, string | number | undefined>): string {
  if (!params) return path;
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && String(v).trim() !== "" && v !== "ALL") {
      qs.set(k, String(v));
    }
  }
  const str = qs.toString();
  return str ? `${path}?${str}` : path;
}

export function fetchAgentStatus(): Promise<ApiResponse<{ agents?: AgentStatusItem[] }>> {
  return fetchAdminApi<{ agents?: AgentStatusItem[] }>("/api/v1/admin/agents/status", {
    cache: "no-store",
  });
}

export function fetchAgentExecutions(params?: {
  agent?: string;
  status?: string;
  workflow_id?: string;
  search?: string;
  page?: number;
  page_size?: number;
}): Promise<ApiResponse<{ executions?: AgentExecutionItem[]; total?: number }>> {
  return fetchAdminApi<{ executions?: AgentExecutionItem[]; total?: number }>(
    withQuery("/api/v1/admin/agents/executions", params),
    { cache: "no-store" }
  );
}

export function fetchLlmUsage(params?: {
  provider?: string;
  model?: string;
  status?: string;
  agent?: string;
  workflow_id?: string;
  page?: number;
  page_size?: number;
}): Promise<ApiResponse<LlmUsageResponse>> {
  return fetchAdminApi<LlmUsageResponse>(
    withQuery("/api/v1/admin/llm-usage", params),
    { cache: "no-store" }
  );
}

export function fetchWorkflows(params?: {
  status?: string;
  page?: number;
  page_size?: number;
}): Promise<ApiResponse<{ workflows: GlobalWorkflowItem[]; total?: number }>> {
  return fetchAdminApi<{ workflows: GlobalWorkflowItem[]; total?: number }>(
    withQuery("/api/v1/orchestrator/admin/workflows", params),
    { cache: "no-store" }
  );
}

export function fetchWorkflowDetail(workflowId: string): Promise<
  ApiResponse<{ workflow: GlobalWorkflowItem; timeline: AgentExecutionItem[] }>
> {
  return fetchAdminApi<{ workflow: GlobalWorkflowItem; timeline: AgentExecutionItem[] }>(
    `/api/v1/admin/workflows/${encodeURIComponent(workflowId)}`,
    { cache: "no-store" }
  );
}

export function fetchAuditLogs(params?: {
  event_type?: string;
  agent?: string;
  severity?: string;
  page?: number;
  page_size?: number;
}): Promise<ApiResponse<{ events?: AuditLogItem[]; logs?: AuditLogItem[]; total?: number }>> {
  return fetchAdminApi<{ events?: AuditLogItem[]; logs?: AuditLogItem[]; total?: number }>(
    withQuery("/api/v1/admin/audit-logs", params),
    { cache: "no-store" }
  );
}

export function fetchSystemHealth(): Promise<ApiResponse<Record<string, unknown>>> {
  return fetchAdminApi<Record<string, unknown>>("/api/v1/admin/system/health", {
    cache: "no-store",
  });
}

export function fetchCaseHealth(): Promise<ApiResponse<Record<string, unknown>>> {
  return fetchAdminApi<Record<string, unknown>>("/api/v1/case/health", {
    cache: "no-store",
  });
}

export function fetchDashboardSummary(): Promise<ApiResponse<AdminDashboardSummary>> {
  return fetchAdminApi<AdminDashboardSummary>("/api/v1/admin/dashboard/summary", {
    cache: "no-store",
  });
}

export function fetchBusinesses(params?: {
  search?: string;
  page?: number;
  page_size?: number;
}): Promise<ApiResponse<{ businesses: AdminBusinessListItem[]; total: number }>> {
  return fetchAdminApi<{ businesses: AdminBusinessListItem[]; total: number }>(
    withQuery("/api/v1/admin/businesses", params),
    { cache: "no-store" }
  );
}

export function fetchBusinessDetail(userId: string): Promise<ApiResponse<Record<string, unknown>>> {
  return fetchAdminApi<Record<string, unknown>>(
    `/api/v1/admin/businesses/${encodeURIComponent(userId)}`,
    { cache: "no-store" }
  );
}

export function fetchConversations(params?: {
  page?: number;
  page_size?: number;
}): Promise<ApiResponse<{ conversations: ConversationListItem[]; total: number }>> {
  return fetchAdminApi<{ conversations: ConversationListItem[]; total: number }>(
    withQuery("/api/v1/admin/conversations", params),
    { cache: "no-store" }
  );
}

export function fetchConversationTrace(
  conversationId: string
): Promise<ApiResponse<ConversationTraceResponse>> {
  return fetchAdminApi<ConversationTraceResponse>(
    `/api/v1/admin/conversations/${encodeURIComponent(conversationId)}/trace`,
    { cache: "no-store" }
  );
}

export function fetchExecutionDetail(executionId: string): Promise<
  ApiResponse<{ execution: AgentExecutionItem; llm_calls: LlmUsageRecord[] }>
> {
  return fetchAdminApi<{ execution: AgentExecutionItem; llm_calls: LlmUsageRecord[] }>(
    `/api/v1/admin/agent-executions/${encodeURIComponent(executionId)}`,
    { cache: "no-store" }
  );
}

export function fetchOperationsGraph(
  userId: string
): Promise<ApiResponse<Record<string, unknown>>> {
  return fetchAdminApi<Record<string, unknown>>(
    `/api/v1/admin/operations/graph/${encodeURIComponent(userId)}`,
    { cache: "no-store" }
  );
}

export interface AdminDossierItem {
  dossier_id: string;
  user_id: string;
  business_name?: string | null;
  scheme_code?: string | null;
  version: number;
  generation_status: string;
  pdf_available: boolean;
  pdf_file_size?: number | null;
  download_url?: string | null;
  created_at?: string | null;
  generated_at?: string | null;
}

export function fetchAdminDossiers(params?: {
  page?: number;
  page_size?: number;
}): Promise<ApiResponse<{ dossiers: AdminDossierItem[]; total: number }>> {
  return fetchAdminApi<{ dossiers: AdminDossierItem[]; total: number }>(
    withQuery("/api/v1/admin/dossiers", params),
    { cache: "no-store" }
  );
}

export function fetchAdminDossierDetail(
  dossierId: string
): Promise<ApiResponse<AdminDossierItem & { dossier?: Record<string, unknown>; version_history?: AdminDossierItem[] }>> {
  return fetchAdminApi<AdminDossierItem & { dossier?: Record<string, unknown>; version_history?: AdminDossierItem[] }>(
    `/api/v1/admin/dossiers/${encodeURIComponent(dossierId)}`,
    { cache: "no-store" }
  );
}

export function formatLocalTimestamp(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}
