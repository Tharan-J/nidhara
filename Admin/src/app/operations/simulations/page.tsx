"use client";

import React, { useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

export default function SimulationsPage() {
  const [schemeId, setSchemeId] = useState("cgtmse_cgs");
  const [turnover, setTurnover] = useState("25000000");
  const [result, setResult] = useState<string | null>(null);

  const runSimulation = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await fetchAdminApi<Record<string, unknown>>("/api/v1/case/what-if", {
      method: "POST",
      body: JSON.stringify({
        scheme_id: schemeId,
        baseline_context: { turnover_inr: Number(turnover) || 0 },
        assumptions: { simulated: true },
      }),
    });
    if (res.status === "ok" && res.data) {
      setResult(JSON.stringify(res.data, null, 2));
    } else {
      setResult(res.message || "Simulation unavailable.");
    }
  };

  return (
    <AdminShell title="What-If Simulation Inspector">
      <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-2 text-xs text-slate-700">
        Non-destructive simulation: does not modify persisted business or graph records.
      </div>
      <SectionCard title="Run Deterministic What-If">
        <form onSubmit={runSimulation} className="flex flex-wrap items-end gap-3 text-xs">
          <div>
            <label className="block text-slate-600">Scheme ID</label>
            <input value={schemeId} onChange={(e) => setSchemeId(e.target.value)} className="rounded border border-slate-300 px-3 py-1.5" />
          </div>
          <div>
            <label className="block text-slate-600">Simulated Turnover (INR)</label>
            <input value={turnover} onChange={(e) => setTurnover(e.target.value)} className="rounded border border-slate-300 px-3 py-1.5" />
          </div>
          <button type="submit" className="rounded bg-emerald-800 px-4 py-1.5 text-white">Simulate</button>
        </form>
        {result && <pre className="mt-4 overflow-x-auto rounded bg-slate-900 p-3 text-xs text-slate-100">{result}</pre>}
      </SectionCard>
    </AdminShell>
  );
}
