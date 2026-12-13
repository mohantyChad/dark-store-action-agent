from typing import Optional
from app.db.database import db_session
from app.models.schemas import IssueType


class SopRetriever:
    """Retrieves the authoritative English SOP rule for a given category & issue type."""

    def retrieve(
        self,
        category: str,
        issue_type: IssueType,
        db_path: Optional[str] = None,
    ) -> dict:
        with db_session(db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM sop_rules
                WHERE category = ? AND issue_type = ?
                LIMIT 1
                """,
                (category, issue_type.value),
            ).fetchone()

            if not row:
                row = conn.execute(
                    """
                    SELECT * FROM sop_rules
                    WHERE issue_type = ?
                    LIMIT 1
                    """,
                    (issue_type.value,),
                ).fetchone()

            if not row:
                row = conn.execute("SELECT * FROM sop_rules WHERE sop_id = 'SOP-GEN-00'").fetchone()

            return dict(row)
