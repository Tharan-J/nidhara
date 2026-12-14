"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

interface SchemeItem {
  scheme_id: string;
  name?: string;
  version?: string;
  status?: string;
  category?: string;
}

interface ReviewItem {
  review_id?: string;
  review_request_id?: string;
  scheme_id: string;
  scheme_name?: string;
  candidate_version?: string;
  status: string;
  proposed_changes?: string;
}

const INSPECTOR_TABS = ["Overview", "Rules", "Sources", "Version History"] as const;

export default function SchemeIntelligencePage() {
  const [schemes, setSchemes] = useState<SchemeItem[]>([]);
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<SchemeItem | null>(null);
  const [tab, setTab] = useState<(typeof INSPECTOR_TABS)[number]>("Overview");

  const load = useCallback(async () => {
    setLoading(true);
    const [sRes, rRes] = await Promise.all([
      fetchAdminApi<{ schemes?: SchemeItem[] }>("/api/v1/case/schemes"),
      fetchAdminApi<{ reviews?: ReviewItem[] }>("/api/v1/case/admin/reviews"),
    ]);
    if (sRes.status === "ok" && sRes.data) {
      const list = sRes.data.schemes ?? [];
      setSchemes(list);
      if (list.length > 0 && !selected) setSelected(list[0]);
      setError(null);
    } else {
      setError(sRes.message || "Scheme intelligence unavailable.");
    }
    if (rRes.status === "ok" && rRes.data) {
      setReviews(rRes.data.reviews ?? []);
    }
    setLoading(false);
  }, [selected]);

  useEffect(() => {
    load();
  }, [load]);

  const pendingReviews = reviews.filter((r) => r.status === "PENDING_REVIEW").length;
  const approvedAwaiting = reviews.filter((r) => r.status === "APPROVED").length;
  const underInvestigation = reviews.filter((r) => r.status === "INVESTIGATING" || r.status === "FURTHER_INVESTIGATION_REQUIRED").length;

  const filteredSchemes = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return schemes;
    return schemes.filter(
      (s) => s.scheme_id.toLowerCase().includes(q) || (s.name || "").toLowerCase().includes(q)
    );
  }, [schemes, search]);

  return (
    <AdminShell title="Live Scheme Intelligence">
      {loading ? (
        <p className="text-xs text-[#64748B]">Loading scheme intelligence...</p>
      ) : error ? (
        <UnavailableState title="Scheme Intelligence Unavailable" message={error} />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Published Scheme Records</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{schemes.length}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Pending Reviews</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">{pendingReviews}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Approved Awaiting Publication</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{approvedAwaiting}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Under Investigation</p>
              <p className="mt-1 text-2xl font-bold text-slate-700">{underInvestigation}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-8">
              <SectionCard title={`Published Schemes (${filteredSchemes.length})`}>
                <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
                  <input
                    type="text"
                    placeholder="Search schemes by name or ID..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="rounded border border-[#E2E8F0] bg-white px-3 py-1.5"
                  />
                  <button type="button" onClick={load} className="rounded bg-[#064E3B] px-3 py-1.5 font-medium text-white">
                    Refresh
                  </button>
                </div>
                {filteredSchemes.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No published schemes found.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-500">
                          <th className="py-2 pr-3">Scheme</th>
                          <th className="py-2 pr-3">Published Version</th>
                          <th className="py-2 pr-3">Publication Status</th>
                          <th className="py-2">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {filteredSchemes.map((s) => (
                          <tr key={s.scheme_id} className={selected?.scheme_id === s.scheme_id ? "bg-emerald-50/60" : ""}>
                            <td className="py-2 pr-3">
                              <div className="font-semibold text-slate-900">{s.name || s.scheme_id}</div>
                              <div className="text-[11px] text-slate-500">{s.scheme_id}</div>
                            </td>
                            <td className="py-2 pr-3 font-mono">{s.version || "v1.0"}</td>
                            <td className="py-2 pr-3">
                              <span className="rounded bg-emerald-100 px-2 py-0.5 text-[11px] font-medium text-emerald-800">
                                {s.status || "PUBLISHED"}
                              </span>
                            </td>
                            <td className="py-2">
                              <button
                                type="button"
                                onClick={() => { setSelected(s); setTab("Overview"); }}
                                className="rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                              >
                                View details
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SectionCard>

              <SectionCard title={`Candidate Updates (${reviews.length})`}>
                {reviews.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No candidate updates queued.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-500">
                          <th className="py-2 pr-3">Scheme</th>
                          <th className="py-2 pr-3">Proposed Change</th>
                          <th className="py-2 pr-3">Review Status</th>
                          <th className="py-2">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {reviews.map((r, idx) => (
                          <tr key={r.review_id || r.review_request_id || idx}>
                            <td className="py-2 pr-3">
                              <div className="font-semibold text-slate-900">{r.scheme_name || r.scheme_id}</div>
                              <div className="text-[11px] text-slate-500">{r.scheme_id}</div>
                            </td>
                            <td className="py-2 pr-3 text-slate-700">{r.proposed_changes || "Candidate update"}</td>
                            <td className="py-2 pr-3">{r.status}</td>
                            <td className="py-2">
                              <Link href="/admin/approvals" className="rounded bg-[#064E3B] px-2.5 py-1 text-[11px] font-medium text-white">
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

            <div className="lg:col-span-4">
              <SectionCard title="Scheme Version Inspector">
                {!selected ? (
                  <p className="text-xs text-slate-500">Select a scheme to inspect.</p>
                ) : (
                  <div className="space-y-3 text-xs">
                    <div>
                      <div className="font-semibold text-slate-900">{selected.name || selected.scheme_id}</div>
                      <div className="text-[11px] text-slate-500">{selected.scheme_id} · {selected.version || "v1.0"}</div>
                    </div>

                    <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2">
                      {INSPECTOR_TABS.map((t) => (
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

                    {tab === "Overview" && (
                      <div className="space-y-1.5">
                        <div><span className="text-slate-500">Category:</span> {selected.category || "MSME"}</div>
                        <div><span className="text-slate-500">Status:</span> {selected.status || "PUBLISHED"}</div>
                      </div>
                    )}
                    {tab === "Rules" && (
                      <p className="text-slate-500">Rule-based eligibility criteria are evaluated by the Case Agent.</p>
                    )}
                    {tab === "Sources" && (
                      <p className="text-slate-500">Official source verification is tracked per candidate review.</p>
                    )}
                    {tab === "Version History" && (
                      <div className="space-y-1.5">
                        <div className="rounded border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 font-medium text-emerald-800">
                          {selected.version || "v1.0"} — Current published record
                        </div>
                      </div>
                    )}

                    <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-2">
                      <Link href="/admin/approvals" className="font-medium text-emerald-800 underline">View pending review →</Link>
                      <Link href="/business/schemes" className="font-medium text-emerald-800 underline">Open scheme directory →</Link>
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
