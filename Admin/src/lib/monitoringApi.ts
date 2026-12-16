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
  failed_stages?: string[];
  revision: number;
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

export function formatLocalTimestamp(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}
