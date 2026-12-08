"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import {
  KpiCard,
  SectionCard,
  UnavailableState,
} from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

export default function SchemeAssessmentPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [status, setStatus] = useState<"ok" | "unavailable" | "error">(
    "unavailable"
  );

  const load = async () => {
    setLoading(true);
    const res = await fetchAdminApi<Record<string, unknown>>(
      "/api/admin/business/schemes"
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
    <AdminShell title="Scheme Assessment and Eligibility">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Total Assessments"
          value={data?.total_assessments as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Businesses Assessed"
          value={data?.businesses_assessed as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Matching >= 1 Scheme"
          value={data?.matching_businesses as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Insufficient Information"
          value={data?.insufficient_info as number | undefined}
          status={kpiStatus}
        />
      </div>

      <SectionCard
        title="Scheme-wise Overview & Eligibility Reasons"
        subtitle="Rule-based eligibility per Nidhara's configured rules. Does not represent guaranteed government scheme or bank loan approval."
      >
        <UnavailableState
          endpoint="/api/admin/business/schemes"
          onRetry={load}
        />
      </SectionCard>
    </AdminShell>
  );
}
