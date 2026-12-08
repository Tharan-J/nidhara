"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import {
  KpiCard,
  SectionCard,
  UnavailableState,
} from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

export default function ProfileAndEvidencePage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [status, setStatus] = useState<"ok" | "unavailable" | "error">(
    "unavailable"
  );

  const load = async () => {
    setLoading(true);
    const res = await fetchAdminApi<Record<string, unknown>>(
      "/api/admin/business/evidence-progress"
    );
    if (res.status === "ok" && res.data) {
      setData(res.data);
      setStatus("ok");
    } else {
      setData(null);
      setStatus(res.status === "error" ? "error" : "unavailable");
    }
    setLoading(false);
  };

  useEffect(() => {
    load();
  }, []);

  const kpiStatus = loading ? "loading" : status;

  return (
    <AdminShell title="Profile and Evidence Progress">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Completed Profiles"
          value={data?.completed_profiles as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Total Documents Uploaded"
          value={data?.documents_uploaded as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Documents Processed"
          value={data?.documents_processed as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Transactions Normalized"
          value={data?.transactions_normalized as number | undefined}
          status={kpiStatus}
        />
      </div>

      <SectionCard
        title="Evidence Tier Distribution (T1–T4 Framework)"
        subtitle="Note: Evidence tiers are Nidhara internal classifications and are not official bank classifications."
      >
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-4">
          <div className="rounded-md border border-slate-200 p-3">
            <p className="text-xs font-semibold text-slate-800">
              T1 – Source-attested
            </p>
            <p className="mt-1 text-lg font-semibold text-slate-900">—</p>
          </div>
          <div className="rounded-md border border-slate-200 p-3">
            <p className="text-xs font-semibold text-slate-800">
              T2 – Third-party confirmed
            </p>
            <p className="mt-1 text-lg font-semibold text-slate-900">—</p>
          </div>
          <div className="rounded-md border border-slate-200 p-3">
            <p className="text-xs font-semibold text-slate-800">
              T3 – Internally corroborated
            </p>
            <p className="mt-1 text-lg font-semibold text-slate-900">—</p>
          </div>
          <div className="rounded-md border border-slate-200 p-3">
            <p className="text-xs font-semibold text-slate-800">
              T4 – Self-declared
            </p>
            <p className="mt-1 text-lg font-semibold text-slate-900">—</p>
          </div>
        </div>
        <UnavailableState
          endpoint="/api/admin/business/evidence-progress"
          onRetry={load}
        />
      </SectionCard>
    </AdminShell>
  );
}
