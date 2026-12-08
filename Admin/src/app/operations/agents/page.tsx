"use client";

import React, { useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";

const CORE_AGENTS = [
  {
    name: "Evidence Agent",
    subtitle:
      "Documents processed, transactions extracted, records normalized, graph updates, rework",
    endpoint: "/api/admin/operations/agents/evidence",
  },
  {
    name: "Verification Agent – Bravest",
    subtitle:
      "Verification executions, graph versions inspected, findings generated/resolved, re-verification",
    endpoint: "/api/admin/operations/agents/verification",
  },
  {
    name: "Intake Voice Agent",
    subtitle:
      "Onboarding sessions, profile & document collection, STT/TTS latency, language usage",
    endpoint: "/api/admin/operations/agents/voice",
  },
];

export default function AgentManagementPage() {
  const [caseTab, setCaseTab] = useState<"business" | "scheme">("business");

  return (
    <AdminShell title="Agent Management">
      {/* Orchestrator kept distinct from AI Agents */}
      <SectionCard
        title="Workflow Orchestrator (Deterministic Coordinator)"
        subtitle="Distinct from AI agents: workflows coordinated, routing decisions, handoffs, transitions, retries & recovery."
      >
        <UnavailableState endpoint="/api/admin/operations/orchestrator" />
      </SectionCard>

      {/* Dedicated Case Agent Operations */}
      <SectionCard
        title="Case Agent Operations"
        subtitle="Dedicated workspace for Business & Credit Intelligence and Live Scheme Intelligence."
      >
        <div className="mb-4 flex gap-2 border-b border-slate-200">
          <button
            onClick={() => setCaseTab("business")}
            className={`border-b-2 px-3 pb-2 text-xs font-medium transition-colors ${
              caseTab === "business"
                ? "border-[#064E3B] text-[#064E3B]"
                : "border-transparent text-slate-500 hover:text-slate-900"
            }`}
          >
            Module 1 — Business & Credit Intelligence
          </button>
          <button
            onClick={() => setCaseTab("scheme")}
            className={`border-b-2 px-3 pb-2 text-xs font-medium transition-colors ${
              caseTab === "scheme"
                ? "border-[#064E3B] text-[#064E3B]"
                : "border-transparent text-slate-500 hover:text-slate-900"
            }`}
          >
            Module 2 — Live Scheme Intelligence
          </button>
        </div>

        {caseTab === "business" ? (
          <UnavailableState
            title="Business & Credit Intelligence Unavailable"
            message="Covers scheme discovery requests, credit-readiness assessments, eligibility evaluations, explainable Q&A, what-if simulations, missing requirements, and individual execution inspection."
            endpoint="/api/admin/operations/agents/case/business-intelligence"
          />
        ) : (
          <UnavailableState
            title="Live Scheme Intelligence Unavailable"
            message="Covers monitored sources, new schemes discovered, existing scheme changes, failed retrievals, confirmed/unconfirmed updates, and pending administrative reviews."
            endpoint="/api/admin/operations/agents/case/scheme-intelligence"
          />
        )}
      </SectionCard>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {CORE_AGENTS.map((agent) => (
          <SectionCard
            key={agent.name}
            title={agent.name}
            subtitle={agent.subtitle}
          >
            <UnavailableState endpoint={agent.endpoint} />
          </SectionCard>
        ))}
      </div>
    </AdminShell>
  );
}
