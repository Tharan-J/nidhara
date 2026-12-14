"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

interface BusinessAnalytics {
  total_businesses: number;
  evidence_runs: number;
  dossiers_generated: number;
  verified_profiles?: number;
  scheme_eligible?: number;
  application_ready?: number;
  onboarding_growth?: Array<{ label: string; count: number }>;
  sectors?: Array<{ name: string; count: number }>;
  languages?: Array<{ name: string; count: number }>;
}

export default function BusinessAnalyticsPage() {
  const [data, setData] = useState<BusinessAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      const res = await fetchAdminApi<BusinessAnalytics>("/api/v1/admin/business/analytics");
      if (res.status === "ok" && res.data) setData(res.data);
      else setError(res.message || "Business analytics unavailable.");
    })();
  }, []);

  const total = data?.total_businesses ?? 0;
  const verRate = total > 0 && data?.verified_profiles !== undefined ? `${((data.verified_profiles / total) * 100).toFixed(1)}%` : "—";
  const readyRate = total > 0 && data?.application_ready !== undefined ? `${((data.application_ready / total) * 100).toFixed(1)}%` : "—";

  return (
    <AdminShell title="Business & Product">
      {error ? (
        <UnavailableState title="Business Analytics Unavailable" message={error} />
      ) : !data ? (
        <p className="text-xs text-[#64748B]">Loading business analytics...</p>
      ) : (
        <div className="space-y-4">
          <SectionCard title="Business & Product Analytics">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6 text-xs">
              <div className="rounded-lg border border-[#E2E8F0] p-4">
                <p className="text-[#64748B]">Total Businesses</p>
                <p className="text-2xl font-bold text-[#1F2937]">{data.total_businesses}</p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-4">
                <p className="text-[#64748B]">Evidence Runs</p>
                <p className="text-2xl font-bold text-[#1F2937]">{data.evidence_runs}</p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-4">
                <p className="text-[#64748B]">Dossiers Generated</p>
                <p className="text-2xl font-bold text-[#1F2937]">{data.dossiers_generated}</p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-4">
                <p className="text-[#64748B]">Verified Profiles</p>
                <p className="text-2xl font-bold text-[#1F2937]">{data.verified_profiles ?? "—"}</p>
                <p className="mt-1 text-[11px] text-emerald-700">Rate: {verRate}</p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-4">
                <p className="text-[#64748B]">Scheme-Eligible</p>
                <p className="text-2xl font-bold text-[#1F2937]">{data.scheme_eligible ?? "—"}</p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-4">
                <p className="text-[#64748B]">Application Ready</p>
                <p className="text-2xl font-bold text-[#1F2937]">{data.application_ready ?? "—"}</p>
                <p className="mt-1 text-[11px] text-emerald-700">Rate: {readyRate}</p>
              </div>
            </div>
          </SectionCard>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <SectionCard title="Credit Readiness Funnel">
              <div className="space-y-3 text-xs">
                {[
                  { label: "Registered", count: data.total_businesses },
                  { label: "Evidence Collected", count: data.evidence_runs },
                  { label: "Verified Profiles", count: data.verified_profiles ?? data.dossiers_generated },
                  { label: "Scheme-Eligible", count: data.scheme_eligible ?? 0 },
                  { label: "Application Ready", count: data.application_ready ?? 0 },
                ].map((stage) => {
                  const pct = total > 0 ? Math.min(100, Math.round((stage.count / total) * 100)) : 0;
                  return (
                    <div key={stage.label}>
                      <div className="mb-1 flex justify-between text-slate-700">
                        <span className="font-medium">{stage.label}</span>
                        <span>{stage.count} ({pct}%)</span>
                      </div>
                      <div className="h-2.5 w-full rounded-full bg-slate-100">
                        <div className="h-2.5 rounded-full bg-emerald-700" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </SectionCard>

            <SectionCard title="Language Adoption">
              {Array.isArray(data.languages) && data.languages.length > 0 ? (
                <div className="space-y-2 text-xs">
                  {data.languages.map((lang) => {
                    const maxLang = Math.max(...data.languages!.map((l) => l.count), 1);
                    const pct = Math.round((lang.count / maxLang) * 100);
                    return (
                      <div key={lang.name}>
                        <div className="mb-1 flex justify-between text-slate-700">
                          <span className="font-medium">{lang.name}</span>
                          <span>{lang.count}</span>
                        </div>
                        <div className="h-2 w-full rounded-full bg-slate-100">
                          <div className="h-2 rounded-full bg-emerald-700" style={{ width: `${pct}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-slate-500">Language adoption breakdown is not yet exposed by the backend.</p>
              )}
            </SectionCard>

            <SectionCard title="Product Conversion Metrics">
              <div className="space-y-3 text-xs">
                <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3">
                  <span className="text-slate-600">Profile Verification Rate</span>
                  <span className="font-bold text-emerald-800">{verRate}</span>
                </div>
                <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3">
                  <span className="text-slate-600">Dossier Generation Rate</span>
                  <span className="font-bold text-emerald-800">
                    {total > 0 ? `${((data.dossiers_generated / total) * 100).toFixed(1)}%` : "—"}
                  </span>
                </div>
                <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3">
                  <span className="text-slate-600">Application Readiness Rate</span>
                  <span className="font-bold text-emerald-800">{readyRate}</span>
                </div>
              </div>
            </SectionCard>
          </div>
        </div>
      )}
    </AdminShell>
  );
}
