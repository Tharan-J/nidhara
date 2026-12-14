"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Eye,
  Info,
  RefreshCw,
  Search,
  X,
  XCircle,
} from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { fetchAdminApi } from "@/lib/apiClient";
import { getDemoMode } from "@/lib/demoMode";

interface ProposedChange {
  field: string;
  current: string;
  proposed: string;
}

interface EvidenceSource {
  id: string;
  label: string;
  verification_status: string;
  reference?: string;
}

interface ReviewHistoryItem {
  timestamp: string;
  actor: string;
  action: string;
  remarks: string;
}

interface ReviewRecord {
  review_request_id: string;
  scheme_id: string;
  scheme_name?: string;
  current_version?: string;
  candidate_version_id: string;
  revision: number;
  status: string;
  candidate_publication_status?: string | null;
  submitted_at?: string;
  proposed_changes_summary?: string;
  proposed_changes?: ProposedChange[];
  supporting_evidence?: EvidenceSource[];
  history?: ReviewHistoryItem[];
}

const QUEUE_TABS = [
  { label: "Review queue", filter: "PENDING_REVIEW" },
  { label: "Investigations", filter: "INVESTIGATION_REQUESTED" },
  { label: "Approved", filter: "APPROVED" },
  { label: "Rejected", filter: "REJECTED" },
] as const;

