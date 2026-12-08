"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

interface CaseHealth {
  status: string;
  agent: string;
  persistence_mode: string;
  database_configured: boolean;
  gemini_configured: boolean;
  gemini_status: string;
}

export default function SystemHealthPage() {
  const [health, setHealth] = useState<CaseHealth | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      const res = await fetchAdminApi<CaseHealth>("/api/v1/case/health");
      if (res.status === "ok" && res.data) {
        setHealth(res.data);
      } else {
        setError(res.message || "Health endpoint unavailable.");
      }
    })();
  }, []);

  return (
    <AdminShell title="System Health">
      {error ? (
        <UnavailableState title="Backend Unavailable" message={error} />
      ) : !health ? (
        <p className="text-xs text-slate-500">Checking backend health...</p>
      ) : (
        <SectionCard title="Case Agent & Persistence Health">
          <dl className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
            <div><dt className="text-slate-500">Status</dt><dd className="font-semibold text-emerald-700">{health.status}</dd></div>
            <div><dt className="text-slate-500">Agent</dt><dd className="font-semibold">{health.agent}</dd></div>
            <div><dt className="text-slate-500">Persistence</dt><dd className="font-semibold">{health.persistence_mode}</dd></div>
            <div><dt className="text-slate-500">PostgreSQL</dt><dd className="font-semibold">{health.database_configured ? "Configured" : "Unconfigured"}</dd></div>
            <div><dt className="text-slate-500">Gemini</dt><dd className="font-semibold">{health.gemini_status}</dd></div>
          </dl>
        </SectionCard>
      )}
    </AdminShell>
  );
}
