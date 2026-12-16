"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";
import { getDemoMode } from "@/lib/demoMode";

interface EvidenceRunItem {
  workflow_id: string;
  business_id: string;
  business_name?: string;
  status: string;
  evidence_count?: number;
  created_at?: string;
}

interface EvidenceSummary {
  total_runs: number;
  runs: EvidenceRunItem[];
}

function FinancialEvidenceContent() {
  const searchParams = useSearchParams();
  const requestedBizId = searchParams.get("business_id");
  const requestedRunId = searchParams.get("run_id");
  const [data, setData] = useState<EvidenceSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [selected, setSelected] = useState<EvidenceRunItem | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await fetchAdminApi<EvidenceSummary>("/api/v1/admin/evidence/summary");
    if (res.status === "ok" && res.data) {
      setData(res.data);
      if (requestedRunId || requestedBizId) {
        const match = (res.data.runs ?? []).find(
          (r) =>
            (requestedRunId && r.workflow_id === requestedRunId) ||
            (requestedBizId && r.business_id === requestedBizId)
        );
        if (match) setSelected(match);
      }
      setError(null);
    } else {
      setError(res.message || "Financial evidence summary unavailable.");
    }
  }, [requestedBizId, requestedRunId]);

  useEffect(() => {
    load();
  }, [load]);

  const runs = useMemo(() => data?.runs ?? [], [data]);
  const completedCount = runs.filter((r) => r.status === "COMPLETED").length;
  const pendingCount = runs.filter((r) => r.status === "PENDING" || r.status === "RUNNING").length;
  const failedCount = runs.filter((r) => r.status === "FAILED").length;

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return runs.filter((r) => {
      if (q && !r.workflow_id.toLowerCase().includes(q) && !r.business_id.toLowerCase().includes(q) && !(r.business_name || "").toLowerCase().includes(q)) {
        return false;
      }
      if (statusFilter !== "ALL" && r.status !== statusFilter) return false;
      return true;
    });
  }, [runs, search, statusFilter]);

  return (
    <AdminShell title="Financial Evidence">
      {error ? (
        <UnavailableState title="Financial Evidence Unavailable" message={error} />
      ) : !data ? (
        <p className="text-xs text-[#64748B]">Loading financial evidence...</p>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Total Evidence Runs</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{data.total_runs ?? runs.length}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Completed Runs</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{completedCount}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Pending Runs</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">{pendingCount}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Failed Runs</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">{failedCount}</p>
            </div>
          </div>

          <SectionCard title={`Evidence Runs (${data.total_runs ?? runs.length})`}>
            <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
              <input
                type="text"
                placeholder="Search workflow or business..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="rounded border border-[#E2E8F0] bg-white px-3 py-1.5"
              />
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                <option value="ALL">All Statuses</option>
                <option value="COMPLETED">COMPLETED</option>
                <option value="PENDING">PENDING</option>
                <option value="FAILED">FAILED</option>
              </select>
              <button type="button" onClick={load} className="rounded bg-[#064E3B] px-3 py-1.5 font-medium text-white">
                Refresh
              </button>
            </div>

            {filtered.length === 0 ? (
              <p className="text-xs text-[#64748B]">No evidence runs match the current filters.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#E2E8F0] text-[#64748B]">
                    <tr>
                      <th className="py-2 pr-4">Workflow ID</th>
                      <th className="py-2 pr-4">Business</th>
                      <th className="py-2 pr-4">Evidence Records</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {filtered.map((r) => (
                      <tr key={r.workflow_id}>
                        <td className="py-2 pr-4 font-mono">{r.workflow_id}</td>
                        <td className="py-2 pr-4">
                          <div className="font-medium text-slate-900">{r.business_name || r.business_id}</div>
                          <div className="text-[11px] text-slate-500">{r.business_id}</div>
                        </td>
                        <td className="py-2 pr-4">{r.evidence_count ?? "—"}</td>
                        <td className="py-2 pr-4">
                          <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                            r.status === "COMPLETED" ? "bg-emerald-100 text-emerald-800"
                            : r.status === "FAILED" ? "bg-rose-100 text-rose-800"
                            : "bg-amber-100 text-amber-800"
                          }`}>
                            {r.status}
                          </span>
                        </td>
                        <td className="py-2">
                          <button
                            type="button"
                            onClick={() => setSelected(r)}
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

          {selected && (
            <SectionCard title={`Evidence Run Inspector — ${selected.workflow_id}`}>
              <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
                <div><span className="text-slate-500">Business:</span> <span className="font-medium">{selected.business_name || selected.business_id}</span></div>
                <div><span className="text-slate-500">Business ID:</span> <span className="font-mono">{selected.business_id}</span></div>
                <div><span className="text-slate-500">Status:</span> <span className="font-semibold">{selected.status}</span></div>
                <div><span className="text-slate-500">Agent:</span> Evidence Intelligence</div>
                <div><span className="text-slate-500">Evidence Records:</span> {selected.evidence_count ?? "Not available"}</div>
                <div><span className="text-slate-500">Created:</span> {selected.created_at ?? "Not available"}</div>
              </div>

              <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4 text-[11px]">
                {[
                  { stage: "Intake Package", done: true },
                  { stage: "Document Extraction", done: selected.status === "COMPLETED" },
                  { stage: "Graph Construction", done: selected.status === "COMPLETED" },
                  { stage: "Verification Handoff", done: selected.status === "COMPLETED" },
                ].map((s) => (
                  <div key={s.stage} className={`rounded border px-2.5 py-1.5 font-medium ${s.done ? "border-emerald-200 bg-emerald-50 text-emerald-800" : selected.status === "FAILED" ? "border-rose-200 bg-rose-50 text-rose-800" : "border-slate-200 bg-slate-50 text-slate-600"}`}>
                    {s.stage}: {s.done ? "Completed" : selected.status === "FAILED" ? "Failed" : "Pending"}
                  </div>
                ))}
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-3 text-xs">
                {selected.status === "PENDING" && (
                  <button
                    type="button"
                    onClick={() => {
                      if (!getDemoMode()) {
                        setActionMsg("Live evidence run resume is not yet exposed on /api/v1/admin/evidence.");
                        return;
                      }
                      setData((prev) =>
                        prev ? { ...prev, runs: prev.runs.map((r) => (r.workflow_id === selected.workflow_id ? { ...r, status: "COMPLETED" } : r)) } : prev
                      );
                      setSelected({ ...selected, status: "COMPLETED" });
                      setActionMsg("Demo Resume Run completed.");
                    }}
                    className="rounded bg-[#064E3B] px-3 py-1.5 font-medium text-white"
                  >
                    Resume Run
                  </button>
                )}
                {selected.status === "FAILED" && (
                  <button
                    type="button"
                    onClick={() => {
                      if (!getDemoMode()) {
                        setActionMsg("Live evidence run retry is not yet exposed on /api/v1/admin/evidence.");
                        return;
                      }
                      setData((prev) =>
                        prev ? { ...prev, runs: prev.runs.map((r) => (r.workflow_id === selected.workflow_id ? { ...r, status: "COMPLETED" } : r)) } : prev
                      );
                      setSelected({ ...selected, status: "COMPLETED" });
                      setActionMsg("Demo Retry Run completed.");
                    }}
                    className="rounded border border-rose-300 px-3 py-1.5 font-medium text-rose-700"
                  >
                    Retry Run
                  </button>
                )}
                <Link href="/operations/graph" className="font-medium text-emerald-800 underline">Open Evidence Graph →</Link>
                <Link href={`/operations/explorer?execution_id=${encodeURIComponent(selected.workflow_id)}`} className="font-medium text-emerald-800 underline">
                  Open Execution Details →
                </Link>
              </div>
              {actionMsg && <p className="mt-2 text-xs font-medium text-slate-700">{actionMsg}</p>}
            </SectionCard>
          )}
        </div>
      )}
    </AdminShell>
  );
}

export default function FinancialEvidencePage() {
  return (
    <Suspense fallback={null}>
      <FinancialEvidenceContent />
    </Suspense>
  );
}
