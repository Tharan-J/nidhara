"""Evidence Agent typed tools and registry."""

from agents.evidence.tools.entity_tools import register_entity_tools
from agents.evidence.tools.graph_tools import register_graph_tools
from agents.evidence.tools.handoff_tools import register_handoff_tools
from agents.evidence.tools.intake_tools import register_intake_tools
from agents.evidence.tools.reconciliation_tools import register_reconciliation_tools
from agents.evidence.tools.registry import ToolContext, ToolPermission, ToolRegistry


def build_evidence_tool_registry(
    allowed_permissions: set[ToolPermission] | None = None,
) -> ToolRegistry:
    """Build and return the complete 21-tool registry for the Evidence Agent."""
    registry = ToolRegistry(allowed_permissions=allowed_permissions)
    register_intake_tools(registry)
    register_entity_tools(registry)
    register_reconciliation_tools(registry)
    register_graph_tools(registry)
    register_handoff_tools(registry)
    return registry


__all__ = ["ToolContext", "ToolPermission", "ToolRegistry", "build_evidence_tool_registry"]
