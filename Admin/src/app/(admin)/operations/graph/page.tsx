"use client";

import { useSearchParams } from "next/navigation";
import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import ReactFlow, {
  Background,
  Controls,
  Edge,
  MarkerType,
  MiniMap,
  Node,
  useEdgesState,
  useNodesState,
} from "reactflow";
import "reactflow/dist/style.css";
import {
  AlertTriangle,
  Calculator,
  Database,
  Eye,
  EyeOff,
  Maximize2,
  Minimize2,
  RefreshCw,
  Search,
  ShieldCheck,
  Wallet,
} from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { EvidenceNodeCard } from "@/components/graph/EvidenceNodeCard";
import { EvidenceInspector } from "@/components/graph/EvidenceInspector";
import { BottomRecordsPanel } from "@/components/graph/BottomRecordsPanel";
import { fetchAdminApi } from "@/lib/apiClient";
import { DEMO_EVIDENCE_GRAPH } from "@/lib/demoEvidenceGraph";
import { getDemoMode } from "@/lib/demoMode";
import {
  EvidenceGraphEdgeData,
  EvidenceGraphNodeData,
  EvidenceGraphPayload,
  EvidenceTier,
  GraphNodeType,
} from "@/types/evidenceGraph";

type LoadState =
  | "idle"
  | "loading"
  | "loaded"
  | "partial"
  | "empty"
  | "unavailable"
  | "unauthorized";

const nodeTypes = { evidenceNode: EvidenceNodeCard };

