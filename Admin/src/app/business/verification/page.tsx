"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import {
  KpiCard,
  SectionCard,
  UnavailableState,
} from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

export default function VerificationQualityPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [status, setStatus] = useState<"ok" | "unavailable" | "error">(
    "unavailable"
  );

  const load = async () => {
    setLoading(true);
    const res = await fetchAdminApi<Record<string, unknown>>(
      "/api/admin/business/verification-quality"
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
    <AdminShell title="Verification and Evidence Quality">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <KpiCard
          label="Total Verifications"
          value={data?.total_verifications as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Completed Verifications"
          value={data?.completed_verifications as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Supported with Limitations"
          value={data?.supported_with_limitations as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Re-upload Required"
          value={data?.reupload_required as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Personal Transfers Flagged"
          value={data?.personal_transfers_flagged as number | undefined}
          definition="Misclassified as business revenue"
          status={kpiStatus}
        />
      </div>

      <SectionCard
        title="Explainable Financial Assessment"
        subtitle="Owner-declared amounts are kept strictly separate from evidence-supported amounts, unverified claims, and inferred estimates. Not a loan approval."
      >
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-4">
          {[
            { label: "Owner-Declared Receipts", note: "Self-reported" },
            { label: "Evidence-Supported Amounts", note: "Corroborated" },
            { label: "Unverified Claims", note: "Pending / Challenged" },
            { label: "Inferred Estimates", note: "Never shown as verified" },
          ].map((item) => (
            <div key={item.label} className="rounded-md border border-slate-200 p-3">
              <p className="text-xs font-semibold text-slate-800">{item.label}</p>
              <p className="text-[10px] text-slate-500">{item.note}</p>
              <p className="mt-1 text-lg font-semibold text-slate-900">—</p>
            </div>
          ))}
        </div>
        <UnavailableState
          endpoint="/api/admin/business/verification-quality"
          onRetry={load}
        />
      </SectionCard>

      <SectionCard
        title="T1–T4 Evidence Distribution & Unclassified Claims"
        subtitle="Evidence tiers are Nidhara internal classifications, not credit risk scores or official bank classifications."
      >
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-5">
          {[
            "T1 – Source-attested",
            "T2 – Third-party confirmed",
            "T3 – Internally corroborated",
            "T4 – Self-declared",
            "Unclassified Claims",
          ].map((tier) => (
            <div key={tier} className="rounded-md border border-slate-200 p-3">
              <p className="text-xs font-semibold text-slate-800">{tier}</p>
              <p className="mt-1 text-lg font-semibold text-slate-900">—</p>
            </div>
          ))}
        </div>
        <UnavailableState
          endpoint="/api/admin/business/verification-quality"
          onRetry={load}
        />
      </SectionCard>
    </AdminShell>
  );
}
