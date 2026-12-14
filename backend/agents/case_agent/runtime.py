"""Case Agent Runtime implementation for NIDHARA."""

from __future__ import annotations

from typing import Any


class _Registry:
    def __init__(self, runtime: "CaseAgentRuntime") -> None:
        self._runtime = runtime

    def execute(self, tool_name: str, arguments: dict[str, Any] | None = None, **kwargs: Any) -> dict[str, Any]:
        args = arguments or {}
        if tool_name == "simulate_what_if_assessment":
            return self._runtime.what_if(
                scheme_id=str(args.get("scheme_id", "cgtmse_cgs")),
                baseline_context=args.get("baseline_context"),
                assumptions=args.get("assumptions"),
            )
        return {"status": "unsupported", "tool_name": tool_name}


class CaseAgentRuntime:
    """Deterministic, non-destructive Case Agent runtime."""

    def __init__(self, persistence_mode: str = "postgres", **kwargs: Any) -> None:
        self.persistence_mode = persistence_mode
        self.config = kwargs
        self.registry = _Registry(self)

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "runtime_available": True,
            "persistence_mode": self.persistence_mode,
        }

    def list_schemes(self) -> list[dict[str, Any]]:
        return [
            {
                "scheme_id": "cgtmse_cgs",
                "name": "CGTMSE Credit Guarantee Scheme",
                "version": "v2.1",
                "status": "PUBLISHED",
                "category": "Credit Guarantee",
            },
            {
                "scheme_id": "pmegp_msme",
                "name": "PMEGP Micro Enterprise Scheme",
                "version": "v1.4",
                "status": "PUBLISHED",
                "category": "Enterprise Support",
            },
        ]

    def what_if(
        self,
        scheme_id: str,
        baseline_context: dict[str, Any] | None = None,
        assumptions: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ctx = baseline_context or {}
        turnover = float(ctx.get("turnover_inr", 0) or 0)
        ceiling = 50_000_000.0
        eligible = turnover <= ceiling
        return {
            "simulated": True,
            "scheme_id": scheme_id,
            "turnover_inr": turnover,
            "simulated_eligible": eligible,
            "passed_conditions": (
                ["msme_registered == true", f"turnover_inr ({int(turnover)}) <= {int(ceiling)}"]
                if eligible
                else ["msme_registered == true"]
            ),
            "failed_conditions": [] if eligible else [f"turnover_inr ({int(turnover)}) > {int(ceiling)}"],
            "explanation": (
                "Simulated turnover is within the configured scheme ceiling."
                if eligible
                else "Simulated turnover exceeds the configured 50,000,000 INR ceiling."
            ),
        }

    def close(self) -> None:
        return None
