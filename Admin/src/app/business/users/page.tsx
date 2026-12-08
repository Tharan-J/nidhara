"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import {
  KpiCard,
  SectionCard,
  UnavailableState,
} from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

export default function UsersAndBusinessesPage() {
  const [category, setCategory] = useState("all");
  const [activityStatus, setActivityStatus] = useState("all");
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [status, setStatus] = useState<"ok" | "unavailable" | "error">(
    "unavailable"
  );

  const load = useCallback(async () => {
    setLoading(true);
    const res = await fetchAdminApi<Record<string, unknown>>(
      `/api/admin/business/users-overview?category=${category}&activity=${activityStatus}`
    );
    if (res.status === "ok" && res.data) {
      setData(res.data);
      setStatus("ok");
    } else {
      setData(null);
      setStatus(res.status === "error" ? "error" : "unavailable");
    }
    setLoading(false);
  }, [category, activityStatus]);

  useEffect(() => {
    load();
  }, [load]);

  const kpiStatus = loading ? "loading" : status;

  return (
    <AdminShell title="Users and Businesses">
      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-md border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700"
        >
          <option value="all">All Business Categories</option>
          <option value="retail">Retail & Trading</option>
          <option value="manufacturing">Manufacturing</option>
          <option value="services">Services</option>
        </select>
        <select
          value={activityStatus}
          onChange={(e) => setActivityStatus(e.target.value)}
          className="rounded-md border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700"
        >
          <option value="all">All Activity Statuses</option>
          <option value="active">Active</option>
          <option value="regular">Regularly Active</option>
          <option value="dormant">Dormant</option>
        </select>
      </div>

      {/* Main KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Total Registered Users"
          value={data?.total_users as number | undefined}
          definition="Unique user accounts"
          status={kpiStatus}
        />
        <KpiCard
          label="Total Registered Businesses"
          value={data?.total_businesses as number | undefined}
          definition="Counted separately from users"
          status={kpiStatus}
        />
        <KpiCard
          label="Completed Initial Onboarding"
          value={data?.onboarded_businesses as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Incomplete Profiles"
          value={data?.incomplete_profiles as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Active Businesses"
          value={data?.active_businesses as number | undefined}
          definition="Meaningful update in last 30d"
          status={kpiStatus}
        />
        <KpiCard
          label="Regularly Active Businesses"
          value={data?.regular_businesses as number | undefined}
          definition="Consistent weekly updates"
          status={kpiStatus}
        />
        <KpiCard
          label="Dormant Businesses"
          value={data?.dormant_businesses as number | undefined}
          definition="No meaningful updates > 30d"
          status={kpiStatus}
        />
      </div>

      <SectionCard
        title="Usage, Activity & Registration Trends"
        subtitle="Meaningful activities: profile updates, document uploads, transaction updates, verification reviews, scheme assessments"
      >
        <UnavailableState
          endpoint="/api/admin/business/users-overview"
          onRetry={load}
        />
      </SectionCard>
    </AdminShell>
  );
}
