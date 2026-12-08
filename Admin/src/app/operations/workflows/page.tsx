"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

interface GlobalWorkflowItem {
  global_workflow_id: string;
  workflow_type: string;
  business_id: string | null;
  status: string;
  current_stage: string;
  active_agent: string | null;
  revision: number;
}

export default function WorkflowsPage() {
  const [workflows, setWorkflows] = useState<GlobalWorkflowItem[]>([]);
  const [state, setState] = useState<"loading" | "ok" | "unauthorized" | "unavailable">("loading");
  const [message, setMessage] = useState<string>("");

  useEffect(() => {
    (async () => {
      const res = await fetchAdminApi<{ workflows: GlobalWorkflowItem[] }>("/api/v1/orchestrator/admin/workflows");
      if (res.status === "unauthorized") {
        setState("unauthorized");
        setMessage(res.message || "Admin sign-in required.");
        return;
      }
      if (res.status !== "ok" || !res.data) {
        setState("unavailable");
        setMessage(res.message || "Orchestrator endpoint unavailable.");
        return;
      }
      setWorkflows(res.data.workflows || []);
      setState("ok");
    })();
  }, []);

  return (
    <AdminShell title="Global Workflows">
      {state === "loading" && <p className="text-xs text-slate-500">Loading workflows...</p>}
      {(state === "unauthorized" || state === "unavailable") && (
        <UnavailableState title={state === "unauthorized" ? "Authorization Required" : "Backend Unavailable"} message={message} />
      )}
      {state === "ok" && (
        <SectionCard title={`Global Orchestrator Workflows (${workflows.length})`}>
          {workflows.length === 0 ? (
            <p className="text-xs text-slate-500">No global workflows recorded.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 pr-4">Workflow ID</th>
                    <th className="py-2 pr-4">Type</th>
                    <th className="py-2 pr-4">Business</th>
                    <th className="py-2 pr-4">Stage</th>
                    <th className="py-2 pr-4">Active Agent</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2">Rev</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {workflows.map((w) => (
                    <tr key={w.global_workflow_id}>
                      <td className="py-2 pr-4 font-mono">{w.global_workflow_id}</td>
                      <td className="py-2 pr-4">{w.workflow_type}</td>
                      <td className="py-2 pr-4">{w.business_id || "SYSTEM"}</td>
                      <td className="py-2 pr-4">{w.current_stage}</td>
                      <td className="py-2 pr-4">{w.active_agent || "-"}</td>
                      <td className="py-2 pr-4 font-medium">{w.status}</td>
                      <td className="py-2">{w.revision}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SectionCard>
      )}
    </AdminShell>
  );
}
