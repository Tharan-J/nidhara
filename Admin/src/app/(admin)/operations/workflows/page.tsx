"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { getDemoMode } from "@/lib/demoMode";
import { fetchWorkflows, type GlobalWorkflowItem } from "@/lib/monitoringApi";

function WorkflowsContent() {
  const [workflows, setWorkflows] = useState<GlobalWorkflowItem[]>([]);
  const [state, setState] = useState<"loading" | "ok" | "unauthorized" | "unavailable">("loading");
  const [message, setMessage] = useState<string>("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const searchParams = useSearchParams();
  const requestedWfId = searchParams.get("workflow_id");
  const requestedBizId = searchParams.get("business_id");
  const [selected, setSelected] = useState<GlobalWorkflowItem | null>(null);

  const inFlightRef = useRef(false);

  const load = useCallback(async (silent = false) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    if (!silent) setState("loading");
    try {
      const res = await fetchWorkflows({ page: 1, page_size: 100 });
      if (res.status === "unauthorized") {
        setState("unauthorized");
        setMessage(res.message || "Admin sign-in required.");
        return;
      }
      if (res.status !== "ok" || !res.data) {
        setState("unavailable");
        setMessage(res.message || "Orchestrator endpoint unavailable.");
        return;
      }
      const list = res.data.workflows || [];
      setWorkflows(list);
      if (requestedWfId || requestedBizId) {
        const match = list.find(
          (w) =>
            (requestedWfId && w.global_workflow_id === requestedWfId) ||
            (requestedBizId && w.business_id === requestedBizId)
        );
        if (match) setSelected(match);
      } else if (list.length > 0 && !selected) {
        setSelected(list[0]);
      }
      setState("ok");
    } finally {
      inFlightRef.current = false;
    }
  }, [selected, requestedWfId, requestedBizId]);

  useEffect(() => {
    load(false);
    if (getDemoMode()) return;
    const timer = setInterval(() => load(true), 5000);
    return () => clearInterval(timer);
  }, [load]);

  const completed = workflows.filter((w) => w.status === "COMPLETED").length;
  const inProgress = workflows.filter((w) => w.status === "RUNNING" || w.status === "IN_PROGRESS").length;
  const awaiting = workflows.filter((w) => w.status === "AWAITING_REVIEW" || w.status === "PAUSED").length;
  const failed = workflows.filter((w) => w.status === "FAILED").length;

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return workflows.filter((w) => {
      if (
        q &&
        !w.global_workflow_id.toLowerCase().includes(q) &&
        !(w.business_id || "").toLowerCase().includes(q) &&
        !(w.business_name || "").toLowerCase().includes(q)
      ) {
        return false;
      }
      if (statusFilter !== "ALL" && w.status !== statusFilter) return false;
      return true;
    });
  }, [workflows, search, statusFilter]);

  return (
    <AdminShell title="Workflow Monitor">
      {state === "loading" && <p className="text-xs text-slate-500">Loading workflows...</p>}
      {(state === "unauthorized" || state === "unavailable") && (
        <UnavailableState title={state === "unauthorized" ? "Authorization Required" : "Backend Unavailable"} message={message} />
      )}
      {state === "ok" && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 text-xs">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Total Workflows</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{workflows.length}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Completed</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{completed}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">In Progress</p>
              <p className="mt-1 text-2xl font-bold text-blue-700">{inProgress}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Awaiting Review</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">{awaiting}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Failed</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">{failed}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
            <div className="lg:col-span-8">
              <SectionCard title={`Global Workflows (${filtered.length})`}>
                <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
                  <input
                    type="text"
                    placeholder="Search business or workflow ID..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="rounded border border-[#E2E8F0] bg-white px-3 py-1.5"
                  />
                  <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                    <option value="ALL">All Statuses</option>
                    <option value="COMPLETED">COMPLETED</option>
                    <option value="RUNNING">RUNNING</option>
                    <option value="AWAITING_REVIEW">AWAITING_REVIEW</option>
                    <option value="FAILED">FAILED</option>
                  </select>
                  <button type="button" onClick={() => load(false)} className="rounded bg-[#064E3B] px-3 py-1.5 font-medium text-white">
                    Refresh
                  </button>
                </div>

                {filtered.length === 0 ? (
                  <p className="text-xs text-slate-500">No global workflows found.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-500">
                          <th className="py-2 pr-3">Business</th>
                          <th className="py-2 pr-3">Workflow ID</th>
                          <th className="py-2 pr-3">Stage</th>
                          <th className="py-2 pr-3">Status</th>
                          <th className="py-2">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {filtered.map((w) => (
                          <tr key={w.global_workflow_id} className={selected?.global_workflow_id === w.global_workflow_id ? "bg-emerald-50/60" : ""}>
                            <td className="py-2 pr-3">
                              <div className="font-medium text-slate-900">{w.business_name || w.business_id || "—"}</div>
                              <div className="text-[11px] text-slate-500">{w.business_id || "—"}</div>
                            </td>
                            <td className="py-2 pr-3 font-mono">{w.global_workflow_id}</td>
                            <td className="py-2 pr-3">{w.current_stage}</td>
                            <td className="py-2 pr-3">{w.status}</td>
                            <td className="py-2">
                              <button
                                type="button"
                                onClick={() => setSelected(w)}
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
              <SectionCard title="Workflow Inspector">
                {!selected ? (
                  <p className="text-xs text-slate-500">Select a workflow to inspect.</p>
                ) : (
                  <div className="space-y-3 text-xs">
                    <div>
                      <div className="font-semibold text-slate-900">{selected.business_name || selected.business_id || "Workflow"}</div>
                      <div className="font-mono text-[11px] text-slate-500">{selected.global_workflow_id} · rev {selected.revision}</div>
                      <div className="mt-1 text-[11px] text-slate-600">
                        Type: <span className="font-medium">{selected.workflow_type}</span> · Duration:{" "}
                        {selected.duration_ms != null ? `${selected.duration_ms} ms` : "—"} · Retries: {selected.retry_count ?? 0}
                      </div>
                    </div>
                    <div className="space-y-1.5 border-t border-slate-100 pt-2">
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                        Executed Nodes
                      </div>
                      {(selected.completed_nodes && selected.completed_nodes.length > 0
                        ? selected.completed_nodes
                        : selected.participating_agents || []
                      ).length === 0 ? (
                        <div className="text-[11px] text-slate-500">
                          Current stage: {selected.current_stage}
                        </div>
                      ) : (
                        (selected.completed_nodes && selected.completed_nodes.length > 0
                          ? selected.completed_nodes
                          : selected.participating_agents || []
                        ).map((nodeName) => (
                          <div key={nodeName} className="flex items-center justify-between rounded border border-slate-200 px-2.5 py-1.5">
                            <span className="font-medium text-slate-700">{nodeName}</span>
                            <span className="text-[11px] font-medium text-emerald-700">Completed</span>
                          </div>
                        ))
                      )}
                      {selected.pending_clarification && (
                        <div className="rounded border border-amber-200 bg-amber-50 px-2.5 py-2 text-[11px] text-amber-800">
                          Pending Clarification: {String((selected.pending_clarification as Record<string, unknown>).question || "Awaiting owner response")}
                        </div>
                      )}
                    </div>
                    {selected.status === "FAILED" && (
                      <div className="rounded border border-rose-200 bg-rose-50 px-2.5 py-2 text-[11px] text-rose-800">
                        Failed at agent: <span className="font-semibold">{selected.active_agent || selected.current_stage}</span>
                        {selected.error_message ? ` — ${selected.error_message}` : ""}
                      </div>
                    )}
                    <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-2">
                      {(selected.status === "AWAITING_REVIEW" || selected.status === "PAUSED") && selected.business_id && (
                        <Link
                          href={`/operations/verification?business_id=${encodeURIComponent(selected.business_id)}&case_id=${encodeURIComponent(selected.global_workflow_id)}`}
                          className="font-medium text-amber-800 underline"
                        >
                          Open Verification Case →
                        </Link>
                      )}
                      {selected.status === "COMPLETED" && (
                        <Link href="/business/schemes" className="font-medium text-emerald-800 underline">
                          Scheme Assessment →
                        </Link>
                      )}
                      <Link href={`/operations/explorer?execution_id=${encodeURIComponent(selected.global_workflow_id)}`} className="font-medium text-emerald-800 underline">
                        Execution History →
                      </Link>
                      <Link href="/business/users" className="font-medium text-emerald-800 underline">
                        MSME Profile →
                      </Link>
                      <Link href="/operations/graph" className="font-medium text-emerald-800 underline">
                        Evidence Graph →
                      </Link>
                    </div>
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

export default function WorkflowsPage() {
  return (
    <Suspense fallback={null}>
      <WorkflowsContent />
    </Suspense>
  );
}
