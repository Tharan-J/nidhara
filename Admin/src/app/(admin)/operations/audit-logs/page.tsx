"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, Download, RefreshCw, Search, ShieldAlert, XCircle } from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { getDemoMode } from "@/lib/demoMode";
import { fetchAuditLogs, formatLocalTimestamp, type AuditLogItem } from "@/lib/monitoringApi";

function csvSafe(val: string): string {
  const s = val.replace(/"/g, '""');
  return /^[=+\-@]/.test(s) ? `"'${s}"` : `"${s}"`;
}

export default function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("ALL");
  const [outcomeFilter, setOutcomeFilter] = useState("ALL");
  const [selectedIdx, setSelectedIdx] = useState(0);

  const inFlightRef = useRef(false);

  const load = useCallback(async (silent = false) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    if (!silent) setLoading(true);
    setError(null);
    try {
      const res = await fetchAuditLogs({ page: 1, page_size: 100 });
      if (res.status === "ok" && res.data) {
        setLogs(res.data.events ?? res.data.logs ?? []);
        if (!silent) setSelectedIdx(0);
      } else {
        setLogs([]);
        setError(res.message || "Audit logs unavailable.");
      }
    } finally {
      if (!silent) setLoading(false);
      inFlightRef.current = false;
    }
  }, []);

  useEffect(() => {
    load(false);
    if (getDemoMode()) return;
    const timer = setInterval(() => load(true), 15000);
    return () => clearInterval(timer);
  }, [load]);

  const normalized = useMemo(() => {
    return logs.map((l, idx) => ({
      key: `${l.event_id ?? "evt"}-${idx}`,
      event_id: l.event_id || `evt_${idx + 1}`,
      event_type: l.event_type || "SYSTEM_EVENT",
      actor: l.actor || l.actor_agent || "system",
      resource: l.resource || l.workflow_id || "—",
      outcome: l.outcome || "Success",
      created_at: formatLocalTimestamp(l.created_at),
      summary: l.summary || "Recorded audit event.",
    }));
  }, [logs]);

  const eventTypes = useMemo(() => Array.from(new Set(normalized.map((l) => l.event_type))), [normalized]);

  const filtered = useMemo(() => {
    return normalized.filter((l) => {
      if (typeFilter !== "ALL" && l.event_type !== typeFilter) return false;
      if (outcomeFilter !== "ALL" && l.outcome.toLowerCase() !== outcomeFilter.toLowerCase()) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        return (
          l.event_type.toLowerCase().includes(q) ||
          l.actor.toLowerCase().includes(q) ||
          l.resource.toLowerCase().includes(q) ||
          l.event_id.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [normalized, typeFilter, outcomeFilter, search]);

  const counts = useMemo(() => {
    return {
      total: normalized.length,
      success: normalized.filter((l) => l.outcome.toLowerCase() === "success").length,
      denied: normalized.filter((l) => l.outcome.toLowerCase() === "denied").length,
      failed: normalized.filter((l) => l.outcome.toLowerCase() === "failed").length,
    };
  }, [normalized]);

  const selected = filtered[selectedIdx] ?? filtered[0] ?? null;

  const exportCsv = () => {
    const header = ["Event ID", "Time", "Event", "Actor", "Resource", "Outcome"].map(csvSafe).join(",");
    const rows = filtered.map((r) =>
      [r.event_id, r.created_at, r.event_type, r.actor, r.resource, r.outcome].map(csvSafe).join(",")
    );
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "nidhara-audit-logs.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AdminShell title="Audit Logs">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl font-bold text-slate-900">Administrator and workflow activity</h2>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => load(false)}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
            <button
              type="button"
              onClick={exportCsv}
              disabled={filtered.length === 0}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#14532d] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#166534] disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" /> Export filtered CSV
            </button>
          </div>
        </div>

        {error && <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">{error}</div>}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Total events</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{error ? "Unavailable" : counts.total}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Successful
            </div>
            <div className="mt-1 text-2xl font-bold text-emerald-700">{error ? "Unavailable" : counts.success}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
              <ShieldAlert className="h-3.5 w-3.5 text-amber-600" /> Denied
            </div>
            <div className="mt-1 text-2xl font-bold text-amber-700">{error ? "Unavailable" : counts.denied}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
              <XCircle className="h-3.5 w-3.5 text-rose-600" /> Failed
            </div>
            <div className="mt-1 text-2xl font-bold text-rose-700">{error ? "Unavailable" : counts.failed}</div>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-8">
            <div className="flex flex-wrap gap-2">
              <div className="relative flex-1 min-w-[180px]">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search by event, actor, workflow or business ID"
                  className="w-full rounded-lg border border-slate-200 py-1.5 pl-8 pr-3 text-xs text-slate-700 focus:border-emerald-600 focus:outline-none"
                />
              </div>
              <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700">
                <option value="ALL">All event types</option>
                {eventTypes.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
              <select value={outcomeFilter} onChange={(e) => setOutcomeFilter(e.target.value)} className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700">
                <option value="ALL">All outcomes</option>
                <option value="Success">Success</option>
                <option value="Denied">Denied</option>
                <option value="Failed">Failed</option>
              </select>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Time</th>
                    <th className="px-3 py-2">Event</th>
                    <th className="px-3 py-2">Actor</th>
                    <th className="px-3 py-2">Resource</th>
                    <th className="px-3 py-2">Outcome</th>
                    <th className="px-3 py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.length === 0 ? (
                    <tr><td colSpan={6} className="px-3 py-6 text-center text-slate-400">No audit events found.</td></tr>
                  ) : (
                    filtered.map((l, idx) => (
                      <tr key={l.key} className={selected?.key === l.key ? "bg-amber-50/70" : "hover:bg-slate-50"}>
                        <td className="px-3 py-2.5 text-slate-500">{l.created_at}</td>
                        <td className="px-3 py-2.5 font-medium text-slate-800">{l.event_type}</td>
                        <td className="px-3 py-2.5 text-slate-600">{l.actor}</td>
                        <td className="px-3 py-2.5 font-mono text-slate-600">{l.resource}</td>
                        <td className="px-3 py-2.5">
                          <span className={`rounded-full px-2 py-0.5 font-medium ${
                            l.outcome.toLowerCase() === "success"
                              ? "bg-emerald-50 text-emerald-700"
                              : l.outcome.toLowerCase() === "denied"
                              ? "bg-amber-100 text-amber-800"
                              : "bg-rose-50 text-rose-700"
                          }`}>
                            {l.outcome}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => setSelectedIdx(idx)}
                            className="rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                          >
                            Inspect
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Event details</h3>
            {selected ? (
              <div className="space-y-3 text-xs">
                <div className="grid grid-cols-2 gap-y-2 rounded-lg bg-slate-50 p-3">
                  <span className="text-slate-500">Event</span>
                  <span className="font-semibold text-slate-900">{selected.event_type}</span>
                  <span className="text-slate-500">Outcome</span>
                  <span className="font-medium text-slate-800">{selected.outcome}</span>
                  <span className="text-slate-500">Time</span>
                  <span className="text-slate-700">{selected.created_at}</span>
                  <span className="text-slate-500">Actor</span>
                  <span className="text-slate-800">{selected.actor}</span>
                  <span className="text-slate-500">Resource</span>
                  <span className="font-mono text-slate-800">{selected.resource}</span>
                  <span className="text-slate-500">Event ID</span>
                  <span className="font-mono text-slate-600">{selected.event_id}</span>
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  <div className="mb-1 font-semibold text-slate-700">Summary</div>
                  <p className="text-slate-600">{selected.summary}</p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-500">
                  Audit records are read-only.
                </div>
              </div>
            ) : (
              <div className="py-8 text-center text-xs text-slate-400">Select an event to inspect.</div>
            )}
          </div>
        </div>
      </div>
    </AdminShell>
  );
}
