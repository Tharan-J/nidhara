import csv
import json
import logging
from pathlib import Path
from decimal import Decimal
from sqlalchemy.orm import Session
from app.db.models import Scheme
from app.core.config import settings

logger = logging.getLogger(__name__)


def _to_decimal(val: str | None):
    if val is None or val == "":
        return None
    return Decimal(str(val))


def seed_schemes_if_empty(db: Session) -> int:
    """Load nidhara_scheme_seed_catalogue.csv into schemes table if empty."""
    existing_count = db.query(Scheme).count()
    if existing_count > 0:
        logger.info("Schemes table already has %d rows; skipping seed.", existing_count)
        return 0

    csv_path = Path(settings.SEED_CSV_PATH)
    if not csv_path.exists():
        logger.warning("Seed CSV not found at %s; skipping seed.", csv_path)
        return 0

    inserted = 0
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rules = json.loads(row["eligibility_rules_json"])
            scheme = Scheme(
                scheme_code=row["scheme_code"],
                scheme_name=row["scheme_name"],
                government_level=row["government_level"],
                implementing_agency=row["implementing_agency"],
                scheme_type=row["scheme_type"],
                geography=row["geography"],
                eligible_sectors=row["eligible_sectors"],
                business_stage=row["business_stage"],
                beneficiary_type=row["beneficiary_type"],
                project_cost_min_inr=_to_decimal(row.get("project_cost_min_inr")),
                project_cost_max_inr=_to_decimal(row.get("project_cost_max_inr")),
                credit_facility_max_inr=_to_decimal(row.get("credit_facility_max_inr")),
                subsidy_rate_pct=_to_decimal(row.get("subsidy_rate_pct")),
                subsidy_cap_inr=_to_decimal(row.get("subsidy_cap_inr")),
                interest_subvention_pct=_to_decimal(row.get("interest_subvention_pct")),
                collateral_rule=row["collateral_rule"],
                who_applies=row["who_applies"],
                eligibility_rules_json=rules,
                official_source_url=row["official_source_url"],
                review_required=row["review_required"],
                catalogue_version=row["catalogue_version"],
            )
            db.add(scheme)
            inserted += 1
    db.commit()
    logger.info("Seeded %d schemes from %s.", inserted, csv_path)
    return inserted
