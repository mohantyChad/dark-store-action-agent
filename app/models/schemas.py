from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class IssueType(str, Enum):
    OUT_OF_STOCK = "OUT_OF_STOCK"
    DAMAGED_BATCH = "DAMAGED_BATCH"
    NEAR_EXPIRY = "NEAR_EXPIRY"


class ActionStatus(str, Enum):
    STAGED = "STAGED"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class FloorAnalyzeRequest(BaseModel):
    transcript: str = Field(..., min_length=2, description="Code-mixed regional or English floor speech")
    language_hint: str = Field(default="hinglish", description="hinglish | kanglish | tanglish | english")
    promo_code: Optional[str] = Field(default=None, description="Active order promo, e.g. BOGO")
    image_base64: Optional[str] = Field(default=None, description="Optional shelf/damage photo in base64")
    picker_id: str = Field(default="PKR-102")


class ParsedFloorIntent(BaseModel):
    sku_query: str
    issue_type: IssueType
    quantity: int = 1
    detected_language: str
    confidence: float
    used_gemini_live: bool = False


class StagedActionProposal(BaseModel):
    action_id: str
    sku_id: str
    sku_name: str
    issue_type: IssueType
    sop_id: str
    sop_title: str
    proposed_substitute_sku: Optional[str] = None
    proposed_substitute_name: Optional[str] = None
    substitute_qty: int = 0
    guardrail_notes: List[str] = Field(default_factory=list)
    spoken_reply: str
    english_audit_summary: str
    status: ActionStatus = ActionStatus.STAGED


class FloorAnalyzeResponse(BaseModel):
    intent: ParsedFloorIntent
    proposal: StagedActionProposal


class ActionConfirmRequest(BaseModel):
    action_id: str
    picker_id: str = "PKR-102"
    voice_confirmation: str = "Confirm"


class ActionConfirmResponse(BaseModel):
    action_id: str
    status: ActionStatus
    ticket_id: Optional[str] = None
    ticket_type: Optional[str] = None
    message: str


class CockpitSnapshot(BaseModel):
    store_id: str
    store_name: str
    kpis: dict
    inventory: List[dict]
    tickets: List[dict]
