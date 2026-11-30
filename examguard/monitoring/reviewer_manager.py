
from datetime import datetime

from database import get_db


def get_session_summary(candidate_id, session_id):
    """
    Retrieve the review summary for one exam session.

    Includes the official integrity score, incidents,
    alerts, evidence metadata, and stored AI report.
    """

    connection = get_db()

    try:
        # 1. Get the official integrity score
        score = connection.execute("""
            SELECT
                integrity_score,
                risk_level,
                event_penalty,
                face_presence_ratio,
                computed_at
            FROM integrity_scores
            WHERE candidate_id = ?
              AND session_id = ?
        """, (
            candidate_id,
            session_id
        )).fetchone()

        # Sessions still in progress have no score yet; show them as pending.
        if score is None:
            score = {
                "integrity_score": None,
                "risk_level": "Pending",
                "event_penalty": None,
                "face_presence_ratio": None,
                "computed_at": None,
            }

        # Candidate + session details
        header = connection.execute("""
            SELECT
                c.id AS candidate_id,
                c.name AS candidate_name,
                c.email AS candidate_email,
                c.photo AS candidate_photo,
                es.status,
                es.started_at,
                es.submitted_at,
                es.score AS exam_score,
                es.total_questions
            FROM exam_sessions es
            JOIN candidates c ON c.id = es.candidate_id
            WHERE es.session_id = ?
              AND es.candidate_id = ?
        """, (session_id, candidate_id)).fetchone()

        if header is None:
            return None

        # Rule-engine flags
        flags = connection.execute("""
            SELECT event_type, reason, severity, event_time
            FROM suspicious_events
            WHERE candidate_id = ? AND session_id = ?
            ORDER BY event_time DESC
        """, (candidate_id, session_id)).fetchall()

        # Browser activity totals
        activity = connection.execute("""
            SELECT event_type, COUNT(*) AS total
            FROM browser_events
            WHERE candidate_id = ? AND session_id = ?
            GROUP BY event_type
            ORDER BY total DESC
        """, (candidate_id, session_id)).fetchall()

        # Face-absence intervals
        face_events = connection.execute("""
            SELECT event_type, started_at, ended_at, duration_seconds
            FROM face_events
            WHERE candidate_id = ? AND session_id = ?
            ORDER BY started_at
        """, (candidate_id, session_id)).fetchall()

        # Previous review decisions (newest first)
        reviews = connection.execute("""
            SELECT r.decision, r.notes, r.reviewed_at, i.name AS invigilator
            FROM session_reviews r
            JOIN invigilators i ON i.id = r.invigilator_id
            WHERE r.session_id = ?
            ORDER BY r.id DESC
        """, (session_id,)).fetchall()

        # 2. Get incident history
        incidents = connection.execute("""
            SELECT
                id,
                event_type,
                description,
                severity,
                event_time,
                created_at
            FROM incident_logs
            WHERE candidate_id = ?
              AND session_id = ?
            ORDER BY event_time DESC
        """, (
            candidate_id,
            session_id
        )).fetchall()

        # 3. Get alerts
        alerts = connection.execute("""
            SELECT
                id,
                alert_type,
                message,
                severity,
                status,
                created_at
            FROM alerts
            WHERE candidate_id = ?
              AND session_id = ?
            ORDER BY created_at DESC
        """, (
            candidate_id,
            session_id
        )).fetchall()

        # 4. Get evidence metadata (not the image bytes)
        evidence = connection.execute("""
            SELECT
                id,
                evidence_type,
                filename,
                mime_type,
                sha256_hash,
                created_at
            FROM evidence
            WHERE candidate_id = ?
              AND session_id = ?
            ORDER BY created_at DESC
        """, (
            candidate_id,
            session_id
        )).fetchall()

        # 5. Get the stored AI report
        ai_report = connection.execute("""
            SELECT
                id,
                report,
                created_at
            FROM ai_reports
            WHERE candidate_id = ?
              AND session_id = ?
            ORDER BY id DESC
            LIMIT 1
        """, (
            candidate_id,
            session_id
        )).fetchone()

        return {
            "candidate_id": candidate_id,
            "session_id": session_id,
            "header": dict(header),
            "flags": [dict(row) for row in flags],
            "activity": [dict(row) for row in activity],
            "face_events": [dict(row) for row in face_events],
            "reviews": [dict(row) for row in reviews],
            "integrity_score": dict(score),
            "incidents": [dict(row) for row in incidents],
            "alerts": [dict(row) for row in alerts],
            "evidence": [dict(row) for row in evidence],
            "ai_report": dict(ai_report) if ai_report else None
        }

    finally:
        connection.close()



