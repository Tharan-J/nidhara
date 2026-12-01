"""Group B tools — Entity resolution."""

from difflib import SequenceMatcher
from typing import Any, Literal
from pydantic import BaseModel, Field

from app.core.exceptions import ToolExecutionError
from app.schemas.evidence import UncertaintyStatus
from agents.evidence.tools.registry import ToolContext, ToolPermission, ToolRegistry, ToolSpec


class SearchEntitiesInput(BaseModel):
    search_query: str = Field(..., description="Name, phone, UPI ID, or alias to search.")
    entity_type: Literal["Person", "Counterparty", "Business", "ALL"] = Field(
        default="ALL", description="Filter by entity type."
    )
    attributes: dict[str, str] | None = Field(
        default=None, description="Optional key-value attributes to match (e.g., phone, tax_id)."
    )


class CompareEntitiesInput(BaseModel):
    entity_ids: list[str] = Field(
        ..., min_length=2, description="Two or more entity IDs to compare."
    )


class ProposeEntityRelationshipInput(BaseModel):
    source_entity_id: str
    target_entity_id: str
    relationship_type: str = Field(
        ..., description="Relationship type (e.g., ASSOCIATED_WITH, CONTRADICTED_BY)."
    )
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    rationale: str = Field(..., min_length=1)
    uncertainty_status: UncertaintyStatus


def _search_entities(ctx: ToolContext, args: SearchEntitiesInput) -> dict[str, Any]:
    q = args.search_query.strip().lower()
    candidates: list[dict[str, Any]] = []

    for ent in ctx.intake.entities:
        if args.entity_type != "ALL" and ent.entity_type != args.entity_type:
            continue

        searchable = [ent.name.lower(), *(a.lower() for a in ent.aliases)]
        if ent.phone:
            searchable.append(ent.phone.lower())
        if ent.upi_id:
            searchable.append(ent.upi_id.lower())
        if ent.tax_id:
            searchable.append(ent.tax_id.lower())

        best_ratio = max(SequenceMatcher(None, q, s).ratio() for s in searchable)
        substring_hit = any(q in s or s in q for s in searchable if s)

        attr_match = False
        if args.attributes:
            ent_dict = ent.model_dump()
            for k, v in args.attributes.items():
                if ent_dict.get(k) and str(ent_dict[k]).lower() == v.lower():
                    attr_match = True

        if substring_hit or best_ratio >= 0.45 or attr_match:
            candidates.append(
                {
                    "entity_id": ent.entity_id,
                    "entity_type": ent.entity_type,
                    "name": ent.name,
                    "aliases": ent.aliases,
                    "matching_attributes": {
                        "phone": ent.phone,
                        "email": ent.email,
                        "address": ent.address,
                        "tax_id": ent.tax_id,
                        "upi_id": ent.upi_id,
                        "bank_account_hint": ent.bank_account_hint,
                    },
                    "name_similarity_score": round(best_ratio, 3),
                    "source_references": [
                        s.model_dump(mode="json") for s in ent.source_references
                    ],
                }
            )

    candidates.sort(key=lambda c: c["name_similarity_score"], reverse=True)
    return {"query": args.search_query, "candidates": candidates}


def _compare_entities(ctx: ToolContext, args: CompareEntitiesInput) -> dict[str, Any]:
    entity_map = {e.entity_id: e for e in ctx.intake.entities}
    selected = []
    for eid in args.entity_ids:
        if eid not in entity_map:
            raise ToolExecutionError(f"Entity '{eid}' not found in IntakePackage.")
        selected.append(entity_map[eid])

    compare_fields = ["name", "phone", "email", "address", "tax_id", "upi_id", "bank_account_hint"]
    matching_attributes: dict[str, Any] = {}
    conflicting_attributes: dict[str, list[Any]] = {}
    missing_information: list[str] = []

    for fld in compare_fields:
        values = [getattr(e, fld) for e in selected]
        non_null = [v for v in values if v is not None and str(v).strip() != ""]
        if not non_null:
            missing_information.append(f"All candidates missing '{fld}'.")
        elif len(non_null) < len(selected):
            missing_information.append(f"Some candidates missing '{fld}'.")
            if len({str(v).lower() for v in non_null}) > 1:
                conflicting_attributes[fld] = values
        else:
            normalized = {str(v).strip().lower() for v in non_null}
            if len(normalized) == 1:
                matching_attributes[fld] = non_null[0]
            else:
                conflicting_attributes[fld] = values

    return {
        "entity_ids": args.entity_ids,
        "matching_attributes": matching_attributes,
        "conflicting_attributes": conflicting_attributes,
        "missing_information": missing_information,
        "supporting_source_references": {
            e.entity_id: [s.model_dump(mode="json") for s in e.source_references]
            for e in selected
        },
    }


def _propose_entity_relationship(
    ctx: ToolContext, args: ProposeEntityRelationshipInput
) -> dict[str, Any]:
    entity_ids = {e.entity_id for e in ctx.intake.entities}
    if args.source_entity_id not in entity_ids:
        raise ToolExecutionError(f"Source entity '{args.source_entity_id}' not found.")
    if args.target_entity_id not in entity_ids:
        raise ToolExecutionError(f"Target entity '{args.target_entity_id}' not found.")

    proposal = {
        "source_entity_id": args.source_entity_id,
        "target_entity_id": args.target_entity_id,
        "relationship_type": args.relationship_type,
        "supporting_evidence_ids": args.supporting_evidence_ids,
        "rationale": args.rationale,
        "uncertainty_status": args.uncertainty_status.value,
    }
    ctx.proposed_entity_relationships.append(proposal)
    return {
        "status": "RECORDED_PROPOSAL",
        "note": "Original entity records preserved without merging. Use create_graph_relationship to persist into the Evidence Graph.",
        "proposal": proposal,
    }


def register_entity_tools(registry: ToolRegistry) -> None:
    """Register Group B entity resolution tools."""
    registry.register(
        ToolSpec(
            name="search_entities",
            description="Search for potentially matching business entities by name, phone, UPI ID, or attributes.",
            permission=ToolPermission.READ,
            input_model=SearchEntitiesInput,
            handler=_search_entities,
        )
    )
    registry.register(
        ToolSpec(
            name="compare_entities",
            description="Compare two or more entity candidates to inspect matching, conflicting, and missing attributes.",
            permission=ToolPermission.READ,
            input_model=CompareEntitiesInput,
            handler=_compare_entities,
        )
    )
    registry.register(
        ToolSpec(
            name="propose_entity_relationship",
            description="Record a proposed entity identity relationship or candidate match without merging original records.",
            permission=ToolPermission.WRITE,
            input_model=ProposeEntityRelationshipInput,
            handler=_propose_entity_relationship,
        )
    )
