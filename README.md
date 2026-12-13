# Dark-Store & Retail Floor Action Agent (Team: Defenders of Gemini)

A voice-first, multimodal co-pilot for quick-commerce dark stores that bridges **regional/code-mixed floor speech** (Hinglish, Kanglish, Tanglish), **English SOP wikis**, and **idempotent WMS/ERP inventory actions**.

## Architecture
- **Floor Edge UI (`app/static/index.html`)**: Split-screen hackathon demo featuring a hands-free **Picker Mobile Co-Pilot** (Web Speech API + 1-click floor presets + voice confirmation) and a real-time **Store Manager Cockpit**.
- **Multimodal NLU (`app/services/gemini_adapter.py`)**: Calls **Gemini 2.5 Flash** (text/audio + shelf photo) when `GEMINI_API_KEY` is set, with an automatic deterministic code-mixed fallback for offline demos.
- **English SOP Retriever (`app/services/sop_rag.py`)**: Grounded lookup across internal planogram, cold-chain expiry, and promo exception rules.
- **Deterministic Policy Engine (`app/services/policy_engine.py`)**: Enforces dietary parity, pack-size substitution math, and BOGO promo guardrails before staging any database mutation.
- **Two-Phase Action Executor (`app/services/action_executor.py`)**: `Stage -> Voice Confirm -> Idempotent WMS Commit` (prevents duplicate stock deductions and logs English audit tickets).

## Quickstart
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Open `http://localhost:8000` for the split-screen demo UI, or `http://localhost:8000/docs` for the interactive OpenAPI spec.

## Run Automated Tests
```bash
python3 -m unittest discover -s tests -v
```
