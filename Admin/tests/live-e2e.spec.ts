import { test, expect } from "@playwright/test";

test("Live FastAPI + Next.js Admin end-to-end verification across all 16+ live routes (no mocks)", async ({
  page,
  request,
}) => {
  const loginResp = await request.post("http://127.0.0.1:8000/api/v1/auth/login", {
    data: { username: "admin@nidhara.in", password: "NidharaAdmin!2026" },
  });
  expect(loginResp.status()).toBe(200);
  const { access_token } = await loginResp.json();
  expect(access_token).toBeTruthy();

  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.evaluate((tok) => {
    window.localStorage.setItem("nidhara_admin_token", tok);
    window.localStorage.setItem("nidhara_admin_demo_mode", "false");
  }, access_token);

  const liveAssertions: Array<[string, string]> = [
    ["/", "Total MSMEs"],
    ["/business", "Business & Product Analytics"],
    ["/business/users", "Registered MSMEs"],
    ["/operations", "Agent Execution Trends"],
    ["/business/evidence", "Evidence Runs"],
    ["/business/verification", "Pending Owner Clarifications"],
    ["/operations/verification", "Verification Runs"],
    ["/operations/graph", "Evidence Graph"],
    ["/operations/agents", "Agent Overview"],
    ["/operations/explorer", "Execution Explorer"],
    ["/operations/voice-agent", "Voice Operations"],
    ["/operations/health", "Service connectivity and agent readiness"],
    ["/operations/llm-usage", "Model invocations"],
    ["/operations/audit-logs", "Administrator and workflow activity"],
    ["/admin/roles", "Configured roles"],
    ["/admin/models", "Provider configuration"],
    ["/admin/budgets", "Global resource limits"],
    ["/operations/workflows", "Workflow Monitor"],
    ["/admin/approvals", "Admin Approval Centre"],
    ["/operations/scheme-intelligence", "Published Schemes"],
    ["/business/schemes", "Scheme"],
  ];

  for (const [route, expectedText] of liveAssertions) {
    await page.goto(route, { waitUntil: "domcontentloaded" });
    await expect(page.getByText(expectedText).first(), `Live text on ${route}`).toBeVisible();
  }
});
