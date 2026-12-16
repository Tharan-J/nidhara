/**
 * Centralized synthetic fixtures for Demo Mode.
 * Never used in Live Mode; never sends requests to the live backend.
 */
export function getDemoResponseForPath(path: string, body?: BodyInit | null): unknown {
  const cleanPath = path.split("?")[0];

  if (cleanPath === "/api/v1/admin/dashboard/summary") {
    return {
      total_msmes: 128,
      verified_profiles: 86,
      scheme_eligible: 64,
      pending_reviews: 12,
    };
  }
  if (cleanPath === "/api/v1/admin/dashboard/business-journey") {
    return {
      stages: [
        { stage: "Registered", count: 128 },
        { stage: "Evidence collected", count: 102 },
        { stage: "Verified", count: 86 },
        { stage: "Assessed", count: 74 },
        { stage: "Application ready", count: 48 },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/dashboard/pending-actions") {
    return {
      actions: [
        { label: "Evidence review", count: 7 },
        { label: "Scheme updates", count: 3 },
        { label: "Failed executions", count: 2 },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/businesses") {
    return {
      businesses: [
        { business_id: "biz_demo_001", business_name: "Kavya Textiles", sector: "Textiles", location: "Coimbatore", workflow_id: "wf_demo_001", stage: "Assessed", status: "Verified", created_at: "2026-12-10T09:15:00Z" },
        { business_id: "biz_demo_002", business_name: "Shree Metal Works", sector: "Manufacturing", location: "Pune", workflow_id: "wf_demo_002", stage: "Verified", status: "Verified", created_at: "2026-12-09T14:20:00Z" },
        { business_id: "biz_demo_003", business_name: "Dharani Food Products", sector: "Food Processing", location: "Hyderabad", workflow_id: "wf_demo_003", stage: "Evidence collected", status: "Manual Review Required", created_at: "2026-12-08T11:05:00Z" },
        { business_id: "biz_demo_004", business_name: "Sri Lakshmi Tailoring", sector: "Textiles", location: "Chennai", workflow_id: "wf_demo_004", stage: "Application ready", status: "Verified", created_at: "2026-12-07T16:40:00Z" },
        { business_id: "biz_demo_005", business_name: "Green Valley Dairy", sector: "Dairy", location: "Erode", workflow_id: "wf_demo_005", stage: "Registered", status: "Awaiting Evidence", created_at: "2026-12-06T08:30:00Z" },
        { business_id: "biz_demo_006", business_name: "Sahana Retail", sector: "Retail", location: "Madurai", workflow_id: "wf_demo_006", stage: "Assessed", status: "Verified", created_at: "2026-12-05T12:10:00Z" },
      ],
    };
  }
  if (cleanPath.startsWith("/api/v1/admin/businesses/") && !cleanPath.endsWith("/graph")) {
    const bizId = cleanPath.split("/").pop() || "biz_demo_001";
    const demoMap: Record<string, { name: string; owner: string; sector: string; loc: string; lang: string; wf: string; stage: string; status: string }> = {
      biz_demo_001: { name: "Kavya Textiles", owner: "Kavya Sundaram", sector: "Textiles", loc: "Coimbatore", lang: "Tamil", wf: "wf_demo_001", stage: "Assessed", status: "Verified" },
      biz_demo_002: { name: "Shree Metal Works", owner: "Rajesh Kulkarni", sector: "Manufacturing", loc: "Pune", lang: "Hindi", wf: "wf_demo_002", stage: "Verified", status: "Verified" },
      biz_demo_003: { name: "Dharani Food Products", owner: "Dharani Reddy", sector: "Food Processing", loc: "Hyderabad", lang: "Telugu", wf: "wf_demo_003", stage: "Evidence collected", status: "Manual Review Required" },
    };
    const info = demoMap[bizId] ?? { name: bizId, owner: "Demo Owner", sector: "MSME", loc: "India", lang: "English", wf: "wf_demo_001", stage: "Registered", status: "Verified" };
    return {
      business_id: bizId,
      business_name: info.name,
      owner_name: info.owner,
      sector: info.sector,
      location: info.loc,
      preferred_language: info.lang,
      workflow_id: info.wf,
      stage: info.stage,
      status: info.status,
      created_at: "2026-12-10T09:15:00Z",
      collected_data: { business_name: info.name, owner_name: info.owner, sector: info.sector, location: info.loc },
      evidence_runs: [{ workflow_id: info.wf, status: "COMPLETED", created_at: "2026-12-10T09:30:00Z" }],
      verification_runs: [{ verification_id: `ver_${bizId}`, status: info.status, created_at: "2026-12-10T09:45:00Z" }],
    };
  }
  if (cleanPath === "/api/v1/admin/business/analytics") {
    return {
      total_businesses: 128,
      evidence_runs: 102,
      dossiers_generated: 86,
      verified_profiles: 86,
      scheme_eligible: 64,
      application_ready: 48,
      onboarding_growth: [
        { label: "Week 1", count: 24 },
        { label: "Week 2", count: 56 },
        { label: "Week 3", count: 91 },
        { label: "Week 4", count: 128 },
      ],
      sectors: [
        { name: "Retail", count: 40 },
        { name: "Manufacturing", count: 32 },
        { name: "Services", count: 26 },
        { name: "Textiles", count: 18 },
        { name: "Other", count: 12 },
      ],
      languages: [
        { name: "Tamil", count: 48 },
        { name: "Hindi", count: 25 },
        { name: "Telugu", count: 20 },
        { name: "Kannada", count: 15 },
        { name: "Malayalam", count: 12 },
        { name: "Marathi", count: 8 },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/operations/summary") {
    return {
      evidence_runs: 102,
      verification_runs: 86,
      global_workflows: 128,
    };
  }
  if (cleanPath === "/api/v1/admin/evidence/summary") {
    return {
      total_runs: 5,
      runs: [
        { workflow_id: "wf_demo_001", business_id: "biz_demo_001", business_name: "Kavya Textiles", status: "COMPLETED", evidence_count: 14, created_at: "2026-12-10T09:20:00Z" },
        { workflow_id: "wf_demo_002", business_id: "biz_demo_002", business_name: "Shree Metal Works", status: "COMPLETED", evidence_count: 11, created_at: "2026-12-09T14:25:00Z" },
        { workflow_id: "wf_demo_003", business_id: "biz_demo_003", business_name: "Dharani Food Products", status: "PENDING", evidence_count: 6, created_at: "2026-12-08T11:10:00Z" },
        { workflow_id: "wf_demo_004", business_id: "biz_demo_004", business_name: "Sri Lakshmi Tailoring", status: "COMPLETED", evidence_count: 18, created_at: "2026-12-07T16:45:00Z" },
        { workflow_id: "wf_demo_005", business_id: "biz_demo_005", business_name: "Green Valley Dairy", status: "FAILED", evidence_count: 2, created_at: "2026-12-06T08:35:00Z" },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/verification/queue") {
    return {
      queue: [
        {
          clarification_id: "clr_demo_001",
          workflow_id: "wf_demo_003",
          business_id: "biz_demo_003",
          business_name: "Dharani Food Products",
          status: "Manual Review Required",
          priority: "HIGH",
          question: "Invoice INV-2026-014 amount differs from bank credit entry by ₹12,500.",
          updated_at: "2026-12-10T11:30:00Z",
        },
        {
          clarification_id: "clr_demo_002",
          workflow_id: "wf_demo_005",
          business_id: "biz_demo_005",
          business_name: "Green Valley Dairy",
          status: "Awaiting Owner Response",
          priority: "MEDIUM",
          question: "Please upload GST return or bank statement for Q3 2026.",
          updated_at: "2026-12-09T15:10:00Z",
        },
        {
          clarification_id: "clr_demo_003",
          workflow_id: "wf_demo_002",
          business_id: "biz_demo_002",
          business_name: "Shree Metal Works",
          status: "Resolved",
          priority: "LOW",
          question: "Counterparty GSTIN corroborated against invoice.",
          updated_at: "2026-12-08T09:45:00Z",
        },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/verification/console") {
    return {
      runs: [
        { verification_id: "ver_demo_001", business_id: "biz_demo_001", status: "PENDING" },
        { verification_id: "ver_demo_002", business_id: "biz_demo_002", status: "COMPLETED" },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/agents/status") {
    return {
      agents: [
        { name: "Intake Voice", status: "Running" },
        { name: "Evidence Intelligence", status: "Running" },
        { name: "Verification", status: "Running" },
        { name: "Case Agent", status: "Running" },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/agents/executions") {
    return {
      executions: [
        { execution_id: "wf_demo_001", agent_name: "INTAKE_AGENT", business_id: "biz_demo_001", status: "COMPLETED" },
        { execution_id: "wf_demo_002", agent_name: "EVIDENCE_AGENT", business_id: "biz_demo_002", status: "COMPLETED" },
        { execution_id: "ver_demo_002", agent_name: "VERIFICATION_AGENT", business_id: "biz_demo_002", status: "COMPLETED" },
        { execution_id: "case_demo_002", agent_name: "CASE_AGENT", business_id: "biz_demo_002", status: "COMPLETED" },
        { execution_id: "wf_demo_004", agent_name: "EVIDENCE_AGENT", business_id: "biz_demo_003", status: "FAILED" },
      ],
    };
  }
  if (cleanPath === "/api/v1/orchestrator/admin/workflows") {
    return {
      workflows: [
        { global_workflow_id: "wf_demo_001", workflow_type: "CREDIT_READINESS", business_id: "biz_demo_001", business_name: "Kavya Textiles", status: "COMPLETED", current_stage: "CASE", active_agent: "CASE_AGENT", revision: 3 },
        { global_workflow_id: "wf_demo_002", workflow_type: "CREDIT_READINESS", business_id: "biz_demo_002", business_name: "Shree Metal Works", status: "COMPLETED", current_stage: "CASE", active_agent: "CASE_AGENT", revision: 2 },
        { global_workflow_id: "wf_demo_003", workflow_type: "CREDIT_READINESS", business_id: "biz_demo_003", business_name: "Dharani Food Products", status: "AWAITING_REVIEW", current_stage: "VERIFICATION", active_agent: "VERIFICATION_AGENT", revision: 2 },
        { global_workflow_id: "wf_demo_004", workflow_type: "CREDIT_READINESS", business_id: "biz_demo_004", business_name: "Sri Lakshmi Tailoring", status: "RUNNING", current_stage: "EVIDENCE", active_agent: "EVIDENCE_AGENT", revision: 1 },
        { global_workflow_id: "wf_demo_005", workflow_type: "CREDIT_READINESS", business_id: "biz_demo_005", business_name: "Green Valley Dairy", status: "FAILED", current_stage: "EVIDENCE", active_agent: "EVIDENCE_AGENT", revision: 1 },
        { global_workflow_id: "wf_demo_006", workflow_type: "CREDIT_READINESS", business_id: "biz_demo_006", business_name: "Sahana Retail", status: "RUNNING", current_stage: "INTAKE", active_agent: "INTAKE_AGENT", revision: 1 },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/voice-sessions") {
    return {
      sessions: [
        { session_id: "isess_demo_001", business_id: "biz_demo_001", business_name: "Kavya Textiles", workflow_id: "wf_demo_001", language: "ta-IN", status: "COMPLETED" },
        { session_id: "isess_demo_002", business_id: "biz_demo_002", business_name: "Shree Metal Works", workflow_id: "wf_demo_002", language: "hi-IN", status: "COMPLETED" },
        { session_id: "isess_demo_003", business_id: "biz_demo_003", business_name: "Dharani Food Products", workflow_id: "wf_demo_003", language: "te-IN", status: "COMPLETED" },
        { session_id: "isess_demo_004", business_id: "biz_demo_004", business_name: "Sri Lakshmi Tailoring", workflow_id: "wf_demo_004", language: "ta-IN", status: "ACTIVE" },
        { session_id: "isess_demo_005", business_id: "biz_demo_005", business_name: "Green Valley Dairy", workflow_id: "wf_demo_005", language: "kn-IN", status: "FAILED" },
        { session_id: "isess_demo_006", business_id: "biz_demo_006", business_name: "Sahana Retail", workflow_id: "wf_demo_006", language: "ml-IN", status: "ABANDONED" },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/llm-usage") {
    return {
      records: [
        { id: 1, agent_name: "EVIDENCE_AGENT", workflow_id: "wf_demo_002", model_name: "gemini-3.5-flash-lite", prompt_tokens: 4200, completion_tokens: 310, total_tokens: 4510 },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/audit-logs") {
    return {
      logs: [
        { id: 1, actor: "admin@nidhara.in", action: "DEMO_VIEW", resource: "dashboard", outcome: "SUCCESS" },
      ],
    };
  }
  if (cleanPath === "/api/v1/admin/system/health") {
    return { status: "ok", database_configured: true, gemini_configured: true, neo4j_configured: true };
  }
  if (cleanPath === "/api/v1/admin/roles") {
    return { roles: [{ role: "TharanJ" }, { role: "SCHEME_REVIEWER" }, { role: "EVALUATOR" }] };
  }
  if (cleanPath === "/api/v1/admin/models") {
    return { models: [{ provider: "gemini", model: "gemini-3.5-flash-lite" }, { provider: "sarvam", model: "saaras:v4 / bulbul:v4-flash" }] };
  }
  if (cleanPath === "/api/v1/admin/budgets") {
    return { default_token_budget: 100000, alert_threshold_pct: 80 };
  }
  if (cleanPath === "/api/v1/case/schemes") {
    return {
      total_assessments: 74,
      businesses_assessed: 74,
      matching_businesses: 64,
      insufficient_info: 10,
      schemes: [
        {
          scheme_id: "cgtmse_cgs",
          name: "CGTMSE Credit Guarantee Scheme",
          version: "v2.1",
          status: "Published",
          category: "Credit Guarantee",
          eligible_count: 42,
          last_updated: "12 Jan 2025, 09:30",
          description: "Collateral-free credit guarantee coverage for micro and small enterprises through member lending institutions.",
          financial_limits: "Guarantee coverage up to ₹5,00,00,000 (₹5 Crore)",
          eligibility_conditions: [
            "Valid Udyam Registration (Micro or Small Enterprise)",
            "Verified 6-month business bank statement",
            "Annual turnover within configured MSME ceiling (≤ ₹5,00,00,000)",
          ],
          required_documents: ["Udyam Registration Certificate", "6-Month Bank Statement", "GST Returns / Invoices"],
          exclusions: ["Retail trade above configured cap", "Wilful defaulter entities"],
          source_reference: "Ministry of MSME / CGTMSE Circular 2024-25",
        },
        {
          scheme_id: "pmegp_msme",
          name: "PMEGP Micro Enterprise Scheme",
          version: "v1.4",
          status: "Published",
          category: "Enterprise Support",
          eligible_count: 22,
          last_updated: "10 Jan 2025, 16:15",
          description: "Credit-linked subsidy programme for setting up new micro-enterprises in manufacturing and service sectors.",
          financial_limits: "Max project cost ₹50,00,000 (Manufacturing) / ₹20,00,000 (Service)",
          eligibility_conditions: [
            "New micro-enterprise unit (non-existing project)",
            "Project cost within sector-specific ceiling",
            "Verified identity and business location",
          ],
          required_documents: ["Udyam / Identity Proof", "Project Cost Estimate", "Bank Mandate"],
          exclusions: ["Existing units that have already availed government subsidy"],
          source_reference: "KVIC / Ministry of MSME PMEGP Guidelines",
        },
      ],
      assessments: [
        {
          assessment_id: "asmt_demo_001",
          business_id: "biz_demo_001",
          business_name: "Kavya Textiles",
          scheme_id: "cgtmse_cgs",
          scheme_name: "CGTMSE Credit Guarantee Scheme",
          scheme_version: "v2.1",
          outcome: "Match",
          passed_count: 3,
          failed_count: 0,
          missing_count: 0,
          assessed_at: "15 Jan 2025, 11:24",
          explanation: "All configured CGTMSE v2.1 rules satisfied based on verified profile and bank statements.",
          rule_evaluations: [
            { check: "Business profile available", expected: "Verified MSME profile", observed: "Udyam Verified (Textiles)", status: "Passed" },
            { check: "Financial evidence", expected: "6-month bank statement", observed: "6 months verified", status: "Passed" },
            { check: "Turnover ceiling", expected: "≤ ₹5,00,00,000", observed: "₹1,45,00,000", status: "Passed" },
          ],
          supporting_evidence: [
            { id: "ev_001", label: "Udyam Registration Certificate", status: "Verified" },
            { id: "ev_002", label: "Bank Statement (6 Months)", status: "Verified" },
          ],
          history: [
            { timestamp: "15 Jan 2025, 11:24", event: "Rule-based assessment completed: Match (v2.1)" },
          ],
        },
        {
          assessment_id: "asmt_demo_002",
          business_id: "biz_demo_002",
          business_name: "Shree Metal Works",
          scheme_id: "pmegp_msme",
          scheme_name: "PMEGP Micro Enterprise Scheme",
          scheme_version: "v1.4",
          outcome: "No match",
          passed_count: 2,
          failed_count: 1,
          missing_count: 0,
          assessed_at: "15 Jan 2025, 11:41",
          explanation: "Existing enterprise unit exceeds PMEGP new-unit eligibility condition.",
          rule_evaluations: [
            { check: "Business profile available", expected: "Verified MSME profile", observed: "Udyam Verified (Manufacturing)", status: "Passed" },
            { check: "Financial evidence", expected: "Project cost & bank records", observed: "Verified", status: "Passed" },
            { check: "New enterprise unit", expected: "New unit (0 yrs)", observed: "Existing unit (6 yrs)", status: "Failed" },
          ],
          supporting_evidence: [
            { id: "ev_003", label: "GST Returns & Invoices", status: "Verified" },
            { id: "ev_004", label: "Incorporation Record", status: "Verified" },
          ],
          history: [
            { timestamp: "15 Jan 2025, 11:41", event: "Rule-based assessment completed: No match (v1.4)" },
          ],
        },
        {
          assessment_id: "asmt_demo_003",
          business_id: "biz_demo_003",
          business_name: "Dharani Food Products",
          scheme_id: "cgtmse_cgs",
          scheme_name: "CGTMSE Credit Guarantee Scheme",
          scheme_version: "v2.1",
          outcome: "Insufficient information",
          passed_count: 1,
          failed_count: 0,
          missing_count: 1,
          assessed_at: "15 Jan 2025, 12:07",
          verification_case_id: "ver_demo_003",
          explanation: "Financial evidence is incomplete; 6-month bank statement is missing for turnover verification.",
          rule_evaluations: [
            { check: "Business profile available", expected: "Verified MSME profile", observed: "Dharani Food Products (Food)", status: "Passed" },
            { check: "Financial evidence", expected: "6-month bank statement", observed: "Not uploaded", status: "Missing" },
          ],
          supporting_evidence: [
            { id: "ev_005", label: "Business Identity & Sector", status: "Verified" },
            { id: "ev_006", label: "Bank Statement (6 Months)", status: "Missing" },
          ],
          history: [
            { timestamp: "15 Jan 2025, 12:07", event: "Rule-based assessment paused: Insufficient information (v2.1)" },
          ],
        },
      ],
    };
  }
  if (cleanPath === "/api/v1/case/what-if") {
    let turnover = 25000000;
    let schemeId = "cgtmse_cgs";
    if (typeof body === "string") {
      try {
        const parsed = JSON.parse(body) as { scheme_id?: string; baseline_context?: { turnover_inr?: number } };
        if (parsed.scheme_id) schemeId = parsed.scheme_id;
        if (typeof parsed.baseline_context?.turnover_inr === "number") turnover = parsed.baseline_context.turnover_inr;
      } catch {
        // ignore parse error in demo mode
      }
    }
    const ceiling = 50000000;
    const eligible = turnover <= ceiling;
    return {
      simulated: true,
      scheme_id: schemeId,
      turnover_inr: turnover,
      baseline_eligible: true,
      simulated_eligible: eligible,
      passed_conditions: eligible ? ["msme_registered == true", `turnover_inr (${turnover}) <= ${ceiling}`] : ["msme_registered == true"],
      failed_conditions: eligible ? [] : [`turnover_inr (${turnover}) > ${ceiling}`],
      explanation: eligible
        ? "Demo Mode deterministic simulation: business remains eligible under CGTMSE turnover ceiling."
        : "Demo Mode deterministic simulation: simulated turnover exceeds 50,000,000 INR ceiling.",
    };
  }
  if (cleanPath === "/api/v1/case/admin/reviews") {
    return {
      reviews: DEMO_REVIEWS,
    };
  }
  if (cleanPath.startsWith("/api/v1/case/admin/reviews/") && cleanPath.endsWith("/decision")) {
    const parts = cleanPath.split("/");
    const reviewId = parts[parts.length - 2] || "rev_demo_001";
    let decision = "INVESTIGATION_REQUESTED";
    let remarks = "";
    if (typeof body === "string") {
      try {
        const parsed = JSON.parse(body) as { decision?: string; remarks?: string; comment?: string };
        if (parsed.decision) decision = parsed.decision;
        remarks = parsed.remarks || parsed.comment || "";
      } catch {
        // ignore
      }
    }
    const target = DEMO_REVIEWS.find((r) => r.review_request_id === reviewId);
    if (target) {
      target.status =
        decision === "APPROVE"
          ? "APPROVED"
          : decision === "REJECT"
            ? "REJECTED"
            : "INVESTIGATION_REQUESTED";
      target.revision += 1;
      target.history.unshift({
        timestamp: "Just now",
        actor: "Admin (Demo)",
        action: target.status,
        remarks: remarks || "Demo decision recorded.",
      });
    }
    return { status: "ok", review: target ?? DEMO_REVIEWS[0] };
  }
  if (cleanPath.startsWith("/api/v1/case/admin/reviews/")) {
    const reviewId = cleanPath.split("/").pop() || "rev_demo_001";
    const found = DEMO_REVIEWS.find((r) => r.review_request_id === reviewId) ?? DEMO_REVIEWS[0];
    return {
      ...found,
      review: found,
    };
  }
  return {};
}

const DEMO_REVIEWS = [
  {
    review_request_id: "rev_demo_001",
    review_id: "rev_demo_001",
    scheme_id: "cgtmse_cgs",
    scheme_name: "CGTMSE Credit Guarantee Scheme",
    current_version: "v2.1",
    candidate_version_id: "v2.2",
    revision: 1,
    status: "PENDING_REVIEW",
    candidate_publication_status: "Draft",
    submitted_at: "15 Jan 2025, 10:15",
    proposed_changes_summary: "Illustrative demo update: eligibility guidance clarification",
    proposed_changes: [
      { field: "Guidance text", current: "Existing guidance", proposed: "Revised guidance (Demo)" },
      { field: "Guarantee ceiling", current: "₹5,00,00,000", proposed: "₹5,00,00,000 (unchanged)" },
    ],
    supporting_evidence: [
      { id: "src_001", label: "Sample source record", verification_status: "Unverified", reference: "Demo circular ref #2025-01" },
    ],
    rules: [
      { field: "msme_registered", operator: "==", value: true },
      { field: "turnover_inr", operator: "<=", value: 50000000 },
    ],
    candidate_rules_count: 2,
    history: [
      { timestamp: "15 Jan 2025, 10:15", actor: "System", action: "SUBMITTED", remarks: "Candidate v2.2 queued for review." },
    ],
  },
];
