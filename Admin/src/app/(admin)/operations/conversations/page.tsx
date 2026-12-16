"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { useDemoMode } from "@/lib/demoMode";
import {
  fetchConversations,
  fetchConversationTrace,
  formatLocalTimestamp,
  type ConversationListItem,
  type ConversationTraceResponse,
} from "@/lib/monitoringApi";

export default function ConversationTracesPage() {
  const [demo] = useDemoMode();
  const [list, setList] = useState<ConversationListItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [trace, setTrace] = useState<ConversationTraceResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (demo) {
      setLoading(false);
      return;
    }
    let active = true;
    (async () => {
      setLoading(true);
      const res = await fetchConversations({ page: 1, page_size: 25 });
      if (!active) return;
      if (res.status === "ok" && res.data) {
        setList(res.data.conversations);
        setError(null);
        if (res.data.conversations.length > 0) {
          setSelectedId(res.data.conversations[0].conversation_id);
        }
      } else {
        setError(res.message || "Unable to load conversations.");
      }
      setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [demo]);

  useEffect(() => {
    if (demo || !selectedId) return;
    let active = true;
    (async () => {
      const res = await fetchConversationTrace(selectedId);
      if (!active) return;
      if (res.status === "ok" && res.data) {
        setTrace(res.data);
      } else {
        setTrace(null);
      }
    })();
    return () => {
      active = false;
    };
  }, [demo, selectedId]);

  return (
    <AdminShell title="Conversation Traces">
      {demo ? (
        <UnavailableState
          title="Demo Mode Active"
          message="Switch to Live Mode to inspect real Intake Agent conversations, specialist agent traces, and LLM calls."
        />
      ) : error ? (
        <UnavailableState title="Conversation Traces Unavailable" message={error} />
      ) : loading ? (
        <p className="text-xs text-slate-500">Loading conversations...</p>
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <SectionCard title="Recent Conversations" subtitle={`${list.length} sessions`}>
            {list.length === 0 ? (
              <p className="text-xs text-slate-500">No conversations recorded yet.</p>
            ) : (
              <div className="divide-y divide-slate-100 text-xs">
                {list.map((c) => (
                  <button
                    key={c.conversation_id}
                    type="button"
                    onClick={() => setSelectedId(c.conversation_id)}
                    className={`w-full py-2.5 text-left transition-colors ${
                      selectedId === c.conversation_id ? "bg-emerald-50/70 px-2 rounded" : ""
                    }`}
                  >
                    <div className="font-mono font-medium text-slate-900">
                      {c.conversation_id.slice(0, 8)}…
                    </div>
                    <div className="text-slate-500">
                      {c.current_intent || "—"} · {c.status}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </SectionCard>

          <div className="lg:col-span-2 space-y-5">
            {!trace ? (
              <SectionCard title="Trace Detail">
                <p className="text-xs text-slate-500">Select a conversation to inspect its full trace.</p>
              </SectionCard>
            ) : (
              <>
                <SectionCard
                  title={`Conversation ${trace.conversation.conversation_id}`}
                  subtitle={`Intent: ${trace.conversation.current_intent || "—"} · Status: ${trace.conversation.status} · Clarifications: ${trace.conversation.clarification_count}`}
                >
                  <div className="space-y-2 text-xs">
                    {trace.turns.map((t) => (
                      <div
                        key={t.turn_id}
                        className={`rounded-lg border p-2.5 ${
                          t.role === "user"
                            ? "border-slate-200 bg-slate-50"
                            : "border-emerald-200 bg-emerald-50/50"
                        }`}
                      >
                        <div className="flex justify-between text-[11px] text-slate-500">
                          <span className="font-semibold uppercase">{t.role}</span>
                          <span>{formatLocalTimestamp(t.created_at)}</span>
                        </div>
                        <p className="mt-1 text-slate-800">{t.content}</p>
                        {t.intent && (
                          <p className="mt-1 text-[11px] text-slate-500">
                            Intent: {t.intent} {t.workflow_id ? `· Workflow: ${t.workflow_id}` : ""}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </SectionCard>

                <SectionCard
                  title="Agent Executions & LLM Calls"
                  subtitle={`${trace.agent_executions.length} agent steps · ${trace.llm_calls.length} LLM calls`}
                >
                  <div className="space-y-2 text-xs">
                    {trace.agent_executions.map((ex) => (
                      <div key={ex.execution_id} className="flex items-center justify-between rounded border border-slate-100 p-2">
                        <div>
                          <span className="font-semibold text-slate-900">{ex.agent_name}</span>
                          <span className="ml-2 text-slate-500">{ex.decision_taken || ex.status}</span>
                        </div>
                        <span className="text-slate-600">
                          {ex.duration_ms != null ? `${ex.duration_ms} ms` : "—"}
                        </span>
                      </div>
                    ))}
                    {trace.llm_calls.map((c) => (
                      <div key={String(c.call_id)} className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 p-2">
                        <div>
                          <span className="font-mono text-slate-800">{c.provider}/{c.model}</span>
                          <span className="ml-2 text-slate-500">({c.agent_name})</span>
                        </div>
                        <span className="text-slate-700">
                          {c.total_tokens ?? "—"} tok · {c.cost_usd != null ? `$${c.cost_usd.toFixed(6)}` : "—"}
                        </span>
                      </div>
                    ))}
                  </div>
                </SectionCard>
              </>
            )}
          </div>
        </div>
      )}
    </AdminShell>
  );
}
