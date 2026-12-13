import json
import re
from typing import Optional
import httpx
from app.config import settings
from app.models.schemas import IssueType, ParsedFloorIntent


class GeminiMultimodalAdapter:
    """
    Multimodal NLU adapter:
    - Uses Gemini 2.5 Flash REST API when GEMINI_API_KEY is present (supports audio/text + shelf photo).
    - Falls back to deterministic Code-Mixed Floor NLU (Hinglish/Kanglish/Tanglish/English) offline.
    """

    SYSTEM_PROMPT = (
        "You are a dark-store retail floor parser. Extract JSON with keys: "
        "sku_query (string), issue_type (OUT_OF_STOCK | DAMAGED_BATCH | NEAR_EXPIRY), "
        "quantity (int), detected_language (string), confidence (float 0-1). "
        "Return ONLY valid JSON."
    )

    async def parse_floor_input(
        self,
        transcript: str,
        language_hint: str = "hinglish",
        image_base64: Optional[str] = None,
    ) -> ParsedFloorIntent:
        if settings.gemini_api_key:
            try:
                return await self._call_gemini_api(transcript, language_hint, image_base64)
            except Exception:
                # Graceful fallback to local deterministic parser if network/API fails
                pass

        return self._offline_codemixed_parse(transcript, language_hint)

    async def _call_gemini_api(
        self,
        transcript: str,
        language_hint: str,
        image_base64: Optional[str],
    ) -> ParsedFloorIntent:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
        )
        parts = [{"text": f"{self.SYSTEM_PROMPT}\nLanguage hint: {language_hint}\nFloor speech: {transcript}"}]
        if image_base64:
            cleaned = image_base64.split(",")[-1]
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": cleaned}})

        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
        }
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(raw_text)
        return ParsedFloorIntent(
            sku_query=parsed["sku_query"],
            issue_type=IssueType(parsed["issue_type"]),
            quantity=int(parsed.get("quantity", 1)),
            detected_language=parsed.get("detected_language", language_hint),
            confidence=float(parsed.get("confidence", 0.94)),
            used_gemini_live=True,
        )

    def _offline_codemixed_parse(self, transcript: str, language_hint: str) -> ParsedFloorIntent:
        text = transcript.lower()

        # Issue classification across Hinglish / Kanglish / Tanglish / English
        if any(k in text for k in ["phata", "phat", "damaged", "damage", "leak", "toot", "broken", "torn", "kharab"]):
            issue_type = IssueType.DAMAGED_BATCH
        elif any(k in text for k in ["expiry", "expire", "expired", "aaj ki", "today", "date"]):
            issue_type = IssueType.NEAR_EXPIRY
        else:
            issue_type = IssueType.OUT_OF_STOCK

        # Quantity extraction (defaults to 1)
        qty_match = re.search(r"\b(\d+)\s*(?:packet|pack|pcs|piece|unit|units)?\b", text)
        qty = 1
        if qty_match and qty_match.group(1) not in {"100", "50", "90", "180", "500", "55"}:
            qty = max(1, min(10, int(qty_match.group(1))))

        # SKU query normalization
        if "amul" in text or "butter" in text:
            sku_query = "Amul Butter 100g"
        elif "lay" in text or "chips" in text or "salted" in text:
            sku_query = "Lay's Classic Salted 50g"
        elif "epigamia" in text or "yogurt" in text or "curd" in text:
            sku_query = "Epigamia Greek Yogurt 90g"
        elif "nandini" in text or "milk" in text or "doodh" in text:
            sku_query = "Nandini GoodLife Milk 500ml"
        else:
            sku_query = transcript.strip()[:60]

        detected_lang = language_hint
        if any(w in text for w in ["phata", "hai", "kya", "khaali", "aaj", "du", "karu"]):
            detected_lang = "hinglish"
        elif any(w in text for w in ["illa", "beeku", "yenu"]):
            detected_lang = "kanglish"

        return ParsedFloorIntent(
            sku_query=sku_query,
            issue_type=issue_type,
            quantity=qty,
            detected_language=detected_lang,
            confidence=0.92,
            used_gemini_live=False,
        )
