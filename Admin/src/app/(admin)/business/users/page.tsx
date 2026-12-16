"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";
import { getDemoMode } from "@/lib/demoMode";
import { validateReturnTo } from "@/lib/navigation";

interface BusinessProfileDetail {
  business_id: string;
  business_name?: string | null;
  owner_name?: string | null;
  sector?: string | null;
  location?: string | null;
  preferred_language?: string | null;
  workflow_id?: string | null;
  stage?: string | null;
  status?: string | null;
  created_at?: string | null;
  collected_data?: Record<string, unknown>;
  evidence_runs?: { workflow_id: string; status: string; created_at?: string | null }[];
  verification_runs?: { verification_id: string; status: string; created_at?: string | null }[];
}

interface BusinessItem {
  business_id: string;
  business_name?: string;
  sector?: string;
  location?: string;
  workflow_id?: string | null;
  stage?: string;
  status: string;
  created_at: string | null;
}

const PROFILE_TABS = [
  "Overview",
  "Evidence",
  "Verification",
  "Scheme Matching",
  "Credit Dossier",
  "Activity",
] as const;

function MsmeDirectoryContent() {
  const [search, setSearch] = useState("");
  const [sectorFilter, setSectorFilter] = useState("ALL");
  const [locationFilter, setLocationFilter] = useState("ALL");
  const [stageFilter, setStageFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [businesses, setBusinesses] = useState<BusinessItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<BusinessItem | null>(null);
  const searchParams = useSearchParams();
  const requestedBizId = searchParams.get("business_id");
  const requestedTab = searchParams.get("tab");
  const returnTo = searchParams.get("returnTo");
  const [profileTab, setProfileTab] = useState<(typeof PROFILE_TABS)[number]>(() =>
    PROFILE_TABS.includes(requestedTab as (typeof PROFILE_TABS)[number])
      ? (requestedTab as (typeof PROFILE_TABS)[number])
      : "Overview"
  );
  const [remarks, setRemarks] = useState("");
  const [decisionMsg, setDecisionMsg] = useState<string | null>(null);
  const [profileDetail, setProfileDetail] = useState<BusinessProfileDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    if (!selected?.business_id) {
      setProfileDetail(null);
      return;
    }
    let cancelled = false;
    setDetailLoading(true);
    setProfileDetail(null);
    fetchAdminApi<BusinessProfileDetail>(`/api/v1/admin/businesses/${encodeURIComponent(selected.business_id)}`)
      .then((res) => {
        if (!cancelled && res.status === "ok" && res.data) {
          setProfileDetail(res.data);
        }
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selected?.business_id]);

  const load = useCallback(async () => {
    setLoading(true);
    const q = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    const res = await fetchAdminApi<{ businesses: BusinessItem[] }>(`/api/v1/admin/businesses${q}`);
    if (res.status === "ok" && res.data) {
      const list = res.data.businesses ?? [];
      setBusinesses(list);
      if (requestedBizId) {
        const match = list.find((b) => b.business_id === requestedBizId);
        if (match) setSelected(match);
      }
      setError(null);
    } else {
      setError(res.message || "MSME directory unavailable.");
    }
    setLoading(false);
  }, [search, requestedBizId]);

  useEffect(() => {
    load();
  }, [load]);

  const sectors = useMemo(
    () => Array.from(new Set(businesses.map((b) => b.sector).filter(Boolean) as string[])),
    [businesses]
  );
  const locations = useMemo(
    () => Array.from(new Set(businesses.map((b) => b.location).filter(Boolean) as string[])),
    [businesses]
  );
  const stages = useMemo(
    () => Array.from(new Set(businesses.map((b) => b.stage).filter(Boolean) as string[])),
    [businesses]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return businesses.filter((b) => {
      if (q && !b.business_id.toLowerCase().includes(q) && !(b.business_name || "").toLowerCase().includes(q)) {
        return false;
      }
      if (sectorFilter !== "ALL" && b.sector !== sectorFilter) return false;
      if (locationFilter !== "ALL" && b.location !== locationFilter) return false;
      if (stageFilter !== "ALL" && b.stage !== stageFilter) return false;
      return true;
    });
  }, [businesses, search, sectorFilter, locationFilter, stageFilter]);

  const verifiedCount = businesses.filter((b) => b.status === "Verified" || b.status === "COMPLETED").length;
  const pendingCount = businesses.length - verifiedCount;
  const readyCount = businesses.filter((b) => b.stage === "Application ready").length;

  return (
    <AdminShell title={selected ? "MSME Profile" : "MSME Directory"}>
      {returnTo && (
        <div className="mb-3">
          <Link
            href={validateReturnTo(returnTo, "/business/users")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            ← Back to originating view
          </Link>
        </div>
      )}
      {!selected && (
      <>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
          <p className="text-[#64748B]">Total Registered MSMEs</p>
          <p className="mt-1 text-2xl font-bold text-[#1F2937]">{businesses.length}</p>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
          <p className="text-[#64748B]">Verified Profiles</p>
          <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{verifiedCount}</p>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
          <p className="text-[#64748B]">Awaiting Verification</p>
          <p className="mt-1 text-2xl font-bold text-amber-700">{pendingCount}</p>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
          <p className="text-[#64748B]">Application Ready</p>
          <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{readyCount}</p>
        </div>
      </div>

      <SectionCard title="Registered MSMEs">
        <div className="mb-4 flex flex-wrap items-center gap-2 text-xs">
          <input
            type="text"
            placeholder="Search business name or ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="rounded border border-[#E2E8F0] bg-white px-3 py-1.5"
          />
          <select value={sectorFilter} onChange={(e) => setSectorFilter(e.target.value)} className="rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5">
            <option value="ALL">All Sectors</option>
            {sectors.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select value={locationFilter} onChange={(e) => setLocationFilter(e.target.value)} className="rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5">
            <option value="ALL">All Locations</option>
            {locations.map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
          <select value={stageFilter} onChange={(e) => setStageFilter(e.target.value)} className="rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5">
            <option value="ALL">All Stages</option>
            {stages.map((st) => <option key={st} value={st}>{st}</option>)}
          </select>
          <button
            type="button"
            onClick={() => { setSearch(""); setSectorFilter("ALL"); setLocationFilter("ALL"); setStageFilter("ALL"); }}
            className="rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-slate-700"
          >
            Clear
          </button>
          <button
            type="button"
            onClick={load}
            className="rounded bg-[#064E3B] px-3 py-1.5 font-medium text-white"
          >
            Refresh
          </button>
        </div>

        {loading ? (
          <p className="text-xs text-[#64748B]">Loading MSME directory...</p>
        ) : error ? (
          <UnavailableState title="MSME Directory Unavailable" message={error} />
        ) : filtered.length === 0 ? (
          <p className="text-xs text-[#64748B]">No MSMEs match the current filters.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-4 font-medium">Business</th>
                  <th className="py-2 pr-4 font-medium">Sector</th>
                  <th className="py-2 pr-4 font-medium">Location</th>
                  <th className="py-2 pr-4 font-medium">Workflow ID</th>
                  <th className="py-2 pr-4 font-medium">Stage</th>
                  <th className="py-2 pr-4 font-medium">Verification</th>
                  <th className="py-2 font-medium">Action</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((b) => (
                  <tr key={b.business_id} className="border-b border-slate-100">
                    <td className="py-2.5 pr-4">
                      <div className="font-semibold text-slate-900">{b.business_name || b.business_id}</div>
                      <div className="text-[11px] text-slate-500">{b.business_id}</div>
                    </td>
                    <td className="py-2.5 pr-4 text-slate-600">{b.sector || "Not available"}</td>
                    <td className="py-2.5 pr-4 text-slate-600">{b.location || "Not available"}</td>
                    <td className="py-2.5 pr-4 font-mono text-[11px] text-slate-600">{b.workflow_id || "Not available"}</td>
                    <td className="py-2.5 pr-4">
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                        {b.stage || "Registered"}
                      </span>
                    </td>
                    <td className="py-2.5 pr-4">
                      <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${b.status === "Verified" || b.status === "COMPLETED" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>
                        {b.status}
                      </span>
                    </td>
                    <td className="py-2.5">
                      <button
                        type="button"
                        onClick={() => {
                          setSelected(b);
                          setProfileTab(b.status === "Manual Review Required" ? "Verification" : "Overview");
                          setDecisionMsg(null);
                        }}
                        className="rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                      >
                        {b.status === "Manual Review Required" ? "Review Evidence" : "View profile"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
      </>
      )}

      {selected && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="text-slate-500">
              <span className="font-medium text-emerald-800">MSME Management</span> /{" "}
              <span className="font-semibold text-slate-800">
                {profileDetail?.business_name || selected.business_name || selected.business_id}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="inline-flex items-center gap-1 font-medium text-emerald-800 hover:underline"
            >
              ← Back to MSME Directory
            </button>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                MSME Profile — {profileDetail?.business_name || selected.business_name || selected.business_id}
              </h2>
              <p className="text-xs text-slate-500">
                {selected.business_id} • {profileDetail?.location || selected.location || "Not provided"} •{" "}
                {profileDetail?.sector || selected.sector || "Not provided"}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-full bg-emerald-50 px-2.5 py-1 font-medium text-emerald-700">
                Stage: {profileDetail?.stage || selected.stage || "Registered"}
              </span>
              <span className="rounded-full bg-slate-100 px-2.5 py-1 font-mono text-slate-700">
                Workflow: {profileDetail?.workflow_id || selected.workflow_id || "Not provided"}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {PROFILE_TABS.map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setProfileTab(tab)}
                className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                  profileTab === tab
                    ? "bg-[#14532d] text-white shadow-sm"
                    : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {tab}
              </button>
            ))}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          {profileTab === "Overview" && (
            <div className="space-y-5 text-xs">
              {detailLoading && <p className="text-slate-500">Loading persisted business details...</p>}

              {/* 4 KPI Cards */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                  <div className="text-slate-500">Annual turnover</div>
                  <div className="mt-1 text-base font-bold text-slate-900">
                    {(profileDetail?.collected_data?.annual_turnover as string | undefined) || "Not provided"}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                  <div className="text-slate-500">Financing requirement</div>
                  <div className="mt-1 text-base font-bold text-slate-900">
                    {(profileDetail?.collected_data?.financing_requirement as string | undefined) || "Not provided"}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                  <div className="text-slate-500">Evidence runs</div>
                  <div className="mt-1 text-base font-bold text-slate-900">
                    {profileDetail?.evidence_runs?.length ?? 0}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                  <div className="text-slate-500">Verification runs</div>
                  <div className="mt-1 text-base font-bold text-slate-900">
                    {profileDetail?.verification_runs?.length ?? 0}
                  </div>
                </div>
              </div>

              {/* Business & Owner Information */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="rounded-xl border border-slate-200 bg-slate-50/50 p-4">
                  <div className="mb-3 text-sm font-semibold text-slate-800">Business information</div>
                  <div className="grid grid-cols-2 gap-y-2">
                    <span className="text-slate-500">Business name</span>
                    <span className="font-semibold text-slate-900">{profileDetail?.business_name || selected.business_name || selected.business_id}</span>
                    <span className="text-slate-500">Business ID</span>
                    <span className="font-mono font-medium text-slate-800">{selected.business_id}</span>
                    <span className="text-slate-500">Sector</span>
                    <span className="font-medium text-slate-800">{profileDetail?.sector || selected.sector || "Not provided"}</span>
                    <span className="text-slate-500">Location</span>
                    <span className="font-medium text-slate-800">{profileDetail?.location || selected.location || "Not provided"}</span>
                    <span className="text-slate-500">Business type</span>
                    <span className="font-medium text-slate-800">{(profileDetail?.collected_data?.business_type as string | undefined) || "Not provided"}</span>
                    <span className="text-slate-500">Udyam registration</span>
                    <span className="font-medium text-slate-800">{(profileDetail?.collected_data?.udyam_number as string | undefined) || "Not provided"}</span>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 bg-slate-50/50 p-4">
                  <div className="mb-3 text-sm font-semibold text-slate-800">Owner information</div>
                  <div className="grid grid-cols-2 gap-y-2">
                    <span className="text-slate-500">Owner name</span>
                    <span className="font-semibold text-slate-900">{profileDetail?.owner_name || "Not provided"}</span>
                    <span className="text-slate-500">Preferred language</span>
                    <span className="font-medium text-slate-800">{profileDetail?.preferred_language || "Not provided"}</span>
                    <span className="text-slate-500">Mobile number</span>
                    <span className="font-medium text-slate-800">{(profileDetail?.collected_data?.phone as string | undefined) || "Not provided"}</span>
                    <span className="text-slate-500">Email</span>
                    <span className="font-medium text-slate-800">{(profileDetail?.collected_data?.email as string | undefined) || "Not provided"}</span>
                    <span className="text-slate-500">Onboarded</span>
                    <span className="font-medium text-slate-800">{profileDetail?.created_at || selected.created_at || "Not available"}</span>
                  </div>
                </div>
              </div>

              {/* Workflow Progress */}
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="mb-3 flex items-center justify-between">
                  <span className="text-sm font-semibold text-slate-800">Workflow progress</span>
                  <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700">
                    Current stage: {profileDetail?.stage || selected.stage || "Registered"}
                  </span>
                </div>
                <div className="grid grid-cols-4 gap-2 text-center">
                  {["Intake", "Evidence", "Verification", "Assessment"].map((step) => (
                    <div key={step} className="rounded-lg border border-slate-200 bg-slate-50 py-2 font-medium text-slate-700">
                      {step}
                    </div>
                  ))}
                </div>
              </div>

              {/* Financial Information Banner */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3">
                <span className="text-amber-900">
                  {profileDetail?.collected_data?.annual_turnover
                    ? "Submitted financial values are recorded; verify against uploaded evidence."
                    : "Annual turnover and financing requirement have not been provided."}
                </span>
                <div className="flex gap-4 font-semibold text-emerald-800">
                  <Link href={`/business/evidence?business_id=${encodeURIComponent(selected.business_id)}`} className="hover:underline">
                    Review evidence →
                  </Link>
                  <Link href={`/verification?business_id=${encodeURIComponent(selected.business_id)}`} className="hover:underline">
                    View verification →
                  </Link>
                </div>
              </div>
            </div>
          )}

          {profileTab === "Evidence" && (
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-3 gap-3">
                <div className="rounded border border-slate-200 p-3">
                  <div className="text-slate-500">Business</div>
                  <div className="mt-1 font-semibold text-slate-900">{selected.business_name || selected.business_id}</div>
                </div>
                <div className="rounded border border-slate-200 p-3">
                  <div className="text-slate-500">Evidence Stage</div>
                  <div className="mt-1 font-semibold text-emerald-800">{selected.stage || "Registered"}</div>
                </div>
                <div className="rounded border border-slate-200 p-3">
                  <div className="text-slate-500">Workflow Reference</div>
                  <div className="mt-1 font-mono text-slate-800">{selected.workflow_id || "Not available"}</div>
                </div>
              </div>
              <Link href="/operations/graph" className="inline-block font-medium text-emerald-800 underline">
                Open Business Evidence Graph →
              </Link>
            </div>
          )}

          {profileTab === "Verification" && (
            <div className="space-y-3 text-xs">
              <div className="rounded border border-slate-200 p-3">
                <span className="text-slate-500">Verification Status:</span>{" "}
                <span className="font-semibold text-slate-900">{selected.status}</span>
              </div>
              <div className="space-y-2 rounded border border-slate-200 p-3">
                <label className="block font-medium text-slate-700">Mandatory Administrator Remarks</label>
                <textarea
                  rows={2}
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  placeholder="Enter verification remarks..."
                  className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                />
                <div className="flex flex-wrap gap-2">
                  {(["Verified", "Awaiting Evidence", "Rejected"] as const).map((nextStatus) => (
                    <button
                      key={nextStatus}
                      type="button"
                      onClick={() => {
                        if (!remarks.trim()) {
                          setDecisionMsg("Administrator remarks are mandatory.");
                          return;
                        }
                        if (!getDemoMode()) {
                          setDecisionMsg("Live manual verification decision endpoint is not yet exposed on the backend.");
                          return;
                        }
                        setBusinesses((prev) => prev.map((b) => (b.business_id === selected.business_id ? { ...b, status: nextStatus } : b)));
                        setSelected({ ...selected, status: nextStatus });
                        setDecisionMsg(`Demo decision recorded: ${nextStatus}`);
                      }}
                      className={`rounded px-3 py-1 font-medium ${
                        nextStatus === "Verified"
                          ? "bg-[#064E3B] text-white"
                          : nextStatus === "Rejected"
                          ? "border border-rose-300 text-rose-700"
                          : "border border-amber-300 text-amber-800"
                      }`}
                    >
                      {nextStatus === "Verified"
                        ? "Approve Verification"
                        : nextStatus === "Rejected"
                        ? "Reject Verification"
                        : "Request Additional Evidence"}
                    </button>
                  ))}
                </div>
                {decisionMsg && <p className="text-[11px] font-medium text-slate-700">{decisionMsg}</p>}
              </div>
              <Link href="/business/verification" className="inline-block font-medium text-emerald-800 underline">
                Open Verification Queue →
              </Link>
            </div>
          )}

          {profileTab === "Scheme Matching" && (
            <div className="space-y-2 text-xs">
              <div className="rounded border border-slate-200 p-3">
                <span className="text-slate-500">Rule-Based Eligibility:</span>{" "}
                <span className="font-medium text-slate-800">
                  {selected.stage === "Assessed" || selected.stage === "Application ready"
                    ? "Assessed against configured MSME schemes (rule-based matching, not official approval)."
                    : "Pending completion of evidence & verification."}
                </span>
              </div>
              <Link href="/business/schemes" className="inline-block font-medium text-emerald-800 underline">
                Open Scheme Matching →
              </Link>
            </div>
          )}

          {profileTab === "Credit Dossier" && (
            <div className="space-y-2 text-xs">
              <div className="rounded border border-slate-200 p-3">
                <span className="text-slate-500">Dossier Status:</span>{" "}
                <span className="font-semibold text-slate-900">
                  {selected.status === "Verified" || selected.status === "COMPLETED" ? "Generated" : "Pending Verification"}
                </span>
              </div>
            </div>
          )}

          {profileTab === "Activity" && (
            <div className="space-y-2 text-xs">
              <div className="rounded border border-slate-200 p-3">
                <div className="font-medium text-slate-800">Workflow {selected.workflow_id || "Not available"}</div>
                <div className="text-slate-500">Current Stage: {selected.stage || "Registered"} · Created: {selected.created_at || "Not available"}</div>
              </div>
              <Link href="/operations/explorer" className="inline-block font-medium text-emerald-800 underline">
                Inspect Execution History →
              </Link>
            </div>
          )}
        </div>
        </div>
      )}
    </AdminShell>
  );
}

export default function MsmeDirectoryPage() {
  return (
    <Suspense fallback={null}>
      <MsmeDirectoryContent />
    </Suspense>
  );
}