export default function AdminApprovalCentrePage() {
  const [reviews, setReviews] = useState<ReviewRecord[]>([]);
  const [activeTab, setActiveTab] = useState<string>("PENDING_REVIEW");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ReviewRecord | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isDemo, setIsDemo] = useState(false);

  const [remarks, setRemarks] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [inspectedEvidence, setInspectedEvidence] = useState<EvidenceSource | null>(null);

  const loadReviews = useCallback(async () => {
    setLoadingList(true);
    setError(null);
    setIsDemo(getDemoMode());
    try {
      const res = await fetchAdminApi<{ reviews?: ReviewRecord[] }>("/api/v1/case/admin/reviews");
      if (res.status === "ok" && res.data) {
        const list = res.data.reviews ?? [];
        setReviews(list);
        if (!selectedId && list.length > 0) {
          setSelectedId(list[0].review_request_id);
        }
      } else {
        setReviews([]);
        if (res.httpStatus === 401) {
          setError("Session expired or sign-in required. Please sign in again.");
        } else if (res.httpStatus === 403) {
          setError("Insufficient permissions. SCHEME_REVIEWER or SUPER_ADMIN role is required.");
        } else if (res.httpStatus === 503) {
          setError("Case Agent or backend service is currently unavailable (HTTP 503).");
        } else {
          setError(res.message || "Review queue is unavailable.");
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reviews.");
    } finally {
      setLoadingList(false);
    }
  }, [selectedId]);

  useEffect(() => {
    loadReviews();
  }, [loadReviews]);

  const loadDetail = useCallback(async (reviewId: string) => {
    setLoadingDetail(true);
    setInspectedEvidence(null);
    try {
      const res = await fetchAdminApi<{ review?: ReviewRecord } & Partial<ReviewRecord>>(
        `/api/v1/case/admin/reviews/${encodeURIComponent(reviewId)}`
      );
      if (res.status === "ok" && res.data) {
        const rec = res.data.review ?? (res.data as ReviewRecord);
        setDetail(rec);
      } else {
        setDetail(null);
      }
    } catch {
      setDetail(null);
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  useEffect(() => {
    if (selectedId) {
      loadDetail(selectedId);
    } else {
      setDetail(null);
    }
  }, [selectedId, loadDetail]);

  const counts = useMemo(() => {
    return {
      PENDING_REVIEW: reviews.filter((r) => r.status === "PENDING_REVIEW").length,
      INVESTIGATION_REQUESTED: reviews.filter((r) => r.status === "INVESTIGATION_REQUESTED").length,
      APPROVED: reviews.filter((r) => r.status === "APPROVED").length,
      REJECTED: reviews.filter((r) => r.status === "REJECTED").length,
    };
  }, [reviews]);

  const filteredReviews = useMemo(() => {
    return reviews.filter((r) => {
      if (r.status !== activeTab) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        return (
          (r.scheme_name ?? r.scheme_id).toLowerCase().includes(q) ||
          r.scheme_id.toLowerCase().includes(q) ||
          r.review_request_id.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [reviews, activeTab, search]);

  const handleDecision = async (decision: "APPROVE" | "INVESTIGATION_REQUESTED" | "REJECT") => {
    if (!detail || submitting) return;
    if (!remarks.trim()) {
      setActionError("Administrator rationale is required before submitting a decision.");
      return;
    }
    setActionError(null);
    setActionMsg(null);
    setSubmitting(true);
    try {
      const res = await fetchAdminApi<{ status?: string }>(
        `/api/v1/case/admin/reviews/${encodeURIComponent(detail.review_request_id)}/decision`,
        {
          method: "POST",
          body: JSON.stringify({ decision, remarks: remarks.trim() }),
        }
      );
      if (res.status === "ok") {
        setActionMsg(`Decision (${decision}) recorded.`);
        setRemarks("");
        await loadReviews();
        await loadDetail(detail.review_request_id);
        setActiveTab(
          decision === "APPROVE"
            ? "APPROVED"
            : decision === "REJECT"
            ? "REJECTED"
            : "INVESTIGATION_REQUESTED"
        );
      } else {
        setActionError(res.message || "Decision endpoint is unavailable.");
      }
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to submit decision.");
    } finally {
      setSubmitting(false);
    }
  };

  const hasUnverifiedSource = (detail?.supporting_evidence ?? []).some(
    (e) => e.verification_status.toLowerCase() !== "verified"
  );
  const isReadOnly = detail?.status === "APPROVED" || detail?.status === "REJECTED";

  return (
    <AdminShell title="Admin Approval Centre">
      <div className="space-y-5">
        <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900">
          <Info className="h-4 w-4 shrink-0 text-amber-600" />
          Internal approval does not constitute official publication.
        </div>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">{error}</div>
        )}

        {/* 4 Summary KPI Cards */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <button
            type="button"
            onClick={() => setActiveTab("PENDING_REVIEW")}
            className={`flex items-center gap-3 rounded-xl border bg-white p-4 text-left shadow-sm ${
              activeTab === "PENDING_REVIEW" ? "border-amber-400" : "border-slate-200"
            }`}
          >
            <div className="rounded-lg bg-amber-50 p-2.5 text-amber-600">
              <Clock className="h-5 w-5" />
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Pending review</div>
              <div className="text-2xl font-bold text-slate-900">{error ? "Unavailable" : counts.PENDING_REVIEW}</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("INVESTIGATION_REQUESTED")}
            className={`flex items-center gap-3 rounded-xl border bg-white p-4 text-left shadow-sm ${
              activeTab === "INVESTIGATION_REQUESTED" ? "border-blue-400" : "border-slate-200"
            }`}
          >
            <div className="rounded-lg bg-blue-50 p-2.5 text-blue-600">
              <Search className="h-5 w-5" />
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Under investigation</div>
              <div className="text-2xl font-bold text-slate-900">{error ? "Unavailable" : counts.INVESTIGATION_REQUESTED}</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("APPROVED")}
            className={`flex items-center gap-3 rounded-xl border bg-white p-4 text-left shadow-sm ${
              activeTab === "APPROVED" ? "border-emerald-400" : "border-slate-200"
            }`}
          >
            <div className="rounded-lg bg-emerald-50 p-2.5 text-emerald-600">
              <CheckCircle2 className="h-5 w-5" />
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Approved</div>
              <div className="text-2xl font-bold text-slate-900">{error ? "Unavailable" : counts.APPROVED}</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("REJECTED")}
            className={`flex items-center gap-3 rounded-xl border bg-white p-4 text-left shadow-sm ${
              activeTab === "REJECTED" ? "border-rose-400" : "border-slate-200"
            }`}
          >
            <div className="rounded-lg bg-rose-50 p-2.5 text-rose-600">
              <XCircle className="h-5 w-5" />
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500">Rejected</div>
              <div className="text-2xl font-bold text-slate-900">{error ? "Unavailable" : counts.REJECTED}</div>
            </div>
          </button>
        </div>

        {/* 35% Queue / 65% Inspector */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-5">
            <div className="flex flex-wrap gap-1 border-b border-slate-200 pb-2 text-xs font-medium">
              {QUEUE_TABS.map((t) => {
                const count = counts[t.filter];
                const active = activeTab === t.filter;
                return (
                  <button
                    key={t.filter}
                    type="button"
                    onClick={() => setActiveTab(t.filter)}
                    className={`rounded-md px-2.5 py-1.5 ${
                      active ? "bg-[#14532d] text-white" : "text-slate-600 hover:bg-slate-100"
                    }`}
                  >
                    {t.label} ({count})
                  </button>
                );
              })}
            </div>

            <div className="flex gap-2">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search schemes in queue..."
                  className="w-full rounded-lg border border-slate-200 py-1.5 pl-8 pr-3 text-xs text-slate-700 focus:border-emerald-600 focus:outline-none"
                />
              </div>
              <button
                type="button"
                onClick={loadReviews}
                aria-label="Refresh queue"
                className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
              >
                <RefreshCw className={`h-4 w-4 ${loadingList ? "animate-spin" : ""}`} />
              </button>
            </div>

            <div className="space-y-2">
              {loadingList ? (
                <div className="py-8 text-center text-xs text-slate-400">Loading reviews...</div>
              ) : filteredReviews.length === 0 ? (
                <div className="py-8 text-center text-xs text-slate-400">No reviews in this status.</div>
              ) : (
                filteredReviews.map((r) => {
                  const active = selectedId === r.review_request_id;
                  return (
                    <div
                      key={r.review_request_id}
                      className={`rounded-lg border p-3 transition ${
                        active ? "border-emerald-400 bg-emerald-50/60" : "border-slate-200 bg-white hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="text-xs font-bold text-slate-900">
                            {r.scheme_name ?? r.scheme_id}
                          </div>
                          <div className="text-[11px] text-slate-500">
                            Candidate {r.candidate_version_id} • Rev {r.revision}
                          </div>
                        </div>
                        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                          {r.status.replace(/_/g, " ")}
                        </span>
                      </div>
                      {r.proposed_changes_summary && (
                        <p className="mt-1.5 text-[11px] text-slate-600">{r.proposed_changes_summary}</p>
                      )}
                      <div className="mt-2 flex items-center justify-between">
                        <span className="text-[11px] text-slate-400">{r.review_request_id}</span>
                        <button
                          type="button"
                          onClick={() => setSelectedId(r.review_request_id)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          <Eye className="h-3 w-3" /> Inspect
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Right: Review Details */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
            {loadingDetail ? (
              <div className="py-12 text-center text-xs text-slate-400">Loading review details...</div>
            ) : !detail ? (
              <div className="py-12 text-center text-xs text-slate-400">
                Select a review from the queue to inspect its details.
              </div>
            ) : (
              <div className="space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div>
                    <div className="text-xs font-medium text-slate-500">Review details</div>
                    <h3 className="text-lg font-bold text-slate-900">{detail.scheme_name ?? detail.scheme_id}</h3>
                    <div className="mt-1 flex flex-wrap gap-3 text-xs text-slate-600">
                      <span>Candidate: <strong>{detail.candidate_version_id}</strong></span>
                      <span>Current: <strong>{detail.current_version ?? "—"}</strong></span>
                      <span>Review ID: <strong>{detail.review_request_id}</strong></span>
                      <span>Revision: <strong>{detail.revision}</strong></span>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <span className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-medium text-amber-800">
                      Review: {detail.status.replace(/_/g, " ")}
                    </span>
                    <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
                      Publication: {detail.candidate_publication_status ?? "Draft"}
                    </span>
                  </div>
                </div>

                {/* Proposed changes */}
                <div>
                  <h4 className="mb-2 text-xs font-semibold text-slate-800">Proposed changes</h4>
                  <div className="overflow-x-auto rounded-lg border border-slate-200">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-3 py-2">Field</th>
                          <th className="px-3 py-2">Current</th>
                          <th className="px-3 py-2">Proposed</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(detail.proposed_changes ?? []).length === 0 ? (
                          <tr>
                            <td colSpan={3} className="px-3 py-3 text-center text-slate-400">
                              No field-level changes recorded.
                            </td>
                          </tr>
                        ) : (
                          (detail.proposed_changes ?? []).map((pc) => (
                            <tr key={pc.field}>
                              <td className="px-3 py-2 font-medium text-slate-700">{pc.field}</td>
                              <td className="px-3 py-2 text-slate-500">{pc.current}</td>
                              <td className="px-3 py-2 text-slate-800">{pc.proposed}</td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Supporting evidence */}
                <div>
                  <h4 className="mb-2 text-xs font-semibold text-slate-800">Supporting evidence</h4>
                  <div className="overflow-x-auto rounded-lg border border-slate-200">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-3 py-2">Source</th>
                          <th className="px-3 py-2">Verification</th>
                          <th className="px-3 py-2 text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(detail.supporting_evidence ?? []).length === 0 ? (
                          <tr>
                            <td colSpan={3} className="px-3 py-3 text-center text-slate-400">
                              No supporting evidence attached.
                            </td>
                          </tr>
                        ) : (
                          (detail.supporting_evidence ?? []).map((ev) => (
                            <tr key={ev.id}>
                              <td className="px-3 py-2 font-medium text-slate-700">{ev.label}</td>
                              <td className="px-3 py-2">
                                <span className="rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-800">
                                  {ev.verification_status}
                                </span>
                              </td>
                              <td className="px-3 py-2 text-right">
                                <button
                                  type="button"
                                  onClick={() => setInspectedEvidence(ev)}
                                  className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                                >
                                  <Eye className="h-3 w-3" /> View evidence
                                </button>
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                  {inspectedEvidence && (
                    <div className="mt-2 flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                      <div>
                        <div className="font-semibold text-slate-800">{inspectedEvidence.label}</div>
                        <div className="text-slate-500">
                          Status: {inspectedEvidence.verification_status}
                          {inspectedEvidence.reference ? ` • Ref: ${inspectedEvidence.reference}` : ""}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setInspectedEvidence(null)}
                        className="rounded p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}
                </div>

                {/* Decision */}
                <div className="space-y-3 border-t border-slate-100 pt-4">
                  <h4 className="text-xs font-semibold text-slate-800">Decision</h4>
                  {isReadOnly ? (
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                      This review is <strong>{detail.status}</strong> and is read-only.
                    </div>
                  ) : (
                    <>
                      <textarea
                        value={remarks}
                        onChange={(e) => {
                          setRemarks(e.target.value);
                          setActionError(null);
                        }}
                        rows={3}
                        placeholder="Enter decision rationale *"
                        className="w-full rounded-lg border border-slate-200 p-2.5 text-xs text-slate-800 focus:border-emerald-600 focus:outline-none"
                      />
                      {actionError && <p className="text-xs font-medium text-rose-600">{actionError}</p>}
                      {actionMsg && <p className="text-xs font-medium text-emerald-700">{actionMsg}</p>}
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          disabled={submitting}
                          onClick={() => handleDecision("INVESTIGATION_REQUESTED")}
                          className="rounded-lg border border-emerald-700 bg-white px-3.5 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-50 disabled:opacity-50"
                        >
                          Request investigation
                        </button>
                        <button
                          type="button"
                          disabled={submitting}
                          onClick={() => handleDecision("REJECT")}
                          className="rounded-lg border border-rose-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                        >
                          Reject
                        </button>
                        <button
                          type="button"
                          disabled={submitting || hasUnverifiedSource}
                          onClick={() => handleDecision("APPROVE")}
                          className="rounded-lg bg-[#14532d] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#166534] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-400"
                        >
                          Approve
                        </button>
                        {hasUnverifiedSource && (
                          <span className="text-[11px] text-slate-500">
                            Review source evidence before approval.
                          </span>
                        )}
                      </div>
                    </>
                  )}
                </div>

                {/* History */}
                {(detail.history ?? []).length > 0 && (
                  <div className="border-t border-slate-100 pt-3">
                    <h4 className="mb-2 text-xs font-semibold text-slate-800">Review history</h4>
                    <div className="space-y-1.5">
                      {(detail.history ?? []).map((h, idx) => (
                        <div key={idx} className="flex items-center justify-between text-[11px] text-slate-600">
                          <span>
                            <strong>{h.action}</strong> by {h.actor}: {h.remarks}
                          </span>
                          <span className="text-slate-400">{h.timestamp}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {isDemo && (
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600 shadow-sm">
            <AlertTriangle className="h-4 w-4 shrink-0 text-slate-500" />
            Demo records only. No official scheme changes are represented.
          </div>
        )}
      </div>
    </AdminShell>
  );
}
