import unittest
from fastapi.testclient import TestClient
from app.main import app


class TestDarkStoreActionAgent(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.client.post("/api/v1/demo/reset")

    def test_healthcheck(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "healthy")

    def test_damaged_dairy_twin_pack_and_idempotency(self):
        # 1. Picker reports damaged Amul Butter 100g in Hinglish
        res = self.client.post(
            "/api/v1/floor/analyze",
            json={"transcript": "Amul Butter 100g packet phata hai, swap kya du?", "language_hint": "hinglish"},
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["intent"]["issue_type"], "DAMAGED_BATCH")
        self.assertEqual(data["proposal"]["proposed_substitute_sku"], "SKU-AML-050")
        self.assertEqual(data["proposal"]["substitute_qty"], 2)
        action_id = data["proposal"]["action_id"]

        # 2. Confirm action -> decrements 100g (2->1) and 50g (14->12), logs SHRINKAGE ticket
        confirm_res = self.client.post(
            "/api/v1/floor/confirm",
            json={"action_id": action_id, "picker_id": "PKR-102"},
        )
        self.assertEqual(confirm_res.status_code, 200)
        self.assertEqual(confirm_res.json()["ticket_type"], "SHRINKAGE")

        # 3. Idempotent re-confirm must NOT double-deduct stock
        reconfirm = self.client.post(
            "/api/v1/floor/confirm",
            json={"action_id": action_id, "picker_id": "PKR-102"},
        )
        self.assertEqual(reconfirm.status_code, 200)

        cockpit = self.client.get("/api/v1/cockpit").json()
        inv = {item["sku_id"]: item["stock_qty"] for item in cockpit["inventory"]}
        self.assertEqual(inv["SKU-AML-100"], 1)
        self.assertEqual(inv["SKU-AML-050"], 12)
        self.assertEqual(cockpit["kpis"]["exceptions_resolved"], 1)
        self.assertEqual(cockpit["kpis"]["shrinkage_logged"], 1)

    def test_bogo_promo_guardrail_blocks_non_promo_pack(self):
        res = self.client.post(
            "/api/v1/floor/analyze",
            json={
                "transcript": "Lays Classic Salted 50g shelf khaali hai",
                "language_hint": "hinglish",
                "promo_code": "BOGO",
            },
        )
        self.assertEqual(res.status_code, 200)
        proposal = res.json()["proposal"]
        self.assertEqual(proposal["sop_id"], "SOP-SNK-04")
        # Must NOT choose SKU-LAY-090 (promo_eligible=0), must choose Uncle Chipps
        self.assertEqual(proposal["proposed_substitute_sku"], "SKU-UNC-055")

    def test_cancel_action_does_not_mutate_inventory(self):
        res = self.client.post(
            "/api/v1/floor/analyze",
            json={"transcript": "Epigamia Greek Yogurt expiry aaj ki hai", "language_hint": "hinglish"},
        )
        self.assertEqual(res.status_code, 200)
        action_id = res.json()["proposal"]["action_id"]

        cancel_res = self.client.post(
            "/api/v1/floor/cancel",
            json={"action_id": action_id},
        )
        self.assertEqual(cancel_res.status_code, 200)
        self.assertEqual(cancel_res.json()["status"], "CANCELLED")

        cockpit = self.client.get("/api/v1/cockpit").json()
        self.assertEqual(cockpit["kpis"]["exceptions_resolved"], 0)
        self.assertEqual(len(cockpit["tickets"]), 0)


if __name__ == "__main__":
    unittest.main()
