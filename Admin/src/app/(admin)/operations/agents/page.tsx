"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { getDemoMode } from "@/lib/demoMode";
import {
  fetchAgentExecutions,
  fetchAgentStatus,
  type AgentExecutionItem,
  type AgentStatusItem,
} from "@/lib/monitoringApi";

const AGENT_DEFS = [
  { key: "intake", legacyKey: "INTAKE_AGENT", label: "Intake Voice Agent", match: "Intake", desc: "Onboarding and voice intake." },
  { key: "evidence", legacyKey: "EVIDENCE_AGENT", label: "Evidence Intelligence Agent", match: "Evidence", desc: "Extract and reconcile financial evidence." },
  { key: "readiness_coach", legacyKey: "VERIFICATION_AGENT", label: "Readiness Coach / Verification", match: "Readiness", desc: "Validate financial evidence and raise clarifications." },
  { key: "receivables_monitor", legacyKey: "RECEIVABLES_AGENT", label: "Receivables Monitor Agent", match: "Receivables", desc: "Scan overdue receivables and Samadhaan drafts." },
  { key: "lsp", legacyKey: "CASE_AGENT", label: "LSP & Case Agent", match: "Case", desc: "Scheme matching, prudence checks, and dossier assembly." },
];

export default function AgentOverviewPage() {
  const [agents, setAgents] = useState<AgentStatusItem[]>([]);
  const [executions, setExecutions] = useState<AgentExecutionItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const inFlightRef = useRef(false);

  const load = useCallback(async (silent = false) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    if (!silent) setLoading(true);
    try {
      const [sRes, eRes] = await Promise.all([
        fetchAgentStatus(),
        fetchAgentExecutions({ page: 1, page_size: 100 }),
      ]);
      if (sRes.status === "ok" && sRes.data) {
        setAgents(sRes.data.agents ?? []);
        setError(null);
      } else {
        setError(sRes.message || "Agent status unavailable.");
      }
      if (eRes.status === "ok" && eRes.data) {
        setExecutions(eRes.data.executions ?? []);
      }
    } finally {
      if (!silent) setLoading(false);
      inFlightRef.current = false;
    }
  }, []);

  useEffect(() => {
    load(false);
    if (getDemoMode()) return;
    const timer = setInterval(() => load(true), 5000);
    return () => clearInterval(timer);
  }, [load]);

  const healthyCount = agents.filter((a) => a.status === "Running" || a.status === "Healthy" || a.status === "AVAILABLE").length;
  const completedCount = executions.filter((e) => e.status === "COMPLETED").length;
  const failedCount = executions.filter((e) => e.status === "FAILED").length;
  const activeCount = executions.filter((e) => e.status === "RUNNING" || e.status === "PENDING").length;
  const terminalCount = completedCount + failedCount;
  const successRate = terminalCount > 0 ? `${((completedCount / terminalCount) * 100).toFixed(1)}%` : "—";

  return (
    <AdminShell title="Agent Overview">
      <div className="flex justify-end">
        <button type="button" onClick={() => load(false)} className="rounded bg-[#064E3B] px-3 py-1.5 text-xs font-medium text-white">
          Refresh
        </button>
      </div>

      {loading ? (
        <p className="text-xs text-[#64748B]">Loading agent overview...</p>
      ) : error ? (
        <UnavailableState title="Agent Overview Unavailable" message={error} />
      ) : (
        <div className="space-y-4">
          {/* 5 KPI Cards */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 text-xs">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Configured Agents</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{AGENT_DEFS.length}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Healthy Agents</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{healthyCount}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Active Executions</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{activeCount}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Failed Executions</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">{failedCount}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Success Rate</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{successRate}</p>
            </div>
          </div>

          {/* 2x2 Agent Cards */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {AGENT_DEFS.map((def) => {
              const statusObj = agents.find(
                (a) =>
                  a.key === def.key ||
                  a.agent_id === def.key ||
                  a.name.toLowerCase().includes(def.match.toLowerCase())
              );
              const statusLabel = statusObj?.status || "Unavailable";
              const isHealthy = statusLabel === "Running" || statusLabel === "Healthy" || statusLabel === "AVAILABLE";
              const agentExecs = executions.filter(
                (e) => e.agent_name === def.key || e.agent_name === def.legacyKey
              );
              const aCompleted = agentExecs.filter((e) => e.status === "COMPLETED").length;
              const aActive = agentExecs.filter((e) => e.status === "RUNNING" || e.status === "PENDING").length;
              const aFailed = agentExecs.filter((e) => e.status === "FAILED").length;

              return (
                <div key={def.key} className="rounded-xl border border-[#E2E8F0] bg-white p-4 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-sm font-semibold text-slate-900">{def.label}</div>
                      <div className="mt-0.5 text-slate-500">Responsibility: {def.desc}</div>
                    </div>
                    <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${isHealthy ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-700"}`}>
                      {statusLabel}
                    </span>
                  </div>
                  <div className="mt-3 grid grid-cols-5 items-center gap-2 border-t border-slate-100 pt-3">
                    <div><div className="text-slate-400">Total</div><div className="font-bold text-slate-800">{agentExecs.length}</div></div>
                    <div><div className="text-slate-400">Completed</div><div className="font-bold text-emerald-700">{aCompleted}</div></div>
                    <div><div className="text-slate-400">Active</div><div className="font-bold text-slate-800">{aActive}</div></div>
                    <div><div className="text-slate-400">Failed</div><div className="font-bold text-rose-600">{aFailed}</div></div>
                    <div className="text-right">
                      <Link href={`/operations/explorer?agent=${encodeURIComponent(def.key)}`} className="font-medium text-emerald-800 underline">
                        View executions →
                      </Link>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Bottom Row: Recent Agent Activity & Operational Alerts */}
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
            <SectionCard title="Recent Agent Activity">
              {executions.length === 0 ? (
                <p className="text-xs text-[#64748B]">No recent agent executions.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500">
                      <tr>
                        <th className="py-2 pr-3">Agent</th>
                        <th className="py-2 pr-3">Execution ID</th>
                        <th className="py-2 pr-3">Status</th>
                        <th className="py-2">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {executions.slice(0, 5).map((e) => (
                        <tr key={e.execution_id}>
                          <td className="py-2 pr-3 font-medium text-slate-800">{e.agent_name}</td>
                          <td className="py-2 pr-3 font-mono">{e.execution_id}</td>
                          <td className="py-2 pr-3">{e.status}</td>
                          <td className="py-2">
                            <Link href={`/operations/explorer?execution_id=${encodeURIComponent(e.execution_id)}`} className="font-medium text-emerald-800 underline">
                              Inspect →
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SectionCard>

            <SectionCard title="Operational Alerts">
              <div className="space-y-2 text-xs">
                {agents.filter((a) => a.status !== "Running" && a.status !== "Healthy" && a.status !== "AVAILABLE").map((a) => (
                  <div key={a.name} className="flex items-center justify-between rounded-lg border border-amber-200 bg-amber-50 px-3 py-2">
                    <span className="font-medium text-amber-900">{a.name} is {a.status}</span>
                    <Link href="/operations/health" className="font-medium text-emerald-800 underline">System Health →</Link>
                  </div>
                ))}
                {executions.filter((e) => e.status === "FAILED").slice(0, 3).map((e) => (
                  <div key={e.execution_id} className="flex items-center justify-between rounded-lg border border-rose-200 bg-rose-50 px-3 py-2">
                    <span className="font-medium text-rose-900">{e.agent_name} failed ({e.execution_id})</span>
                    <Link href={`/operations/explorer?execution_id=${encodeURIComponent(e.execution_id)}`} className="font-medium text-emerald-800 underline">
                      View error details →
                    </Link>
                  </div>
                ))}
                {failedCount === 0 && healthyCount === agents.length && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 font-medium text-emerald-900">
                    All configured agents are healthy with zero failed executions.
                  </div>
                )}
              </div>
            </SectionCard>
          </div>
        </div>
      )}
    </AdminShell>
  );
}
