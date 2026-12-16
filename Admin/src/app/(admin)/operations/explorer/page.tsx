"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAgentExecutions, type AgentExecutionItem as ExecutionItem } from "@/lib/monitoringApi";

const INSPECTOR_TABS = ["Overview", "Inputs & Outputs", "Events"] as const;

export default function ExecutionExplorerPage() {
  const [executions, setExecutions] = useState<ExecutionItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [agentFilter, setAgentFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [selected, setSelected] = useState<ExecutionItem | null>(null);
  const [inspectorTab, setInspectorTab] = useState<(typeof INSPECTOR_TABS)[number]>("Overview");

  const inFlightRef = useRef(false);

  const load = useCallback(async () => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    setLoading(true);
    try {
      const params = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;
      const qAgent = params?.get("agent") || "";
      const qExec = params?.get("execution_id") || "";

      const res = await fetchAgentExecutions({ page: 1, page_size: 100 });
      if (res.status === "ok" && res.data) {
        const list = res.data.executions ?? [];
        setExecutions(list);
        if (qAgent) setAgentFilter(qAgent);
        if (qExec) {
          const match = list.find((e) => e.execution_id === qExec);
          if (match) setSelected(match);
        } else if (list.length > 0 && !selected) {
          setSelected(list[0]);
        }
        setError(null);
      } else {
        setError(res.message || "Execution history unavailable.");
      }
    } finally {
      setLoading(false);
      inFlightRef.current = false;
    }
  }, [selected]);

  useEffect(() => {
    load();
  }, [load]);

  const completed = executions.filter((e) => e.status === "COMPLETED").length;
  const failed = executions.filter((e) => e.status === "FAILED").length;
  const running = executions.filter((e) => e.status === "RUNNING" || e.status === "PENDING").length;
  const terminal = completed + failed;
  const successRate = terminal > 0 ? `${((completed / terminal) * 100).toFixed(1)}%` : "—";

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return executions.filter((e) => {
      if (q && !e.execution_id.toLowerCase().includes(q) && !e.business_id.toLowerCase().includes(q)) return false;
      if (agentFilter !== "ALL" && e.agent_name !== agentFilter) return false;
      if (statusFilter !== "ALL" && e.status !== statusFilter) return false;
      return true;
    });
  }, [executions, search, agentFilter, statusFilter]);

  return (
    <AdminShell title="Execution Explorer">
      {loading ? (
        <p className="text-xs text-[#64748B]">Loading execution history...</p>
      ) : error ? (
        <UnavailableState title="Execution History Unavailable" message={error} />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 text-xs">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Total Executions</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{executions.length}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Completed</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{completed}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Failed</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">{failed}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Running</p>
              <p className="mt-1 text-2xl font-bold text-blue-700">{running}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Success Rate</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{successRate}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
            <div className="lg:col-span-8">
              <SectionCard title={`Agent Executions (${filtered.length})`}>
                <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
                  <input
                    type="text"
                    placeholder="Search execution or business ID..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="rounded border border-[#E2E8F0] bg-white px-3 py-1.5"
                  />
                  <select value={agentFilter} onChange={(e) => setAgentFilter(e.target.value)} className="rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                    <option value="ALL">All Agents</option>
                    <option value="INTAKE_AGENT">Intake</option>
                    <option value="EVIDENCE_AGENT">Evidence</option>
                    <option value="VERIFICATION_AGENT">Verification</option>
                    <option value="CASE_AGENT">Case</option>
                  </select>
                  <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                    <option value="ALL">All Statuses</option>
                    <option value="COMPLETED">Completed</option>
                    <option value="FAILED">Failed</option>
                    <option value="RUNNING">Running</option>
                  </select>
                  <button type="button" onClick={load} className="rounded bg-[#064E3B] px-3 py-1.5 font-medium text-white">
                    Refresh
                  </button>
                </div>

                {filtered.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No agent executions match the current filters.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-500">
                          <th className="py-2 pr-3">Execution ID</th>
                          <th className="py-2 pr-3">Agent</th>
                          <th className="py-2 pr-3">Business ID</th>
                          <th className="py-2 pr-3">Status</th>
                          <th className="py-2">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {filtered.map((e) => (
                          <tr
                            key={`${e.agent_name}_${e.execution_id}`}
                            className={selected?.execution_id === e.execution_id ? "bg-emerald-50/60" : e.status === "FAILED" ? "bg-rose-50/50" : ""}
                          >
                            <td className="py-2 pr-3 font-mono">{e.execution_id}</td>
                            <td className="py-2 pr-3">{e.agent_name}</td>
                            <td className="py-2 pr-3 font-mono">{e.business_id}</td>
                            <td className="py-2 pr-3">
                              <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                                e.status === "COMPLETED" ? "bg-emerald-100 text-emerald-800"
                                : e.status === "FAILED" ? "bg-rose-100 text-rose-800"
                                : "bg-blue-100 text-blue-800"
                              }`}>
                                {e.status}
                              </span>
                            </td>
                            <td className="py-2">
                              <button
                                type="button"
                                onClick={() => { setSelected(e); setInspectorTab("Overview"); }}
                                className="rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                              >
                                Inspect
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SectionCard>
            </div>

            <div className="lg:col-span-4">
              <SectionCard title="Execution Inspector">
                {!selected ? (
                  <p className="text-xs text-slate-500">Select an execution to inspect.</p>
                ) : (
                  <div className="space-y-3 text-xs">
                    <div>
                      <div className="font-mono font-semibold text-slate-900">{selected.execution_id}</div>
                      <div className="text-slate-500">{selected.agent_name} · {selected.business_id}</div>
                    </div>

                    <div className="flex gap-1.5 border-b border-slate-200 pb-2">
                      {INSPECTOR_TABS.map((t) => (
                        <button
                          key={t}
                          type="button"
                          onClick={() => setInspectorTab(t)}
                          className={`rounded px-2.5 py-1 font-medium ${inspectorTab === t ? "bg-[#064E3B] text-white" : "bg-slate-100 text-slate-700"}`}
                        >
                          {t}
                        </button>
                      ))}
                    </div>

                    {inspectorTab === "Overview" && (
                      <div className="space-y-2">
                        <div><span className="text-slate-500">Status:</span> <span className="font-semibold">{selected.status}</span></div>
                        <div><span className="text-slate-500">Duration:</span> {selected.duration_ms != null ? `${selected.duration_ms} ms` : "Not recorded"}</div>
                        <div><span className="text-slate-500">Workflow ID:</span> <span className="font-mono">{selected.workflow_id || "—"}</span></div>
                        <div><span className="text-slate-500">Started:</span> {selected.started_at || "—"}</div>
                        <div><span className="text-slate-500">Ended:</span> {selected.ended_at || "—"}</div>
                        {selected.error_message && (
                          <div className="rounded border border-rose-200 bg-rose-50 p-2 text-rose-700">
                            Error: {selected.error_message}
                          </div>
                        )}
                        <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-2">
                          <Link href="/operations/workflows" className="font-medium text-emerald-800 underline">Open workflow →</Link>
                          <Link href="/operations/conversations" className="font-medium text-emerald-800 underline">Conversation traces →</Link>
                        </div>
                      </div>
                    )}

                    {inspectorTab === "Inputs & Outputs" && (
                      <div className="space-y-2">
                        <div>
                          <div className="font-medium text-slate-700">Input Summary</div>
                          <div className="rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-700">
                            {selected.input_summary || "—"}
                          </div>
                        </div>
                        <div>
                          <div className="font-medium text-slate-700">Output Summary</div>
                          <div className="rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-700">
                            {selected.output_summary || "—"}
                          </div>
                        </div>
                      </div>
                    )}

                    {inspectorTab === "Events" && (
                      <div className="space-y-2">
                        <div><span className="text-slate-500">Decision Taken:</span> {selected.decision_taken || "—"}</div>
                        <div><span className="text-slate-500">Next Node:</span> {selected.next_node || "—"}</div>
                        <div><span className="text-slate-500">Task Type:</span> {selected.task_type || "—"}</div>
                      </div>
                    )}
                  </div>
                )}
              </SectionCard>
            </div>
          </div>
        </div>
      )}
    </AdminShell>
  );
}
