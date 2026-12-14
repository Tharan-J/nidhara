"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  ClipboardCheck,
  ExternalLink,
  FileSearch,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  X,
  XCircle,
} from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { fetchAdminApi } from "@/lib/apiClient";
import { getDemoMode } from "@/lib/demoMode";

interface SchemeEntry {
  scheme_id: string;
  name: string;
  category?: string;
  version?: string;
  status?: string;
  last_updated?: string;
  description?: string;
  financial_limits?: string;
  eligibility_conditions?: string[];
  required_documents?: string[];
  exclusions?: string[];
  source_reference?: string;
}

interface RuleEvaluation {
  check: string;
  expected: string;
  observed: string;
  status: "Passed" | "Failed" | "Missing";
}

interface AssessmentEntry {
  assessment_id: string;
  business_id: string;
  business_name: string;
  scheme_id: string;
  scheme_name: string;
  scheme_version: string;
  outcome: "Match" | "No match" | "Insufficient information";
  passed_count: number;
  failed_count: number;
  missing_count: number;
  assessed_at: string;
  explanation: string;
  verification_case_id?: string;
  rule_evaluations: RuleEvaluation[];
  supporting_evidence: { id: string; label: string; status: string }[];
  history?: { timestamp: string; event: string }[];
}

function SchemesEligibilityContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [loading, setLoading] = useState(true);

  const [schemeSearch, setSchemeSearch] = useState("");
  const [schemeCategory, setSchemeCategory] = useState("ALL");
  const [schemeStatus, setSchemeStatus] = useState("ALL");
  const [selectedRuleScheme, setSelectedRuleScheme] = useState<SchemeEntry | null>(null);

  const [asmtSearch, setAsmtSearch] = useState(() => searchParams.get("q") ?? "");
  const [asmtSchemeFilter, setAsmtSchemeFilter] = useState(() => searchParams.get("scheme") ?? "ALL");
  const [asmtOutcomeFilter, setAsmtOutcomeFilter] = useState(() => searchParams.get("outcome") ?? "ALL");
  const [selectedAsmtId, setSelectedAsmtId] = useState<string>(() => searchParams.get("selected") ?? "asmt_demo_003");
  const [reassessing, setReassessing] = useState(false);
  const [reassessMsg, setReassessMsg] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams();
    if (asmtSearch) params.set("q", asmtSearch);
    if (asmtSchemeFilter !== "ALL") params.set("scheme", asmtSchemeFilter);
    if (asmtOutcomeFilter !== "ALL") params.set("outcome", asmtOutcomeFilter);
    if (selectedAsmtId) params.set("selected", selectedAsmtId);
    const qs = params.toString();
    router.replace(qs ? `/business/schemes?${qs}` : "/business/schemes", { scroll: false });
  }, [asmtSearch, asmtSchemeFilter, asmtOutcomeFilter, selectedAsmtId, router]);

  const currentReturnTo = useMemo(() => {
    const params = new URLSearchParams();
    if (asmtSearch) params.set("q", asmtSearch);
    if (asmtSchemeFilter !== "ALL") params.set("scheme", asmtSchemeFilter);
    if (asmtOutcomeFilter !== "ALL") params.set("outcome", asmtOutcomeFilter);
    if (selectedAsmtId) params.set("selected", selectedAsmtId);
    const qs = params.toString();
    return qs ? `/business/schemes?${qs}` : "/business/schemes";
  }, [asmtSearch, asmtSchemeFilter, asmtOutcomeFilter, selectedAsmtId]);

  const loadData = useCallback(() => {
    setLoading(true);
    setIsDemo(getDemoMode());
    fetchAdminApi<Record<string, unknown>>("/api/v1/case/schemes")
      .then((res) => {
        setData(res.data ?? null);
        setError(res.status === "ok" ? null : res.message ?? "Failed to load");
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const schemes = useMemo(() => {
    const raw = (data?.schemes as SchemeEntry[] | undefined) ?? [];
    return raw.filter((s) => {
      if (schemeCategory !== "ALL" && (s.category ?? "") !== schemeCategory) return false;
      if (schemeStatus !== "ALL" && (s.status ?? "Published") !== schemeStatus) return false;
      if (schemeSearch.trim()) {
        const q = schemeSearch.toLowerCase();
        return (
          s.name.toLowerCase().includes(q) ||
          s.scheme_id.toLowerCase().includes(q) ||
          (s.category ?? "").toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [data, schemeSearch, schemeCategory, schemeStatus]);

  const assessments = useMemo(() => {
    return (data?.assessments as AssessmentEntry[] | undefined) ?? [];
  }, [data]);

  const filteredAssessments = useMemo(() => {
    return assessments.filter((a) => {
      if (asmtSchemeFilter !== "ALL" && a.scheme_id !== asmtSchemeFilter) return false;
      if (asmtOutcomeFilter !== "ALL" && a.outcome !== asmtOutcomeFilter) return false;
      if (asmtSearch.trim()) {
        const q = asmtSearch.toLowerCase();
        return (
          a.business_name.toLowerCase().includes(q) ||
          a.business_id.toLowerCase().includes(q) ||
          a.assessment_id.toLowerCase().includes(q) ||
          a.scheme_name.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [assessments, asmtSearch, asmtSchemeFilter, asmtOutcomeFilter]);

  const selectedAsmt = useMemo(() => {
    return (
      assessments.find((a) => a.assessment_id === selectedAsmtId) ??
      filteredAssessments[0] ??
      assessments[0] ??
      null
    );
  }, [assessments, filteredAssessments, selectedAsmtId]);

  const totalAssessments = data?.total_assessments as number | undefined;
  const businessesAssessed = data?.businesses_assessed as number | undefined;
  const matchingBusinesses = data?.matching_businesses as number | undefined;
  const insufficientInfo = data?.insufficient_info as number | undefined;

  const matchPct =
    typeof businessesAssessed === "number" &&
    businessesAssessed > 0 &&
    typeof matchingBusinesses === "number"
      ? Math.round((matchingBusinesses / businessesAssessed) * 100)
      : null;

  const insuffPct =
    typeof businessesAssessed === "number" &&
    businessesAssessed > 0 &&
    typeof insufficientInfo === "number"
      ? Math.round((insufficientInfo / businessesAssessed) * 100)
      : null;

  const handleReassess = () => {
    if (!isDemo || !selectedAsmt) return;
    setReassessing(true);
    setReassessMsg(null);
    setTimeout(() => {
      setReassessing(false);
      setReassessMsg(
        `Demo reassessment completed for ${selectedAsmt.business_name} (${selectedAsmt.scheme_name} ${selectedAsmt.scheme_version}).`
      );
    }, 400);
  };

  return (
    <AdminShell title="Scheme Assessment and Eligibility">
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Scheme Assessment and Eligibility</h2>
        <p className="text-xs text-slate-500">
          Explainable rule-based scheme directory and MSME eligibility assessments.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">{error}</div>
      )}

      {/* 1. Summary Analytics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <button
          type="button"
          onClick={() => setAsmtOutcomeFilter("ALL")}
          className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-emerald-300"
        >
          <div className="rounded-lg bg-slate-100 p-2.5 text-slate-700">
            <ClipboardCheck className="h-5 w-5" />
          </div>
          <div>
            <div className="text-xs font-medium text-slate-500">Total assessments</div>
            <div className="text-2xl font-bold text-slate-900">{totalAssessments ?? "Unavailable"}</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setAsmtOutcomeFilter("ALL")}
          className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-emerald-300"
        >
          <div className="rounded-lg bg-slate-100 p-2.5 text-slate-700">
            <Building2 className="h-5 w-5" />
          </div>
          <div>
            <div className="text-xs font-medium text-slate-500">Businesses assessed</div>
            <div className="text-2xl font-bold text-slate-900">{businessesAssessed ?? "Unavailable"}</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setAsmtOutcomeFilter("Match")}
          className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-emerald-300"
        >
          <div className="rounded-lg bg-emerald-50 p-2.5 text-emerald-700">
            <CheckCircle2 className="h-5 w-5" />
          </div>
          <div>
            <div className="text-xs font-medium text-slate-500">Matching at least one scheme</div>
            <div className="text-2xl font-bold text-emerald-700">{matchingBusinesses ?? "Unavailable"}</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setAsmtOutcomeFilter("Insufficient information")}
          className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-emerald-300"
        >
          <div className="rounded-lg bg-amber-50 p-2.5 text-amber-700">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div>
            <div className="text-xs font-medium text-slate-500">Insufficient information</div>
            <div className="text-2xl font-bold text-amber-700">{insufficientInfo ?? "Unavailable"}</div>
          </div>
        </button>
      </div>

      {/* Assessment Outcomes + Scheme Directory */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
          <h3 className="mb-4 text-sm font-semibold text-slate-800">Assessment outcomes</h3>
          {matchPct !== null && insuffPct !== null ? (
            <div className="space-y-4">
              <div className="flex h-8 w-full overflow-hidden rounded-lg bg-slate-100 text-xs font-semibold text-white">
                <div
                  className="flex items-center justify-center bg-[#16a34a]"
                  style={{ width: `${matchPct}%` }}
                >
                  {matchingBusinesses}
                </div>
                <div
                  className="flex items-center justify-center bg-[#f59e0b] text-slate-900"
                  style={{ width: `${insuffPct}%` }}
                >
                  {insufficientInfo}
                </div>
              </div>
              <div className="flex flex-wrap gap-4 text-xs text-slate-700">
                <div className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-[#16a34a]" />
                  Matching at least one scheme: <span className="font-semibold">{matchingBusinesses} ({matchPct}%)</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-[#f59e0b]" />
                  Insufficient information: <span className="font-semibold">{insufficientInfo} ({insuffPct}%)</span>
                </div>
              </div>
            </div>
          ) : (
            <div className="rounded-lg bg-slate-50 p-4 text-xs text-slate-500">
              Aggregate assessment outcome metrics are unavailable in Live Mode while CaseAgentRuntime is disconnected.
            </div>
          )}
        </div>

        {/* 2. Scheme Directory */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-800">Scheme Directory</h3>
            <div className="flex flex-wrap gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  value={schemeSearch}
                  onChange={(e) => setSchemeSearch(e.target.value)}
                  placeholder="Search schemes..."
                  className="rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-700 focus:border-emerald-500 focus:outline-none"
                />
              </div>
              <select
                value={schemeCategory}
                onChange={(e) => setSchemeCategory(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
              >
                <option value="ALL">All categories</option>
                <option value="Credit Guarantee">Credit Guarantee</option>
                <option value="Enterprise Support">Enterprise Support</option>
              </select>
              <select
                value={schemeStatus}
                onChange={(e) => setSchemeStatus(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
              >
                <option value="ALL">All statuses</option>
                <option value="Published">Published</option>
              </select>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-3 py-2">Scheme name</th>
                  <th className="px-3 py-2">Version</th>
                  <th className="px-3 py-2">Category</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Updated</th>
                  <th className="px-3 py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={6} className="px-3 py-6 text-center text-slate-400">
                      Loading schemes...
                    </td>
                  </tr>
                ) : schemes.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-3 py-6 text-center text-slate-400">
                      No schemes found.
                    </td>
                  </tr>
                ) : (
                  schemes.map((s) => (
                    <tr key={s.scheme_id} className="hover:bg-slate-50/70">
                      <td className="px-3 py-2.5">
                        <div className="font-semibold text-slate-800">{s.name}</div>
                        <div className="text-[11px] text-slate-400">{s.scheme_id}</div>
                      </td>
                      <td className="px-3 py-2.5 text-slate-600">{s.version ?? "—"}</td>
                      <td className="px-3 py-2.5 text-slate-600">{s.category ?? "—"}</td>
                      <td className="px-3 py-2.5">
                        <span className="inline-flex rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                          {s.status ?? "Published"}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-slate-500">{s.last_updated ?? "—"}</td>
                      <td className="px-3 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => setSelectedRuleScheme(s)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                        >
                          View rules <ExternalLink className="h-3 w-3" />
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* View Rules Right-Side Detail Drawer */}
      {selectedRuleScheme && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/30 backdrop-blur-[1px]">
          <div className="flex h-full w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-xl">
            <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-5 py-4">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  {selectedRuleScheme.name}
                </h3>
                <p className="text-xs text-slate-500">
                  {selectedRuleScheme.scheme_id} • {selectedRuleScheme.version ?? "—"} •{" "}
                  {selectedRuleScheme.status ?? "Published"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedRuleScheme(null)}
                className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                aria-label="Close rules drawer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 space-y-4 overflow-y-auto p-5 text-xs">
              <div className="space-y-1.5 rounded-lg bg-slate-50 p-3.5">
                <div className="font-semibold text-slate-700">Description & Limits</div>
                <p className="text-slate-600">{selectedRuleScheme.description ?? "Recorded scheme rule definition."}</p>
                {selectedRuleScheme.financial_limits && (
                  <p className="font-medium text-slate-700">Limits: {selectedRuleScheme.financial_limits}</p>
                )}
                {selectedRuleScheme.source_reference && (
                  <p className="text-slate-500">Source: {selectedRuleScheme.source_reference}</p>
                )}
              </div>
              <div className="space-y-1.5 rounded-lg bg-slate-50 p-3.5">
                <div className="font-semibold text-slate-700">Configured Conditions</div>
                <ul className="list-disc space-y-1 pl-4 text-slate-600">
                  {(selectedRuleScheme.eligibility_conditions ?? ["Registered MSME with verified identity"]).map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
              </div>
              {selectedRuleScheme.required_documents && (
                <div className="space-y-1.5 rounded-lg bg-slate-50 p-3.5">
                  <div className="font-semibold text-slate-700">Required Evidence</div>
                  <ul className="list-disc space-y-1 pl-4 text-slate-600">
                    {selectedRuleScheme.required_documents.map((doc) => (
                      <li key={doc}>{doc}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
            <div className="border-t border-slate-200 px-5 py-3 text-right">
              <button
                type="button"
                onClick={() => setSelectedRuleScheme(null)}
                className="rounded-lg border border-slate-200 bg-white px-4 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 3 & 4. Business Eligibility Assessments + Assessment Inspector */}
      {isDemo ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
            <div className="mb-1 flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-800">Business Eligibility Assessments</h3>
            </div>
            <p className="mb-3 text-xs text-slate-500">Illustrative assessment records (sample only, for demonstration).</p>

            <div className="mb-3 flex flex-wrap gap-2">
              <div className="relative flex-1 min-w-[180px]">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  value={asmtSearch}
                  onChange={(e) => setAsmtSearch(e.target.value)}
                  placeholder="Search by business name or Business ID"
                  className="w-full rounded-lg border border-slate-200 py-1.5 pl-8 pr-3 text-xs text-slate-700 focus:border-emerald-500 focus:outline-none"
                />
              </div>
              <select
                value={asmtSchemeFilter}
                onChange={(e) => setAsmtSchemeFilter(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
              >
                <option value="ALL">All schemes</option>
                <option value="cgtmse_cgs">CGTMSE Credit Guarantee Scheme</option>
                <option value="pmegp_msme">PMEGP Micro Enterprise Scheme</option>
              </select>
              <select
                value={asmtOutcomeFilter}
                onChange={(e) => setAsmtOutcomeFilter(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
              >
                <option value="ALL">All outcomes</option>
                <option value="Match">Match</option>
                <option value="No match">No match</option>
                <option value="Insufficient information">Insufficient information</option>
              </select>
              <button
                type="button"
                onClick={loadData}
                className="inline-flex items-center gap-1 rounded-lg bg-[#14532d] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#166534]"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Refresh
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Business name</th>
                    <th className="px-3 py-2">Business ID</th>
                    <th className="px-3 py-2">Scheme assessed</th>
                    <th className="px-3 py-2">Outcome</th>
                    <th className="px-3 py-2">Conditions (P/F/M)</th>
                    <th className="px-3 py-2">Assessed on</th>
                    <th className="px-3 py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredAssessments.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-3 py-6 text-center text-slate-400">
                        No assessments match the current filters.
                      </td>
                    </tr>
                  ) : (
                    filteredAssessments.map((a) => {
                      const active = selectedAsmt?.assessment_id === a.assessment_id;
                      return (
                        <tr
                          key={a.assessment_id}
                          onClick={() => setSelectedAsmtId(a.assessment_id)}
                          className={`cursor-pointer ${
                            active ? "bg-emerald-50/70" : "hover:bg-slate-50/70"
                          }`}
                        >
                          <td className="px-3 py-2.5 font-semibold text-slate-800">{a.business_name}</td>
                          <td className="px-3 py-2.5 text-slate-500">{a.business_id}</td>
                          <td className="px-3 py-2.5 text-slate-700">{a.scheme_name}</td>
                          <td className="px-3 py-2.5">
                            <span
                              className={`inline-flex rounded-full px-2 py-0.5 font-medium ${
                                a.outcome === "Match"
                                  ? "bg-emerald-50 text-emerald-700"
                                  : a.outcome === "No match"
                                  ? "bg-rose-50 text-rose-700"
                                  : "bg-amber-100 text-amber-800"
                              }`}
                            >
                              {a.outcome}
                            </span>
                          </td>
                          <td className="px-3 py-2.5 text-slate-600">
                            {a.passed_count} / {a.failed_count} / {a.missing_count}
                          </td>
                          <td className="px-3 py-2.5 text-slate-500">{a.assessed_at}</td>
                          <td className="px-3 py-2.5 text-right">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedAsmtId(a.assessment_id);
                              }}
                              className="rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                            >
                              Inspect
                            </button>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Assessment Inspector */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
            {selectedAsmt ? (
              <div className="space-y-4">
                <div>
                  <div className="text-xs font-medium text-slate-500">Assessment details</div>
                  <h3 className="text-base font-bold text-slate-900">{selectedAsmt.business_name}</h3>
                  <p className="text-xs text-slate-500">
                    {selectedAsmt.business_id} • {selectedAsmt.assessment_id} • {selectedAsmt.scheme_name} (
                    {selectedAsmt.scheme_version})
                  </p>
                  <div className="mt-2">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        selectedAsmt.outcome === "Match"
                          ? "bg-emerald-50 text-emerald-700"
                          : selectedAsmt.outcome === "No match"
                          ? "bg-rose-50 text-rose-700"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {selectedAsmt.outcome}
                    </span>
                  </div>
                </div>

                <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">{selectedAsmt.explanation}</p>

                <div>
                  <div className="mb-2 text-xs font-semibold text-slate-800">Rule evaluation</div>
                  <div className="overflow-x-auto rounded-lg border border-slate-200">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-3 py-2">Check</th>
                          <th className="px-3 py-2">Observed</th>
                          <th className="px-3 py-2 text-right">Result</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {selectedAsmt.rule_evaluations.map((re) => (
                          <tr key={re.check}>
                            <td className="px-3 py-2 font-medium text-slate-700">
                              <div>{re.check}</div>
                              <div className="text-[11px] font-normal text-slate-400">Expected: {re.expected}</div>
                            </td>
                            <td className="px-3 py-2 text-slate-600">{re.observed}</td>
                            <td className="px-3 py-2 text-right">
                              <span
                                className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium ${
                                  re.status === "Passed"
                                    ? "bg-emerald-50 text-emerald-700"
                                    : re.status === "Failed"
                                    ? "bg-rose-50 text-rose-700"
                                    : "bg-amber-100 text-amber-800"
                                }`}
                              >
                                {re.status === "Passed" ? (
                                  <CheckCircle2 className="h-3 w-3" />
                                ) : re.status === "Failed" ? (
                                  <XCircle className="h-3 w-3" />
                                ) : (
                                  <AlertTriangle className="h-3 w-3" />
                                )}
                                {re.status}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {reassessMsg && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-2.5 text-xs text-emerald-800">
                    {reassessMsg}
                  </div>
                )}

                <div className="flex flex-wrap gap-2 pt-1">
                  <Link
                    href={`/business/users?business_id=${encodeURIComponent(selectedAsmt.business_id)}&from=eligibility&returnTo=${encodeURIComponent(currentReturnTo)}`}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#14532d] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#166534]"
                  >
                    <ExternalLink className="h-3.5 w-3.5" /> Open MSME profile
                  </Link>
                  <Link
                    href={`/business/evidence?business_id=${encodeURIComponent(selectedAsmt.business_id)}&from=eligibility&returnTo=${encodeURIComponent(currentReturnTo)}`}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <FileSearch className="h-3.5 w-3.5" /> Review evidence
                  </Link>
                  {selectedAsmt.verification_case_id && (
                    <Link
                      href={`/verification?case_id=${encodeURIComponent(selectedAsmt.verification_case_id)}&business_id=${encodeURIComponent(selectedAsmt.business_id)}&from=eligibility&returnTo=${encodeURIComponent(currentReturnTo)}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <ShieldAlert className="h-3.5 w-3.5" /> Open verification case
                    </Link>
                  )}
                  <Link
                    href={`/operations/simulations?scheme_id=${encodeURIComponent(selectedAsmt.scheme_id)}&business_id=${encodeURIComponent(selectedAsmt.business_id)}&from=eligibility&returnTo=${encodeURIComponent(currentReturnTo)}`}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Play className="h-3.5 w-3.5" /> Run what-if
                  </Link>
                  <button
                    type="button"
                    onClick={handleReassess}
                    disabled={reassessing}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${reassessing ? "animate-spin" : ""}`} />
                    {reassessing ? "Reassessing..." : "Reassess eligibility"}
                  </button>
                </div>
              </div>
            ) : (
              <div className="py-8 text-center text-xs text-slate-400">Select an assessment to inspect.</div>
            )}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs text-slate-600 shadow-sm">
          Individual business eligibility assessments and reassessment actions are unavailable in Live Mode while{" "}
          <span className="font-semibold">CaseAgentRuntime</span> is not connected.
        </div>
      )}

      <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600 shadow-sm">
        <AlertTriangle className="h-4 w-4 shrink-0 text-slate-500" />
        Rule-based assessment, not government or bank approval.
      </div>
    </div>
    </AdminShell>
  );
}

export default function SchemesEligibilityPage() {
  return (
    <Suspense fallback={null}>
      <SchemesEligibilityContent />
    </Suspense>
  );
}
