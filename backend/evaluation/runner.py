"""Repeatable live evaluation runner for Nidhara's 12-scenario dataset (Phase 5).

Executes the real Evidence Agent and Verification Agent via production FastAPI/orchestrator
endpoints using Gemini (gemini-3.5-flash-lite), PostgreSQL, and Neo4j.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Protocol
import uuid

from app.core.config import get_settings
from app.core.exceptions import ConfigurationError
from app.schemas.intake import IntakePackage

BASE_DIR = Path(__file__).resolve().parent.parent
INTAKE_DIR = BASE_DIR / "evaluation" / "intake_packages"
OWNER_RESP_DIR = BASE_DIR / "evaluation" / "owner_responses"
GROUND_TRUTH_DIR = BASE_DIR / "evaluation" / "ground_truth"
RESULTS_DIR = BASE_DIR / "evaluation" / "results"

_FORBIDDEN_GT_TOKENS = ("ground_truth", "expected_findings", "injected_errors")


class HttpClientProtocol(Protocol):
    """Minimal HTTP client interface satisfied by FastAPI TestClient and httpx.Client."""

    def get(self, url: str, **kwargs: Any) -> Any: ...
    def post(self, url: str, **kwargs: Any) -> Any: ...


class AgentExecutionBoundary:
    """Strictly isolated boundary for agent execution. Never reads ground truth."""

    def __init__(self, client: HttpClientProtocol) -> None:
        self._client = client
        self._ground_truth_loaded = False

    @property
    def ground_truth_loaded_during_agent_exec(self) -> bool:
        return self._ground_truth_loaded

    @staticmethod
    def load_scoped_intake(scenario_id: str, run_id: str) -> IntakePackage:
        sid = scenario_id.lower()
        intake_path = INTAKE_DIR / f"{sid}.json"
        if not intake_path.exists():
            raise FileNotFoundError(f"IntakePackage not found: {intake_path}")

        raw_text = intake_path.read_text(encoding="utf-8")
        lower_text = raw_text.lower()
        for tok in _FORBIDDEN_GT_TOKENS:
            if tok in lower_text:
                raise ValueError(f"Isolation violation: '{tok}' found in {intake_path}")

        pkg = IntakePackage.model_validate_json(raw_text)
        # Scope IDs uniquely to this evaluation run to prevent cross-run DB/graph collisions
        scoped_biz = f"{pkg.metadata.business_id}_{run_id}"
        scoped_wf = f"{pkg.metadata.workflow_id}_{run_id}"
        scoped_pkg = f"{pkg.metadata.package_id}_{run_id}"
        pkg.metadata.business_id = scoped_biz
        pkg.metadata.workflow_id = scoped_wf
        pkg.metadata.package_id = scoped_pkg
        pkg.business_profile.business_id = scoped_biz
        return pkg

    @staticmethod
    def load_external_owner_response(scenario_id: str) -> dict[str, Any] | None:
        sid = scenario_id.lower()
        path = OWNER_RESP_DIR / f"{sid}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def verify_payload_isolation(self, payload: dict[str, Any]) -> bool:
        serialized = json.dumps(payload, default=str).lower()
        for tok in _FORBIDDEN_GT_TOKENS:
            if tok in serialized:
                return False
        return not self._ground_truth_loaded

    def execute_scenario(self, scenario_id: str, run_id: str) -> dict[str, Any]:
        """Execute Evidence Agent and Verification Agent through production API routes."""
        sid = scenario_id.upper()
        pkg = self.load_scoped_intake(sid, run_id)
        payload = {"intake_package": pkg.model_dump(mode="json")}
        isolation_ok = self.verify_payload_isolation(payload)
        if not isolation_ok:
            raise RuntimeError("Runtime ground-truth isolation check failed before agent dispatch.")

        errors: list[str] = []
        warnings: list[str] = []
        evidence_out: dict[str, Any] = {}
        verification_out: dict[str, Any] = {}
        graph_out: dict[str, Any] = {}
        dossier_out: dict[str, Any] = {}
        audit_trail_out: dict[str, Any] = {}

        # 1. Start Evidence Agent
        ev_resp = self._client.post("/api/v1/evidence/runs", json=payload)
        if ev_resp.status_code not in (200, 201):
            errors.append(f"Evidence start failed ({ev_resp.status_code}): {ev_resp.text}")
            return {
                "scenario_id": sid,
                "business_id": pkg.metadata.business_id,
                "workflow_id": pkg.metadata.workflow_id,
                "evidence_status": "FAILED",
                "verification_status": "NOT_STARTED",
                "ground_truth_isolation": "VERIFIED" if isolation_ok else "NOT_VERIFIED",
                "errors": errors,
                "warnings": warnings,
                "evidence_output": evidence_out,
                "verification_output": verification_out,
                "graph_output": graph_out,
                "dossier_output": dossier_out,
                "audit_trail_output": audit_trail_out,
            }

        evidence_out = ev_resp.json()
        # Handle Evidence Agent clarification pause if triggered
        if evidence_out.get("status") == "AWAITING_CLARIFICATION" and evidence_out.get("pending_clarification_id"):
            owner_data = self.load_external_owner_response(sid)
            if owner_data is not None:
                clar_id = evidence_out["pending_clarification_id"]
                res_resp = self._client.post(
                    f"/api/v1/evidence/runs/{pkg.metadata.workflow_id}/clarifications/{clar_id}/resume",
                    json={"owner_response": owner_data["owner_response"]},
                )
                if res_resp.status_code == 200:
                    evidence_out = res_resp.json()
                else:
                    errors.append(f"Evidence clarification resume failed ({res_resp.status_code}): {res_resp.text}")
            else:
                warnings.append("Evidence Agent requested clarification, but no external owner response fixture exists.")

        # Fetch constructed Neo4j graph via read-only API
        g_resp = self._client.get(f"/api/v1/evidence/businesses/{pkg.metadata.business_id}/graph")
        if g_resp.status_code == 200:
            graph_out = g_resp.json()

        ev_status = evidence_out.get("status", "UNKNOWN")
        if ev_status != "COMPLETED":
            warnings.append(f"Evidence Agent ended with status '{ev_status}'; Verification Agent not started.")
            return {
                "scenario_id": sid,
                "business_id": pkg.metadata.business_id,
                "workflow_id": pkg.metadata.workflow_id,
                "evidence_status": ev_status,
                "verification_status": "SKIPPED",
                "ground_truth_isolation": "VERIFIED" if isolation_ok else "NOT_VERIFIED",
                "errors": errors,
                "warnings": warnings,
                "evidence_output": evidence_out,
                "verification_output": verification_out,
                "graph_output": graph_out,
                "dossier_output": dossier_out,
                "audit_trail_output": audit_trail_out,
            }

        # 2. Start Verification Agent (Bravest)
        ver_resp = self._client.post(
            "/api/v1/verification/runs",
            json={
                "workflow_id": pkg.metadata.workflow_id,
                "graph_version": evidence_out.get("graph_version"),
            },
        )
        if ver_resp.status_code not in (200, 201):
            errors.append(f"Verification start failed ({ver_resp.status_code}): {ver_resp.text}")
            return {
                "scenario_id": sid,
                "business_id": pkg.metadata.business_id,
                "workflow_id": pkg.metadata.workflow_id,
                "evidence_status": ev_status,
                "verification_status": "FAILED",
                "ground_truth_isolation": "VERIFIED" if isolation_ok else "NOT_VERIFIED",
                "errors": errors,
                "warnings": warnings,
                "evidence_output": evidence_out,
                "verification_output": verification_out,
                "graph_output": graph_out,
                "dossier_output": dossier_out,
                "audit_trail_output": audit_trail_out,
            }

        verification_out = ver_resp.json()
        ver_id = verification_out.get("verification_id")

        # Handle Verification Agent clarification pause(s) if triggered (bounded multi-cycle loop)
        max_clar_cycles = 5
        submitted_clar_ids: set[str] = set()
        clar_cycle = 0
        while (
            verification_out.get("status") == "AWAITING_CLARIFICATION"
            and verification_out.get("pending_clarification_id")
            and clar_cycle < max_clar_cycles
        ):
            clar_id = verification_out["pending_clarification_id"]
            if clar_id in submitted_clar_ids:
                warnings.append(f"Repeated clarification '{clar_id}' detected; stopping clarification loop.")
                break
            owner_raw = self.load_external_owner_response(sid)
            if owner_raw is None:
                warnings.append("Verification Agent requested clarification, but no external owner response fixture exists.")
                break
            if isinstance(owner_raw, dict) and isinstance(owner_raw.get("responses"), list):
                resp_list = owner_raw["responses"]
                owner_data = resp_list[clar_cycle] if clar_cycle < len(resp_list) else None
            elif isinstance(owner_raw, list):
                owner_data = owner_raw[clar_cycle] if clar_cycle < len(owner_raw) else None
            else:
                owner_data = owner_raw if clar_cycle == 0 else None

            if owner_data is None:
                warnings.append(
                    f"Verification Agent requested clarification '{clar_id}' (cycle {clar_cycle + 1}), "
                    "but no further owner response fixture entry exists."
                )
                break

            submitted_clar_ids.add(clar_id)
            res_resp = self._client.post(
                f"/api/v1/verification/runs/{ver_id}/clarifications/{clar_id}/resume",
                json={
                    "owner_response": owner_data["owner_response"],
                    "responder_identity": owner_data["responder_identity"],
                    "disposition": owner_data.get("disposition", "OWNER_RESPONDED"),
                    "attachment_refs": owner_data.get("attachment_refs", []),
                },
            )
            if res_resp.status_code == 200:
                verification_out = res_resp.json()
                clar_cycle += 1
            else:
                errors.append(f"Verification clarification resume failed ({res_resp.status_code}): {res_resp.text}")
                break

        if ver_id:
            dos_resp = self._client.get(f"/api/v1/verification/runs/{ver_id}/dossier")
            if dos_resp.status_code == 200:
                dossier_out = dos_resp.json()
            at_resp = self._client.get(f"/api/v1/verification/runs/{ver_id}/audit-trail")
            if at_resp.status_code == 200:
                audit_trail_out = at_resp.json()

        return {
            "scenario_id": sid,
            "business_id": pkg.metadata.business_id,
            "workflow_id": pkg.metadata.workflow_id,
            "verification_id": ver_id,
            "evidence_status": ev_status,
            "verification_status": verification_out.get("status", "UNKNOWN"),
            "ground_truth_isolation": "VERIFIED" if (isolation_ok and not self._ground_truth_loaded) else "NOT_VERIFIED",
            "errors": errors,
            "warnings": warnings,
            "evidence_output": evidence_out,
            "verification_output": verification_out,
            "graph_output": graph_out,
            "dossier_output": dossier_out,
            "audit_trail_output": audit_trail_out,
        }


class EvaluatorBoundary:
    """Post-execution evaluator boundary. Loads ground truth ONLY after agents finish."""

    @staticmethod
    def load_ground_truth(scenario_id: str) -> dict[str, Any]:
        sid = scenario_id.lower()
        gt_path = GROUND_TRUTH_DIR / f"{sid}.json"
        if not gt_path.exists():
            raise FileNotFoundError(f"Ground truth file not found: {gt_path}")
        return json.loads(gt_path.read_text(encoding="utf-8"))

    @classmethod
    def evaluate(cls, scenario_id: str, agent_result: dict[str, Any]) -> dict[str, Any]:
        gt = cls.load_ground_truth(scenario_id)
        graph_nodes = agent_result.get("graph_output", {}).get("nodes", [])
        graph_rels = agent_result.get("graph_output", {}).get("relationships", [])
        audit = agent_result.get("audit_trail_output", {})
        findings = audit.get("findings", [])
        conflicts = audit.get("conflicts", [])
        dossier = agent_result.get("dossier_output", {})

        return {
            "scenario_id": scenario_id.upper(),
            "ground_truth_title": gt.get("title"),
            "expected_findings": gt.get("expected_findings", []),
            "owner_clarification_expected": gt.get("owner_clarification_expected", False),
            "observed_evidence_graph": {
                "nodes_count": len(graph_nodes),
                "relationships_count": len(graph_rels),
                "graph_version": agent_result.get("evidence_output", {}).get("graph_version"),
            },
            "observed_verification": {
                "findings_count": len(findings),
                "conflicts_count": len(conflicts),
                "dossier_generated": bool(dossier.get("dossier_id")),
                "dossier_version": dossier.get("dossier_version"),
                "disclosure_included": dossier.get("disclosure_included"),
            },
        }


def validate_live_prerequisites(client: HttpClientProtocol | None = None) -> dict[str, Any]:
    """Verify Gemini config (without printing secrets) and optional DB/Neo4j health."""
    settings = get_settings()
    if not settings.gemini_api_key or settings.gemini_api_key == "your-gemini-api-key":
        raise ConfigurationError("GEMINI_API_KEY is not configured.")
    if settings.gemini_model != "gemini-3.5-flash-lite":
        raise ConfigurationError(
            f"Expected gemini_model='gemini-3.5-flash-lite', got '{settings.gemini_model}'."
        )

    health: dict[str, Any] = {"gemini_model": settings.gemini_model, "gemini_key_configured": True}
    if client is not None:
        resp = client.get("/api/v1/health")
        if resp.status_code != 200:
            raise ConfigurationError(f"/api/v1/health returned {resp.status_code}: {resp.text}")
        h = resp.json()
        health["health"] = h
        if h.get("postgres") != "ok" or h.get("neo4j") != "ok":
            raise ConfigurationError(f"Infrastructure not healthy: {h}")
    return health


def run_evaluation(
    *,
    scenarios: list[str],
    client: HttpClientProtocol | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Run selected scenarios sequentially and persist structured results."""
    active_run_id = run_id or f"eval_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    run_dir = RESULTS_DIR / active_run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    def _execute_with_client(http_client: HttpClientProtocol) -> dict[str, Any]:
        prereqs = validate_live_prerequisites(http_client)
        scenario_records: list[dict[str, Any]] = []

        for sid in scenarios:
            scen_dir = run_dir / sid.upper()
            scen_dir.mkdir(parents=True, exist_ok=True)
            started_at = datetime.now(timezone.utc)
            t0 = time.monotonic()

            boundary = AgentExecutionBoundary(http_client)
            agent_res = boundary.execute_scenario(sid, active_run_id)
            eval_report = EvaluatorBoundary.evaluate(sid, agent_res)

            duration_ms = int((time.monotonic() - t0) * 1000)
            ended_at = datetime.now(timezone.utc)

            ev_tokens = agent_res.get("evidence_output", {}).get("token_usage", {})
            ver_tokens = agent_res.get("verification_output", {}).get("token_usage", {})
            ev_usage = {
                "prompt_tokens": int(ev_tokens.get("prompt_tokens", 0)),
                "completion_tokens": int(ev_tokens.get("completion_tokens", 0)),
                "total_tokens": int(ev_tokens.get("total_tokens", 0)),
            }
            ver_usage = {
                "prompt_tokens": int(ver_tokens.get("prompt_tokens", 0)),
                "completion_tokens": int(ver_tokens.get("completion_tokens", 0)),
                "total_tokens": int(ver_tokens.get("total_tokens", 0)),
            }
            overall_usage = {
                "prompt_tokens": ev_usage["prompt_tokens"] + ver_usage["prompt_tokens"],
                "completion_tokens": ev_usage["completion_tokens"] + ver_usage["completion_tokens"],
                "total_tokens": ev_usage["total_tokens"] + ver_usage["total_tokens"],
            }
            exec_status = (
                "COMPLETED"
                if (
                    agent_res["evidence_status"] == "COMPLETED"
                    and agent_res["verification_status"] in {"COMPLETED", "ESCALATED"}
                    and not agent_res["errors"]
                )
                else "FAILED_OR_INCOMPLETE"
            )

            exec_record = {
                "run_id": active_run_id,
                "scenario_id": sid.upper(),
                "business_id": agent_res["business_id"],
                "workflow_id": agent_res["workflow_id"],
                "verification_id": agent_res.get("verification_id"),
                "started_at": started_at.isoformat(),
                "ended_at": ended_at.isoformat(),
                "duration_ms": duration_ms,
                "execution_status": exec_status,
                "evidence_agent_status": agent_res["evidence_status"],
                "bravest_status": agent_res["verification_status"],
                "model": prereqs["gemini_model"],
                "model_call_status": "OK" if not agent_res["errors"] else "ERROR",
                "database_persistence_status": "OK" if agent_res.get("evidence_output") else "ERROR",
                "neo4j_persistence_status": "OK" if agent_res.get("graph_output", {}).get("nodes") else "EMPTY_OR_ERROR",
                "ground_truth_isolation": agent_res["ground_truth_isolation"],
                "token_usage": {
                    "evidence_agent": ev_usage,
                    "verification_agent": ver_usage,
                    "overall": overall_usage,
                },
                "errors": agent_res["errors"],
                "warnings": agent_res["warnings"],
            }

            (scen_dir / "execution_record.json").write_text(json.dumps(exec_record, indent=2), encoding="utf-8")
            (scen_dir / "evidence_output.json").write_text(json.dumps(agent_res["evidence_output"], indent=2), encoding="utf-8")
            (scen_dir / "verification_output.json").write_text(json.dumps(agent_res["verification_output"], indent=2), encoding="utf-8")
            (scen_dir / "graph_output.json").write_text(json.dumps(agent_res["graph_output"], indent=2), encoding="utf-8")
            (scen_dir / "dossier.json").write_text(json.dumps(agent_res["dossier_output"], indent=2), encoding="utf-8")
            (scen_dir / "evaluation_report.json").write_text(json.dumps(eval_report, indent=2), encoding="utf-8")
            scenario_records.append(exec_record)

        summary = {
            "run_id": active_run_id,
            "scenarios_requested": [s.upper() for s in scenarios],
            "scenarios_completed": sum(1 for r in scenario_records if r["execution_status"] == "COMPLETED"),
            "results": scenario_records,
        }
        (run_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        md_lines = [
            f"# Nidhara Evaluation Run `{active_run_id}`",
            "",
            "| Scenario | Status | Evidence | Bravest | Isolation | Duration (ms) |",
            "|---|---|---|---|---|---|",
        ]
        for r in scenario_records:
            md_lines.append(
                f"| {r['scenario_id']} | {r['execution_status']} | {r['evidence_agent_status']} | "
                f"{r['bravest_status']} | {r['ground_truth_isolation']} | {r['duration_ms']} |"
            )
        (run_dir / "summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        return summary

    if client is not None:
        return _execute_with_client(client)

    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as test_client:
        return _execute_with_client(test_client)


def main() -> None:
    parser = argparse.ArgumentParser(description="Nidhara 12-Scenario Live Evaluation Runner")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--scenario", type=str, help="Single scenario ID for pilot mode (e.g. S01)")
    group.add_argument("--all", action="store_true", help="Run all 12 scenarios sequentially")
    group.add_argument("--order", type=str, help="Comma-separated scenario order (e.g. S01,S04,S08)")
    parser.add_argument("--base-url", type=str, default=None, help="Optional running API base URL")
    args = parser.parse_args()

    if args.scenario:
        scenarios = [args.scenario.upper()]
    elif args.all:
        scenarios = [f"S{i:02d}" for i in range(1, 13)]
    else:
        scenarios = [s.strip().upper() for s in args.order.split(",") if s.strip()]

    if args.base_url:
        import httpx
        with httpx.Client(base_url=args.base_url, timeout=300.0) as http_client:
            summary = run_evaluation(scenarios=scenarios, client=http_client)
    else:
        summary = run_evaluation(scenarios=scenarios)

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
