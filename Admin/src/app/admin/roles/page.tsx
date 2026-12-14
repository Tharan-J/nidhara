"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, Lock, RefreshCw } from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { fetchAdminApi } from "@/lib/apiClient";

const ROLES = [
  { id: "SUPER_ADMIN", name: "Super Admin", holder: "Aarav Mehta", description: "Full administrative access" },
  { id: "SCHEME_REVIEWER", name: "Scheme Reviewer", holder: "Priya Nair", description: "Scheme review access" },
  { id: "EVALUATOR", name: "Evaluator", holder: "Rohit Desai", description: "Read-only evaluation access" },
] as const;

const MATRIX = [
  { capability: "List scheme reviews", SUPER_ADMIN: "Allowed", SCHEME_REVIEWER: "Allowed", EVALUATOR: "Not granted" },
  { capability: "Inspect scheme reviews", SUPER_ADMIN: "Allowed", SCHEME_REVIEWER: "Allowed", EVALUATOR: "Not granted" },
  { capability: "Submit review decision", SUPER_ADMIN: "Allowed", SCHEME_REVIEWER: "Allowed", EVALUATOR: "Not granted" },
  { capability: "Manage role assignments", SUPER_ADMIN: "Not exposed", SCHEME_REVIEWER: "Not exposed", EVALUATOR: "Not exposed" },
  { capability: "Edit model configuration", SUPER_ADMIN: "Not reported", SCHEME_REVIEWER: "Not reported", EVALUATOR: "Not reported" },
  { capability: "Edit budgets", SUPER_ADMIN: "Not reported", SCHEME_REVIEWER: "Not reported", EVALUATOR: "Not reported" },
];

export default function RolesPage() {
  const [selectedRole, setSelectedRole] = useState<(typeof ROLES)[number]["id"]>("SCHEME_REVIEWER");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const res = await fetchAdminApi<Record<string, unknown>>("/api/v1/admin/roles");
    if (res.status !== "ok") {
      setError(res.message || "Roles endpoint unavailable.");
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const activeRole = ROLES.find((r) => r.id === selectedRole) ?? ROLES[1];

  return (
    <AdminShell title="Roles & Permissions">
      <div className="space-y-5">
        <div className="flex items-center gap-2 text-xs text-slate-600">
          <Lock className="h-3.5 w-3.5 text-slate-500" />
          Permissions reflect server policy, not frontend visibility.
        </div>

        {error && <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">{error}</div>}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-bold text-slate-900">Configured roles</h2>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
              Read-only policy
            </span>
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

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {ROLES.map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => setSelectedRole(r.id)}
              className={`rounded-xl border bg-white p-4 text-left shadow-sm transition ${
                selectedRole === r.id ? "border-emerald-600 ring-1 ring-emerald-600" : "border-slate-200 hover:border-slate-300"
              }`}
            >
              <div className="font-semibold text-slate-900">{r.holder}</div>
              <span className="mt-1 inline-block rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-700">
                {r.id}
              </span>
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-8">
            <h3 className="text-sm font-semibold text-slate-800">Permission matrix</h3>
            <p className="mb-3 text-xs text-slate-500">Based on backend authorization policy.</p>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Capability</th>
                    <th className="px-3 py-2">SUPER_ADMIN</th>
                    <th className="px-3 py-2">SCHEME_REVIEWER</th>
                    <th className="px-3 py-2">EVALUATOR</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {MATRIX.map((row) => (
                    <tr key={row.capability}>
                      <td className="px-3 py-2.5 font-medium text-slate-800">{row.capability}</td>
                      {(["SUPER_ADMIN", "SCHEME_REVIEWER", "EVALUATOR"] as const).map((col) => {
                        const val = row[col];
                        return (
                          <td key={col} className="px-3 py-2.5">
                            <span className={`rounded-full px-2 py-0.5 font-medium ${
                              val === "Allowed"
                                ? "bg-emerald-50 text-emerald-700"
                                : val === "Not granted"
                                ? "bg-rose-50 text-rose-700"
                                : "bg-slate-100 text-slate-600"
                            }`}>
                              {val}
                            </span>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">Role details</h3>
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-y-2 rounded-lg bg-slate-50 p-3">
                <span className="text-slate-500">Role ID</span>
                <span className="font-mono font-semibold text-slate-800">{activeRole.id}</span>
                <span className="text-slate-500">Role label</span>
                <span className="font-medium text-slate-800">{activeRole.name}</span>
                <span className="text-slate-500">Description</span>
                <span className="text-slate-700">{activeRole.description}</span>
              </div>
              {activeRole.id !== "EVALUATOR" && (
                <div className="space-y-1.5">
                  <div className="font-semibold text-slate-700">Allowed (scheme review access)</div>
                  {["View review queue", "Inspect review evidence", "Submit review decision"].map((item) => (
                    <div key={item} className="flex items-center gap-1.5 rounded-md bg-emerald-50 px-2.5 py-1 text-emerald-800">
                      <CheckCircle2 className="h-3.5 w-3.5" /> {item}
                    </div>
                  ))}
                </div>
              )}
              <Link href="/admin/approvals" className="inline-flex items-center gap-1 font-semibold text-emerald-800 hover:underline">
                Open Review & Approval <ExternalLink className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>
        </div>
      </div>
    </AdminShell>
  );
}
