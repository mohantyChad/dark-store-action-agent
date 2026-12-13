from app.db.database import db_session, init_db


def reset_and_seed(db_path: str | None = None) -> None:
    init_db(db_path)
    with db_session(db_path) as conn:
        conn.executescript(
            """
            DELETE FROM skus;
            DELETE FROM sop_rules;
            DELETE FROM staged_actions;
            DELETE FROM tickets;
            DELETE FROM store_metrics;
            """
        )

        skus = [
            ("SKU-AML-100", "Amul Butter 100g", "Amul", "Dairy", "100g", 58.0, 2, "B-14", "VEG", 1),
            ("SKU-AML-050", "Amul Butter 50g", "Amul", "Dairy", "50g", 30.0, 14, "B-14", "VEG", 1),
            ("SKU-LAY-050", "Lay's Classic Salted 50g", "Lay's", "Snacks", "50g", 20.0, 0, "A-03", "VEG", 1),
            ("SKU-LAY-090", "Lay's Classic Salted 90g", "Lay's", "Snacks", "90g", 40.0, 9, "A-03", "VEG", 0),
            ("SKU-UNC-055", "Uncle Chipps Spicy 55g", "Uncle Chipps", "Snacks", "55g", 20.0, 12, "A-04", "VEG", 1),
            ("SKU-EPG-090", "Epigamia Greek Yogurt 90g", "Epigamia", "Dairy", "90g", 60.0, 5, "C-02", "VEG", 1),
            ("SKU-EPG-180", "Epigamia Greek Yogurt 180g", "Epigamia", "Dairy", "180g", 110.0, 6, "C-02", "VEG", 1),
            ("SKU-NAN-500", "Nandini GoodLife Milk 500ml", "Nandini", "Dairy", "500ml", 28.0, 18, "C-01", "VEG", 1),
        ]
        conn.executemany(
            "INSERT INTO skus VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            skus,
        )

        sops = [
            (
                "SOP-DRY-01",
                "Dairy Damaged Batch & Twin-Pack Substitution",
                "Dairy",
                "DAMAGED_BATCH",
                "When a 100g butter pack is torn or damaged, mark damaged unit as shrinkage and substitute with 2x 50g packs of the same brand if stock >= 2.",
                1,
                0,
                "SHRINKAGE_AND_SUBSTITUTE",
            ),
            (
                "SOP-SNK-04",
                "Snacks Out-of-Stock & BOGO Promo Guardrail",
                "Snacks",
                "OUT_OF_STOCK",
                "For BOGO promo orders, never substitute a single larger pack that voids promo eligibility. Propose an equivalent-price promo-eligible brand in the same category and raise a replenishment ticket.",
                0,
                1,
                "REPLENISHMENT_AND_SUBSTITUTE",
            ),
            (
                "SOP-EXP-02",
                "Same-Day Expiry Cold-Chain Removal",
                "Dairy",
                "NEAR_EXPIRY",
                "Any chilled dairy SKU expiring today must be pulled from active picking bins immediately, logged as near-expiry shrinkage, and replaced from fresh backroom stock if available.",
                0,
                0,
                "SHRINKAGE_PULL",
            ),
            (
                "SOP-GEN-00",
                "Standard Out-of-Stock Replenishment Protocol",
                "General",
                "OUT_OF_STOCK",
                "Check same-brand pack variants within +/- 20% price delta. If unavailable, raise an immediate backroom replenishment ticket.",
                1,
                0,
                "REPLENISHMENT_AND_SUBSTITUTE",
            ),
        ]
        conn.executemany(
            "INSERT INTO sop_rules VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            sops,
        )

        conn.execute(
            "INSERT INTO store_metrics VALUES (1, 240, 224, 0, 0, 0)"
        )
