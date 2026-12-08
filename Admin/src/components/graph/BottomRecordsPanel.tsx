"use client";

import React, { useState } from "react";
import { Search } from "lucide-react";
import { EvidenceGraphPayload } from "@/types/evidenceGraph";

const TABS = [
  { key: "transactions", label: "Transactions" },
  { key: "source_documents", label: "Source Documents" },
  { key: "verification_history", label: "Verification History" },
  { key: "flagged_inconsistencies", label: "Flagged Inconsistencies" },
  { key: "calculation_history", label: "Calculation History" },
  { key: "version_comparison", label: "Version Comparison" },
] as const;

type TabKey = (typeof TABS)[number]["key"];

export function BottomRecordsPanel({
  records,
}: {
  records?: EvidenceGraphPayload["records"];
}) {
  const [activeTab, setActiveTab] = useState<TabKey>("transactions");
  const [query, setQuery] = useState("");

  const rows = (records?.[activeTab] || []).filter((row) =>
    JSON.stringify(row).toLowerCase().includes(query.toLowerCase())
  );

  const columns = rows.length > 0 ? Object.keys(rows[0]) : [];

  return (
    <section className="rounded-lg border border-[#E2E8F0] bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] px-4 pt-3">
        <div className="flex flex-wrap gap-1">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`border-b-2 px-3 pb-2.5 text-xs font-medium transition-colors ${
                activeTab === tab.key
                  ? "border-[#0F172A] text-[#0F172A]"
                  : "border-transparent text-[#64748B] hover:text-[#0F172A]"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <div className="relative mb-2">
          <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-[#64748B]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter records..."
            className="rounded-md border border-[#E2E8F0] pl-8 pr-3 py-1 text-xs text-[#0F172A] focus:border-[#0F172A] focus:outline-none"
          />
        </div>
      </div>

      <div className="overflow-x-auto p-4">
        {rows.length === 0 ? (
          <p className="py-6 text-center text-xs text-[#64748B]">
            No records available for this tab.
          </p>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-100 text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                {columns.map((col) => (
                  <th key={col} className="pb-2 pr-4">
                    {col.replace(/_/g, " ")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((row, idx) => (
                <tr key={idx} className="hover:bg-slate-50">
                  {columns.map((col) => (
                    <td key={col} className="py-2 pr-4 text-[#0F172A]">
                      {String(row[col] ?? "—")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
