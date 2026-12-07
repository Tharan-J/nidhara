"""Idempotent CSV validator and importer for Nidhara government scheme catalogue."""

import argparse
import csv
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import SchemeCatalogueRecord
from app.db.session import SessionLocal

_REQUIRED_COLUMNS = {
    "scheme_code",
    "scheme_name",
    "government_level",
    "implementing_agency",
    "scheme_type",
    "geography",
    "eligible_sectors",
    "business_stage",
    "beneficiary_type",
    "collateral_rule",
    "who_applies",
    "eligibility_rules_json",
    "official_source_url",
    "source_status",
    "researched_on",
    "catalogue_version",
}


def _clean_text(val: Any) -> str:
    return str(val or "").replace("\u200b", "").strip()


def _parse_decimal(raw: str) -> Decimal | None:
    cleaned = _clean_text(raw)
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None


def _parse_rate_range(raw: str) -> tuple[Decimal | None, Decimal | None]:
    cleaned = _clean_text(raw)
    if not cleaned:
        return None, None
    single = _parse_decimal(cleaned)
    if single is not None:
        return single, single
    m = re.match(r"^(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)", cleaned)
    if m:
        return Decimal(m.group(1)), Decimal(m.group(2))
    return None, None


@dataclass
class SchemeImportReport:
    total_rows: int = 0
    inserted: int = 0
    updated: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def validate_and_import_scheme_csv(db: Session, csv_path: Path) -> SchemeImportReport:
    """Validate CSV structure/JSON fields and idempotently upsert rows into scheme_catalogue."""
    report = SchemeImportReport()
    if not csv_path.exists():
        raise FileNotFoundError(f"Scheme CSV not found: {csv_path}")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("Scheme CSV has no header row.")
        missing_cols = _REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing_cols:
            raise ValueError(f"Scheme CSV missing required columns: {sorted(missing_cols)}")

        for row_num, raw_row in enumerate(reader, start=2):
            report.total_rows += 1
            code = _clean_text(raw_row.get("scheme_code"))
            if not code:
                report.errors.append(f"Row {row_num}: missing scheme_code")
                continue

            # Validate JSON columns
            rules_raw = _clean_text(raw_row.get("eligibility_rules_json"))
            try:
                rules_json = json.loads(rules_raw) if rules_raw else []
                if not isinstance(rules_json, list):
                    raise ValueError("eligibility_rules_json must be a JSON list")
            except Exception as exc:
                report.errors.append(f"Row {row_num} ({code}): malformed eligibility_rules_json: {exc}")
                continue

            limits_raw = _clean_text(raw_row.get("project_cost_limits_json"))
            try:
                limits_json = json.loads(limits_raw) if limits_raw else {}
                if not isinstance(limits_json, dict):
                    raise ValueError("project_cost_limits_json must be a JSON object")
            except Exception as exc:
                report.errors.append(f"Row {row_num} ({code}): malformed project_cost_limits_json: {exc}")
                continue

            credit_raw = _clean_text(raw_row.get("credit_facility_max_inr"))
            credit_num = _parse_decimal(credit_raw)
            if credit_raw and credit_num is None:
                report.warnings.append(f"{code}: non-numeric credit_facility_max_inr preserved in raw column ('{credit_raw}')")

            sub_raw = _clean_text(raw_row.get("subsidy_rate_pct"))
            sub_min, sub_max = _parse_rate_range(sub_raw)
            if sub_raw and sub_min is None:
                report.warnings.append(f"{code}: descriptive subsidy_rate_pct preserved in raw column ('{sub_raw}')")

            int_raw = _clean_text(raw_row.get("interest_subvention_pct"))
            int_num = _parse_decimal(int_raw)
            if int_raw and int_num is None:
                report.warnings.append(f"{code}: descriptive interest_subvention_pct preserved in raw column ('{int_raw}')")

            existing = db.scalar(
                select(SchemeCatalogueRecord).where(SchemeCatalogueRecord.scheme_code == code)
            )
            payload = dict(
                scheme_code=code,
                scheme_name=_clean_text(raw_row.get("scheme_name")),
                government_level=_clean_text(raw_row.get("government_level")).upper(),
                implementing_agency=_clean_text(raw_row.get("implementing_agency")),
                scheme_type=_clean_text(raw_row.get("scheme_type")),
                geography=_clean_text(raw_row.get("geography")),
                eligible_sectors=_clean_text(raw_row.get("eligible_sectors")),
                business_stage=_clean_text(raw_row.get("business_stage")),
                beneficiary_type=_clean_text(raw_row.get("beneficiary_type")),
                project_cost_min_inr=_parse_decimal(raw_row.get("project_cost_min_inr", "")),
                project_cost_max_inr=_parse_decimal(raw_row.get("project_cost_max_inr", "")),
                credit_facility_max_inr=credit_num,
                credit_facility_max_raw=credit_raw or None,
                subsidy_rate_min_pct=sub_min,
                subsidy_rate_max_pct=sub_max,
                subsidy_rate_raw=sub_raw or None,
                subsidy_cap_inr=_parse_decimal(raw_row.get("subsidy_cap_inr", "")),
                interest_subvention_pct=int_num,
                interest_subvention_raw=int_raw or None,
                collateral_rule=_clean_text(raw_row.get("collateral_rule")),
                who_applies=_clean_text(raw_row.get("who_applies")),
                application_procedure=_clean_text(raw_row.get("who_applies")),
                eligibility_rules_json=rules_json,
                project_cost_limits_json=limits_json,
                required_documents_json=[],
                official_source_url=_clean_text(raw_row.get("official_source_url")),
                supporting_source_url=_clean_text(raw_row.get("supporting_source_url")) or None,
                source_notes=_clean_text(raw_row.get("source_notes")),
                source_status=_clean_text(raw_row.get("source_status")),
                review_required=_clean_text(raw_row.get("review_required")),
                researched_on=_clean_text(raw_row.get("researched_on")),
                catalogue_version=_clean_text(raw_row.get("catalogue_version")),
                rule_version=_clean_text(raw_row.get("catalogue_version")) or "seed-0.1",
                is_active=True,
            )

            if existing is None:
                db.add(SchemeCatalogueRecord(**payload))
                report.inserted += 1
            else:
                for k, v in payload.items():
                    setattr(existing, k, v)
                report.updated += 1

    db.commit()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Nidhara scheme catalogue CSV into PostgreSQL.")
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path(__file__).resolve().parents[3] / "nidhara_scheme_seed_catalogue.csv",
        help="Path to scheme CSV file",
    )
    args = parser.parse_args()
    db = SessionLocal()
    try:
        res = validate_and_import_scheme_csv(db, args.csv)
        print(
            json.dumps(
                {
                    "total_rows": res.total_rows,
                    "inserted": res.inserted,
                    "updated": res.updated,
                    "warnings": res.warnings,
                    "errors": res.errors,
                },
                indent=2,
            )
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
