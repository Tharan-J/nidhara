"""PostgreSQL-backed SchemeRepository for Scheme Intelligence Engine."""

from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import SchemeCatalogueRecord


class SchemeRepository:
    """Read-only repository retrieving government schemes and rules from PostgreSQL."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_active_schemes(self) -> list[SchemeCatalogueRecord]:
        """Return all active schemes ordered by government_level and scheme_code."""
        return list(
            self.db.scalars(
                select(SchemeCatalogueRecord)
                .where(SchemeCatalogueRecord.is_active.is_(True))
                .order_by(SchemeCatalogueRecord.government_level.asc(), SchemeCatalogueRecord.scheme_code.asc())
            )
        )

    def get_scheme_by_code(self, scheme_code: str) -> SchemeCatalogueRecord | None:
        """Retrieve a single scheme by its unique scheme_code."""
        return self.db.scalar(
            select(SchemeCatalogueRecord).where(SchemeCatalogueRecord.scheme_code == scheme_code)
        )

    def get_eligibility_rules(self, scheme_code: str) -> list[dict[str, Any]]:
        """Retrieve structured eligibility_rules_json for a scheme."""
        rec = self.get_scheme_by_code(scheme_code)
        return list(rec.eligibility_rules_json) if rec else []

    def filter_schemes(
        self,
        *,
        government_level: str | None = None,
        geography: str | None = None,
        business_activity: str | None = None,
    ) -> list[SchemeCatalogueRecord]:
        """Filter active schemes by government_level, geography, and optional business activity."""
        stmt = select(SchemeCatalogueRecord).where(SchemeCatalogueRecord.is_active.is_(True))
        if government_level:
            stmt = stmt.where(SchemeCatalogueRecord.government_level == government_level.upper())

        rows = list(self.db.scalars(stmt.order_by(SchemeCatalogueRecord.scheme_code.asc())))
        if geography:
            geo_l = geography.lower()
            rows = [
                r for r in rows
                if r.geography.lower() == "india" or r.geography.lower() in geo_l or geo_l in r.geography.lower()
            ]
        if business_activity:
            act_l = business_activity.lower()
            rows = [
                r for r in rows
                if act_l in r.eligible_sectors.lower()
                or "all" in r.eligible_sectors.lower()
                or "micro" in r.eligible_sectors.lower()
                or "manufacturing" in r.eligible_sectors.lower()
                or "service" in r.eligible_sectors.lower()
            ]
        return rows

    def get_source_and_version(self, scheme_code: str) -> dict[str, Any] | None:
        """Return official source URLs, verification date, and version metadata."""
        rec = self.get_scheme_by_code(scheme_code)
        if rec is None:
            return None
        return {
            "scheme_code": rec.scheme_code,
            "official_source_url": rec.official_source_url,
            "supporting_source_url": rec.supporting_source_url,
            "researched_on": rec.researched_on,
            "catalogue_version": rec.catalogue_version,
            "rule_version": rec.rule_version,
            "source_status": rec.source_status,
        }