# ------------------------------------------------------------
# INVIGILATOR DASHBOARD DATA
# ------------------------------------------------------------
def list_sessions_for_review(search="", risk="", status="", review=""):
    """
    One row per exam session for the invigilator dashboard.

    Optional filters (all case-insensitive):
        search : candidate name / email contains text
        risk   : Low | Medium | High | Pending
        status : in_progress | paused | submitted
        review : pending | reviewed
    """

    connection = get_db()

    try:
        rows = connection.execute("""
            SELECT
                es.session_id,
                es.candidate_id,
                c.name AS candidate_name,
                c.email AS candidate_email,
                c.photo AS candidate_photo,
                es.status,
                es.started_at,
                es.submitted_at,
                es.score AS exam_score,
                es.total_questions,
                s.integrity_score,
                s.risk_level,
                s.face_presence_ratio,
                (SELECT COUNT(*) FROM alerts a
                   WHERE a.session_id = es.session_id
                     AND a.status = 'open') AS open_alerts,
                (SELECT COUNT(*) FROM suspicious_events f
                   WHERE f.session_id = es.session_id) AS flags,
                (SELECT COUNT(*) FROM evidence e
                   WHERE e.session_id = es.session_id) AS evidence_count,
                (SELECT r.decision FROM session_reviews r
                   WHERE r.session_id = es.session_id
                   ORDER BY r.id DESC LIMIT 1) AS review_decision
            FROM exam_sessions es
            JOIN candidates c ON c.id = es.candidate_id
            LEFT JOIN integrity_scores s ON s.session_id = es.session_id
            ORDER BY es.started_at DESC
        """).fetchall()

    finally:
        connection.close()

    sessions = []

    for row in rows:
        row = dict(row)
        row["risk_level"] = row["risk_level"] or "Pending"
        sessions.append(row)

    stats = {
        "total": len(sessions),
        "live": sum(1 for r in sessions if r["status"] != "submitted"),
        "high_risk": sum(1 for r in sessions if r["risk_level"] == "High"),
        "open_alerts": sum(r["open_alerts"] for r in sessions),
        "awaiting_review": sum(
            1 for r in sessions
            if r["status"] == "submitted" and not r["review_decision"]
        ),
    }

    term = (search or "").strip().lower()

    def keep(r):
        if term and term not in r["candidate_name"].lower() \
                and term not in r["candidate_email"].lower():
            return False
        if risk and r["risk_level"].lower() != risk.lower():
            return False
        if status and r["status"] != status:
            return False
        if review == "pending" and r["review_decision"]:
            return False
        if review == "reviewed" and not r["review_decision"]:
            return False
        return True

    return [r for r in sessions if keep(r)], stats


REVIEW_DECISIONS = {
    "cleared": "Cleared — no misconduct",
    "warning": "Warning issued",
    "investigate": "Escalated for investigation",
    "misconduct": "Misconduct confirmed",
}


def save_review(invigilator_id, candidate_id, session_id, decision, notes):
    """Record an invigilator's decision for one candidate session."""

    if decision not in REVIEW_DECISIONS:
        raise ValueError("Invalid review decision")

    connection = get_db()

    try:
        exists = connection.execute("""
            SELECT id FROM exam_sessions
            WHERE session_id = ? AND candidate_id = ?
        """, (session_id, candidate_id)).fetchone()

        if exists is None:
            raise ValueError("Session not found")

        connection.execute("""
            INSERT INTO session_reviews
                (invigilator_id, candidate_id, session_id,
                 decision, notes, reviewed_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            invigilator_id, candidate_id, session_id,
            decision, (notes or "").strip(),
            datetime.now().isoformat()
        ))

        # Close the open alerts of a reviewed session.
        connection.execute("""
            UPDATE alerts SET status = 'reviewed'
            WHERE session_id = ? AND status = 'open'
        """, (session_id,))

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
