"use client";

import React from "react";
import Link from "next/link";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard } from "@/components/ui/DataState";

const OPS_SECTIONS = [
  {
    title: "2.1 Workflow Overview",
    description:
      "Total, running, completed, failed, paused, and rework workflows with performance metrics.",
    href: "/operations/workflows",
  },
  {
    title: "2.2 Workflow Execution Explorer",
    description:
      "Step-by-step lifecycle timeline, agent handoffs, tool calls, and structured execution summaries.",
    href: "/operations/explorer",
  },
  {
    title: "2.3 Agent Management",
    description:
      "Dedicated operational views for Orchestrator, Evidence Agent, Verification Agent (Bravest), and Case Agent.",
    href: "/operations/agents",
  },
  {
    title: "2.3 Verification Console & Evidence Graph",
    description:
      "Inspect Bravest verification findings, challenged relationships, and interactive evidence graph.",
    href: "/operations/verification",
  },
  {
    title: "2.4 LLM Usage, Cost & System Health",
    description:
      "Token consumption, provider-reported vs estimated costs, budget limits, and service health checks.",
    href: "/operations/llm-usage",
  },
  {
    title: "2.4 System Health & Audit Logs",
    description:
      "Live status of FastAPI, PostgreSQL, Neo4j, Redis, workers, queues, and admin audit trail.",
    href: "/operations/health",
  },
];

export default function AgentOperationsPage() {
  return (
    <AdminShell title="Agent Operations Overview">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {OPS_SECTIONS.map((s) => (
          <SectionCard
            key={s.href}
            title={s.title}
            action={
              <Link
                href={s.href}
                className="text-xs font-medium text-slate-700 hover:text-slate-900 underline"
              >
                Open →
              </Link>
            }
          >
            <p className="text-xs text-slate-600">{s.description}</p>
          </SectionCard>
        ))}
      </div>
    </AdminShell>
  );
}
