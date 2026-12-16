"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

interface QueueItem {
  clarification_id: string;
  workflow_id: string;
  business_id: string;
  business_name?: string;
  status: string;
  priority?: string;
  question: string;
  updated_at?: string;
}

const TABS = [
  "All Open Cases",
  "Manual Review Required",
  "Awaiting Owner Response",
  "Resolved Cases",
] as const;

export default function VerificationQueuePage() {
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<(typeof TABS)[number]>("All Open Cases");
  const [search, setSearch] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    const res = await fetchAdminApi<{ queue: QueueItem[] }>("/api/v1/admin/verification/queue");
    if (res.status === "ok" && res.data) {
      setQueue(res.data.queue ?? []);
      setError(null);
    } else {
      setError(res.message || "Verification queue endpoint unavailable.");
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const manualCount = queue.filter((q) => q.status === "Manual Review Required").length;
  const awaitingCount = queue.filter((q) => q.status === "Awaiting Owner Response" || q.status === "PENDING").length;
  const resolvedCount = queue.filter((q) => q.status === "Resolved" || q.status === "COMPLETED").length;
  const openCount = queue.length - resolvedCount;

  const filtered = useMemo(() => {
    const s = search.trim().toLowerCase();
    return queue.filter((q) => {
      const isResolved = q.status === "Resolved" || q.status === "COMPLETED";
      if (tab === "All Open Cases" && isResolved) return false;
      if (tab === "Manual Review Required" && q.status !== "Manual Review Required") return false;
      if (tab === "Awaiting Owner Response" && q.status !== "Awaiting Owner Response" && q.status !== "PENDING") return false;
      if (tab === "Resolved Cases" && !isResolved) return false;
      if (
        s &&
        !q.clarification_id.toLowerCase().includes(s) &&
        !q.business_id.toLowerCase().includes(s) &&
        !(q.business_name || "").toLowerCase().includes(s)
      ) {
        return false;
      }
      return true;
    });
  }, [queue, tab, search]);

  return (
    <AdminShell title="Verification Queue">
      {loading ? (
        <p className="text-xs text-[#64748B]">Loading verification queue...</p>
      ) : error ? (
        <UnavailableState title="Verification Queue Unavailable" message={error} />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Open Review Cases</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{openCount}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Awaiting Owner Response</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">{awaitingCount}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Manual Review Required</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">{manualCount}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Resolved Cases</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{resolvedCount}</p>
            </div>
          </div>

          <SectionCard title={`Pending Owner Clarifications (${filtered.length})`}>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex flex-wrap gap-1.5">
                {TABS.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setTab(t)}
                    className={`rounded px-2.5 py-1 font-medium ${tab === t ? "bg-[#064E3B] text-white" : "bg-slate-100 text-slate-700"}`}
                  >
                    {t}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  placeholder="Search case or business..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="rounded border border-[#E2E8F0] bg-white px-3 py-1.5"
                />
                <button type="button" onClick={load} className="rounded bg-[#064E3B] px-3 py-1.5 font-medium text-white">
                  Refresh
                </button>
              </div>
            </div>

            {filtered.length === 0 ? (
              <p className="text-xs text-[#64748B]">No pending verification clarifications.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#E2E8F0] text-[#64748B]">
                    <tr>
                      <th className="py-2 pr-4">Case ID</th>
                      <th className="py-2 pr-4">Business</th>
                      <th className="py-2 pr-4">Workflow ID</th>
                      <th className="py-2 pr-4">Verification Issue</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {filtered.map((q) => (
                      <tr key={q.clarification_id}>
                        <td className="py-2 pr-4 font-mono">{q.clarification_id}</td>
                        <td className="py-2 pr-4">
                          <div className="font-medium text-slate-900">{q.business_name || q.business_id}</div>
                          <div className="text-[11px] text-slate-500">{q.business_id}</div>
                        </td>
                        <td className="py-2 pr-4 font-mono">{q.workflow_id}</td>
                        <td className="py-2 pr-4 text-slate-700">{q.question}</td>
                        <td className="py-2 pr-4">
                          <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                            q.status === "Resolved" || q.status === "COMPLETED"
                              ? "bg-emerald-100 text-emerald-800"
                              : q.status === "Manual Review Required"
                              ? "bg-rose-100 text-rose-800"
                              : "bg-amber-100 text-amber-800"
                          }`}>
                            {q.status}
                          </span>
                        </td>
                        <td className="py-2">
                          <Link
                            href={`/operations/verification?business_id=${encodeURIComponent(q.business_id)}&case_id=${encodeURIComponent(q.clarification_id)}`}
                            className="rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                          >
                            Review
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SectionCard>
        </div>
      )}
    </AdminShell>
  );
}
