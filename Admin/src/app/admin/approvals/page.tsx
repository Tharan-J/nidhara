"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi, getAdminToken, setAdminToken } from "@/lib/apiClient";

interface ReviewSummary {
  review_request_id: string;
  scheme_id: string;
  candidate_version_id: string;
  status: string;
  revision: number;
}

interface ReviewDetail extends ReviewSummary {
  candidate_publication_status: string | null;
  candidate_rules_count: number;
}

const QUEUE_TABS = [
  { label: "Review Queue", filter: "PENDING_REVIEW" },
  { label: "Pending Investigations", filter: "INVESTIGATION_REQUESTED" },
  { label: "Approved Updates", filter: "APPROVED" },
  { label: "Rejected Updates", filter: "REJECTED" },
] as const;

export default function AdminApprovalCentrePage() {
  const [activeTab, setActiveTab] = useState<string>("PENDING_REVIEW");
  const [reviews, setReviews] = useState<ReviewSummary[]>([]);
  const [selected, setSelected] = useState<ReviewDetail | null>(null);
  const [authState, setAuthState] = useState<"loading" | "ok" | "unauthorized" | "unavailable">("loading");
  const [username, setUsername] = useState("admin@nidhara.in");
  const [password, setPassword] = useState("");
  const [decisionComment, setDecisionComment] = useState("");
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setAuthState("loading");
    const res = await fetchAdminApi<{ reviews: ReviewSummary[] }>("/api/v1/case/admin/reviews");
    if (res.status === "unauthorized") {
      setAuthState("unauthorized");
      return;
    }
    if (res.status !== "ok" || !res.data) {
      setAuthState("unavailable");
      setActionNotice(res.message || "Unable to load review queue.");
      return;
    }
    setReviews(res.data.reviews);
    setAuthState("ok");
  }, []);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await fetchAdminApi<{ access_token: string }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    if (res.status === "ok" && res.data?.access_token) {
      setAdminToken(res.data.access_token);
      setActionNotice("Signed in.");
      await loadQueue();
    } else {
      setActionNotice(res.message || "Invalid credentials.");
    }
  };

  const handleSelectReview = async (id: string) => {
    const res = await fetchAdminApi<ReviewDetail>(`/api/v1/case/admin/reviews/${id}`);
    if (res.status === "ok" && res.data) {
      setSelected(res.data);
    } else {
      setActionNotice(res.message || "Unable to load review details.");
    }
  };

  const handleAction = async (decisionType: "APPROVE" | "REJECT" | "REQUEST_FURTHER_INVESTIGATION") => {
    if (!selected) return;
    if (!decisionComment.trim()) {
      setActionNotice("A mandatory decision comment is required before submitting.");
      return;
    }
    const idempotencyKey = `ui_${selected.review_request_id}_${decisionType}_${selected.revision}`;
    const res = await fetchAdminApi<{ status: string; revision: number }>(
      `/api/v1/case/admin/reviews/${selected.review_request_id}/decision`,
      {
        method: "POST",
        body: JSON.stringify({
          decision_type: decisionType,
          expected_revision: selected.revision,
          reason: decisionComment.trim(),
          idempotency_key: idempotencyKey,
        }),
      }
    );
    if (res.status === "ok" && res.data) {
      setActionNotice(`Decision recorded: ${res.data.status} (revision ${res.data.revision}). Publication remains separate.`);
      setDecisionComment("");
      await loadQueue();
      await handleSelectReview(selected.review_request_id);
    } else {
      setActionNotice(res.message || "Failed to submit decision.");
    }
  };

  const filtered = reviews.filter((r) => r.status === activeTab);

  return (
    <AdminShell title="Admin Approval Centre">
      <div className="rounded-lg border border-amber-200 bg-amber-50/70 px-4 py-2.5 text-xs text-amber-900">
        <strong>Scheme-Information Review Centre:</strong> Approval is distinct
        from official publication. Unsupported news cannot become officially
        confirmed solely by administrator approval.
      </div>

      {authState === "unauthorized" && (
        <SectionCard title="Administrator Sign-In Required">
          <form onSubmit={handleLogin} className="flex flex-wrap items-end gap-3 text-sm">
            <div>
              <label className="block text-xs text-slate-600">Admin Email</label>
              <input
                type="email"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="rounded border border-slate-300 px-3 py-1.5"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-600">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="rounded border border-slate-300 px-3 py-1.5"
              />
            </div>
            <button type="submit" className="rounded bg-slate-900 px-4 py-1.5 text-white">
              Sign In
            </button>
          </form>
        </SectionCard>
      )}

      {authState === "unavailable" && (
        <UnavailableState title="Backend Unavailable" message={actionNotice || "Case Agent API unreachable."} />
      )}

      {authState === "ok" && (
        <>
          <div className="flex items-center justify-between border-b border-slate-200">
            <div className="flex flex-wrap gap-1">
              {QUEUE_TABS.map((t) => (
                <button
                  key={t.filter}
                  onClick={() => setActiveTab(t.filter)}
                  className={`px-3 py-2 text-xs font-medium ${
                    activeTab === t.filter
                      ? "border-b-2 border-slate-900 text-slate-900"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
            {getAdminToken() && (
              <button
                onClick={() => {
                  setAdminToken(null);
                  setAuthState("unauthorized");
                }}
                className="text-xs text-slate-500 hover:text-slate-900"
              >
                Sign Out
              </button>
            )}
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <SectionCard title={`Queue (${filtered.length})`}>
              {filtered.length === 0 ? (
                <p className="text-xs text-slate-500">No items in this queue.</p>
              ) : (
                <ul className="divide-y divide-slate-100 text-xs">
                  {filtered.map((r) => (
                    <li key={r.review_request_id} className="flex items-center justify-between py-2">
                      <div>
                        <div className="font-semibold text-slate-900">{r.scheme_id}</div>
                        <div className="text-slate-500">
                          {r.review_request_id} · {r.candidate_version_id} · rev {r.revision}
                        </div>
                      </div>
                      <button
                        onClick={() => handleSelectReview(r.review_request_id)}
                        className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50"
                      >
                        Inspect
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard title="Review Detail & Decision">
              {!selected ? (
                <p className="text-xs text-slate-500">Select a review item to inspect evidence and decide.</p>
              ) : (
                <div className="space-y-3 text-xs">
                  <div className="rounded bg-slate-50 p-3">
                    <div><strong>Review ID:</strong> {selected.review_request_id}</div>
                    <div><strong>Scheme:</strong> {selected.scheme_id} ({selected.candidate_version_id})</div>
                    <div><strong>Review Status:</strong> {selected.status} (rev {selected.revision})</div>
                    <div><strong>Publication Status:</strong> {selected.candidate_publication_status ?? "DRAFT"}</div>
                    <div><strong>Structured Rules:</strong> {selected.candidate_rules_count}</div>
                  </div>

                  <textarea
                    rows={3}
                    placeholder="Mandatory decision comment..."
                    value={decisionComment}
                    onChange={(e) => setDecisionComment(e.target.value)}
                    className="w-full rounded border border-slate-300 p-2"
                  />

                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={() => handleAction("APPROVE")}
                      className="rounded bg-emerald-700 px-3 py-1.5 text-white hover:bg-emerald-800"
                    >
                      Approve
                    </button>
                    <button
                      onClick={() => handleAction("REQUEST_FURTHER_INVESTIGATION")}
                      className="rounded bg-amber-600 px-3 py-1.5 text-white hover:bg-amber-700"
                    >
                      Request Investigation
                    </button>
                    <button
                      onClick={() => handleAction("REJECT")}
                      className="rounded bg-rose-700 px-3 py-1.5 text-white hover:bg-rose-800"
                    >
                      Reject
                    </button>
                  </div>
                </div>
              )}
            </SectionCard>
          </div>
        </>
      )}

      {actionNotice && (
        <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
          {actionNotice}
        </div>
      )}
    </AdminShell>
  );
}
