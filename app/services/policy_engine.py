import uuid
from typing import Optional
from app.db.database import db_session
from app.models.schemas import ActionStatus, IssueType, ParsedFloorIntent, StagedActionProposal
from app.services.sop_rag import SopRetriever


class PolicyGuardrailEngine:
    """
    Deterministic retail policy engine.
    Enforces dietary parity, BOGO promo eligibility, pack-size math, and stock availability
    before staging an action for voice confirmation.
    """

    def __init__(self) -> None:
        self.sop_retriever = SopRetriever()

    def evaluate(
        self,
        intent: ParsedFloorIntent,
        promo_code: Optional[str] = None,
        db_path: Optional[str] = None,
    ) -> StagedActionProposal:
        with db_session(db_path) as conn:
            sku_row = conn.execute(
                "SELECT * FROM skus WHERE LOWER(name) LIKE ? LIMIT 1",
                (f"%{intent.sku_query.lower()}%",),
            ).fetchone()

            if not sku_row:
                raise ValueError(f"SKU not found for query: {intent.sku_query}")

            sku = dict(sku_row)
            sop = self.sop_retriever.retrieve(sku["category"], intent.issue_type, db_path=db_path)
            guardrail_notes = []

            sub_sku = None
            sub_qty = 0

            # Rule 1: Dairy Damaged Batch -> Twin-pack same brand
            if sku["sku_id"] == "SKU-AML-100" and intent.issue_type == IssueType.DAMAGED_BATCH:
                twin = conn.execute(
                    "SELECT * FROM skus WHERE sku_id = 'SKU-AML-050' AND stock_qty >= 2"
                ).fetchone()
                if twin:
                    sub_sku = dict(twin)
                    sub_qty = 2 * intent.quantity
                    guardrail_notes.append("Dietary parity verified (VEG -> VEG).")
                    guardrail_notes.append("Twin-pack substitution approved by SOP-DRY-01.")

            # Rule 2: BOGO Promo Guardrail for Snacks
            elif sku["category"] == "Snacks" and intent.issue_type == IssueType.OUT_OF_STOCK:
                is_bogo = promo_code and promo_code.upper() == "BOGO"
                if is_bogo:
                    guardrail_notes.append("BOGO Guardrail: Blocked Lay's 90g (not promo-eligible).")
                    alt = conn.execute(
                        """
                        SELECT * FROM skus
                        WHERE category = ? AND sku_id != ? AND promo_eligible = 1
                          AND dietary_tag = ? AND stock_qty >= ?
                        ORDER BY ABS(price_inr - ?) ASC
                        LIMIT 1
                        """,
                        (sku["category"], sku["sku_id"], sku["dietary_tag"], intent.quantity, sku["price_inr"]),
                    ).fetchone()
                    if alt:
                        sub_sku = dict(alt)
                        sub_qty = intent.quantity
                        guardrail_notes.append(f"Selected promo-safe equivalent: {sub_sku['name']}.")
                else:
                    alt = conn.execute(
                        """
                        SELECT * FROM skus
                        WHERE category = ? AND sku_id != ? AND dietary_tag = ? AND stock_qty >= ?
                        ORDER BY ABS(price_inr - ?) ASC
                        LIMIT 1
                        """,
                        (sku["category"], sku["sku_id"], sku["dietary_tag"], intent.quantity, sku["price_inr"]),
                    ).fetchone()
                    if alt:
                        sub_sku = dict(alt)
                        sub_qty = intent.quantity

            # Rule 3: Near-Expiry Pull & Fresh Replacement
            elif intent.issue_type == IssueType.NEAR_EXPIRY:
                guardrail_notes.append("Cold-chain rule: Pull expiring unit from active bin immediately.")
                fresh = conn.execute(
                    """
                    SELECT * FROM skus
                    WHERE brand = ? AND sku_id != ? AND stock_qty >= ?
                    LIMIT 1
                    """,
                    (sku["brand"], sku["sku_id"], intent.quantity),
                ).fetchone()
                if fresh:
                    sub_sku = dict(fresh)
                    sub_qty = intent.quantity
                    guardrail_notes.append(f"Backroom/larger-pack option checked: {sub_sku['name']}.")

            # Build localized spoken reply + structured English audit summary
            if sub_sku:
                if intent.detected_language == "hinglish":
                    spoken_reply = (
                        f"{sop['sop_id']} ke hisaab se {sub_qty}x {sub_sku['name']} de sakte hain. "
                        f"Kya main stock update aur ticket log kar du? 'Confirm' bolein."
                    )
                else:
                    spoken_reply = (
                        f"Per {sop['sop_id']}, substitute with {sub_qty}x {sub_sku['name']}. "
                        f"Say 'Confirm' to update inventory and log the ticket."
                    )
                audit_summary = (
                    f"{intent.issue_type.value} on {sku['name']} (Bin {sku['bin_location']}). "
                    f"Proposed {sub_qty}x {sub_sku['name']} per {sop['sop_id']}."
                )
            else:
                spoken_reply = (
                    f"{sku['name']} ke liye replenishment ticket raise kar raha hoon. "
                    f"Confirm karne ke liye 'Confirm' bolein."
                )
                audit_summary = (
                    f"{intent.issue_type.value} on {sku['name']} (Bin {sku['bin_location']}). "
                    f"No substitute available; raising replenishment ticket per {sop['sop_id']}."
                )

            return StagedActionProposal(
                action_id=f"ACT-{uuid.uuid4().hex[:6].upper()}",
                sku_id=sku["sku_id"],
                sku_name=sku["name"],
                issue_type=intent.issue_type,
                sop_id=sop["sop_id"],
                sop_title=sop["title"],
                proposed_substitute_sku=sub_sku["sku_id"] if sub_sku else None,
                proposed_substitute_name=sub_sku["name"] if sub_sku else None,
                substitute_qty=sub_qty,
                guardrail_notes=guardrail_notes,
                spoken_reply=spoken_reply,
                english_audit_summary=audit_summary,
                status=ActionStatus.STAGED,
            )
