"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";
import { useDemoMode } from "@/lib/demoMode";
import {
  fetchBusinesses,
  fetchBusinessDetail,
  fetchConversations,
  fetchConversationTrace,
  formatLocalTimestamp,
  type AdminBusinessListItem,
  type ConversationListItem,
  type ConversationTraceResponse,
} from "@/lib/monitoringApi";

interface OpsSummary {
  evidence_runs: number;
  verification_runs: number;
  global_workflows: number;
}

interface ExecutionItem {
  execution_id: string;
  agent_name: string;
  business_id: string;
  status: string;
}

const DEMO_TRENDS = [
  { week: "Week 1", completed: 76, failed: 2 },
  { week: "Week 2", completed: 89, failed: 4 },
  { week: "Week 3", completed: 104, failed: 3 },
  { week: "Week 4", completed: 113, failed: 3 },
];

const DEMO_DURATION = [
  { agent: "Intake", seconds: 18.4 },
  { agent: "Evidence", seconds: 23.7 },
  { agent: "Verification", seconds: 28.9 },
  { agent: "Case", seconds: 26.8 },
];

function StatusPill({ status }: { status?: string | null }) {
  const s = (status || "UNKNOWN").toUpperCase();
  const cls =
    s === "COMPLETED" || s === "PROCESSED"
      ? "bg-emerald-100 text-emerald-800"
      : s === "FAILED" || s === "ERROR"
        ? "bg-rose-100 text-rose-800"
        : s === "AWAITING_CLARIFICATION" || s === "WAITING" || s === "PAUSED"
          ? "bg-amber-100 text-amber-800"
          : "bg-slate-100 text-slate-700";
  return <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${cls}`}>{s}</span>;
}

export default function OperationsOverviewPage() {
  const [isDemo] = useDemoMode();
  const [data, setData] = useState<OpsSummary | null>(null);
  const [executions, setExecutions] = useState<ExecutionItem[]>([]);
  const [businesses, setBusinesses] = useState<AdminBusinessListItem[]>([]);
  const [selectedUserId, setSelectedUserId] = useState<string>("ALL");
  const [customerDetail, setCustomerDetail] = useState<Record<string, unknown> | null>(null);
  const [customerConvs, setCustomerConvs] = useState<ConversationListItem[]>([]);
  const [latestTrace, setLatestTrace] = useState<ConversationTraceResponse | null>(null);
  const [loadingCustomer, setLoadingCustomer] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadGlobal = useCallback(async () => {
    setError(null);
    const [res, execRes, bizRes] = await Promise.all([
      fetchAdminApi<OpsSummary>("/api/v1/admin/operations/summary"),
      fetchAdminApi<{ executions?: ExecutionItem[] }>("/api/v1/admin/agents/executions"),
      isDemo ? Promise.resolve(null) : fetchBusinesses({ page: 1, page_size: 100 }),
    ]);
    if (res.status === "ok" && res.data) setData(res.data);
    else setError(res.message || "Operations summary unavailable.");
    if (execRes.status === "ok" && Array.isArray(execRes.data?.executions)) {
      setExecutions(execRes.data.executions);
    } else {
      setExecutions([]);
    }
    if (bizRes && bizRes.status === "ok" && Array.isArray(bizRes.data?.businesses)) {
      setBusinesses(bizRes.data.businesses);
    } else if (isDemo) {
      setBusinesses([]);
    }
  }, [isDemo]);

  useEffect(() => {
    void loadGlobal();
  }, [loadGlobal]);

  const loadCustomer = useCallback(async (uid: string) => {
    if (uid === "ALL" || isDemo) {
      setCustomerDetail(null);
      setCustomerConvs([]);
      setLatestTrace(null);
      return;
    }
    setLoadingCustomer(true);
    const [detailRes, convRes] = await Promise.all([
      fetchBusinessDetail(uid),
      fetchConversations({ page: 1, page_size: 100 }),
    ]);
    if (detailRes.status === "ok" && detailRes.data) {
      setCustomerDetail(detailRes.data);
    } else {
      setCustomerDetail(null);
    }
    const matchingConvs =
      convRes.status === "ok" && convRes.data
        ? convRes.data.conversations.filter((c) => c.user_id === uid)
        : [];
    setCustomerConvs(matchingConvs);
    if (matchingConvs.length > 0) {
      const traceRes = await fetchConversationTrace(matchingConvs[0].conversation_id);
      setLatestTrace(traceRes.status === "ok" && traceRes.data ? traceRes.data : null);
    } else {
      setLatestTrace(null);
    }
    setLoadingCustomer(false);
  }, [isDemo]);

  useEffect(() => {
    void loadCustomer(selectedUserId);
  }, [selectedUserId, loadCustomer]);

  const filteredExecutions =
    selectedUserId === "ALL"
      ? executions
      : executions.filter((e) => e.business_id === selectedUserId);

  const totalExecs = filteredExecutions.length;
  const completedExecs = filteredExecutions.filter((e) => e.status === "COMPLETED").length;
  const failedExecs = filteredExecutions.filter((e) => e.status === "FAILED").length;
  const runningExecs = Math.max(0, totalExecs - completedExecs - failedExecs);
  const successRate = totalExecs > 0 ? `${((completedExecs / totalExecs) * 100).toFixed(1)}%` : "—";

  const outcomeData = [
    { name: "Completed", value: completedExecs, color: "#0B5D3B" },
    { name: "Failed", value: failedExecs, color: "#E11D48" },
    { name: "Running / Pending", value: runningExecs, color: "#F59E0B" },
  ].filter((d) => d.value > 0);

  const byAgent = filteredExecutions.reduce<Record<string, { total: number; completed: number; failed: number; pending: number }>>((acc, e) => {
    const k = e.agent_name || "UNKNOWN";
    if (!acc[k]) acc[k] = { total: 0, completed: 0, failed: 0, pending: 0 };
    acc[k].total += 1;
    if (e.status === "COMPLETED") acc[k].completed += 1;
    else if (e.status === "FAILED") acc[k].failed += 1;
    else acc[k].pending += 1;
    return acc;
  }, {});

  const profile = (customerDetail?.profile as Record<string, unknown> | undefined) ?? undefined;
  const collection = (customerDetail?.collection as Record<string, unknown> | undefined) ?? undefined;
  const financialSummary = (customerDetail?.financial_summary as Record<string, unknown> | undefined) ?? undefined;
  const finTotals = (financialSummary?.totals as Record<string, unknown> | undefined) ?? undefined;
  const recentWorkflows = Array.isArray(customerDetail?.recent_workflows)
    ? (customerDetail?.recent_workflows as Array<Record<string, unknown>>)
    : [];
  const recentExecutions = Array.isArray(customerDetail?.recent_executions)
    ? (customerDetail?.recent_executions as Array<Record<string, unknown>>)
    : [];
  const documents = Array.isArray(customerDetail?.documents)
    ? (customerDetail?.documents as Array<Record<string, unknown>>)
    : [];

  return (
    <AdminShell title="Agent Operations">
      <div className="space-y-4">
        {/* Customer / Business Selector Bar — always visible at top */}
        {isDemo ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
            <span>
              <strong>Demo Mode is active.</strong> Switch the top-right mode toggle to <strong>Live</strong> to select real customers (such as Lakshmi or Tharan) and inspect live agent status.
            </span>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-white p-4 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <label htmlFor="customer-select" className="font-semibold text-[#1F2937]">
                Live Customer / Business:
              </label>
              <select
                id="customer-select"
                value={selectedUserId}
                onChange={(e) => setSelectedUserId(e.target.value)}
                className="min-w-[280px] rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 focus:border-[#0B5D3B] focus:outline-none"
              >
                <option value="ALL">All Customers (Global View — {businesses.length} businesses)</option>
                {businesses.map((b) => (
                  <option key={b.user_id} value={b.user_id}>
                    {b.name || b.owner_name || "Unnamed Business"}
                    {b.owner_name && b.name !== b.owner_name ? ` (${b.owner_name})` : ""}
                    {` — ${b.sector || "general"} [${b.user_id.slice(0, 8)}]`}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  void loadGlobal();
                  if (selectedUserId !== "ALL") void loadCustomer(selectedUserId);
                }}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Refresh Live Data
              </button>
            </div>
          </div>
        )}

        {error ? (
          <UnavailableState title="Operations Summary Unavailable" message={error} />
        ) : !data ? (
          <p className="text-xs text-[#64748B]">Loading operations summary...</p>
        ) : (
          <>

          {/* Selected Customer Live Detail Panel */}
          {!isDemo && selectedUserId !== "ALL" && (
            <div className="space-y-4">
              {loadingCustomer ? (
                <SectionCard title="Loading Customer Live Status...">
                  <p className="text-xs text-[#64748B]">Fetching profile, workflows, agent executions, conversations, and financials...</p>
                </SectionCard>
              ) : !customerDetail ? (
                <UnavailableState title="Customer Data Unavailable" message="Could not load live details for the selected customer." />
              ) : (
                <>
                  {/* Customer Profile & Financial Snapshot */}
                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <SectionCard title="Customer Profile & Collection Status">
                      <div className="grid grid-cols-2 gap-2 text-xs">
                        <div><span className="text-slate-500">Business:</span> <span className="font-semibold text-slate-900">{String(profile?.name ?? "—")}</span></div>
                        <div><span className="text-slate-500">Owner:</span> <span className="font-medium text-slate-900">{String(profile?.owner_name ?? "—")}</span></div>
                        <div><span className="text-slate-500">Sector:</span> <span className="font-medium text-slate-900">{String(profile?.sector ?? "—")}</span></div>
                        <div><span className="text-slate-500">Language:</span> <span className="font-medium text-slate-900">{String(profile?.preferred_language ?? "—")}</span></div>
                        <div><span className="text-slate-500">Collection:</span> <StatusPill status={collection?.status ? String(collection.status) : "NOT_STARTED"} /></div>
                        <div><span className="text-slate-500">Completion:</span> <span className="font-medium text-slate-900">{collection?.completion_pct != null ? `${collection.completion_pct}%` : "—"}</span></div>
                      </div>
                    </SectionCard>

                    <SectionCard title="Live Financial & Evidence Summary">
                      <div className="grid grid-cols-2 gap-2 text-xs">
                        <div><span className="text-slate-500">Recorded Revenue:</span> <span className="font-semibold text-emerald-800">{finTotals?.revenue_inr != null ? `₹${Number(finTotals.revenue_inr).toLocaleString("en-IN")}` : "—"}</span></div>
                        <div><span className="text-slate-500">Recorded Expenses:</span> <span className="font-semibold text-slate-900">{finTotals?.expense_inr != null ? `₹${Number(finTotals.expense_inr).toLocaleString("en-IN")}` : "—"}</span></div>
                        <div><span className="text-slate-500">Receivables:</span> <span className="font-semibold text-amber-800">{finTotals?.receivables_inr != null ? `₹${Number(finTotals.receivables_inr).toLocaleString("en-IN")}` : "—"}</span></div>
                        <div><span className="text-slate-500">Documents:</span> <span className="font-semibold text-slate-900">{documents.length}</span></div>
                      </div>
                    </SectionCard>
                  </div>

                  {/* Live Workflows & Agent Traces */}
                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <SectionCard title={`Live Workflows (${recentWorkflows.length})`}>
                      {recentWorkflows.length === 0 ? (
                        <p className="text-xs text-[#64748B]">No workflows recorded yet for this customer.</p>
                      ) : (
                        <div className="space-y-2 text-xs">
                          {recentWorkflows.map((w) => (
                            <div key={String(w.workflow_id)} className="rounded-lg border border-slate-200 p-2.5">
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-slate-900">{String(w.workflow_type)}</span>
                                <StatusPill status={String(w.status)} />
                              </div>
                              <div className="mt-1 flex flex-wrap gap-x-4 text-[11px] text-slate-600">
                                <span>Stage: {String(w.current_stage ?? "—")}</span>
                                <span>Duration: {w.duration_ms != null ? `${w.duration_ms} ms` : "—"}</span>
                                <span>Started: {formatLocalTimestamp(String(w.started_at ?? ""))}</span>
                              </div>
                              {Boolean(w.error_message) && (
                                <p className="mt-1 text-[11px] text-rose-700">{String(w.error_message)}</p>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </SectionCard>

                    <SectionCard title={`Live Agent Executions (${recentExecutions.length})`}>
                      {recentExecutions.length === 0 ? (
                        <p className="text-xs text-[#64748B]">No specialist agent traces recorded yet for this customer.</p>
                      ) : (
                        <div className="space-y-2 text-xs max-h-80 overflow-y-auto">
                          {recentExecutions.map((ex, idx) => (
                            <div key={String(ex.trace_id ?? ex.execution_id ?? idx)} className="rounded-lg border border-slate-200 p-2.5">
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-slate-900">{String(ex.agent_name ?? ex.node_name ?? "Agent")}</span>
                                <StatusPill status={String(ex.status ?? "UNKNOWN")} />
                              </div>
                              <div className="mt-1 flex flex-wrap gap-x-4 text-[11px] text-slate-600">
                                <span>Duration: {ex.duration_ms != null ? `${ex.duration_ms} ms` : "—"}</span>
                                <span>{formatLocalTimestamp(String(ex.node_entered_at ?? ex.started_at ?? ""))}</span>
                              </div>
                              {Boolean(ex.output_summary) && (
                                <p className="mt-1 text-[11px] text-slate-700 line-clamp-2">{String(ex.output_summary)}</p>
                              )}
                              {Boolean(ex.error_message) && (
                                <p className="mt-1 text-[11px] text-rose-700">{String(ex.error_message)}</p>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </SectionCard>
                  </div>

                  {/* Live Intake Agent Conversations */}
                  <SectionCard title={`Live Intake Agent Conversations (${customerConvs.length})`}>
                    {customerConvs.length === 0 ? (
                      <p className="text-xs text-[#64748B]">No Intake Agent conversations recorded yet for this customer.</p>
                    ) : (
                      <div className="space-y-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
                          <span>
                            Latest Conversation: <span className="font-mono text-slate-800">{customerConvs[0].conversation_id}</span> · Intent:{" "}
                            <span className="font-semibold text-[#0B5D3B]">{customerConvs[0].current_intent || "—"}</span>
                          </span>
                          <Link href="/operations/conversations" className="font-medium text-[#0B5D3B] underline">
                            Open Full Conversation Traces →
                          </Link>
                        </div>
                        {latestTrace && Array.isArray(latestTrace.turns) && latestTrace.turns.length > 0 && (
                          <div className="space-y-2 max-h-72 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3">
                            {latestTrace.turns.map((t) => (
                              <div
                                key={t.turn_id}
                                className={`rounded-lg px-3 py-2 ${t.role === "user" ? "bg-amber-50 border border-amber-200" : "bg-white border border-slate-200"}`}
                              >
                                <div className="flex items-center justify-between text-[10px] text-slate-500">
                                  <span className="font-semibold uppercase">{t.role === "user" ? "Customer" : "Intake Agent"}</span>
                                  <span>{t.intent ? `Intent: ${t.intent} · ` : ""}{formatLocalTimestamp(t.created_at)}</span>
                                </div>
                                <p className="mt-1 text-xs text-slate-800">{t.content}</p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </SectionCard>
                </>
              )}
            </div>
          )}

          {/* Row 1: Six KPI Cards */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6 text-xs">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Total Executions</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{totalExecs}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Completed</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{completedExecs}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Failed</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">{failedExecs}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Active Workflows</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{data.global_workflows}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Completion Rate</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{successRate}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Avg Duration</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{isDemo ? "24.6s" : "—"}</p>
            </div>
          </div>

          {/* Row 2: Two Chart Panels */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <SectionCard title="Agent Execution Trends">
                {isDemo ? (
                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={DEMO_TRENDS}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="week" tick={{ fontSize: 12 }} />
                        <YAxis tick={{ fontSize: 12 }} />
                        <Tooltip />
                        <Bar dataKey="completed" stackId="a" fill="#0B5D3B" name="Completed" />
                        <Bar dataKey="failed" stackId="a" fill="#E11D48" name="Failed" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="py-12 text-center text-xs text-[#64748B]">
                    Time-series execution trends are not yet exposed by the backend.
                  </p>
                )}
              </SectionCard>
            </div>

            <SectionCard title="Execution Outcomes">
              {outcomeData.length > 0 ? (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={outcomeData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={72} paddingAngle={2}>
                        {outcomeData.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-xs text-[#64748B]">No execution records available.</p>
              )}
            </SectionCard>
          </div>

          {/* Row 3: Agent Performance Table */}
          <SectionCard title="Agent Performance">
            {Object.keys(byAgent).length === 0 ? (
              <p className="text-xs text-[#64748B]">No agent execution records available.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-4 font-medium">Agent</th>
                      <th className="py-2 pr-4 font-medium">Executions</th>
                      <th className="py-2 pr-4 font-medium">Completed</th>
                      <th className="py-2 pr-4 font-medium">Failed</th>
                      <th className="py-2 pr-4 font-medium">Running / Pending</th>
                      <th className="py-2 pr-4 font-medium">Completion Rate</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(byAgent).map(([agent, stats]) => (
                      <tr key={agent} className="border-b border-slate-100">
                        <td className="py-2 pr-4 font-medium text-slate-800">{agent}</td>
                        <td className="py-2 pr-4 text-slate-600">{stats.total}</td>
                        <td className="py-2 pr-4 text-emerald-700">{stats.completed}</td>
                        <td className="py-2 pr-4 text-rose-700">{stats.failed}</td>
                        <td className="py-2 pr-4 text-amber-700">{stats.pending}</td>
                        <td className="py-2 pr-4 font-medium text-slate-700">
                          {stats.total > 0 ? `${((stats.completed / stats.total) * 100).toFixed(1)}%` : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SectionCard>

          {/* Row 4: Operational Issues & Average Duration by Agent */}
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
            <SectionCard title={`Operational Issues (${failedExecs})`}>
              {failedExecs === 0 ? (
                <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs">
                  <span className="font-medium text-emerald-900">No failed executions</span>
                  <Link href="/operations/explorer" className="font-medium text-emerald-800 underline">
                    View All Executions →
                  </Link>
                </div>
              ) : (
                <div className="space-y-2.5 text-xs">
                  {filteredExecutions
                    .filter((e) => e.status === "FAILED")
                    .slice(0, 3)
                    .map((e) => {
                      const label =
                        e.agent_name === "EVIDENCE_AGENT" ? "Evidence Agent"
                        : e.agent_name === "VERIFICATION_AGENT" ? "Verification Agent"
                        : e.agent_name === "INTAKE_AGENT" ? "Intake Agent"
                        : e.agent_name === "CASE_AGENT" ? "Case Agent"
                        : e.agent_name;
                      return (
                        <div key={e.execution_id} className="rounded-lg border border-slate-200 bg-white p-3">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-900">{label}</span>
                            <span className="rounded bg-rose-100 px-2 py-0.5 text-[11px] font-medium text-rose-800">
                              Failed
                            </span>
                          </div>
                          <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] text-slate-600">
                            <div><span className="text-slate-400">Execution ID:</span> {e.execution_id}</div>
                            <div><span className="text-slate-400">Business ID:</span> {e.business_id}</div>
                          </div>
                          <div className="mt-2 flex justify-end">
                            <Link
                              href={`/operations/explorer?execution_id=${encodeURIComponent(e.execution_id)}`}
                              className="rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                            >
                              Inspect Execution
                            </Link>
                          </div>
                        </div>
                      );
                    })}
                  <div className="flex items-center justify-between pt-1 text-[11px] text-slate-500">
                    <span>Showing {Math.min(3, failedExecs)} of {failedExecs} failed</span>
                    <Link href="/operations/explorer" className="font-medium text-emerald-800 underline">
                      View All Executions →
                    </Link>
                  </div>
                </div>
              )}
            </SectionCard>

            <SectionCard title="Average Duration by Agent">
              {isDemo ? (
                <div className="h-44 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={DEMO_DURATION} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" tick={{ fontSize: 12 }} />
                      <YAxis dataKey="agent" type="category" width={85} tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Bar dataKey="seconds" fill="#0B5D3B" name="Seconds" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-8 text-center text-xs text-[#64748B]">
                  Per-agent duration metrics are not yet exposed by the backend.
                </p>
              )}
            </SectionCard>
          </div>
          </>
        )}
      </div>
    </AdminShell>
  );
}
