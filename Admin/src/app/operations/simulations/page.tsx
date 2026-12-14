"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Info,
  Play,
  RotateCcw,
  XCircle,
} from "lucide-react";
import { AdminShell } from "@/components/AdminShell";
import { fetchAdminApi } from "@/lib/apiClient";
import { getDemoMode } from "@/lib/demoMode";

const SCHEMES = [
  { id: "cgtmse_cgs", name: "CGTMSE Credit Guarantee Scheme", version: "v2.1" },
  { id: "pmegp_msme", name: "PMEGP Micro Enterprise Scheme", version: "v1.4" },
];

interface SimulationResult {
  simulated?: boolean;
  scheme_id?: string;
  turnover_inr?: number;
  baseline_eligible?: boolean;
  simulated_eligible?: boolean;
  passed_conditions?: string[];
  failed_conditions?: string[];
  explanation?: string;
}

function SimulationsContent() {
  const searchParams = useSearchParams();
  const initialScheme = searchParams.get("scheme_id") || "cgtmse_cgs";
  const initialBusiness = searchParams.get("business_id") || "";
  const returnTo = searchParams.get("returnTo") || "";

  const [schemeId, setSchemeId] = useState(initialScheme);
  const [businessContext, setBusinessContext] = useState(initialBusiness);
  const [turnover, setTurnover] = useState("25000000");
  const [validationError, setValidationError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [isDemo, setIsDemo] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [result, setResult] = useState<SimulationResult | null>(null);
  const [rawJson, setRawJson] = useState<string | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [showJson, setShowJson] = useState(false);

  useEffect(() => {
    setIsDemo(getDemoMode());
  }, []);

  const selectedScheme = SCHEMES.find((s) => s.id === schemeId);
  const numericTurnover = Number(turnover);
  const formattedTurnover =
    turnover.trim() !== "" && !Number.isNaN(numericTurnover) && numericTurnover >= 0
      ? `₹${numericTurnover.toLocaleString("en-IN")}`
      : "Invalid";

  const handleInputChange = (setter: (v: string) => void) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setter(e.target.value);
    setValidationError(null);
    if (result) setIsStale(true);
  };

  const runSimulation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;

    const trimmed = turnover.trim();
    const parsedNum = Number(trimmed);
    if (!trimmed || Number.isNaN(parsedNum) || parsedNum < 0) {
      setValidationError("Please enter a valid non-negative annual turnover in INR.");
      return;
    }

    setValidationError(null);
    setApiError(null);
    setLoading(true);
    setIsDemo(getDemoMode());

    try {
      const res = await fetchAdminApi<SimulationResult>("/api/v1/case/what-if", {
        method: "POST",
        body: JSON.stringify({
          scheme_id: schemeId,
          baseline_context: { turnover_inr: parsedNum },
          assumptions: { simulated: true },
        }),
      });
      if (res.status === "ok" && res.data) {
        setResult(res.data);
        setRawJson(JSON.stringify(res.data, null, 2));
        setIsStale(false);
      } else {
        setResult(null);
        setRawJson(null);
        setApiError(res.message || "Simulation endpoint is unavailable.");
      }
    } catch (err) {
      setResult(null);
      setRawJson(null);
      setApiError(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleReset = () => {
    setSchemeId(initialScheme);
    setBusinessContext(initialBusiness);
    setTurnover("25000000");
    setValidationError(null);
    setApiError(null);
    setResult(null);
    setRawJson(null);
    setIsStale(false);
    setShowJson(false);
  };

  const baselineEligible = result?.baseline_eligible;
  const simulatedEligible = result?.simulated_eligible;
  const outcomeChanged =
    typeof baselineEligible === "boolean" &&
    typeof simulatedEligible === "boolean" &&
    baselineEligible !== simulatedEligible;

  return (
    <AdminShell title="What-if Simulator">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl font-bold text-slate-900">Eligibility What-if Simulator</h2>
          {returnTo && (
            <Link
              href={returnTo}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Back to Eligibility & Directory
            </Link>
          )}
        </div>

        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50/70 px-4 py-2.5 text-xs text-emerald-900">
          <Info className="h-4 w-4 shrink-0 text-emerald-700" />
          Simulation only — actual business records remain unchanged.
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left: Configure scenario */}
          <form
            onSubmit={runSimulation}
            className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5"
          >
            <h3 className="text-sm font-semibold text-slate-800">Configure scenario</h3>

            <div>
              <label htmlFor="sim-scheme" className="mb-1 block text-xs font-medium text-slate-600">
                Scheme
              </label>
              <select
                id="sim-scheme"
                value={schemeId}
                onChange={handleInputChange(setSchemeId)}
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 focus:border-emerald-600 focus:outline-none"
              >
                {SCHEMES.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.version})
                  </option>
                ))}
              </select>
              {selectedScheme && (
                <div className="mt-1 text-[11px] text-slate-400">
                  ID: {selectedScheme.id} • Version: {selectedScheme.version}
                </div>
              )}
            </div>

            <div>
              <label htmlFor="sim-business" className="mb-1 block text-xs font-medium text-slate-600">
                Business context (optional)
              </label>
              <input
                id="sim-business"
                type="text"
                value={businessContext}
                onChange={handleInputChange(setBusinessContext)}
                placeholder="Standalone demo scenario"
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs text-slate-800 focus:border-emerald-600 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="sim-turnover" className="mb-1 block text-xs font-medium text-slate-600">
                Annual turnover (INR)
              </label>
              <input
                id="sim-turnover"
                type="number"
                value={turnover}
                onChange={handleInputChange(setTurnover)}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs text-slate-800 focus:border-emerald-600 focus:outline-none"
              />
              <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                <span>Formatted: {formattedTurnover}</span>
                {isDemo && <span>Synthetic demo rule only.</span>}
              </div>
              {validationError && <p className="mt-1 text-xs font-medium text-rose-600">{validationError}</p>}
            </div>

            <div className="flex gap-2 pt-1">
              <button
                type="submit"
                disabled={loading}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-[#14532d] px-4 py-2 text-xs font-semibold text-white hover:bg-[#166534] disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                {loading ? "Running..." : "Run simulation"}
              </button>
              <button
                type="button"
                onClick={handleReset}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Reset
              </button>
            </div>
          </form>

          {/* Right: Simulation results */}
          <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-800">Simulation results</h3>
              <div className="flex items-center gap-2">
                {isStale && (
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-medium text-amber-800">
                    Inputs changed — re-run simulation
                  </span>
                )}
                {isDemo && (
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                    DEMO SIMULATION
                  </span>
                )}
              </div>
            </div>

            {apiError ? (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">
                <div className="font-semibold">Backend simulation unavailable</div>
                <p className="mt-1">{apiError}</p>
              </div>
            ) : !result ? (
              <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 p-8 text-center text-xs text-slate-500">
                Configure a scenario and click <span className="font-semibold">Run simulation</span> to compare baseline and hypothetical outcomes.
              </div>
            ) : (
              <div className={`space-y-4 ${isStale ? "opacity-60" : ""}`}>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
                    <div className="text-xs font-semibold text-slate-700">Original scenario</div>
                    <div className="mt-1 text-[11px] text-slate-500">Annual turnover</div>
                    <div className="mt-0.5 text-lg font-bold text-slate-900">
                      {isDemo ? "₹2,50,00,000" : "Unavailable"}
                    </div>
                    <div className="mt-2">
                      {typeof baselineEligible === "boolean" ? (
                        <span
                          className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                            baselineEligible ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"
                          }`}
                        >
                          {baselineEligible ? "Match" : "No match"}
                        </span>
                      ) : (
                        <span className="inline-flex rounded-full bg-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-600">
                          Unavailable
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
                    <div className="text-xs font-semibold text-slate-700">Simulated scenario</div>
                    <div className="mt-1 text-[11px] text-slate-500">Annual turnover</div>
                    <div className="mt-0.5 text-lg font-bold text-slate-900">
                      ₹{(result.turnover_inr ?? numericTurnover).toLocaleString("en-IN")}
                    </div>
                    <div className="mt-2">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          simulatedEligible ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"
                        }`}
                      >
                        {simulatedEligible ? "Match" : "No match"}
                      </span>
                    </div>
                  </div>
                </div>

                <div
                  className={`rounded-lg px-4 py-2.5 text-xs font-semibold ${
                    outcomeChanged
                      ? "border border-rose-200 bg-rose-50 text-rose-800"
                      : "border border-emerald-200 bg-emerald-50 text-emerald-800"
                  }`}
                >
                  {outcomeChanged
                    ? `Outcome changed: ${baselineEligible ? "Match" : "No match"} → ${
                        simulatedEligible ? "Match" : "No match"
                      }.`
                    : `Outcome unchanged: ${simulatedEligible ? "Match" : "No match"}.`}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Rule-by-rule comparison */}
        {result && (
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-sm font-semibold text-slate-800">Rule-by-rule comparison</h3>
            <p className="mb-3 text-xs text-slate-500">
              {isDemo
                ? "The rules below are illustrative demo-only, not official scheme criteria."
                : "Returned rule evaluation conditions."}
            </p>
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5">Condition</th>
                    <th className="px-4 py-2.5 text-right">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(result.passed_conditions ?? []).map((cond) => (
                    <tr key={`pass-${cond}`}>
                      <td className="px-4 py-2.5 font-medium text-slate-700">{cond}</td>
                      <td className="px-4 py-2.5 text-right">
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 font-medium text-emerald-700">
                          <CheckCircle2 className="h-3 w-3" /> Passed
                        </span>
                      </td>
                    </tr>
                  ))}
                  {(result.failed_conditions ?? []).map((cond) => (
                    <tr key={`fail-${cond}`}>
                      <td className="px-4 py-2.5 font-medium text-slate-700">{cond}</td>
                      <td className="px-4 py-2.5 text-right">
                        <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2.5 py-0.5 font-medium text-rose-700">
                          <XCircle className="h-3 w-3" /> Failed
                        </span>
                      </td>
                    </tr>
                  ))}
                  {(result.passed_conditions?.length ?? 0) === 0 &&
                    (result.failed_conditions?.length ?? 0) === 0 && (
                      <tr>
                        <td colSpan={2} className="px-4 py-4 text-center text-slate-400">
                          <AlertTriangle className="mr-1 inline h-3.5 w-3.5" /> No rule breakdown returned.
                        </td>
                      </tr>
                    )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Explanation + Collapsible Technical Response */}
        {result && (
          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-sm font-semibold text-slate-800">Why did the outcome change?</h3>
            <p className="text-xs text-slate-600">{result.explanation ?? "No explanation provided."}</p>

            {rawJson && (
              <div className="border-t border-slate-100 pt-3">
                <button
                  type="button"
                  onClick={() => setShowJson((v) => !v)}
                  className="flex w-full items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  <span>Technical response (JSON)</span>
                  {showJson ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                </button>
                {showJson && (
                  <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
                    {rawJson}
                  </pre>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </AdminShell>
  );
}

export default function SimulationsPage() {
  return (
    <Suspense fallback={null}>
      <SimulationsContent />
    </Suspense>
  );
}
