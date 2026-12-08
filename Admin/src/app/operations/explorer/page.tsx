"use client";

import React, { useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";

export default function WorkflowExplorerPage() {
  const [workflowId, setWorkflowId] = useState("");
  const [searchedId, setSearchedId] = useState<string | null>(null);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (workflowId.trim()) {
      setSearchedId(workflowId.trim());
    }
  };

  return (
    <AdminShell title="Workflow Execution Explorer">
      <form
        onSubmit={handleSearch}
        className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white p-3"
      >
        <input
          type="text"
          value={workflowId}
          onChange={(e) => setWorkflowId(e.target.value)}
          placeholder="Enter Workflow ID (e.g. wf_...)"
          className="w-72 rounded-md border border-slate-200 px-3 py-1.5 text-xs text-slate-800 focus:border-[#064E3B] focus:outline-none"
        />
        <button
          type="submit"
          className="rounded-md bg-[#064E3B] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#059669]"
        >
          Inspect Workflow
        </button>
      </form>

      {/* Deterministic Orchestrator State Viewer */}
      <SectionCard
        title="Workflow Orchestrator State"
        subtitle="Deterministic coordinator state (distinct from AI agents): current/previous state, active agent, next action, checkpoint, retries, rework, and budget."
      >
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7 text-xs">
          {[
            "Current State",
            "Previous State",
            "Current Agent",
            "Next Action",
            "Checkpoint Ref",
            "Retries / Rework",
            "Execution Budget",
          ].map((label) => (
            <div
              key={label}
              className="rounded-md border border-slate-200 bg-slate-50/60 p-2.5"
            >
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                {label}
              </p>
              <p className="mt-1 font-semibold text-slate-900">—</p>
            </div>
          ))}
        </div>
      </SectionCard>

      <SectionCard
        title="Execution Timeline & Agent Handoffs"
        subtitle="Displays actual execution sequence, state transitions, durations, failures, retries, and clarification loops without fabricating unexecuted steps."
      >
        <UnavailableState
          title={
            searchedId
              ? `Workflow ${searchedId} unavailable`
              : "No workflow selected"
          }
          message={
            searchedId
              ? `Unable to fetch execution timeline for ${searchedId}.`
              : "Enter a Workflow ID above or select a workflow from Workflow Overview to inspect its lifecycle, agent handoffs, and tool calls."
          }
          endpoint={
            searchedId
              ? `/api/admin/operations/workflows/${searchedId}`
              : "/api/admin/operations/workflows/{workflow_id}"
          }
        />
      </SectionCard>
    </AdminShell>
  );
}
