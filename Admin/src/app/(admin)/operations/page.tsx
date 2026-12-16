"use client";

import Link from "next/link";
import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";
import { getDemoMode } from "@/lib/demoMode";

interface OpsSummary {
  evidence_runs: number;
  verification_runs: number;
  global_workflows: number;
}

interface ExecutionItem {
  execution_id: string;
  agent_name: string;
  business_id: string;
  status: string;
}

const DEMO_TRENDS = [
  { week: "Week 1", completed: 76, failed: 2 },
  { week: "Week 2", completed: 89, failed: 4 },
  { week: "Week 3", completed: 104, failed: 3 },
  { week: "Week 4", completed: 113, failed: 3 },
];

const DEMO_DURATION = [
  { agent: "Intake", seconds: 18.4 },
  { agent: "Evidence", seconds: 23.7 },
  { agent: "Verification", seconds: 28.9 },
  { agent: "Case", seconds: 26.8 },
];

export default function OperationsOverviewPage() {
  const [data, setData] = useState<OpsSummary | null>(null);
  const [executions, setExecutions] = useState<ExecutionItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [isDemo, setIsDemo] = useState(false);

  useEffect(() => {
    setIsDemo(getDemoMode());
    (async () => {
      const [res, execRes] = await Promise.all([
        fetchAdminApi<OpsSummary>("/api/v1/admin/operations/summary"),
        fetchAdminApi<{ executions?: ExecutionItem[] }>("/api/v1/admin/agents/executions"),
      ]);
      if (res.status === "ok" && res.data) setData(res.data);
      else setError(res.message || "Operations summary unavailable.");
      if (execRes.status === "ok" && Array.isArray(execRes.data?.executions)) {
        setExecutions(execRes.data.executions);
      }
    })();
  }, []);

  const totalExecs = executions.length;
  const completedExecs = executions.filter((e) => e.status === "COMPLETED").length;
  const failedExecs = executions.filter((e) => e.status === "FAILED").length;
  const runningExecs = Math.max(0, totalExecs - completedExecs - failedExecs);
  const successRate = totalExecs > 0 ? `${((completedExecs / totalExecs) * 100).toFixed(1)}%` : "—";

  const outcomeData = [
    { name: "Completed", value: completedExecs, color: "#0B5D3B" },
    { name: "Failed", value: failedExecs, color: "#E11D48" },
    { name: "Running / Pending", value: runningExecs, color: "#F59E0B" },
  ].filter((d) => d.value > 0);

  const byAgent = executions.reduce<Record<string, { total: number; completed: number; failed: number; pending: number }>>((acc, e) => {
    const k = e.agent_name || "UNKNOWN";
    if (!acc[k]) acc[k] = { total: 0, completed: 0, failed: 0, pending: 0 };
    acc[k].total += 1;
    if (e.status === "COMPLETED") acc[k].completed += 1;
    else if (e.status === "FAILED") acc[k].failed += 1;
    else acc[k].pending += 1;
    return acc;
  }, {});

  return (
    <AdminShell title="Agent Operations">
      {error ? (
        <UnavailableState title="Operations Summary Unavailable" message={error} />
      ) : !data ? (
        <p className="text-xs text-[#64748B]">Loading operations summary...</p>
      ) : (
        <div className="space-y-4">
          {/* Row 1: Six KPI Cards */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6 text-xs">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Total Executions</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{totalExecs}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Completed</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{completedExecs}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Failed</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">{failedExecs}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Active Workflows</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{data.global_workflows}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Completion Rate</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{successRate}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Avg Duration</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{isDemo ? "24.6s" : "—"}</p>
            </div>
          </div>

          {/* Row 2: Two Chart Panels */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <SectionCard title="Agent Execution Trends">
                {isDemo ? (
                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={DEMO_TRENDS}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="week" tick={{ fontSize: 12 }} />
                        <YAxis tick={{ fontSize: 12 }} />
                        <Tooltip />
                        <Bar dataKey="completed" stackId="a" fill="#0B5D3B" name="Completed" />
                        <Bar dataKey="failed" stackId="a" fill="#E11D48" name="Failed" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="py-12 text-center text-xs text-[#64748B]">
                    Time-series execution trends are not yet exposed by the backend.
                  </p>
                )}
              </SectionCard>
            </div>

            <SectionCard title="Execution Outcomes">
              {outcomeData.length > 0 ? (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={outcomeData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={72} paddingAngle={2}>
                        {outcomeData.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-xs text-[#64748B]">No execution records available.</p>
              )}
            </SectionCard>
          </div>

          {/* Row 3: Agent Performance Table */}
          <SectionCard title="Agent Performance">
            {Object.keys(byAgent).length === 0 ? (
              <p className="text-xs text-[#64748B]">No agent execution records available.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-4 font-medium">Agent</th>
                      <th className="py-2 pr-4 font-medium">Executions</th>
                      <th className="py-2 pr-4 font-medium">Completed</th>
                      <th className="py-2 pr-4 font-medium">Failed</th>
                      <th className="py-2 pr-4 font-medium">Running / Pending</th>
                      <th className="py-2 pr-4 font-medium">Completion Rate</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(byAgent).map(([agent, stats]) => (
                      <tr key={agent} className="border-b border-slate-100">
                        <td className="py-2 pr-4 font-medium text-slate-800">{agent}</td>
                        <td className="py-2 pr-4 text-slate-600">{stats.total}</td>
                        <td className="py-2 pr-4 text-emerald-700">{stats.completed}</td>
                        <td className="py-2 pr-4 text-rose-700">{stats.failed}</td>
                        <td className="py-2 pr-4 text-amber-700">{stats.pending}</td>
                        <td className="py-2 pr-4 font-medium text-slate-700">
                          {stats.total > 0 ? `${((stats.completed / stats.total) * 100).toFixed(1)}%` : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SectionCard>

          {/* Row 4: Operational Issues & Average Duration by Agent */}
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
            <SectionCard title={`Operational Issues (${failedExecs})`}>
              {failedExecs === 0 ? (
                <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs">
                  <span className="font-medium text-emerald-900">No failed executions</span>
                  <Link href="/operations/explorer" className="font-medium text-emerald-800 underline">
                    View All Executions →
                  </Link>
                </div>
              ) : (
                <div className="space-y-2.5 text-xs">
                  {executions
                    .filter((e) => e.status === "FAILED")
                    .slice(0, 3)
                    .map((e) => {
                      const label =
                        e.agent_name === "EVIDENCE_AGENT" ? "Evidence Agent"
                        : e.agent_name === "VERIFICATION_AGENT" ? "Verification Agent"
                        : e.agent_name === "INTAKE_AGENT" ? "Intake Agent"
                        : e.agent_name === "CASE_AGENT" ? "Case Agent"
                        : e.agent_name;
                      return (
                        <div key={e.execution_id} className="rounded-lg border border-slate-200 bg-white p-3">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-900">{label}</span>
                            <span className="rounded bg-rose-100 px-2 py-0.5 text-[11px] font-medium text-rose-800">
                              Failed
                            </span>
                          </div>
                          <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] text-slate-600">
                            <div><span className="text-slate-400">Execution ID:</span> {e.execution_id}</div>
                            <div><span className="text-slate-400">Business ID:</span> {e.business_id}</div>
                          </div>
                          <div className="mt-2 flex justify-end">
                            <Link
                              href={`/operations/explorer?execution_id=${encodeURIComponent(e.execution_id)}`}
                              className="rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                            >
                              Inspect Execution
                            </Link>
                          </div>
                        </div>
                      );
                    })}
                  <div className="flex items-center justify-between pt-1 text-[11px] text-slate-500">
                    <span>Showing {Math.min(3, failedExecs)} of {failedExecs} failed</span>
                    <Link href="/operations/explorer" className="font-medium text-emerald-800 underline">
                      View All Executions →
                    </Link>
                  </div>
                </div>
              )}
            </SectionCard>

            <SectionCard title="Average Duration by Agent">
              {isDemo ? (
                <div className="h-44 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={DEMO_DURATION} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" tick={{ fontSize: 12 }} />
                      <YAxis dataKey="agent" type="category" width={85} tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Bar dataKey="seconds" fill="#0B5D3B" name="Seconds" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-8 text-center text-xs text-[#64748B]">
                  Per-agent duration metrics are not yet exposed by the backend.
                </p>
              )}
            </SectionCard>
          </div>
        </div>
      )}
    </AdminShell>
  );
}
