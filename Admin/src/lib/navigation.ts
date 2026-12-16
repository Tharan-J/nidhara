const ALLOWED_INTERNAL_PREFIXES = [
  "/admin",
  "/business",
  "/operations",
  "/verification",
  "/",
];

export function validateReturnTo(returnTo: string | null | undefined, fallback = "/admin"): string {
  if (!returnTo || typeof returnTo !== "string") return fallback;
  const trimmed = returnTo.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//")) return fallback;
  const pathOnly = trimmed.split("?")[0].split("#")[0];
  const isAllowed = ALLOWED_INTERNAL_PREFIXES.some(
    (prefix) => pathOnly === prefix || (prefix !== "/" && pathOnly.startsWith(`${prefix}/`))
  );
  return isAllowed ? trimmed : fallback;
}

function buildUrl(base: string, params: Record<string, string | undefined>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v && v.trim()) qs.set(k, v.trim());
  }
  const str = qs.toString();
  return str ? `${base}?${str}` : base;
}

export const adminNav = {
  msmeProfile: (businessId: string, opts?: { tab?: string; returnTo?: string }) =>
    buildUrl("/business/users", {
      business_id: businessId,
      tab: opts?.tab,
      returnTo: opts?.returnTo,
    }),
  evidenceGraph: (businessId: string, opts?: { graphVersion?: string; returnTo?: string }) =>
    buildUrl("/operations/graph", {
      business_id: businessId,
      graph_version: opts?.graphVersion,
      returnTo: opts?.returnTo,
    }),
  financialEvidence: (opts: { businessId?: string; runId?: string; returnTo?: string }) =>
    buildUrl("/business/evidence", {
      business_id: opts.businessId,
      run_id: opts.runId,
      returnTo: opts.returnTo,
    }),
  verificationCase: (opts: { caseId?: string; businessId?: string; workflowId?: string; returnTo?: string }) =>
    buildUrl("/verification", {
      case_id: opts.caseId,
      business_id: opts.businessId,
      workflow_id: opts.workflowId,
      returnTo: opts.returnTo,
    }),
  workflowMonitor: (opts: { workflowId?: string; businessId?: string; returnTo?: string }) =>
    buildUrl("/operations/workflows", {
      workflow_id: opts.workflowId,
      business_id: opts.businessId,
      returnTo: opts.returnTo,
    }),
  executionHistory: (opts: { executionId?: string; agent?: string; businessId?: string; returnTo?: string }) =>
    buildUrl("/operations/explorer", {
      execution_id: opts.executionId,
      agent: opts.agent,
      business_id: opts.businessId,
      returnTo: opts.returnTo,
    }),
  voiceSession: (opts: { sessionId?: string; businessId?: string; returnTo?: string }) =>
    buildUrl("/operations/voice-agent", {
      session_id: opts.sessionId,
      business_id: opts.businessId,
      returnTo: opts.returnTo,
    }),
  schemeEligibility: (opts?: { assessmentId?: string; schemeId?: string; q?: string }) =>
    buildUrl("/business/schemes", {
      selected: opts?.assessmentId,
      scheme: opts?.schemeId,
      q: opts?.q,
    }),
  schemeReview: (reviewId: string, opts?: { returnTo?: string }) =>
    buildUrl("/admin/approvals", {
      review_id: reviewId,
      returnTo: opts?.returnTo,
    }),
  whatIfSimulator: (opts: { schemeId?: string; businessId?: string; returnTo?: string }) =>
    buildUrl("/operations/simulations", {
      scheme_id: opts.schemeId,
      business_id: opts.businessId,
      returnTo: opts.returnTo,
    }),
};
