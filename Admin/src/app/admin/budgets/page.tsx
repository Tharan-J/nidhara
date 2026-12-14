"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, ExternalLink, Info, RefreshCw } from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { fetchAdminApi } from "@/lib/apiClient";

export default function BudgetsPage() {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedKey, setSelectedKey] = useState<string>("max_tokens_per_workflow");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const res = await fetchAdminApi<Record<string, unknown>>("/api/v1/admin/budgets");
    if (res.status === "ok" && res.data) {
      setData(res.data);
    } else {
      setData(null);
      setError(res.message || "Budget settings unavailable.");
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const limits = [
    {
      key: "max_rework_cycles",
      label: "Max rework cycles",
      value: (data?.max_rework_cycles as number | undefined) ?? 3,
      unit: "cycles",
      scope: "Workflow",
      explanation: "Maximum rework loops permitted per workflow.",
    },
    {
      key: "max_agent_executions",
      label: "Max agent executions",
      value: (data?.max_agent_executions as number | undefined) ?? 12,
      unit: "executions",
      scope: "Workflow",
      explanation: "Maximum agent runs allowed within a single workflow.",
    },
    {
      key: "max_llm_calls_per_execution",
      label: "Max LLM calls / execution",
      value: (data?.max_llm_calls_per_execution as number | undefined) ?? 5,
      unit: "calls",
      scope: "Execution",
      explanation: "Maximum LLM invocations allowed per agent execution.",
    },
    {
      key: "max_tokens_per_workflow",
      label: "Max tokens / workflow",
      value: (data?.max_tokens_per_workflow as number | undefined) ?? (data?.default_token_budget as number | undefined) ?? 50000,
      unit: "tokens",
      scope: "Workflow",
      explanation: "Maximum token allocation for a workflow.",
    },
    {
      key: "max_transient_retries",
      label: "Max transient retries",
      value: (data?.max_transient_retries as number | undefined) ?? 2,
      unit: "retries",
      scope: "Execution",
      explanation: "Maximum automatic retries on transient provider failures.",
    },
  ];

  const selected = limits.find((l) => l.key === selectedKey) ?? limits[3];

  return (
    <AdminShell title="Budget Settings">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-bold text-slate-900">Global resource limits</h2>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">Read-only</span>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={load}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
            <Link
              href="/operations/llm-usage"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <ExternalLink className="h-3.5 w-3.5" /> View AI Usage
            </Link>
          </div>
        </div>

        {error && <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">{error}</div>}

        <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
          Limits are managed by the backend. Enforcement is not verified by this view.
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {limits.map((l) => (
            <div key={l.key} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">{l.label}</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {error ? "Unavailable" : l.value.toLocaleString("en-IN")}
              </div>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-8">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Resource limits</h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-3 py-2">Resource</th>
                  <th className="px-3 py-2">Configured limit</th>
                  <th className="px-3 py-2">Scope</th>
                  <th className="px-3 py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {limits.map((l) => (
                  <tr key={l.key} className={selected.key === l.key ? "bg-emerald-50/60" : ""}>
                    <td className="px-3 py-2.5 font-medium text-slate-800">{l.label}</td>
                    <td className="px-3 py-2.5 font-semibold text-slate-900">{l.value.toLocaleString("en-IN")}</td>
                    <td className="px-3 py-2.5 text-slate-600">{l.scope}</td>
                    <td className="px-3 py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedKey(l.key)}
                        className="rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Limit details</h3>
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-y-2 rounded-lg bg-slate-50 p-3">
                <span className="text-slate-500">Resource</span>
                <span className="font-semibold text-slate-900">{selected.label}</span>
                <span className="text-slate-500">Configured limit</span>
                <span className="font-medium text-slate-800">{selected.value.toLocaleString("en-IN")} {selected.unit}</span>
                <span className="text-slate-500">Scope</span>
                <span className="text-slate-700">{selected.scope}</span>
                <span className="text-slate-500">Status</span>
                <span className="text-slate-600">Enforcement not checked</span>
              </div>
              <p className="text-slate-600">{selected.explanation}</p>
              <Link href="/operations/llm-usage" className="inline-flex items-center gap-1 font-semibold text-emerald-800 hover:underline">
                <ExternalLink className="h-3.5 w-3.5" /> View AI usage
              </Link>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
            Monetary budget
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">Not configured</span>
          </div>
          <div className="mt-1.5 flex items-center gap-1.5 text-xs text-slate-500">
            <Info className="h-3.5 w-3.5" /> No spending cap or billing data returned.
          </div>
        </div>
      </div>
    </AdminShell>
  );
}
