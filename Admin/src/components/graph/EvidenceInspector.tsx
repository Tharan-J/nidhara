"use client";

import React from "react";
import {
  AlertTriangle,
  Calculator,
  ChevronRight,
  ExternalLink,
  FileText,
  GitCompare,
  MessageSquarePlus,
  X,
} from "lucide-react";
import {
  EvidenceGraphEdgeData,
  EvidenceGraphNodeData,
} from "@/types/evidenceGraph";

export function EvidenceInspector({
  selectedNode,
  selectedEdge,
  onClose,
  onAction,
}: {
  selectedNode: EvidenceGraphNodeData | null;
  selectedEdge: EvidenceGraphEdgeData | null;
  onClose: () => void;
  onAction: (action: string, targetId: string) => void;
}) {
  if (!selectedNode && !selectedEdge) {
    return (
      <aside className="w-80 shrink-0 rounded-lg border border-[#E2E8F0] bg-white p-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#0F172A]">
            Evidence Inspector
          </h3>
        </div>
        <p className="mt-6 text-center text-xs text-[#64748B]">
          Select any node or relationship edge in the Evidence Graph to inspect
          its source documents, tier, verification outcome, and calculation
          proof.
        </p>
      </aside>
    );
  }

  return (
    <aside className="w-80 shrink-0 rounded-lg border border-[#E2E8F0] bg-white p-4 shadow-sm space-y-4 overflow-y-auto max-h-[620px]">
      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[#0F172A]">
          Evidence Inspector
        </h3>
        <button
          onClick={onClose}
          aria-label="Close inspector"
          className="rounded p-1 text-[#64748B] hover:bg-slate-100 hover:text-[#0F172A]"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {selectedNode && (
        <div className="space-y-3 text-xs">
          <div>
            <span className="text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
              {selectedNode.nodeType} • {selectedNode.id}
            </span>
            <p className="mt-0.5 text-sm font-bold text-[#0F172A]">
              {selectedNode.label}
            </p>
          </div>

          {selectedNode.duplicateWarning && (
            <div className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 p-2.5 text-[11px] text-[#DC2626]">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{selectedNode.duplicateWarning}</span>
            </div>
          )}

          <div className="grid grid-cols-2 gap-2 rounded-md bg-[#F5F7FA] p-2.5">
            <div>
              <p className="text-[10px] text-[#64748B]">Amount</p>
              <p className="font-semibold text-[#0F172A]">
                {typeof selectedNode.amount === "number"
                  ? `₹${selectedNode.amount.toLocaleString("en-IN")}`
                  : "—"}
              </p>
            </div>
            <div>
              <p className="text-[10px] text-[#64748B]">Date</p>
              <p className="font-semibold text-[#0F172A]">
                {selectedNode.date || "—"}
              </p>
            </div>
            <div>
              <p className="text-[10px] text-[#64748B]">Evidence Tier</p>
              <p className="font-semibold text-[#0B5D3B]">
                {selectedNode.evidenceTier}
              </p>
            </div>
            <div>
              <p className="text-[10px] text-[#64748B]">Verification</p>
              <p className="font-semibold text-[#0F172A]">
                {selectedNode.verificationOutcome}
              </p>
            </div>
            <div>
              <p className="text-[10px] text-[#64748B]">Source Independence</p>
              <p className="font-semibold text-[#0F172A]">
                {selectedNode.sourceIndependence}
              </p>
            </div>
            <div>
              <p className="text-[10px] text-[#64748B]">Extraction Conf.</p>
              <p className="font-semibold text-[#0F172A]">
                {typeof selectedNode.extractionConfidence === "number"
                  ? `${Math.round(selectedNode.extractionConfidence * 100)}%`
                  : "—"}
              </p>
            </div>
          </div>

          {selectedNode.documentRef && (
            <div className="rounded-md border border-[#E2E8F0] p-2.5">
              <p className="text-[10px] font-medium text-[#64748B]">
                Original Document Reference
              </p>
              <p className="mt-0.5 flex items-center gap-1.5 font-mono text-[11px] text-[#0F172A]">
                <FileText className="h-3.5 w-3.5 text-[#0B5D3B]" />
                {selectedNode.documentRef}
              </p>
            </div>
          )}

          {selectedNode.calculationRef && (
            <div className="rounded-md border border-[#E2E8F0] p-2.5">
              <p className="text-[10px] font-medium text-[#64748B]">
                Calculation Reference
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-[#0F172A]">
                {selectedNode.calculationRef}
              </p>
            </div>
          )}

          <div className="space-y-1.5 pt-2 border-t border-slate-100">
            <button
              onClick={() => onAction("inspect_doc", selectedNode.id)}
              className="flex w-full items-center justify-between rounded-md border border-[#E2E8F0] px-2.5 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-slate-50"
            >
              <span className="flex items-center gap-1.5">
                <ExternalLink className="h-3.5 w-3.5 text-[#64748B]" />
                Inspect original document
              </span>
              <ChevronRight className="h-3.5 w-3.5 text-[#64748B]" />
            </button>
            <button
              onClick={() => onAction("view_related", selectedNode.id)}
              className="flex w-full items-center justify-between rounded-md border border-[#E2E8F0] px-2.5 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-slate-50"
            >
              <span className="flex items-center gap-1.5">
                <GitCompare className="h-3.5 w-3.5 text-[#64748B]" />
                View related evidence
              </span>
              <ChevronRight className="h-3.5 w-3.5 text-[#64748B]" />
            </button>
            <button
              onClick={() => onAction("replay_calc", selectedNode.id)}
              className="flex w-full items-center justify-between rounded-md border border-[#E2E8F0] px-2.5 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-slate-50"
            >
              <span className="flex items-center gap-1.5">
                <Calculator className="h-3.5 w-3.5 text-[#0B5D3B]" />
                Replay financial calculation
              </span>
              <ChevronRight className="h-3.5 w-3.5 text-[#64748B]" />
            </button>
            <button
              onClick={() => onAction("request_clarification", selectedNode.id)}
              className="flex w-full items-center justify-between rounded-md bg-[#0F172A] px-2.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              <span className="flex items-center gap-1.5">
                <MessageSquarePlus className="h-3.5 w-3.5" />
                Request clarification
              </span>
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      {selectedEdge && !selectedNode && (
        <div className="space-y-3 text-xs">
          <div>
            <span className="text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
              Relationship • {selectedEdge.id}
            </span>
            <p className="mt-0.5 text-sm font-bold text-[#0F172A]">
              {selectedEdge.relationship}
            </p>
          </div>
          <div className="rounded-md bg-[#F5F7FA] p-2.5 space-y-1.5">
            <p className="text-[11px] text-[#64748B]">
              Status:{" "}
              <span className="font-semibold text-[#0F172A]">
                {selectedEdge.established ? "Established (Solid)" : "Unresolved / Disputed (Dashed)"}
              </span>
            </p>
            <p className="text-[11px] text-[#0F172A]">
              {selectedEdge.reason || "No additional reason recorded."}
            </p>
          </div>
        </div>
      )}
    </aside>
  );
}
