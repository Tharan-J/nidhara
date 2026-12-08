"use client";

import React from "react";
import { Handle, Position } from "reactflow";
import {
  Building2,
  CreditCard,
  FileText,
  Landmark,
  Receipt,
  ShoppingCart,
  Smartphone,
  Truck,
  User,
  Wallet,
} from "lucide-react";
import { EvidenceGraphNodeData, GraphNodeType } from "@/types/evidenceGraph";

const NODE_ICONS: Record<GraphNodeType, React.ComponentType<{ className?: string }>> = {
  Business: Building2,
  Customer: User,
  Supplier: Truck,
  Order: ShoppingCart,
  Invoice: FileText,
  Payment: CreditCard,
  BankTransaction: Landmark,
  UPITransaction: Smartphone,
  Receipt: Receipt,
  FinancialClaim: Wallet,
};

const TIER_STYLES: Record<string, string> = {
  T1: "bg-[#0B5D3B] text-white",
  T2: "bg-[#10B981]/15 text-[#0B5D3B] border border-[#10B981]/40",
  T3: "bg-slate-100 text-slate-700 border border-slate-300",
  T4: "bg-amber-50 text-amber-800 border border-amber-300",
};

const OUTCOME_STYLES: Record<string, string> = {
  Supported: "text-[#0B5D3B] bg-emerald-50 border-emerald-200",
  Challenged: "text-[#DC2626] bg-red-50 border-red-200",
  "Manual Review": "text-[#D97706] bg-amber-50 border-amber-200",
  Pending: "text-slate-600 bg-slate-100 border-slate-200",
  Unresolved: "text-[#D97706] bg-amber-50 border-amber-200",
};

export function EvidenceNodeCard({
  data,
  selected,
}: {
  data: EvidenceGraphNodeData;
  selected?: boolean;
}) {
  const Icon = NODE_ICONS[data.nodeType] || FileText;

  return (
    <div
      className={`w-56 rounded-lg border bg-white p-3 shadow-sm transition-all ${
        selected
          ? "border-[#0F172A] ring-2 ring-[#0F172A]/20"
          : "border-[#E2E8F0] hover:border-slate-400"
      }`}
    >
      <Handle type="target" position={Position.Left} className="!bg-slate-400 !w-2 !h-2" />

      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
          <Icon className="h-3 w-3 text-[#0F172A]" />
          {data.nodeType}
        </span>
        <span
          className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
            TIER_STYLES[data.evidenceTier] || TIER_STYLES.T4
          }`}
          title="Nidhara Evidence Tier (not a credit score)"
        >
          {data.evidenceTier}
        </span>
      </div>

      <p className="mt-1.5 truncate text-xs font-semibold text-[#0F172A]">
        {data.label}
      </p>

      {typeof data.amount === "number" && (
        <p className="mt-0.5 text-sm font-bold text-[#0F172A]">
          ₹{data.amount.toLocaleString("en-IN")}
        </p>
      )}

      <div className="mt-2 flex items-center justify-between gap-1 border-t border-slate-100 pt-1.5">
        <span
          className={`rounded-full border px-1.5 py-0.5 text-[10px] font-medium ${
            OUTCOME_STYLES[data.verificationOutcome] || OUTCOME_STYLES.Pending
          }`}
        >
          {data.verificationOutcome}
        </span>
        <span className="truncate text-[10px] text-[#64748B]">
          {data.sourceIndependence}
        </span>
      </div>

      <Handle type="source" position={Position.Right} className="!bg-slate-400 !w-2 !h-2" />
    </div>
  );
}
