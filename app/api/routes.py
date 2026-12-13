from fastapi import APIRouter, HTTPException
from app.config import settings
from app.db.database import db_session
from app.db.seed import reset_and_seed
from app.models.schemas import (
    ActionConfirmRequest,
    ActionConfirmResponse,
    CockpitSnapshot,
    FloorAnalyzeRequest,
    FloorAnalyzeResponse,
)
from app.services.action_executor import ActionExecutor
from app.services.gemini_adapter import GeminiMultimodalAdapter
from app.services.policy_engine import PolicyGuardrailEngine

router = APIRouter(prefix="/api/v1", tags=["floor-agent"])

gemini_adapter = GeminiMultimodalAdapter()
policy_engine = PolicyGuardrailEngine()
action_executor = ActionExecutor()


@router.post("/floor/analyze", response_model=FloorAnalyzeResponse)
async def analyze_floor_request(payload: FloorAnalyzeRequest):
    intent = await gemini_adapter.parse_floor_input(
        transcript=payload.transcript,
        language_hint=payload.language_hint,
        image_base64=payload.image_base64,
    )
    try:
        proposal = policy_engine.evaluate(intent, promo_code=payload.promo_code)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    action_executor.stage(proposal, quantity=intent.quantity)
    return FloorAnalyzeResponse(intent=intent, proposal=proposal)


@router.post("/floor/confirm", response_model=ActionConfirmResponse)
def confirm_floor_action(payload: ActionConfirmRequest):
    try:
        return action_executor.confirm(action_id=payload.action_id, picker_id=payload.picker_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/floor/cancel", response_model=ActionConfirmResponse)
def cancel_floor_action(payload: ActionConfirmRequest):
    try:
        return action_executor.cancel(action_id=payload.action_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/cockpit", response_model=CockpitSnapshot)
def get_cockpit_snapshot():
    with db_session() as conn:
        metrics_row = dict(conn.execute("SELECT * FROM store_metrics WHERE id = 1").fetchone())
        fill_rate = round(
            (metrics_row["orders_fulfilled"] / max(1, metrics_row["orders_total"])) * 100,
            1,
        )
        metrics_row["fill_rate_pct"] = fill_rate

        inventory = [
            dict(r)
            for r in conn.execute(
                "SELECT sku_id, name, category, price_inr, stock_qty, bin_location, promo_eligible FROM skus ORDER BY bin_location ASC"
            ).fetchall()
        ]
        tickets = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM tickets ORDER BY created_at DESC LIMIT 20"
            ).fetchall()
        ]

    return CockpitSnapshot(
        store_id=settings.store_id,
        store_name=settings.store_name,
        kpis=metrics_row,
        inventory=inventory,
        tickets=tickets,
    )


@router.post("/demo/reset")
def reset_demo_state():
    reset_and_seed()
    return {"status": "ok", "message": "Demo database reset to initial state."}
