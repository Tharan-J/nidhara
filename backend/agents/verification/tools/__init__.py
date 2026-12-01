"""Verification Agent typed tools and registry."""

from agents.verification.tools.document_tools import register_document_tools
from agents.verification.tools.evidence_comm_tools import register_evidence_comm_tools
from agents.verification.tools.graph_investigation_tools import register_graph_investigation_tools
from agents.verification.tools.intake_comm_tools import register_intake_comm_tools
from agents.verification.tools.persistence_tools import register_persistence_tools
from agents.verification.tools.registry import VerificationToolContext, VerificationToolRegistry
from agents.evidence.tools.registry import ToolPermission


def build_verification_tool_registry(
    allowed_permissions: set[ToolPermission] | None = None,
) -> VerificationToolRegistry:
    """Build and return the 24-tool read-only & audit-persistence registry for Verification Agent."""
    registry = VerificationToolRegistry(allowed_permissions=allowed_permissions)
    register_graph_investigation_tools(registry)
    register_document_tools(registry)
    register_evidence_comm_tools(registry)
    register_intake_comm_tools(registry)
    register_persistence_tools(registry)
    return registry


__all__ = [
    "VerificationToolContext",
    "VerificationToolRegistry",
    "build_verification_tool_registry",
]
