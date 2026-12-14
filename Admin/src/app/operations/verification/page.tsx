"use client";

import Link from "next/link";
import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";
import { getDemoMode } from "@/lib/demoMode";

interface VerificationRun {
  verification_id: string;
  business_id: string;
  status: string;
}

export default function VerificationConsolePage() {
  const [runs, setRuns] = useState<VerificationRun[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<VerificationRun | null>(null);
  const [remarks, setRemarks] = useState("");
  const [decisionMsg, setDecisionMsg] = useState<string | null>(null);

  useEffect(() => {
    const params = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;
    const qBiz = params?.get("business_id") || "";
    const qCase = params?.get("case_id") || "";

    (async () => {
      const res = await fetchAdminApi<{ runs: VerificationRun[] }>("/api/v1/admin/verification/console");
      if (res.status === "ok" && res.data) {
        const list = res.data.runs ?? [];
        setRuns(list);
        if (qBiz || qCase) {
          const match = list.find(
            (r) => (qCase && r.verification_id === qCase) || (qBiz && r.business_id === qBiz)
          );
          setSelected(
            match || {
              verification_id: qCase || "case_selected",
              business_id: qBiz || "unknown",
              status: "PENDING_REVIEW",
            }
          );
        } else if (list.length > 0) {
          setSelected(list[0]);
        }
      } else {
        setError(res.message || "Verification console unavailable.");
      }
    })();
  }, []);

  const isDemo = typeof window !== "undefined" ? getDemoMode() : false;

  return (
    <AdminShell title="Verification Console">
      {error ? (
        <UnavailableState title="Verification Console Unavailable" message={error} />
      ) : !runs ? (
        <p className="text-xs text-[#64748B]">Loading verification runs...</p>
      ) : (
        <div className="space-y-4">
          {selected && (
            <>
              {/* Case Header */}
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-white px-4 py-2.5 text-xs">
                <div className="flex flex-wrap items-center gap-3">
                  <Link href="/business/verification" className="rounded border border-slate-300 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50">
                    ← Back to Queue
                  </Link>
                  <span className="text-slate-600">Selected Case: <strong className="font-mono text-slate-900">{selected.verification_id}</strong></span>
                  <span className="text-slate-600">Business: <strong className="font-mono text-slate-900">{selected.business_id}</strong></span>
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">{selected.status}</span>
                </div>
                <Link href="/operations/graph" className="rounded border border-slate-300 px-2.5 py-1 font-medium text-emerald-800 hover:bg-slate-50">
                  Evidence Graph
                </Link>
              </div>

              {/* 65:35 Two-Column Workspace */}
              <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
                <div className="space-y-4 lg:col-span-8">
                  <SectionCard title="Financial Evidence Comparison">
                    {isDemo ? (
                      <div className="space-y-4 text-xs">
                        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-amber-900">
                          Invoice and payment mismatch detected for {selected.business_id}.
                        </div>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                          <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3">
                            <div className="text-slate-500">Sales Invoice</div>
                            <div className="mt-1 text-xl font-bold text-slate-900">₹4,75,000</div>
                          </div>
                          <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3">
                            <div className="text-slate-500">Payment Received</div>
                            <div className="mt-1 text-xl font-bold text-slate-900">₹4,50,000</div>
                          </div>
                          <div className="rounded-lg border border-rose-200 bg-rose-50 p-3">
                            <div className="text-rose-700">Unreconciled Difference</div>
                            <div className="mt-1 text-xl font-bold text-rose-700">₹25,000</div>
                          </div>
                        </div>
                        <div>
                          <div className="mb-1 flex justify-between text-[11px] text-slate-600">
                            <span>Payment Reconciliation</span>
                            <span>94.74% recorded payment · 5.26% difference</span>
                          </div>
                          <div className="h-2.5 w-full rounded-full bg-amber-200">
                            <div className="h-2.5 rounded-full bg-[#0B5D3B]" style={{ width: "94.74%" }} />
                          </div>
                        </div>
                      </div>
                    ) : (
                      <p className="text-xs text-[#64748B]">
                        Detailed side-by-side financial comparison is not yet exposed by /api/v1/admin/verification/console.
                      </p>
                    )}
                  </SectionCard>

                  {isDemo && (
                    <SectionCard title="Verification Findings">
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs">
                          <thead className="border-b border-slate-200 text-slate-500">
                            <tr>
                              <th className="py-2 pr-4">Verification Check</th>
                              <th className="py-2 pr-4">Result</th>
                              <th className="py-2">Details</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            <tr>
                              <td className="py-2 pr-4 font-medium">Sales invoice</td>
                              <td className="py-2 pr-4"><span className="rounded bg-emerald-100 px-2 py-0.5 text-[11px] font-medium text-emerald-800">Available</span></td>
                              <td className="py-2 text-slate-600">Sales invoice document found and parsed. Amount: ₹4,75,000.</td>
                            </tr>
                            <tr>
                              <td className="py-2 pr-4 font-medium">Payment record</td>
                              <td className="py-2 pr-4"><span className="rounded bg-emerald-100 px-2 py-0.5 text-[11px] font-medium text-emerald-800">Available</span></td>
                              <td className="py-2 text-slate-600">Payment evidence found and parsed. Amount: ₹4,50,000.</td>
                            </tr>
                            <tr>
                              <td className="py-2 pr-4 font-medium">Amount reconciliation</td>
                              <td className="py-2 pr-4"><span className="rounded bg-rose-100 px-2 py-0.5 text-[11px] font-medium text-rose-800">Mismatch</span></td>
                              <td className="py-2 text-slate-600">Invoice (₹4,75,000) vs payment (₹4,50,000). Difference: ₹25,000.</td>
                            </tr>
                          </tbody>
                        </table>
                      </div>
                    </SectionCard>
                  )}
                </div>

                <div className="space-y-4 lg:col-span-4">
                  <SectionCard title="Administrator Review">
                    <div className="space-y-2.5 text-xs">
                      <label className="block font-medium text-slate-700">Remarks *</label>
                      <textarea
                        rows={3}
                        value={remarks}
                        onChange={(e) => setRemarks(e.target.value)}
                        placeholder="Enter verification decision remarks..."
                        className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                      />
                      <div className="flex flex-wrap gap-2">
                        {(["CLARIFICATION_REQUESTED", "REJECTED", "VERIFIED"] as const).map((nextStatus) => (
                          <button
                            key={nextStatus}
                            type="button"
                            onClick={() => {
                              if (!remarks.trim()) {
                                setDecisionMsg("Administrator remarks are mandatory.");
                                return;
                              }
                              if (!getDemoMode()) {
                                setDecisionMsg("Live manual verification decision endpoint is not yet exposed on /api/v1/admin/verification.");
                                return;
                              }
                              setRuns((prev) =>
                                prev ? prev.map((r) => (r.verification_id === selected.verification_id ? { ...r, status: nextStatus } : r)) : prev
                              );
                              setSelected({ ...selected, status: nextStatus });
                              setDecisionMsg(`Demo decision recorded: ${nextStatus}`);
                            }}
                            className={`rounded px-3 py-1.5 font-medium ${
                              nextStatus === "VERIFIED"
                                ? "bg-[#064E3B] text-white"
                                : nextStatus === "REJECTED"
                                ? "border border-rose-300 text-rose-700"
                                : "border border-amber-300 bg-amber-50 text-amber-800"
                            }`}
                          >
                            {nextStatus === "VERIFIED"
                              ? "Approve Verification"
                              : nextStatus === "REJECTED"
                              ? "Reject"
                              : "Request Clarification"}
                          </button>
                        ))}
                      </div>
                      {decisionMsg && <p className="text-[11px] font-medium text-slate-700">{decisionMsg}</p>}
                    </div>
                  </SectionCard>

                  <details className="rounded-xl border border-[#E2E8F0] bg-white p-4 text-xs">
                    <summary className="cursor-pointer font-semibold text-slate-800">
                      Verification Runs ({runs.length})
                    </summary>
                    <div className="mt-3 overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-[#E2E8F0] text-[#64748B]">
                          <tr>
                            <th className="py-1.5 pr-3">Verification ID</th>
                            <th className="py-1.5 pr-3">Business ID</th>
                            <th className="py-1.5 pr-3">Status</th>
                            <th className="py-1.5">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#E2E8F0]">
                          {runs.map((r) => (
                            <tr key={r.verification_id}>
                              <td className="py-1.5 pr-3 font-mono">{r.verification_id}</td>
                              <td className="py-1.5 pr-3">{r.business_id}</td>
                              <td className="py-1.5 pr-3">{r.status}</td>
                              <td className="py-1.5">
                                <button
                                  type="button"
                                  onClick={() => { setSelected(r); setDecisionMsg(null); }}
                                  className="rounded border border-slate-300 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                                >
                                  Inspect
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </AdminShell>
  );
}
