from datetime import datetime, timezone
from typing import Optional
import uuid
from app.db.database import db_session
from app.models.schemas import (
    ActionConfirmResponse,
    ActionStatus,
    IssueType,
    StagedActionProposal,
)


class ActionExecutor:
    """Two-phase commit executor: Stage -> Voice Confirm -> Idempotent WMS Mutation."""

    def stage(self, proposal: StagedActionProposal, quantity: int = 1, db_path: Optional[str] = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with db_session(db_path) as conn:
            conn.execute(
                """
                INSERT INTO staged_actions
                (action_id, sku_id, issue_type, quantity, sop_id, substitute_sku_id, substitute_qty, english_summary, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal.action_id,
                    proposal.sku_id,
                    proposal.issue_type.value,
                    quantity,
                    proposal.sop_id,
                    proposal.proposed_substitute_sku,
                    proposal.substitute_qty,
                    proposal.english_audit_summary,
                    ActionStatus.STAGED.value,
                    now,
                ),
            )

    def confirm(self, action_id: str, picker_id: str, db_path: Optional[str] = None) -> ActionConfirmResponse:
        now = datetime.now(timezone.utc).isoformat()
        with db_session(db_path) as conn:
            row = conn.execute(
                "SELECT * FROM staged_actions WHERE action_id = ?",
                (action_id,),
            ).fetchone()
            if not row:
                raise ValueError(f"Staged action {action_id} not found")

            action = dict(row)
            # Idempotency check: prevent duplicate stock deduction
            if action["status"] == ActionStatus.CONFIRMED.value:
                return ActionConfirmResponse(
                    action_id=action_id,
                    status=ActionStatus.CONFIRMED,
                    message="Action already confirmed and committed (idempotent).",
                )
            if action["status"] == ActionStatus.CANCELLED.value:
                raise ValueError(f"Action {action_id} was already cancelled")

            # 1. Deduct damaged/expired units from primary SKU if > 0
            if action["issue_type"] in (IssueType.DAMAGED_BATCH.value, IssueType.NEAR_EXPIRY.value):
                conn.execute(
                    "UPDATE skus SET stock_qty = MAX(0, stock_qty - ?) WHERE sku_id = ?",
                    (action["quantity"], action["sku_id"]),
                )

            # 2. Deduct substitute stock if approved substitute was issued
            if action["substitute_sku_id"] and action["substitute_qty"] > 0:
                conn.execute(
                    "UPDATE skus SET stock_qty = MAX(0, stock_qty - ?) WHERE sku_id = ?",
                    (action["substitute_qty"], action["substitute_sku_id"]),
                )

            # 3. Create structured English WMS ticket
            if action["issue_type"] in (IssueType.DAMAGED_BATCH.value, IssueType.NEAR_EXPIRY.value):
                ticket_type = "SHRINKAGE"
                prefix = "SHK"
            else:
                ticket_type = "REPLENISHMENT"
                prefix = "RST"

            ticket_id = f"#{prefix}-{uuid.uuid4().hex[:4].upper()}"
            conn.execute(
                """
                INSERT INTO tickets (ticket_id, ticket_type, sku_id, sop_id, summary, picker_id, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ticket_id,
                    ticket_type,
                    action["sku_id"],
                    action["sop_id"],
                    action["english_summary"],
                    picker_id,
                    "OPEN",
                    now,
                ),
            )

            # 4. Update staged action status & store KPIs
            conn.execute(
                "UPDATE staged_actions SET status = ? WHERE action_id = ?",
                (ActionStatus.CONFIRMED.value, action_id),
            )

            fulfilled_delta = 1 if action["substitute_sku_id"] else 0
            shrinkage_delta = 1 if ticket_type == "SHRINKAGE" else 0
            conn.execute(
                """
                UPDATE store_metrics
                SET orders_fulfilled = orders_fulfilled + ?,
                    seconds_saved = seconds_saved + 45,
                    exceptions_resolved = exceptions_resolved + 1,
                    shrinkage_logged = shrinkage_logged + ?
                WHERE id = 1
                """,
                (fulfilled_delta, shrinkage_delta),
            )

            return ActionConfirmResponse(
                action_id=action_id,
                status=ActionStatus.CONFIRMED,
                ticket_id=ticket_id,
                ticket_type=ticket_type,
                message=f"Confirmed: Inventory updated & {ticket_type} ticket {ticket_id} logged.",
            )

    def cancel(self, action_id: str, db_path: Optional[str] = None) -> ActionConfirmResponse:
        with db_session(db_path) as conn:
            row = conn.execute(
                "SELECT * FROM staged_actions WHERE action_id = ?",
                (action_id,),
            ).fetchone()
            if not row:
                raise ValueError(f"Staged action {action_id} not found")
            if row["status"] == ActionStatus.CONFIRMED.value:
                raise ValueError("Cannot cancel an already confirmed action")

            conn.execute(
                "UPDATE staged_actions SET status = ? WHERE action_id = ?",
                (ActionStatus.CANCELLED.value, action_id),
            )
            return ActionConfirmResponse(
                action_id=action_id,
                status=ActionStatus.CANCELLED,
                message="Action cancelled. No inventory changes were committed.",
            )
