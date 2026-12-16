"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";
import { getDemoMode } from "@/lib/demoMode";

interface VoiceSessionItem {
  session_id: string;
  business_id: string;
  business_name?: string;
  workflow_id?: string | null;
  language: string;
  status: string;
}

const LANG_LABELS: Record<string, string> = {
  "ta-IN": "Tamil",
  "hi-IN": "Hindi",
  "te-IN": "Telugu",
  "kn-IN": "Kannada",
  "ml-IN": "Malayalam",
  "mr-IN": "Marathi",
};

const INSPECTOR_TABS = ["Overview", "Transcript", "Collected Data", "Events"] as const;

function VoiceAgentMonitoringContent() {
  const [sessions, setSessions] = useState<VoiceSessionItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [langFilter, setLangFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const searchParams = useSearchParams();
  const requestedSessionId = searchParams.get("session_id");
  const requestedBizId = searchParams.get("business_id");
  const [selected, setSelected] = useState<VoiceSessionItem | null>(null);
  const [tab, setTab] = useState<(typeof INSPECTOR_TABS)[number]>("Overview");

  const load = useCallback(async () => {
    setLoading(true);
    const res = await fetchAdminApi<{ sessions: VoiceSessionItem[] }>("/api/v1/admin/voice-sessions");
    if (res.status === "ok" && res.data) {
      const list = res.data.sessions ?? [];
      setSessions(list);
      if (requestedSessionId || requestedBizId) {
        const match = list.find(
          (s) =>
            (requestedSessionId && s.session_id === requestedSessionId) ||
            (requestedBizId && s.business_id === requestedBizId)
        );
        if (match) setSelected(match);
      } else if (list.length > 0 && !selected) {
        setSelected(list[0]);
      }
      setError(null);
    } else {
      setError(res.message || "Voice sessions unavailable.");
    }
    setLoading(false);
  }, [selected, requestedSessionId, requestedBizId]);

  useEffect(() => {
    load();
  }, [load]);

  const completed = sessions.filter((s) => s.status === "COMPLETED").length;
  const active = sessions.filter((s) => s.status === "ACTIVE" || s.status === "RUNNING").length;
  const failed = sessions.filter((s) => s.status === "FAILED").length;
  const abandoned = sessions.filter((s) => s.status === "ABANDONED").length;

  const langCounts = useMemo(() => {
    const map: Record<string, number> = { "ta-IN": 0, "hi-IN": 0, "te-IN": 0, "kn-IN": 0, "ml-IN": 0, "mr-IN": 0 };
    for (const s of sessions) {
      map[s.language] = (map[s.language] || 0) + 1;
    }
    return Object.entries(map);
  }, [sessions]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return sessions.filter((s) => {
      if (q && !s.session_id.toLowerCase().includes(q) && !s.business_id.toLowerCase().includes(q) && !(s.business_name || "").toLowerCase().includes(q)) {
        return false;
      }
      if (langFilter !== "ALL" && s.language !== langFilter) return false;
      if (statusFilter !== "ALL" && s.status !== statusFilter) return false;
      return true;
    });
  }, [sessions, search, langFilter, statusFilter]);

  const isDemo = typeof window !== "undefined" ? getDemoMode() : false;

  return (
    <AdminShell title="Voice Operations">
      {loading ? (
        <p className="text-xs text-[#64748B]">Loading voice sessions...</p>
      ) : error ? (
        <UnavailableState title="Voice Operations Unavailable" message={error} />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 text-xs">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Total Sessions</p>
              <p className="mt-1 text-2xl font-bold text-[#1F2937]">{sessions.length}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Completed</p>
              <p className="mt-1 text-2xl font-bold text-[#0B5D3B]">{completed}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Active</p>
              <p className="mt-1 text-2xl font-bold text-blue-700">{active}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Failed</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">{failed}</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
              <p className="text-[#64748B]">Abandoned</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">{abandoned}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <SectionCard title="Language Usage">
              <div className="space-y-2 text-xs">
                {langCounts.map(([code, count]) => {
                  const max = Math.max(...langCounts.map(([, c]) => c), 1);
                  const pct = Math.round((count / max) * 100);
                  return (
                    <button
                      key={code}
                      type="button"
                      onClick={() => setLangFilter(langFilter === code ? "ALL" : code)}
                      className="block w-full text-left"
                    >
                      <div className="mb-1 flex justify-between text-slate-700">
                        <span className="font-medium">{LANG_LABELS[code] || code}</span>
                        <span>{count}</span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-slate-100">
                        <div className="h-2 rounded-full bg-[#0B5D3B]" style={{ width: `${pct}%` }} />
                      </div>
                    </button>
                  );
                })}
              </div>
            </SectionCard>

            <SectionCard title="Voice Processing Services">
              <div className="space-y-2 text-xs">
                {["Speech-to-text", "Language Understanding", "Text-to-speech"].map((svc) => (
                  <div key={svc} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2">
                    <span className="font-medium text-slate-800">{svc}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">Not recorded</span>
                  </div>
                ))}
              </div>
            </SectionCard>
          </div>

          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <SectionCard title={`Voice Sessions (${filtered.length})`}>
                <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
                  <input
                    type="text"
                    placeholder="Search session or business ID..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="rounded border border-[#E2E8F0] bg-white px-3 py-1.5"
                  />
                  <select value={langFilter} onChange={(e) => setLangFilter(e.target.value)} className="rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                    <option value="ALL">All Languages</option>
                    {Object.entries(LANG_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                  <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                    <option value="ALL">All Statuses</option>
                    <option value="COMPLETED">Completed</option>
                    <option value="ACTIVE">Active</option>
                    <option value="FAILED">Failed</option>
                    <option value="ABANDONED">Abandoned</option>
                  </select>
                  <button type="button" onClick={load} className="rounded bg-[#064E3B] px-3 py-1.5 font-medium text-white">
                    Refresh
                  </button>
                </div>

                {filtered.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No voice sessions match the current filters.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-500">
                          <th className="py-2 pr-3">Session</th>
                          <th className="py-2 pr-3">Business</th>
                          <th className="py-2 pr-3">Language</th>
                          <th className="py-2 pr-3">Status</th>
                          <th className="py-2">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {filtered.map((s) => (
                          <tr key={s.session_id} className={selected?.session_id === s.session_id ? "bg-emerald-50/60" : ""}>
                            <td className="py-2 pr-3 font-mono">{s.session_id}</td>
                            <td className="py-2 pr-3">{s.business_name || s.business_id}</td>
                            <td className="py-2 pr-3">{LANG_LABELS[s.language] || s.language}</td>
                            <td className="py-2 pr-3">{s.status}</td>
                            <td className="py-2">
                              <button
                                type="button"
                                onClick={() => { setSelected(s); setTab("Overview"); }}
                                className="rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                              >
                                Inspect
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SectionCard>
            </div>

            <div className="lg:col-span-5">
              <SectionCard title="Session Inspector">
                {!selected ? (
                  <p className="text-xs text-slate-500">Select a voice session to inspect.</p>
                ) : (
                  <div className="space-y-3 text-xs">
                    <div className="font-semibold text-slate-900">
                      {selected.business_name || selected.business_id} · <span className="font-mono">{selected.session_id}</span> · {LANG_LABELS[selected.language] || selected.language}
                    </div>
                    <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2">
                      {INSPECTOR_TABS.map((t) => (
                        <button
                          key={t}
                          type="button"
                          onClick={() => setTab(t)}
                          className={`rounded px-2.5 py-1 font-medium ${tab === t ? "bg-[#064E3B] text-white" : "bg-slate-100 text-slate-700"}`}
                        >
                          {t}
                        </button>
                      ))}
                    </div>

                    {tab === "Overview" && (
                      <div className="space-y-1.5">
                        <div><span className="text-slate-500">Business ID:</span> <span className="font-mono">{selected.business_id}</span></div>
                        <div><span className="text-slate-500">Workflow ID:</span> <span className="font-mono">{selected.workflow_id || "Not linked"}</span></div>
                        <div><span className="text-slate-500">Status:</span> <span className="font-semibold">{selected.status}</span></div>
                      </div>
                    )}

                    {tab === "Transcript" && (
                      isDemo ? (
                        <div className="space-y-2 rounded border border-slate-200 bg-slate-50 p-3">
                          <p><strong>Assistant:</strong> What type of business do you run?</p>
                          <p><strong>Customer:</strong> I run {selected.business_name || selected.business_id}.</p>
                          <p className="text-[11px] text-slate-500">Recording not available · Demo transcript</p>
                        </div>
                      ) : (
                        <p className="text-slate-500">Transcripts are not yet exposed by /api/v1/admin/voice-sessions.</p>
                      )
                    )}

                    {tab === "Collected Data" && (
                      <p className="text-slate-500">
                        {isDemo ? `Captured business: ${selected.business_name || selected.business_id} (${selected.business_id}).` : "Collected intake facts are not yet exposed on this endpoint."}
                      </p>
                    )}

                    {tab === "Events" && (
                      <p className="text-slate-500">
                        {isDemo ? `Session ${selected.session_id} status: ${selected.status}.` : "Speech processing events are not yet exposed on this endpoint."}
                      </p>
                    )}

                    <div className="flex flex-wrap gap-3 border-t border-slate-100 pt-2">
                      <Link href="/business/users" className="font-medium text-emerald-800 underline">Open MSME Profile →</Link>
                      <Link href="/operations/explorer" className="font-medium text-emerald-800 underline">View Intake Execution →</Link>
                    </div>
                  </div>
                )}
              </SectionCard>
            </div>
          </div>
        </div>
      )}
    </AdminShell>
  );
}

export default function VoiceAgentMonitoringPage() {
  return (
    <Suspense fallback={null}>
      <VoiceAgentMonitoringContent />
    </Suspense>
  );
}
