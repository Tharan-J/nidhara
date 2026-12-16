"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Check,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileText,
  Landmark,
  Layers,
  CreditCard,
  Store,
  Users,
} from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { UnavailableState } from "@/components/ui/DataState";
import { useDemoMode } from "@/lib/demoMode";
import {
  fetchDashboardSummary,
  fetchWorkflows,
  type AdminDashboardSummary,
  type GlobalWorkflowItem,
} from "@/lib/monitoringApi";

export default function ExecutiveDashboardPage() {
  const [demo] = useDemoMode();
  const [liveSummary, setLiveSummary] = useState<AdminDashboardSummary | null>(null);
  const [recentWorkflows, setRecentWorkflows] = useState<GlobalWorkflowItem[]>([]);
  const [liveError, setLiveError] = useState<string | null>(null);

  const loadLive = async () => {
    const [sumRes, wfRes] = await Promise.all([
      fetchDashboardSummary(),
      fetchWorkflows({ page: 1, page_size: 5 }),
    ]);
    if (sumRes.status === "ok" && sumRes.data) {
      setLiveSummary(sumRes.data);
      setLiveError(null);
    } else {
      setLiveSummary(null);
      setLiveError(sumRes.message || "Live backend metrics unavailable.");
    }
    if (wfRes.status === "ok" && wfRes.data?.workflows) {
      setRecentWorkflows(wfRes.data.workflows);
    } else {
      setRecentWorkflows([]);
    }
  };

  useEffect(() => {
    if (demo) return;
    loadLive();
  }, [demo]);

  if (!demo) {
    return (
      <AdminShell title="Dashboard">
        <div className="flex items-center justify-between">
          <p className="text-xs text-[#64748B]">
            Monitor MSME credit readiness, collection sessions, workflows, and LLM usage.
          </p>
          <button
            type="button"
            onClick={loadLive}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Refresh
          </button>
        </div>
        {liveError ? (
          <UnavailableState
            title="Live Backend Metrics Unavailable"
            message={liveError}
          />
        ) : !liveSummary ? (
          <p className="text-xs text-[#64748B]">Loading live dashboard metrics...</p>
        ) : (
          <div className="space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
                <p className="text-xs text-[#64748B]">Registered Businesses</p>
                <p className="text-2xl font-bold text-[#1F2937]">{liveSummary.total_msmes}</p>
                <p className="mt-1 text-[11px] text-[#64748B]">Active collections: {liveSummary.active_collections}</p>
              </div>
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
                <p className="text-xs text-[#64748B]">Workflows (Completed / Active)</p>
                <p className="text-2xl font-bold text-[#1F2937]">
                  {liveSummary.completed_workflows} / {liveSummary.processing_workflows + liveSummary.awaiting_clarification_workflows}
                </p>
                <p className="mt-1 text-[11px] text-[#64748B]">
                  Awaiting clarification: {liveSummary.awaiting_clarification_workflows} · Failed: {liveSummary.failed_workflows}
                </p>
              </div>
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
                <p className="text-xs text-[#64748B]">Agent Executions</p>
                <p className="text-2xl font-bold text-[#1F2937]">{liveSummary.total_executions}</p>
                <p className="mt-1 text-[11px] text-[#64748B]">Pending clarifications: {liveSummary.pending_reviews}</p>
              </div>
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
                <p className="text-xs text-[#64748B]">LLM Calls & Recorded Cost</p>
                <p className="text-2xl font-bold text-[#1F2937]">
                  {liveSummary.total_llm_calls} ({liveSummary.total_tokens.toLocaleString()} tok)
                </p>
                <p className="mt-1 text-[11px] text-[#64748B]">
                  Cost: {liveSummary.total_cost_usd !== null ? `$${liveSummary.total_cost_usd.toFixed(6)}` : "Unavailable"}
                </p>
              </div>
            </div>

            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <div className="flex flex-wrap items-center gap-4 text-xs">
                <span className="font-semibold text-slate-800">System Status:</span>
                <span className={liveSummary.postgres_ok ? "text-emerald-700" : "text-rose-700"}>
                  PostgreSQL: {liveSummary.postgres_ok ? "Connected" : "Degraded"}
                </span>
                <span className={liveSummary.gemini_configured ? "text-emerald-700" : "text-amber-700"}>
                  Gemini: {liveSummary.gemini_configured ? "Configured" : "Not configured"}
                </span>
                <span className={liveSummary.sarvam_configured ? "text-emerald-700" : "text-amber-700"}>
                  Sarvam: {liveSummary.sarvam_configured ? "Configured" : "Not configured"}
                </span>
              </div>
            </div>

            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Recent Workflows</h2>
                <Link href="/operations/workflows" className="text-xs font-medium text-emerald-800 hover:underline">
                  View all →
                </Link>
              </div>
              {recentWorkflows.length === 0 ? (
                <p className="text-xs text-slate-500">No workflows executed yet.</p>
              ) : (
                <div className="divide-y divide-slate-100 text-xs">
                  {recentWorkflows.map((w) => (
                    <div key={w.global_workflow_id} className="flex items-center justify-between py-2">
                      <div>
                        <span className="font-mono font-medium text-slate-900">{w.global_workflow_id}</span>
                        <span className="ml-2 text-slate-500">{w.workflow_type} · stage: {w.current_stage}</span>
                      </div>
                      <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">{w.status}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </AdminShell>
    );
  }

  return (
    <AdminShell title="Dashboard">
      <div className="-mt-3">
        <p className="text-xs text-[#64748B]">
          Monitor MSME credit readiness and AI operations.
        </p>
      </div>

      {/* 4 Primary KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Link
          href="/business/users"
          className="flex items-center gap-3.5 rounded-xl border border-[#E2E8F0] bg-white p-4 transition-colors hover:border-[#059669]"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#ECFDF5] text-[#059669]">
            <Users className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs text-[#64748B]">Total MSMEs</p>
            <p className="text-2xl font-bold text-[#1F2937]">128</p>
          </div>
        </Link>

        <Link
          href="/business/verification"
          className="flex items-center gap-3.5 rounded-xl border border-[#E2E8F0] bg-white p-4 transition-colors hover:border-[#059669]"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#ECFDF5] text-[#059669]">
            <CheckCircle2 className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs text-[#64748B]">Verified Profiles</p>
            <p className="text-2xl font-bold text-[#1F2937]">86</p>
          </div>
        </Link>

        <Link
          href="/business/schemes"
          className="flex items-center gap-3.5 rounded-xl border border-[#E2E8F0] bg-white p-4 transition-colors hover:border-[#059669]"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#ECFDF5] text-[#059669]">
            <Layers className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs text-[#64748B]">Scheme-Eligible</p>
            <p className="text-2xl font-bold text-[#1F2937]">64</p>
          </div>
        </Link>

        <Link
          href="/admin/approvals"
          className="flex items-center gap-3.5 rounded-xl border border-[#E2E8F0] bg-white p-4 transition-colors hover:border-[#059669]"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#ECFDF5] text-[#059669]">
            <Clock className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs text-[#64748B]">Pending Reviews</p>
            <p className="text-2xl font-bold text-[#1F2937]">12</p>
          </div>
        </Link>
      </div>

      {/* Business Journey + Pending Actions */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-[#1F2937]">Business Journey</h2>
          <div className="mt-5 flex items-start justify-between gap-2">
            {[
              { label: "Registered", count: "(128)", state: "done" },
              { label: "Evidence collected", count: "(102)", state: "done" },
              { label: "Verified", count: "(86)", state: "done" },
              { label: "Assessed", count: "(74)", state: "current" },
              { label: "Application ready", count: "(48)", state: "pending" },
            ].map((step, idx, arr) => (
              <React.Fragment key={step.label}>
                <div className="flex flex-col items-center text-center">
                  {step.state === "done" && (
                    <div className="flex h-7 w-7 items-center justify-center rounded-full bg-[#059669] text-white">
                      <Check className="h-4 w-4" />
                    </div>
                  )}
                  {step.state === "current" && (
                    <div className="flex h-7 w-7 items-center justify-center rounded-full border-2 border-[#059669] bg-white">
                      <div className="h-2.5 w-2.5 rounded-full bg-[#059669]" />
                    </div>
                  )}
                  {step.state === "pending" && (
                    <div className="h-7 w-7 rounded-full border-2 border-[#E2E8F0] bg-white" />
                  )}
                  <p className="mt-2 text-xs font-medium text-[#1F2937]">{step.label}</p>
                  <p className="text-[11px] text-[#64748B]">{step.count}</p>
                </div>
                {idx < arr.length - 1 && (
                  <div className="mt-3.5 h-0.5 flex-1 bg-[#059669]/40" />
                )}
              </React.Fragment>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-[#E2E8F0] bg-white p-5">
          <h2 className="text-sm font-semibold text-[#1F2937]">Pending Actions</h2>
          <div className="mt-3 divide-y divide-[#E2E8F0] text-xs">
            <Link
              href="/business/verification"
              className="flex items-center justify-between py-2.5 hover:text-[#064E3B]"
            >
              <span className="flex items-center gap-2 text-[#1F2937]">
                <FileText className="h-4 w-4 text-[#64748B]" /> Evidence review
              </span>
              <span className="rounded bg-[#ECFDF5] px-2 py-0.5 font-semibold text-[#064E3B]">
                7
              </span>
            </Link>
            <Link
              href="/operations/scheme-intelligence"
              className="flex items-center justify-between py-2.5 hover:text-[#064E3B]"
            >
              <span className="flex items-center gap-2 text-[#1F2937]">
                <Layers className="h-4 w-4 text-[#64748B]" /> Scheme updates
              </span>
              <span className="rounded bg-[#ECFDF5] px-2 py-0.5 font-semibold text-[#064E3B]">
                3
              </span>
            </Link>
            <Link
              href="/operations/explorer"
              className="flex items-center justify-between py-2.5 hover:text-[#064E3B]"
            >
              <span className="flex items-center gap-2 text-[#1F2937]">
                <AlertTriangle className="h-4 w-4 text-[#64748B]" /> Failed executions
              </span>
              <span className="rounded bg-[#ECFDF5] px-2 py-0.5 font-semibold text-[#064E3B]">
                2
              </span>
            </Link>
          </div>
        </div>
      </div>

      {/* AI Agent Status + Evidence Engine */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-[#1F2937]">AI Agent Status</h2>
          <div className="mt-3 divide-y divide-[#E2E8F0] text-xs">
            {[
              "Intake Voice",
              "Evidence Intelligence",
              "Verification",
              "Case Agent",
            ].map((agent) => (
              <div key={agent} className="flex items-center justify-between py-2.5">
                <span className="flex items-center gap-2.5 font-medium text-[#1F2937]">
                  <Bot className="h-4 w-4 text-[#064E3B]" /> {agent}
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#ECFDF5] px-2.5 py-0.5 text-[11px] font-medium text-[#064E3B]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#059669]" /> Running
                </span>
                <Link
                  href="/operations/agents"
                  className="inline-flex items-center gap-1 font-medium text-[#064E3B] hover:underline"
                >
                  View operations <ExternalLink className="h-3 w-3" />
                </Link>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-[#1F2937]">Evidence Engine</h2>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Trace financial evidence to its source.
            </p>
            <div className="mt-4 flex items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-[#F7F9F8] p-3 text-xs font-medium text-[#1F2937]">
              <span className="flex items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                <FileText className="h-3.5 w-3.5 text-[#064E3B]" /> Invoice
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-[#64748B]" />
              <span className="flex items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                <CreditCard className="h-3.5 w-3.5 text-[#064E3B]" /> Payment
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-[#64748B]" />
              <span className="flex items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                <Landmark className="h-3.5 w-3.5 text-[#064E3B]" /> Bank record
              </span>
            </div>
          </div>
          <Link
            href="/operations/graph"
            className="mt-4 inline-flex items-center gap-1 text-xs font-medium text-[#064E3B] hover:underline"
          >
            Explore graph <ExternalLink className="h-3 w-3" />
          </Link>
        </div>
      </div>

      {/* Recent MSME Activity */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-5">
        <h2 className="text-sm font-semibold text-[#1F2937]">Recent MSME Activity</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#E2E8F0] text-[#64748B]">
              <tr>
                <th className="py-2 pr-4 font-medium">Business</th>
                <th className="py-2 pr-4 font-medium">Location</th>
                <th className="py-2 pr-4 font-medium">Stage</th>
                <th className="py-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {[
                {
                  name: "Meena Tailoring",
                  location: "Erode",
                  stage: "Evidence verification",
                  status: "Pending",
                  badge: "bg-amber-50 text-amber-800 border-amber-200",
                },
                {
                  name: "Kavi Dairy",
                  location: "Salem",
                  stage: "Scheme assessment",
                  status: "Assessed",
                  badge: "bg-[#ECFDF5] text-[#064E3B] border-[#A7F3D0]",
                },
                {
                  name: "Sunrise Fabrication",
                  location: "Coimbatore",
                  stage: "Case preparation",
                  status: "Ready",
                  badge: "bg-[#ECFDF5] text-[#064E3B] border-[#A7F3D0]",
                },
              ].map((row) => (
                <tr key={row.name}>
                  <td className="py-2.5 pr-4 font-medium text-[#1F2937]">
                    <span className="inline-flex items-center gap-2">
                      <Store className="h-3.5 w-3.5 text-[#64748B]" /> {row.name}
                    </span>
                  </td>
                  <td className="py-2.5 pr-4 text-[#64748B]">{row.location}</td>
                  <td className="py-2.5 pr-4 text-[#64748B]">{row.stage}</td>
                  <td className="py-2.5">
                    <span className={`rounded border px-2 py-0.5 text-[11px] font-medium ${row.badge}`}>
                      {row.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </AdminShell>
  );
}
