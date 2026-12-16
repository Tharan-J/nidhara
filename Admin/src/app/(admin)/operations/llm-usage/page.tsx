"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ExternalLink, Info, RefreshCw, Search } from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { getDemoMode } from "@/lib/demoMode";
import { adminNav } from "@/lib/navigation";
import { fetchLlmUsage, type LlmUsageRecord } from "@/lib/monitoringApi";

export default function LlmUsagePage() {
  const [records, setRecords] = useState<LlmUsageRecord[]>([]);
  const [aggregates, setAggregates] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isDemo, setIsDemo] = useState(false);

  const [search, setSearch] = useState("");
  const [agentFilter, setAgentFilter] = useState("ALL");
  const [modelFilter, setModelFilter] = useState("ALL");
  const [selectedIdx, setSelectedIdx] = useState<number>(0);

  const inFlightRef = useRef(false);

  const loadUsage = useCallback(async (silent = false) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    if (!silent) setLoading(true);
    setError(null);
    setIsDemo(getDemoMode());
    try {
      const res = await fetchLlmUsage({ page: 1, page_size: 100 });
      if (res.status === "ok" && res.data) {
        const list = res.data.records ?? res.data.items ?? [];
        setRecords(list);
        setAggregates(res.data as unknown as Record<string, unknown>);
        if (!silent) setSelectedIdx(0);
      } else {
        setRecords([]);
        setAggregates(null);
        setError(res.message || "LLM usage endpoint unavailable.");
      }
    } finally {
      if (!silent) setLoading(false);
      inFlightRef.current = false;
    }
  }, []);

  useEffect(() => {
    loadUsage(false);
    if (getDemoMode()) return;
    const timer = setInterval(() => loadUsage(true), 15000);
    return () => clearInterval(timer);
  }, [loadUsage]);

  const normalized = useMemo(() => {
    return records.map((r, idx) => {
      const input = Number(r.input_tokens ?? r.prompt_tokens ?? 0);
      const output = Number(r.output_tokens ?? r.completion_tokens ?? 0);
      const total = Number(r.total_tokens ?? input + output);
      const cost = r.recorded_cost ?? r.cost_usd ?? null;
      return {
        key: `${r.id ?? idx}`,
        agent: r.agent_name || r.agent || "Unknown Agent",
        model: r.model_name || r.model || "Unknown Model",
        workflow_id: r.workflow_id || "—",
        input,
        output,
        total,
        cost: typeof cost === "number" ? cost : null,
        created_at: r.created_at,
      };
    });
  }, [records]);

  const totalTokensDisplay = (aggregates?.total_tokens as number | undefined) ?? normalized.reduce((s, r) => s + r.total, 0);
  const failedCalls = (aggregates?.failed_calls as number | undefined) ?? 0;
  const failureRate = (aggregates?.failure_rate_pct as number | undefined) ?? 0;
  const avgLatencyMs = aggregates?.avg_latency_ms as number | null | undefined;
  const sarvamObs = aggregates?.sarvam_observability as { configured?: boolean; instrumented?: boolean; note?: string } | undefined;
  const agents = useMemo(() => Array.from(new Set(normalized.map((r) => r.agent))), [normalized]);
  const models = useMemo(() => Array.from(new Set(normalized.map((r) => r.model))), [normalized]);

  const filtered = useMemo(() => {
    return normalized.filter((r) => {
      if (agentFilter !== "ALL" && r.agent !== agentFilter) return false;
      if (modelFilter !== "ALL" && r.model !== modelFilter) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        return r.workflow_id.toLowerCase().includes(q) || r.model.toLowerCase().includes(q) || r.agent.toLowerCase().includes(q);
      }
      return true;
    });
  }, [normalized, agentFilter, modelFilter, search]);

  const totalInvocations =
    typeof aggregates?.total_invocations === "number" ? aggregates.total_invocations : normalized.length;
  const totalInput =
    typeof aggregates?.total_input_tokens === "number"
      ? aggregates.total_input_tokens
      : normalized.reduce((s, r) => s + r.input, 0);
  const totalOutput =
    typeof aggregates?.total_output_tokens === "number"
      ? aggregates.total_output_tokens
      : normalized.reduce((s, r) => s + r.output, 0);
  const totalTokens =
    typeof aggregates?.total_tokens === "number"
      ? aggregates.total_tokens
      : totalInput + totalOutput;

  const hasCost = normalized.some((r) => r.cost !== null);
  const totalCost = hasCost ? normalized.reduce((s, r) => s + (r.cost ?? 0), 0) : null;

  const inputPct = totalTokens > 0 ? Math.round((totalInput / totalTokens) * 1000) / 10 : 0;
  const outputPct = totalTokens > 0 ? Math.round((totalOutput / totalTokens) * 1000) / 10 : 0;

  const byAgent = useMemo(() => {
    const map = new Map<string, { invocations: number; total: number; cost: number | null }>();
    for (const r of normalized) {
      const cur = map.get(r.agent) ?? { invocations: 0, total: 0, cost: null };
      cur.invocations += 1;
      cur.total += r.total;
      if (r.cost !== null) cur.cost = (cur.cost ?? 0) + r.cost;
      map.set(r.agent, cur);
    }
    return Array.from(map.entries()).map(([agent, stats]) => ({ agent, ...stats }));
  }, [normalized]);

  const selected = filtered[selectedIdx] ?? filtered[0] ?? null;

  return (
    <AdminShell title="AI Usage & Cost">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-bold text-slate-900">AI usage & cost</h2>
            {isDemo && (
              <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
                DEMO DATA
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={() => loadUsage(false)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">{error}</div>
        )}

        {!hasCost && !error && (
          <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900">
            <Info className="h-4 w-4 shrink-0 text-amber-600" />
            Cost is unavailable until billing or pricing data is recorded.
          </div>
        )}

        {/* 5 KPI Cards */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Invocations</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{error ? "Unavailable" : totalInvocations.toLocaleString("en-IN")}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Input tokens</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{error ? "Unavailable" : totalInput.toLocaleString("en-IN")}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Output tokens</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{error ? "Unavailable" : totalOutput.toLocaleString("en-IN")}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Total tokens</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{error ? "Unavailable" : totalTokens.toLocaleString("en-IN")}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Recorded cost</div>
            <div className="mt-1 text-xl font-bold text-slate-900">
              {error ? "Unavailable" : totalCost !== null ? `$${totalCost.toFixed(4)}` : "Not available"}
            </div>
          </div>
        </div>

        {/* Token distribution + Usage by agent */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-6">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Token distribution</h3>
            {totalTokens > 0 ? (
              <div className="space-y-3">
                <div className="flex h-7 w-full overflow-hidden rounded-lg bg-slate-100 text-xs font-semibold text-white">
                  <div className="flex items-center justify-center bg-[#14532d]" style={{ width: `${inputPct}%` }}>
                    {inputPct}%
                  </div>
                  <div className="flex items-center justify-center bg-[#86efac] text-slate-900" style={{ width: `${outputPct}%` }}>
                    {outputPct}%
                  </div>
                </div>
                <div className="flex flex-wrap gap-4 text-xs text-slate-700">
                  <span>Input: <strong>{totalInput.toLocaleString("en-IN")}</strong> ({inputPct}%)</span>
                  <span>Output: <strong>{totalOutput.toLocaleString("en-IN")}</strong> ({outputPct}%)</span>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-400">No token usage recorded.</p>
            )}
          </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-6">
            <h3 className="mb-1 text-sm font-semibold text-slate-800">Usage by agent</h3>
            <p className="mb-3 text-[11px] text-slate-500">
              Total tokens: {totalTokensDisplay.toLocaleString("en-IN")} · Avg latency:{" "}
              {avgLatencyMs != null ? `${avgLatencyMs} ms` : "—"} · Failed calls: {failedCalls} ({failureRate}%)
              {sarvamObs ? ` · Sarvam STT/TTS: ${sarvamObs.instrumented ? "Logged" : "Not instrumented"}` : ""}
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Agent</th>
                    <th className="px-3 py-2">Invocations</th>
                    <th className="px-3 py-2">Total tokens</th>
                    <th className="px-3 py-2 text-right">Recorded cost</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {byAgent.length === 0 ? (
                    <tr><td colSpan={4} className="px-3 py-4 text-center text-slate-400">No agent records.</td></tr>
                  ) : (
                    byAgent.map((a) => (
                      <tr key={a.agent}>
                        <td className="px-3 py-2 font-medium text-slate-800">{a.agent}</td>
                        <td className="px-3 py-2 text-slate-600">{a.invocations}</td>
                        <td className="px-3 py-2 font-semibold text-slate-800">{a.total.toLocaleString("en-IN")}</td>
                        <td className="px-3 py-2 text-right text-slate-500">{a.cost !== null ? `$${a.cost.toFixed(4)}` : "—"}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        {/* Model invocations + Invocation details */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-8">
            <h3 className="text-sm font-semibold text-slate-800">Model invocations ({filtered.length})</h3>
            <div className="flex flex-wrap gap-2">
              <div className="relative flex-1 min-w-[180px]">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search workflow or model..."
                  className="w-full rounded-lg border border-slate-200 py-1.5 pl-8 pr-3 text-xs text-slate-700 focus:border-emerald-600 focus:outline-none"
                />
              </div>
              <select value={agentFilter} onChange={(e) => setAgentFilter(e.target.value)} className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700">
                <option value="ALL">All agents</option>
                {agents.map((a) => <option key={a} value={a}>{a}</option>)}
              </select>
              <select value={modelFilter} onChange={(e) => setModelFilter(e.target.value)} className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700">
                <option value="ALL">All models</option>
                {models.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Agent</th>
                    <th className="px-3 py-2">Model</th>
                    <th className="px-3 py-2">Workflow</th>
                    <th className="px-3 py-2">Input</th>
                    <th className="px-3 py-2">Output</th>
                    <th className="px-3 py-2">Total</th>
                    <th className="px-3 py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.length === 0 ? (
                    <tr><td colSpan={7} className="px-3 py-6 text-center text-slate-400">No invocations found.</td></tr>
                  ) : (
                    filtered.map((r, idx) => (
                      <tr key={r.key} className={selected?.key === r.key ? "bg-emerald-50/60" : "hover:bg-slate-50"}>
                        <td className="px-3 py-2.5 font-medium text-slate-800">{r.agent}</td>
                        <td className="px-3 py-2.5 font-mono text-slate-600">{r.model}</td>
                        <td className="px-3 py-2.5 font-mono text-slate-600">{r.workflow_id}</td>
                        <td className="px-3 py-2.5 text-slate-600">{r.input.toLocaleString("en-IN")}</td>
                        <td className="px-3 py-2.5 text-slate-600">{r.output.toLocaleString("en-IN")}</td>
                        <td className="px-3 py-2.5 font-bold text-slate-900">{r.total.toLocaleString("en-IN")}</td>
                        <td className="px-3 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => setSelectedIdx(idx)}
                            className="rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                          >
                            Inspect
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Invocation details</h3>
            {selected ? (
              <div className="space-y-3 text-xs">
                <div className="rounded-lg bg-emerald-50/70 px-3 py-2 font-semibold text-emerald-950">
                  {selected.agent}
                </div>
                <div className="grid grid-cols-2 gap-y-2 rounded-lg bg-slate-50 p-3">
                  <span className="text-slate-500">Model</span>
                  <span className="font-mono text-slate-800">{selected.model}</span>
                  <span className="text-slate-500">Workflow</span>
                  <span className="font-mono text-slate-800">{selected.workflow_id}</span>
                  <span className="text-slate-500">Input tokens</span>
                  <span className="font-medium text-slate-800">{selected.input.toLocaleString("en-IN")}</span>
                  <span className="text-slate-500">Output tokens</span>
                  <span className="font-medium text-slate-800">{selected.output.toLocaleString("en-IN")}</span>
                  <span className="text-slate-500">Total tokens</span>
                  <span className="font-bold text-slate-900">{selected.total.toLocaleString("en-IN")}</span>
                  <span className="text-slate-500">Recorded cost</span>
                  <span className="text-slate-700">{selected.cost !== null ? `$${selected.cost.toFixed(4)}` : "Not available"}</span>
                </div>
                {selected.workflow_id !== "—" && (
                  <Link
                    href={adminNav.workflowMonitor({ workflowId: selected.workflow_id, returnTo: "/operations/llm-usage" })}
                    className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <ExternalLink className="h-3.5 w-3.5" /> Open workflow
                  </Link>
                )}
              </div>
            ) : (
              <div className="py-8 text-center text-xs text-slate-400">Select an invocation to inspect.</div>
            )}
          </div>
        </div>
      </div>
    </AdminShell>
  );
}
