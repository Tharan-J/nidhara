"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { fetchAdminApi } from "@/lib/apiClient";

export default function ModelsPromptsPage() {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedProvider, setSelectedProvider] = useState<"gemini" | "sarvam">("gemini");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const res = await fetchAdminApi<Record<string, unknown>>("/api/v1/admin/models");
    if (res.status === "ok" && res.data) {
      setData(res.data);
    } else {
      setData(null);
      setError(res.message || "Model configuration unavailable.");
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const geminiModel = String(data?.gemini_model ?? "gemini-2.5-flash");
  const sarvamModel = String(data?.sarvam_model ?? "saaras:v4 / bulbul:v3");
  const geminiStatus = data?.gemini_configured ? "Configured" : "Unconfigured";
  const sarvamStatus = data?.sarvam_configured ? "Configured" : "Unconfigured";

  const rows = [
    { id: "gemini" as const, provider: "Gemini", model: geminiModel, capability: "Language model", status: geminiStatus },
    { id: "sarvam" as const, provider: "Sarvam", model: sarvamModel, capability: "Speech-to-text / Text-to-speech", status: sarvamStatus },
  ];

  const active = rows.find((r) => r.id === selectedProvider) ?? rows[0];

  return (
    <AdminShell title="Models & Prompts">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-bold text-slate-900">Provider configuration</h2>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">Read-only</span>
          </div>
          <button
            type="button"
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </button>
        </div>

        {error && <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">{error}</div>}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {rows.map((r) => (
            <div key={r.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-sm font-bold text-slate-900">{r.provider}</div>
              <div className="mt-2 space-y-1 text-xs text-slate-600">
                <div>Model: <span className="font-mono text-slate-800">{r.model}</span></div>
                <div>Type: {r.capability}</div>
                <div>
                  Configuration:{" "}
                  <span className={`rounded-full px-2 py-0.5 font-medium ${
                    r.status === "Configured" ? "bg-emerald-50 text-emerald-700" : "bg-amber-100 text-amber-800"
                  }`}>
                    {r.status}
                  </span>
                </div>
                <div>Connectivity: Not checked</div>
              </div>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-8">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Provider & model registry</h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-3 py-2">Provider</th>
                  <th className="px-3 py-2">Model identifier</th>
                  <th className="px-3 py-2">Capability</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.id} className={selectedProvider === r.id ? "bg-emerald-50/60" : ""}>
                    <td className="px-3 py-2.5 font-semibold text-slate-800">{r.provider}</td>
                    <td className="px-3 py-2.5 font-mono text-slate-700">{r.model}</td>
                    <td className="px-3 py-2.5 text-slate-600">{r.capability}</td>
                    <td className="px-3 py-2.5">
                      <span className={`rounded-full px-2 py-0.5 font-medium ${
                        r.status === "Configured" ? "bg-emerald-50 text-emerald-700" : "bg-amber-100 text-amber-800"
                      }`}>
                        {r.status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedProvider(r.id)}
                        className="rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Model details</h3>
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-y-2 rounded-lg bg-slate-50 p-3">
                <span className="text-slate-500">Provider</span>
                <span className="font-semibold text-slate-800">{active.provider}</span>
                <span className="text-slate-500">Model ID</span>
                <span className="font-mono text-slate-800">{active.model}</span>
                <span className="text-slate-500">Configuration</span>
                <span>{active.status}</span>
                <span className="text-slate-500">Health</span>
                <span>Not checked</span>
                <span className="text-slate-500">API key</span>
                <span>Not exposed</span>
              </div>
              <div className="flex gap-4 font-semibold text-emerald-800">
                <Link href="/operations/llm-usage" className="hover:underline">View usage</Link>
                <Link href="/operations/health" className="hover:underline">Open System Health</Link>
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 text-center shadow-sm">
          <div className="text-sm font-semibold text-slate-800">Prompt metadata unavailable</div>
          <p className="mt-1 text-xs text-slate-500">No versioned prompt records returned by the backend.</p>
        </div>
      </div>
    </AdminShell>
  );
}