function EvidenceGraphExplorerContent() {
  const searchParams = useSearchParams();
  const initialBiz = searchParams.get("business_id") ?? "";
  const initialVer = searchParams.get("graph_version") ?? "latest";
  const [businessInput, setBusinessInput] = useState(initialBiz);
  const [activeBusinessId, setActiveBusinessId] = useState<string>(initialBiz);
  const [graphVersion, setGraphVersion] = useState<string>(initialVer);
  const [dateRange, setDateRange] = useState<string>("30d");
  const [demoMode, setDemoMode] = useState<boolean>(false);

  const [loadState, setLoadState] = useState<LoadState>("idle");
  const [errorMessage, setErrorMessage] = useState<string>("");
  const [payload, setPayload] = useState<EvidenceGraphPayload | null>(null);

  // Filters & workspace controls
  const [nodeTypeFilter, setNodeTypeFilter] = useState<GraphNodeType | "ALL">("ALL");
  const [tierFilter, setTierFilter] = useState<EvidenceTier | "ALL">("ALL");
  const [relSearch, setRelSearch] = useState("");
  const [showDisputed, setShowDisputed] = useState(true);
  const [fullscreen, setFullscreen] = useState(false);

  // Inspector state
  const [selectedNode, setSelectedNode] = useState<EvidenceGraphNodeData | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<EvidenceGraphEdgeData | null>(null);
  const [actionToast, setActionToast] = useState<string | null>(null);

  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);

  const loadGraph = useCallback(
    async (bizId: string) => {
      if (!bizId.trim()) {
        setLoadState("idle");
        setPayload(null);
        return;
      }

      setLoadState("loading");
      setErrorMessage("");
      setSelectedNode(null);
      setSelectedEdge(null);

      const res = await fetchAdminApi<EvidenceGraphPayload>(
        `/api/admin/operations/graph/${encodeURIComponent(
          bizId.trim()
        )}?version=${graphVersion}&range=${dateRange}`
      );

      if (res.status === "unauthorized") {
        setLoadState("unauthorized");
        setPayload(null);
        setErrorMessage(res.message || "Admin authorization required.");
        return;
      }

      if (res.status === "unavailable" || res.status === "error" || !res.data) {
        setLoadState("unavailable");
        setPayload(null);
        setErrorMessage(
          res.message || "Unable to reach Evidence Graph endpoint."
        );
        return;
      }

      if (!res.data.nodes || res.data.nodes.length === 0) {
        setLoadState("empty");
        setPayload(res.data);
        return;
      }

      setPayload(res.data);
      setLoadState(res.data.partial ? "partial" : "loaded");
    },
    [graphVersion, dateRange]
  );

  // Handle Demo Mode toggle
  useEffect(() => {
    if (getDemoMode()) {
      setDemoMode(true);
    }
  }, []);

  useEffect(() => {
    if (demoMode) {
      setPayload(DEMO_EVIDENCE_GRAPH);
      setActiveBusinessId(DEMO_EVIDENCE_GRAPH.business_id);
      setLoadState("loaded");
      setErrorMessage("");
    } else if (!activeBusinessId) {
      setPayload(null);
      setLoadState("idle");
    }
  }, [demoMode, activeBusinessId]);

  // Build React Flow nodes & edges whenever payload or filters change
  useEffect(() => {
    if (getDemoMode()) {
      setDemoMode(true);
    }
  }, []);

  useEffect(() => {
    if (!payload) {
      setNodes([]);
      setEdges([]);
      return;
    }

    const filteredNodes = payload.nodes.filter((n) => {
      if (nodeTypeFilter !== "ALL" && n.nodeType !== nodeTypeFilter) return false;
      if (tierFilter !== "ALL" && n.evidenceTier !== tierFilter) return false;
      return true;
    });

    const visibleIds = new Set(filteredNodes.map((n) => n.id));

    const rfNodes: Node[] = filteredNodes.map((n, idx) => ({
      id: n.id,
      type: "evidenceNode",
      position: {
        x: (idx % 4) * 280 + 40,
        y: Math.floor(idx / 4) * 180 + 40,
      },
      data: n,
    }));

    const rfEdges: Edge[] = payload.edges
      .filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target))
      .filter((e) => (showDisputed ? true : !e.disputed))
      .filter((e) =>
        relSearch.trim()
          ? e.relationship.toLowerCase().includes(relSearch.toLowerCase())
          : true
      )
      .map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.relationship,
        animated: !e.established,
        style: {
          stroke: e.disputed
            ? "#DC2626"
            : e.established
              ? "#0F172A"
              : "#D97706",
          strokeWidth: 1.75,
          strokeDasharray: e.established ? undefined : "5,5",
        },
        labelStyle: { fontSize: 10, fill: "#0F172A", fontWeight: 500 },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: e.disputed ? "#DC2626" : "#0F172A",
        },
        data: e,
      }));

    setNodes(rfNodes);
    setEdges(rfEdges);
  }, [
    payload,
    nodeTypeFilter,
    tierFilter,
    showDisputed,
    relSearch,
    setNodes,
    setEdges,
  ]);

  const summary = payload?.summary;

  const summaryCards = useMemo(
    () => [
      {
        label: "Total Evidence Records",
        value: summary?.total_evidence_records ?? "—",
      },
      {
        label: "Supported Business Receipts",
        value:
          typeof summary?.supported_receipts === "number"
            ? `₹${summary.supported_receipts.toLocaleString("en-IN")}`
            : "—",
      },
      {
        label: "Matched Records",
        value: summary?.matched_records ?? "—",
      },
      {
        label: "Unresolved Relationships",
        value: summary?.unresolved_relationships ?? "—",
      },
      {
        label: "Potential Duplicates",
        value: summary?.potential_duplicates ?? "—",
      },
      {
        label: "Manual Review Required",
        value: summary?.manual_review_records ?? "—",
      },
    ],
    [summary]
  );

  const handleInspectorAction = (action: string, targetId: string) => {
    setActionToast(`Triggered "${action}" for record ${targetId}.`);
    setTimeout(() => setActionToast(null), 3500);
  };

  return (
    <AdminShell title="Evidence Graph Explorer">
      {/* Header & Business Selection */}
      <div className="rounded-lg border border-[#E2E8F0] bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-[11px] font-medium text-[#64748B]">
              Agent Operations / Evidence Graph Explorer
            </p>
            <h2 className="text-lg font-bold text-[#0F172A]">
              Financial Evidence Investigation Workspace
            </h2>
            <p className="text-xs text-[#64748B]">
              Inspect independent corroboration, challenged relationships, and
              replayable financial proofs.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                demoMode
                  ? "border-amber-300 bg-amber-50 text-amber-800"
                  : loadState === "loaded"
                    ? "border-emerald-200 bg-emerald-50 text-[#0B5D3B]"
                    : "border-slate-200 bg-slate-100 text-[#64748B]"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  demoMode
                    ? "bg-amber-500"
                    : loadState === "loaded"
                      ? "bg-[#10B981]"
                      : "bg-slate-400"
                }`}
              />
              {demoMode
                ? "Demo Mode (Synthetic)"
                : loadState === "loaded"
                  ? "Live Backend Connected"
                  : "Backend Unavailable"}
            </span>
            <button
              onClick={() => setDemoMode(!demoMode)}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                demoMode
                  ? "border-amber-300 bg-amber-50 text-amber-900"
                  : "border-[#E2E8F0] bg-white text-[#0F172A] hover:bg-slate-50"
              }`}
            >
              {demoMode ? "Exit Demo Mode" : "Load Demo Mode"}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setDemoMode(false);
              setActiveBusinessId(businessInput.trim());
              loadGraph(businessInput.trim());
            }}
            className="flex items-center gap-2"
          >
            <div className="relative">
              <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-[#64748B]" />
              <input
                type="text"
                value={businessInput}
                onChange={(e) => setBusinessInput(e.target.value)}
                placeholder="Search Business ID or Name..."
                className="w-64 rounded-md border border-[#E2E8F0] pl-8 pr-3 py-1.5 text-xs text-[#0F172A] focus:border-[#0F172A] focus:outline-none"
              />
            </div>
            <button
              type="submit"
              className="rounded-md bg-[#0F172A] px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              Load Graph
            </button>
          </form>

          <select
            value={graphVersion}
            onChange={(e) => setGraphVersion(e.target.value)}
            aria-label="Graph version"
            className="rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs text-[#0F172A]"
          >
            <option value="latest">Version: Latest</option>
            {(payload?.available_versions || []).map((v) => (
              <option key={v} value={v}>
                Version: {v}
              </option>
            ))}
          </select>

          <select
            value={dateRange}
            onChange={(e) => setDateRange(e.target.value)}
            aria-label="Date range"
            className="rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs text-[#0F172A]"
          >
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
            <option value="90d">Last 90 days</option>
            <option value="all">All time</option>
          </select>

          <button
            onClick={() => loadGraph(activeBusinessId)}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>

          {payload?.last_updated && (
            <span className="ml-auto text-[11px] text-[#64748B]">
              Last updated: {payload.last_updated}
            </span>
          )}
        </div>
      </div>

      {/* Evidence Summary Cards */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {summaryCards.map((card) => (
          <div
            key={card.label}
            className="rounded-lg border border-[#E2E8F0] bg-white p-3.5 shadow-sm"
          >
            <p className="text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
              {card.label}
            </p>
            <p className="mt-1.5 text-lg font-bold text-[#0F172A]">
              {loadState === "loading" ? "..." : card.value}
            </p>
          </div>
        ))}
      </div>

      {/* NIDHARA Core Innovations Strip */}
      {payload?.innovations && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="rounded-lg border border-[#E2E8F0] bg-white p-3.5 shadow-sm">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
              <ShieldCheck className="h-4 w-4 text-[#0B5D3B]" />
              Independence-Aware Corroboration
            </div>
            <p className="mt-1.5 text-xs text-[#64748B]">
              Independent sources:{" "}
              <span className="font-semibold text-[#0F172A]">
                {payload.innovations.independent_sources_count ?? "—"}
              </span>{" "}
              • Duplicate copies:{" "}
              <span className="font-semibold text-[#D97706]">
                {payload.innovations.duplicate_representations_count ?? "—"}
              </span>
            </p>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-white p-3.5 shadow-sm">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
              <Wallet className="h-4 w-4 text-[#0B5D3B]" />
              Cost-Side Cash Reconstruction
            </div>
            <p className="mt-1.5 text-xs text-[#64748B]">
              Documented:{" "}
              <span className="font-semibold text-[#0F172A]">
                ₹{(payload.innovations.documented_expenses ?? 0).toLocaleString("en-IN")}
              </span>{" "}
              • Est. Cash:{" "}
              <span className="font-semibold text-[#D97706]">
                ₹{(payload.innovations.estimated_cash_activity ?? 0).toLocaleString("en-IN")}
              </span>
            </p>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-white p-3.5 shadow-sm">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
              <Calculator className="h-4 w-4 text-[#0B5D3B]" />
              Replayable Financial Proof
            </div>
            <p className="mt-1.5 text-xs text-[#64748B]">
              {payload.innovations.calculation_proofs?.[0]
                ? `${payload.innovations.calculation_proofs[0].metric}: ${payload.innovations.calculation_proofs[0].result} (${payload.innovations.calculation_proofs[0].version})`
                : "No calculation proofs loaded."}
            </p>
          </div>
        </div>
      )}

      {actionToast && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-[#0B5D3B]">
          {actionToast}
        </div>
      )}

      {/* Main Graph + Inspector Workspace */}
      <div
        className={`flex flex-col gap-4 lg:flex-row ${
          fullscreen ? "fixed inset-0 z-50 bg-[#F5F7FA] p-4" : ""
        }`}
      >
        <div className="flex-1 flex flex-col rounded-lg border border-[#E2E8F0] bg-white shadow-sm overflow-hidden">
          {/* Canvas Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] px-3 py-2 bg-slate-50/60">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={nodeTypeFilter}
                onChange={(e) =>
                  setNodeTypeFilter(e.target.value as GraphNodeType | "ALL")
                }
                className="rounded border border-[#E2E8F0] bg-white px-2 py-1 text-xs text-[#0F172A]"
              >
                <option value="ALL">All Node Types</option>
                <option value="Business">Business</option>
                <option value="Customer">Customer</option>
                <option value="Order">Order</option>
                <option value="Invoice">Invoice</option>
                <option value="BankTransaction">Bank Transaction</option>
                <option value="UPITransaction">UPI Transaction</option>
                <option value="Receipt">Receipt</option>
                <option value="FinancialClaim">Financial Claim</option>
              </select>

              <select
                value={tierFilter}
                onChange={(e) =>
                  setTierFilter(e.target.value as EvidenceTier | "ALL")
                }
                className="rounded border border-[#E2E8F0] bg-white px-2 py-1 text-xs text-[#0F172A]"
              >
                <option value="ALL">All Tiers (T1–T3)</option>
                <option value="T1">T1 — Source-attested</option>
                <option value="T2">T2 — Third-party confirmed</option>
                <option value="T2">T2 — Internally corroborated</option>
                <option value="T3">T3 — Self-declared</option>
              </select>

              <input
                type="text"
                value={relSearch}
                onChange={(e) => setRelSearch(e.target.value)}
                placeholder="Filter relationships..."
                className="w-40 rounded border border-[#E2E8F0] bg-white px-2 py-1 text-xs text-[#0F172A]"
              />
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => setShowDisputed(!showDisputed)}
                className="inline-flex items-center gap-1 rounded border border-[#E2E8F0] bg-white px-2 py-1 text-xs font-medium text-[#0F172A] hover:bg-slate-50"
              >
                {showDisputed ? (
                  <Eye className="h-3.5 w-3.5 text-[#DC2626]" />
                ) : (
                  <EyeOff className="h-3.5 w-3.5 text-[#64748B]" />
                )}
                {showDisputed ? "Hide Disputed" : "Show Disputed"}
              </button>
              <button
                onClick={() => setFullscreen(!fullscreen)}
                aria-label="Toggle fullscreen"
                className="rounded border border-[#E2E8F0] bg-white p-1 text-[#0F172A] hover:bg-slate-50"
              >
                {fullscreen ? (
                  <Minimize2 className="h-3.5 w-3.5" />
                ) : (
                  <Maximize2 className="h-3.5 w-3.5" />
                )}
              </button>
            </div>
          </div>

          {/* Graph Canvas or State */}
          <div className="relative h-[540px] w-full">
            {loadState === "idle" && (
              <div className="flex h-full flex-col items-center justify-center p-6 text-center">
                <Database className="h-8 w-8 text-[#64748B]" />
                <p className="mt-2 text-sm font-semibold text-[#0F172A]">
                  No Business Selected
                </p>
                <p className="mt-1 max-w-md text-xs text-[#64748B]">
                  Enter a Business ID above to load its live Evidence Graph, or
                  click <span className="font-semibold">Load Demo Mode</span> to
                  explore the interactive workspace.
                </p>
              </div>
            )}

            {(loadState === "unavailable" || loadState === "unauthorized") && (
              <div className="flex h-full flex-col items-center justify-center p-6 text-center">
                <AlertTriangle className="h-8 w-8 text-[#D97706]" />
                <p className="mt-2 text-sm font-semibold text-[#0F172A]">
                  {loadState === "unauthorized"
                    ? "Unauthorized Access"
                    : "Backend Endpoint Unavailable"}
                </p>
                <p className="mt-1 max-w-md text-xs text-[#64748B]">
                  {errorMessage}
                </p>
                <div className="mt-4 flex items-center gap-2">
                  <button
                    onClick={() => loadGraph(activeBusinessId)}
                    className="rounded-md bg-[#0F172A] px-3 py-1.5 text-xs font-medium text-white"
                  >
                    Retry
                  </button>
                  <button
                    onClick={() => setDemoMode(true)}
                    className="rounded-md border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#0F172A]"
                  >
                    Open Demo Mode
                  </button>
                </div>
              </div>
            )}

            {(loadState === "loaded" || loadState === "partial") && (
              <ReactFlow
                nodes={nodes}
                edges={edges}
                nodeTypes={nodeTypes}
                onNodesChange={onNodesChange}
                onEdgesChange={onEdgesChange}
                onNodeClick={(_, node) => {
                  setSelectedNode(node.data as EvidenceGraphNodeData);
                  setSelectedEdge(null);
                }}
                onEdgeClick={(_, edge) => {
                  setSelectedEdge(edge.data as EvidenceGraphEdgeData);
                  setSelectedNode(null);
                }}
                fitView
              >
                <Background color="#E2E8F0" gap={16} />
                <Controls />
                <MiniMap
                  nodeColor="#0F172A"
                  maskColor="rgba(245, 247, 250, 0.7)"
                />
              </ReactFlow>
            )}
          </div>
        </div>

        <EvidenceInspector
          selectedNode={selectedNode}
          selectedEdge={selectedEdge}
          onClose={() => {
            setSelectedNode(null);
            setSelectedEdge(null);
          }}
          onAction={handleInspectorAction}
        />
      </div>

      {/* Bottom Tabbed Information Panel */}
      <BottomRecordsPanel records={payload?.records} />
    </AdminShell>
  );
}

export default function EvidenceGraphExplorerPage() {
  return (
    <Suspense fallback={null}>
      <EvidenceGraphExplorerContent />
    </Suspense>
  );
}
