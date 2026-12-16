"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, HelpCircle, RefreshCw, XCircle } from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { getDemoMode } from "@/lib/demoMode";
import { fetchCaseHealth, fetchSystemHealth } from "@/lib/monitoringApi";

type ServiceStatus = "Healthy" | "Unavailable" | "Not checked";

interface ServiceHealthItem {
  id: string;
  name: string;
  status: ServiceStatus;
  check_result: string;
  impact: string;
  source: string;
  last_checked: string;
}

export default function SystemHealthPage() {
  const [services, setServices] = useState<ServiceHealthItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [filterStatus, setFilterStatus] = useState<"ALL" | ServiceStatus>("ALL");
  const [selectedId, setSelectedId] = useState<string>("case_agent");
  const [lastChecked, setLastChecked] = useState<string>("—");

  const inFlightRef = useRef(false);

  const loadHealth = useCallback(async (silent = false) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    if (!silent) setLoading(true);
    setError(null);
    const demo = getDemoMode();
    setIsDemo(demo);

    try {
      const [sysRes, caseRes] = await Promise.all([
        fetchSystemHealth(),
        fetchCaseHealth(),
      ]);

    if (sysRes.status !== "ok" && !demo) {
      setServices([]);
      setError(sysRes.message || "System health endpoint unavailable.");
      setLoading(false);
      return;
    }

    const sys = sysRes.data ?? {};
    const nowLabel = demo ? "Demo snapshot" : new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
    setLastChecked(nowLabel);

    const caseAvailable = caseRes.status === "ok" && Boolean(caseRes.data?.runtime_available ?? false);
    const pgOk = Boolean(sys.postgres_ok ?? sys.database_ok ?? demo);
    const alembicVersion = (sys.alembic_version as string | undefined) || "unknown";
    const recentAgentFailures = Number(sys.recent_agent_failures ?? 0);
    const recentFailedWorkflows = Number(sys.recent_failed_workflows ?? 0);
    const geminiConfigured = Boolean(sys.gemini_configured ?? demo);
    const voiceConfigured = Boolean(sys.sarvam_configured ?? sys.voice_configured ?? demo);

    const items: ServiceHealthItem[] = [
      {
        id: "fastapi",
        name: "FastAPI",
        status: "Healthy",
        check_result: `Health check passed (Alembic: ${alembicVersion})`,
        impact: "Core Admin and mobile API gateway",
        source: "Backend readiness check",
        last_checked: nowLabel,
      },
      {
        id: "postgres",
        name: "PostgreSQL & BTEG",
        status: pgOk ? "Healthy" : "Unavailable",
        check_result: pgOk ? `Connected · Failed workflows: ${recentFailedWorkflows}` : "Database connection failed",
        impact: "Business profiles, NetworkX BTEG JSONB, workflows, evidence and audit logs",
        source: "SQLAlchemy health query",
        last_checked: nowLabel,
      },
      {
        id: "workflows",
        name: "LangGraph & Agent Execution",
        status: recentAgentFailures > 0 || recentFailedWorkflows > 0 ? "Not checked" : "Healthy",
        check_result: `Failed agent steps: ${recentAgentFailures} · Failed workflows: ${recentFailedWorkflows}`,
        impact: "Collection, BI, LSP, and Clarification workflows",
        source: "WorkflowExecution & AgentTrace",
        last_checked: nowLabel,
      },
      {
        id: "case_agent",
        name: "Case Agent Runtime",
        status: caseAvailable ? "Healthy" : "Unavailable",
        check_result: caseAvailable ? "Runtime loaded" : "Runtime not loaded",
        impact: "Scheme assessments, what-if simulations and review decisions",
        source: "Backend readiness check",
        last_checked: nowLabel,
      },
      {
        id: "gemini",
        name: "Gemini API",
        status: "Not checked",
        check_result: geminiConfigured ? "Configuration only" : "Not configured",
        impact: "LLM extraction and verification reasoning",
        source: "Environment configuration",
        last_checked: nowLabel,
      },
      {
        id: "voice",
        name: "Voice provider",
        status: "Not checked",
        check_result: voiceConfigured ? "No connectivity check" : "Not configured",
        impact: "Multilingual STT/TTS voice intake",
        source: "Environment configuration",
        last_checked: nowLabel,
      },
      {
        id: "orchestrator",
        name: "Global Orchestrator",
        status: "Not checked",
        check_result: "No readiness probe",
        impact: "End-to-end multi-agent workflow coordination",
        source: "Runtime status",
        last_checked: nowLabel,
      },
    ];

    setServices(items);
    setLoading(false);
    } finally {
      if (!silent) setLoading(false);
      inFlightRef.current = false;
    }
  }, []);

  useEffect(() => {
    loadHealth(false);
    if (getDemoMode()) return;
    const timer = setInterval(() => loadHealth(true), 15000);
    return () => clearInterval(timer);
  }, [loadHealth]);

  const counts = useMemo(() => {
    return {
      total: services.length,
      healthy: services.filter((s) => s.status === "Healthy").length,
      unavailable: services.filter((s) => s.status === "Unavailable").length,
      notChecked: services.filter((s) => s.status === "Not checked").length,
    };
  }, [services]);

  const filtered = useMemo(() => {
    if (filterStatus === "ALL") return services;
    return services.filter((s) => s.status === filterStatus);
  }, [services, filterStatus]);

  const selected = useMemo(() => {
    return services.find((s) => s.id === selectedId) ?? services[0] ?? null;
  }, [services, selectedId]);

  const overallDegraded = counts.unavailable > 0;

  return (
    <AdminShell title="System Health">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold text-slate-900">System health</h2>
            <p className="text-xs text-slate-500">Service connectivity and agent readiness</p>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => loadHealth(false)}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#14532d] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#166534] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh health
            </button>
            <span className="text-xs text-slate-500">Last checked: {lastChecked}</span>
          </div>
        </div>

        {error ? (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">{error}</div>
        ) : overallDegraded ? (
          <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <div className="font-semibold">Degraded · Case Agent runtime unavailable</div>
              <div className="text-amber-800">Review and assessment operations are blocked.</div>
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            Healthy · All checked core services are operational.
          </div>
        )}

        {/* 4 Summary Cards */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <button
            type="button"
            onClick={() => setFilterStatus("ALL")}
            className={`rounded-xl border bg-white p-4 text-left shadow-sm ${
              filterStatus === "ALL" ? "border-emerald-500" : "border-slate-200"
            }`}
          >
            <div className="text-xs font-medium text-slate-500">Services monitored</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{counts.total}</div>
          </button>
          <button
            type="button"
            onClick={() => setFilterStatus("Healthy")}
            className={`rounded-xl border bg-white p-4 text-left shadow-sm ${
              filterStatus === "Healthy" ? "border-emerald-500" : "border-slate-200"
            }`}
          >
            <div className="text-xs font-medium text-slate-500">Healthy</div>
            <div className="mt-1 text-2xl font-bold text-emerald-700">{counts.healthy}</div>
          </button>
          <button
            type="button"
            onClick={() => setFilterStatus("Unavailable")}
            className={`rounded-xl border bg-white p-4 text-left shadow-sm ${
              filterStatus === "Unavailable" ? "border-rose-400" : "border-slate-200"
            }`}
          >
            <div className="text-xs font-medium text-slate-500">Unavailable</div>
            <div className="mt-1 text-2xl font-bold text-rose-700">{counts.unavailable}</div>
          </button>
          <button
            type="button"
            onClick={() => setFilterStatus("Not checked")}
            className={`rounded-xl border bg-white p-4 text-left shadow-sm ${
              filterStatus === "Not checked" ? "border-slate-400" : "border-slate-200"
            }`}
          >
            <div className="text-xs font-medium text-slate-500">Not checked</div>
            <div className="mt-1 text-2xl font-bold text-slate-700">{counts.notChecked}</div>
          </button>
        </div>

        {/* Service Status Table + Inspector */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
            <h3 className="text-sm font-semibold text-slate-800">Service status</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Service</th>
                    <th className="px-3 py-2">Status</th>
                    <th className="px-3 py-2">Check result</th>
                    <th className="px-3 py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.map((s) => {
                    const isSelected = selected?.id === s.id;
                    return (
                      <tr
                        key={s.id}
                        className={
                          s.status === "Unavailable"
                            ? "bg-rose-50/70"
                            : isSelected
                            ? "bg-emerald-50/50"
                            : "hover:bg-slate-50"
                        }
                      >
                        <td className="px-3 py-2.5 font-semibold text-slate-800">{s.name}</td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium ${
                              s.status === "Healthy"
                                ? "bg-emerald-50 text-emerald-700"
                                : s.status === "Unavailable"
                                ? "bg-rose-100 text-rose-800"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {s.status === "Healthy" ? (
                              <CheckCircle2 className="h-3 w-3" />
                            ) : s.status === "Unavailable" ? (
                              <XCircle className="h-3 w-3" />
                            ) : (
                              <HelpCircle className="h-3 w-3" />
                            )}
                            {s.status}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 text-slate-600">{s.check_result}</td>
                        <td className="px-3 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => setSelectedId(s.id)}
                            className="font-medium text-emerald-800 hover:underline"
                          >
                            Inspect
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-500">
              Configured does not mean connected. Not checked services have no verified health result.
              {isDemo ? " (Demo Mode synthetic snapshot)" : ""}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Service inspector</h3>
            {selected ? (
              <div className="space-y-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-base font-bold text-slate-900">{selected.name}</span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 font-medium ${
                      selected.status === "Healthy"
                        ? "bg-emerald-50 text-emerald-700"
                        : selected.status === "Unavailable"
                        ? "bg-rose-100 text-rose-800"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {selected.status}
                  </span>
                </div>
                <div className="space-y-2 rounded-lg bg-slate-50 p-3.5">
                  <div><span className="font-semibold text-slate-600">Check result:</span> {selected.check_result}</div>
                  <div><span className="font-semibold text-slate-600">Impact:</span> {selected.impact}</div>
                  <div><span className="font-semibold text-slate-600">Source:</span> {selected.source}</div>
                  <div><span className="font-semibold text-slate-600">Last checked:</span> {selected.last_checked}</div>
                </div>
                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <button
                    type="button"
                    onClick={() => loadHealth(false)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> Recheck health
                  </button>
                  <Link href="/operations/agents" className="font-semibold text-emerald-800 hover:underline">
                    Open Agent Monitoring
                  </Link>
                </div>
              </div>
            ) : (
              <div className="py-8 text-center text-xs text-slate-400">Select a service to inspect.</div>
            )}
          </div>
        </div>
      </div>
    </AdminShell>
  );
}
