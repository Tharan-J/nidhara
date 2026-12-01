"""Deterministic Evidence Classification Policy Service.

Enforces Nidhara's T1-T4 operational evidence classification policy.
The LLM interprets source characteristics and proposes classifications;
this service validates and enforces the final classification.
"""

from app.schemas.evidence import (
    ClassificationDecision,
    EvidenceClassification,
    SourceOriginType,
    SourceReference,
)

_T1_ORIGINS = {
    SourceOriginType.ACCOUNT_AGGREGATOR,
    SourceOriginType.DIGILOCKER,
    SourceOriginType.GOVERNMENT_REGISTRY,
    SourceOriginType.BANK_API,
}


class EvidenceClassificationPolicyService:
    """Deterministic policy engine for T1-T4 evidence classifications."""

    def evaluate(
        self,
        source_references: list[SourceReference],
        proposed_classification: EvidenceClassification | None = None,
        is_relationship: bool = False,
    ) -> ClassificationDecision:
        """Evaluate source references and return the policy-enforced classification."""
        if not source_references:
            return ClassificationDecision(
                classification=EvidenceClassification.REQUIRES_REVIEW,
                reason="No source references provided; cannot determine classification.",
                policy_rule_applied="NO_SOURCES_REQUIRES_REVIEW",
                requires_review=True,
            )

        distinct_source_ids = {ref.source_id for ref in source_references}
        origins = {ref.source_origin for ref in source_references}

        # Check T1: authenticated authoritative source
        has_authenticated_t1 = any(
            ref.is_authenticated and ref.source_origin in _T1_ORIGINS
            for ref in source_references
        )

        # Check T2: independent third-party confirmation
        has_t2 = SourceOriginType.THIRD_PARTY_CONFIRMED in origins

        # Check T3: multiple distinct internal/supporting sources (not duplicates of same source_id)
        non_owner_distinct_sources = {
            ref.source_id
            for ref in source_references
            if ref.source_origin != SourceOriginType.OWNER_DECLARED
        }
        has_t3 = len(non_owner_distinct_sources) >= 2 or (
            is_relationship and len(distinct_source_ids) >= 2
            and not origins.issubset({SourceOriginType.OWNER_DECLARED})
        )

        # Determine maximum permitted tier from actual source characteristics
        if has_authenticated_t1 and not is_relationship:
            permitted = EvidenceClassification.T1
            rule = "T1_AUTHENTICATED_AUTHORITATIVE_SOURCE"
        elif has_t2:
            permitted = EvidenceClassification.T2
            rule = "T2_INDEPENDENT_THIRD_PARTY_CONFIRMED"
        elif has_authenticated_t1 and is_relationship and len(distinct_source_ids) >= 2:
            permitted = EvidenceClassification.T3
            rule = "T3_CORROBORATED_WITH_AUTHENTICATED_SOURCE"
        elif has_t3:
            permitted = EvidenceClassification.T3
            rule = "T3_INTERNALLY_CORROBORATED_DISTINCT_SOURCES"
        elif origins == {SourceOriginType.OWNER_DECLARED}:
            permitted = EvidenceClassification.T4
            rule = "T4_OWNER_DECLARED_ONLY"
        elif SourceOriginType.USER_UPLOADED_DOCUMENT in origins and len(distinct_source_ids) == 1:
            # Single unauthenticated user-uploaded document cannot be T1 or T3
            if proposed_classification == EvidenceClassification.T1:
                return ClassificationDecision(
                    classification=EvidenceClassification.T4,
                    reason=(
                        "User-uploaded document without source authentication cannot be "
                        "classified as T1; downgraded to T4."
                    ),
                    policy_rule_applied="DOWNGRADE_UNAUTHENTICATED_UPLOAD_FROM_T1",
                    requires_review=True,
                )
            permitted = EvidenceClassification.T4
            rule = "T4_SINGLE_UNAUTHENTICATED_UPLOAD"
        elif origins == {SourceOriginType.UNKNOWN}:
            return ClassificationDecision(
                classification=EvidenceClassification.REQUIRES_REVIEW,
                reason="Source origin is UNKNOWN; marked as REQUIRES_REVIEW.",
                policy_rule_applied="UNKNOWN_ORIGIN_REQUIRES_REVIEW",
                requires_review=True,
            )
        else:
            permitted = EvidenceClassification.T4
            rule = "T4_DEFAULT_UNCORROBORATED"

        # Enforce that proposed classification cannot exceed permitted tier
        tier_rank = {
            EvidenceClassification.T1: 1,
            EvidenceClassification.T2: 2,
            EvidenceClassification.T3: 3,
            EvidenceClassification.T4: 4,
            EvidenceClassification.REQUIRES_REVIEW: 5,
        }

        if proposed_classification and proposed_classification != EvidenceClassification.REQUIRES_REVIEW:
            if tier_rank[proposed_classification] < tier_rank[permitted]:
                return ClassificationDecision(
                    classification=permitted,
                    reason=(
                        f"Proposed classification {proposed_classification.value} exceeds "
                        f"policy-permitted tier {permitted.value} ({rule}); enforced {permitted.value}."
                    ),
                    policy_rule_applied=f"CAPPED_TO_{rule}",
                    requires_review=False,
                )
            return ClassificationDecision(
                classification=proposed_classification,
                reason=f"Proposed classification {proposed_classification.value} complies with {rule}.",
                policy_rule_applied=rule,
                requires_review=False,
            )

        return ClassificationDecision(
            classification=permitted,
            reason=f"Assigned {permitted.value} under policy rule {rule}.",
            policy_rule_applied=rule,
            requires_review=(permitted == EvidenceClassification.REQUIRES_REVIEW),
        )
