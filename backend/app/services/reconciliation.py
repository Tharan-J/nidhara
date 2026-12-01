"""Deterministic Transaction Reconciliation & Payment Allocation Service.

Validates monetary constraints, currency compatibility, remaining balances,
and prevents double-counting or over-allocation.
"""

from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AllocationValidationError
from app.db.models import TransactionAllocationRecord
from app.schemas.evidence import AllocationValidationResult
from app.schemas.intake import ExtractedFinancialRecord, IntakePackage


class TransactionReconciliationService:
    """Deterministic validation and persistence for payment-to-invoice allocations."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _find_record(
        self, intake: IntakePackage, record_id: str
    ) -> ExtractedFinancialRecord | None:
        for rec in intake.financial_records:
            if rec.record_id == record_id:
                return rec
        return None

    def _sum_existing_allocations(
        self,
        business_id: str,
        graph_version: str,
        *,
        transaction_id: str | None = None,
        invoice_id: str | None = None,
    ) -> Decimal:
        stmt = select(TransactionAllocationRecord).where(
            TransactionAllocationRecord.business_id == business_id,
            TransactionAllocationRecord.graph_version == graph_version,
            TransactionAllocationRecord.status != "REJECTED",
        )
        if transaction_id is not None:
            stmt = stmt.where(TransactionAllocationRecord.transaction_id == transaction_id)
        if invoice_id is not None:
            stmt = stmt.where(TransactionAllocationRecord.invoice_id == invoice_id)

        rows = self.db.scalars(stmt).all()
        return sum((Decimal(str(r.allocated_amount)) for r in rows), Decimal("0.00"))

    def validate_allocation(
        self,
        intake: IntakePackage,
        graph_version: str,
        transaction_id: str,
        invoice_id: str,
        proposed_allocation_amount: Decimal,
    ) -> AllocationValidationResult:
        """Validate monetary and currency constraints for a proposed allocation."""
        tx = self._find_record(intake, transaction_id)
        if tx is None:
            raise AllocationValidationError(
                f"Transaction '{transaction_id}' not found in IntakePackage for business '{intake.metadata.business_id}'."
            )
        if tx.record_type not in {"transaction", "receipt"}:
            raise AllocationValidationError(
                f"Record '{transaction_id}' has type '{tx.record_type}', expected 'transaction' or 'receipt'."
            )

        inv = self._find_record(intake, invoice_id)
        if inv is None:
            raise AllocationValidationError(
                f"Invoice/Order '{invoice_id}' not found in IntakePackage for business '{intake.metadata.business_id}'."
            )
        if inv.record_type not in {"invoice", "order"}:
            raise AllocationValidationError(
                f"Record '{invoice_id}' has type '{inv.record_type}', expected 'invoice' or 'order'."
            )

        warnings: list[str] = []
        if proposed_allocation_amount <= Decimal("0"):
            warnings.append("Proposed allocation amount must be strictly positive.")

        currency_compatible = tx.currency.upper() == inv.currency.upper()
        if not currency_compatible:
            warnings.append(
                f"Currency mismatch: transaction is {tx.currency}, invoice is {inv.currency}."
            )

        existing_tx_alloc = self._sum_existing_allocations(
            intake.metadata.business_id, graph_version, transaction_id=transaction_id
        )
        existing_inv_alloc = self._sum_existing_allocations(
            intake.metadata.business_id, graph_version, invoice_id=invoice_id
        )

        remaining_tx = tx.amount - existing_tx_alloc
        remaining_inv = inv.amount - existing_inv_alloc

        if proposed_allocation_amount > remaining_tx:
            warnings.append(
                f"Proposed allocation ({proposed_allocation_amount}) exceeds remaining transaction balance ({remaining_tx})."
            )
        if proposed_allocation_amount > remaining_inv:
            warnings.append(
                f"Proposed allocation ({proposed_allocation_amount}) exceeds remaining invoice balance ({remaining_inv})."
            )

        is_valid = (
            proposed_allocation_amount > Decimal("0")
            and currency_compatible
            and proposed_allocation_amount <= remaining_tx
            and proposed_allocation_amount <= remaining_inv
        )

        return AllocationValidationResult(
            is_valid=is_valid,
            transaction_id=transaction_id,
            invoice_id=invoice_id,
            proposed_allocation_amount=proposed_allocation_amount,
            currency_compatible=currency_compatible,
            transaction_currency=tx.currency,
            invoice_currency=inv.currency,
            transaction_amount=tx.amount,
            existing_transaction_allocations=existing_tx_alloc,
            remaining_transaction_balance=remaining_tx,
            invoice_amount=inv.amount,
            existing_invoice_allocations=existing_inv_alloc,
            remaining_invoice_balance=remaining_inv,
            warnings=warnings,
        )

    def record_allocation(
        self,
        business_id: str,
        graph_version: str,
        transaction_id: str,
        invoice_id: str,
        amount: Decimal,
        currency: str,
        status: str = "PROPOSED",
    ) -> TransactionAllocationRecord:
        """Persist a validated allocation in the deterministic ledger."""
        rec = TransactionAllocationRecord(
            business_id=business_id,
            graph_version=graph_version,
            transaction_id=transaction_id,
            invoice_id=invoice_id,
            allocated_amount=amount,
            currency=currency.upper(),
            status=status,
        )
        self.db.add(rec)
        self.db.flush()
        return rec

    def get_reconciliation_status(
        self,
        intake: IntakePackage,
        graph_version: str,
        record_id: str,
    ) -> dict:
        """Return existing allocations, related records, and remaining balances."""
        rec = self._find_record(intake, record_id)
        if rec is None:
            raise AllocationValidationError(
                f"Record '{record_id}' not found in IntakePackage."
            )

        business_id = intake.metadata.business_id
        if rec.record_type in {"transaction", "receipt"}:
            stmt = select(TransactionAllocationRecord).where(
                TransactionAllocationRecord.business_id == business_id,
                TransactionAllocationRecord.graph_version == graph_version,
                TransactionAllocationRecord.transaction_id == record_id,
            )
            allocs = self.db.scalars(stmt).all()
            allocated = sum((Decimal(str(a.allocated_amount)) for a in allocs), Decimal("0.00"))
            remaining = rec.amount - allocated
            state = (
                "UNMATCHED"
                if allocated == Decimal("0.00")
                else ("FULLY_ALLOCATED" if remaining == Decimal("0.00") else "PARTIALLY_ALLOCATED")
            )
            return {
                "record_id": record_id,
                "record_type": rec.record_type,
                "total_amount": str(rec.amount),
                "currency": rec.currency,
                "allocated_amount": str(allocated),
                "remaining_balance": str(remaining),
                "reconciliation_state": state,
                "allocations": [
                    {
                        "invoice_id": a.invoice_id,
                        "amount": str(a.allocated_amount),
                        "status": a.status,
                    }
                    for a in allocs
                ],
            }
        else:
            stmt = select(TransactionAllocationRecord).where(
                TransactionAllocationRecord.business_id == business_id,
                TransactionAllocationRecord.graph_version == graph_version,
                TransactionAllocationRecord.invoice_id == record_id,
            )
            allocs = self.db.scalars(stmt).all()
            allocated = sum((Decimal(str(a.allocated_amount)) for a in allocs), Decimal("0.00"))
            remaining = rec.amount - allocated
            state = (
                "UNPAID"
                if allocated == Decimal("0.00")
                else ("FULLY_SETTLED" if remaining == Decimal("0.00") else "PARTIALLY_SETTLED")
            )
            return {
                "record_id": record_id,
                "record_type": rec.record_type,
                "total_amount": str(rec.amount),
                "currency": rec.currency,
                "allocated_amount": str(allocated),
                "remaining_balance": str(remaining),
                "reconciliation_state": state,
                "allocations": [
                    {
                        "transaction_id": a.transaction_id,
                        "amount": str(a.allocated_amount),
                        "status": a.status,
                    }
                    for a in allocs
                ],
            }
