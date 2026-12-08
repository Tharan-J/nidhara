"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import {
  KpiCard,
  SectionCard,
  UnavailableState,
} from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

export default function LlmUsagePage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [status, setStatus] = useState<"ok" | "unavailable" | "error">(
    "unavailable"
  );

  // Interactive Monthly Cost Estimator
  const [estWorkflows, setEstWorkflows] = useState(500);
  const [estAvgCostPerWorkflow, setEstAvgCostPerWorkflow] = useState(0.12);

  const load = async () => {
    setLoading(true);
    const res = await fetchAdminApi<Record<string, unknown>>(
      "/api/admin/operations/llm-usage"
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
    <AdminShell title="LLM Usage and Cost">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Total LLM Calls"
          value={data?.total_calls as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Total Input Tokens"
          value={data?.input_tokens as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Total Output Tokens"
          value={data?.output_tokens as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Estimated / Provider Cost"
          value={data?.total_cost as string | undefined}
          definition="Provider-reported vs estimated"
          status={kpiStatus}
        />
      </div>

      <SectionCard
        title="Interactive Monthly Cost Estimator"
        subtitle="Estimate monthly LLM spend based on projected workflow volume (does not modify or fabricate live usage)."
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-700">
              Projected Monthly Workflows
            </label>
            <input
              type="number"
              min={0}
              value={estWorkflows}
              onChange={(e) => setEstWorkflows(Number(e.target.value) || 0)}
              className="mt-1 w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs text-slate-900"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">
              Est. Cost per Workflow (USD)
            </label>
            <input
              type="number"
              min={0}
              step={0.01}
              value={estAvgCostPerWorkflow}
              onChange={(e) =>
                setEstAvgCostPerWorkflow(Number(e.target.value) || 0)
              }
              className="mt-1 w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs text-slate-900"
            />
          </div>
          <div className="rounded-md bg-slate-50 p-3 border border-slate-200">
            <p className="text-[11px] font-medium text-slate-500">
              Projected Monthly Estimate
            </p>
            <p className="mt-1 text-xl font-bold text-[#064E3B]">
              ${(estWorkflows * estAvgCostPerWorkflow).toFixed(2)}
            </p>
          </div>
        </div>
      </SectionCard>

      <SectionCard
        title="Per-Request LLM Inspector"
        subtitle="Inspect individual LLM calls: model, agent, token usage, execution duration, calculated cost, pricing source (provider-reported vs estimated), execution ID, prompt version, and request status."
      >
        <UnavailableState
          endpoint="/api/admin/operations/llm-usage/requests"
          onRetry={load}
        />
      </SectionCard>

      <SectionCard
        title="Per-Workflow, Rework & Voice-Service Usage"
        subtitle="Tracks individual LLM calls, pricing versions, token measurement sources, rework cost, and separate STT/TTS voice-service usage."
      >
        <UnavailableState
          endpoint="/api/admin/operations/llm-usage"
          onRetry={load}
        />
      </SectionCard>
    </AdminShell>
  );
}
