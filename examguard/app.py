import pymysql
import uuid
from datetime import datetime

from functools import wraps

from flask import Flask, Response, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash, check_password_hash

from database import init_db, get_db
from camera import save_captured_photo
from monitoring.face_monitor import detect_face
from monitoring.face_logger import log_face_state
from monitoring import event_detector
from monitoring.integrity_score import compute_integrity_score
from monitoring.face_monitor import close_open_face_event

from ai.integrity_agent import generate_real_integrity_report
from monitoring.incident_logger import create_incident
from monitoring.alert_manager import create_alert, create_risk_alert
from monitoring.ai_repor_manager import save_ai_report, get_ai_report

import base64
from monitoring.evidence_manager import save_evidence, get_evidence
from monitoring.evidence_manager import verify_evidence as verify_evidence_record
from monitoring.reviewer_manager import (
    get_session_summary,
    list_sessions_for_review,
    save_review,
    REVIEW_DECISIONS,
)
import exam_questions


app = Flask(__name__)
app.secret_key = "examguard-secret-key"

init_db()


# ------------------------------------------------
# ACCESS CONTROL
# ------------------------------------------------
# Candidates and invigilators use separate session keys. Only a logged-in
# invigilator may open review pages, evidence images or AI reports.
def invigilator_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "invigilator_id" not in session:
            if request.path.startswith(("/invigilator/", "/reviewer/")) \
                    and request.method == "GET" \
                    and request.accept_mimetypes.accept_html:
                return redirect(url_for("invigilator_login"))
            return {"success": False, "message": "Invigilator login required"}, 401
        return view(*args, **kwargs)
    return wrapper


# ------------------------------------------------
# HOME
# ------------------------------------------------
@app.route("/")
def home():
    if "invigilator_id" in session:
        return redirect(url_for("invigilator_dashboard"))
    if "candidate_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


# ------------------------------------------------
# REGISTER
# ------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            return render_template(
                "register.html",
                error="Please fill in every field."
            )

        # Photo must already be captured via /capture-photo (webcam AJAX flow)
        photo_path = session.get("captured_photo")

        if not photo_path:
            return render_template(
                "register.html",
                error="Please capture your photo before registering."
            )

        hashed_password = generate_password_hash(password)

        connection = get_db()

        try:
            connection.execute("""
                INSERT INTO candidates (name, email, password, photo)
                VALUES (?, ?, ?, ?)
            """, (name, email, hashed_password, photo_path))

            connection.commit()

            session.pop("captured_photo", None)

            return redirect(url_for("login", registered=1))

        except pymysql.err.IntegrityError:
            connection.rollback()
            return render_template(
                "register.html",
                error="An account with this email already exists."
            )

        except Exception as e:
            connection.rollback()
            return render_template(
                "register.html",
                error=f"Registration failed: {e}"
            )

        finally:
            connection.close()

    return render_template("register.html")


# ------------------------------------------------
# CAPTURE PHOTO (webcam AJAX call from register.html)
# ------------------------------------------------
@app.route("/capture-photo", methods=["POST"])
def capture_candidate_photo():

    photo = request.files.get("photo")

    if not photo:
        return {"success": False, "message": "No photo received"}, 400

    image_data = photo.read()
    photo_path = save_captured_photo(image_data)

    if not photo_path:
        return {"success": False, "message": "Could not process photo"}, 400

    session["captured_photo"] = photo_path

    return {
        "success": True,
        "message": "Photo captured successfully",
        "photo_path": photo_path,
    }


# ------------------------------------------------
# LOGIN
# ------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db()

        try:
            candidate = connection.execute("""
                SELECT * FROM candidates WHERE email = ?
            """, (email,)).fetchone()

            if candidate and check_password_hash(candidate["password"], password):
                session.clear()
                session["candidate_id"] = candidate["id"]
                session["candidate_name"] = candidate["name"]
                return redirect(url_for("dashboard"))

            return render_template("login.html", error="Invalid email or password.")

        finally:
            connection.close()

    registered = request.args.get("registered")
    return render_template("login.html", registered=registered)


# ------------------------------------------------
# DASHBOARD
# ------------------------------------------------
@app.route("/dashboard")
def dashboard():

    if "candidate_id" not in session:
        return redirect(url_for("login"))

    candidate_id = session["candidate_id"]

    connection = get_db()

    try:
        candidate = connection.execute("""
            SELECT * FROM candidates WHERE id = ?
        """, (candidate_id,)).fetchone()

        if not candidate:
            session.clear()
            return redirect(url_for("login"))

        recent_sessions = connection.execute("""
            SELECT session_id, status, started_at, submitted_at,
                   score, total_questions
            FROM exam_sessions
            WHERE candidate_id = ?
            ORDER BY started_at DESC
            LIMIT 10
        """, (candidate_id,)).fetchall()

        recent_sessions = [dict(r) for r in recent_sessions]

        submitted = [r for r in recent_sessions if r["status"] == "submitted"]
        scored = [r for r in submitted if r["score"] is not None]

        stats = {
            "attempts": len(recent_sessions),
            "completed": len(submitted),
            "best": max(
                (round(r["score"] * 100 / r["total_questions"])
                 for r in scored if r["total_questions"]),
                default=None
            ),
        }

        open_session = next(
            (r for r in recent_sessions if r["status"] in ("in_progress", "paused")),
            None
        )

        return render_template(
            "dashboard.html",
            candidate=candidate,
            recent_sessions=recent_sessions,
            stats=stats,
            open_session=open_session,
            exam_title=exam_questions.EXAM_TITLE,
            question_count=len(exam_questions.QUESTIONS),
            duration_minutes=exam_questions.EXAM_DURATION_MINUTES,
        )

    finally:
        connection.close()


# ------------------------------------------------
# LOGOUT
# ------------------------------------------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ------------------------------------------------
# START EXAM
# ------------------------------------------------
@app.route("/start-exam", methods=["POST"])
def start_exam():
    if "candidate_id" not in session:
        return redirect(url_for("login"))
    candidate_id = session["candidate_id"]
    connection = get_db()
    try:
        row = connection.execute("""
            SELECT session_id FROM exam_sessions
            WHERE candidate_id = ? AND status IN ('in_progress','paused')
            ORDER BY started_at DESC LIMIT 1""", (candidate_id,)).fetchone()
        if row:
            exam_session_id = row["session_id"]
        else:
            exam_session_id = str(uuid.uuid4())
            connection.execute("""
                INSERT INTO exam_sessions (candidate_id, session_id, status, started_at)
                VALUES (?, ?, 'in_progress', ?)""",
                (candidate_id, exam_session_id, datetime.now().isoformat()))
            connection.commit()
        session["exam_session_id"] = exam_session_id

        started = connection.execute(
            "SELECT started_at FROM exam_sessions WHERE session_id = ?",
            (exam_session_id,)
        ).fetchone()["started_at"]

        saved = connection.execute("""
            SELECT question_no, selected_option, marked_for_review
            FROM exam_answers WHERE session_id = ?
        """, (exam_session_id,)).fetchall()

    finally:
        connection.close()

    elapsed = (datetime.now() - datetime.fromisoformat(started)).total_seconds()
    remaining = max(0, int(exam_questions.EXAM_DURATION_MINUTES * 60 - elapsed))

    saved_answers = {
        str(r["question_no"]): {
            "selected": r["selected_option"],
            "marked": bool(r["marked_for_review"]),
        }
        for r in saved
    }

    return render_template(
        "exam.html",
        candidate_name=session.get("candidate_name"),
        exam_title=exam_questions.EXAM_TITLE,
        questions=exam_questions.public_questions(),
        saved_answers=saved_answers,
        remaining_seconds=remaining,
        duration_minutes=exam_questions.EXAM_DURATION_MINUTES,
    )


# ------------------------------------------------
# SAVE ANSWER (called on every selection / mark-for-review change)
# ------------------------------------------------
def _store_answer(connection, candidate_id, exam_session_id, question_no, selected, marked):

    if question_no not in {q["no"] for q in exam_questions.QUESTIONS}:
        raise ValueError("Unknown question")

    if selected not in (None, "A", "B", "C", "D"):
        raise ValueError("Invalid option")

    connection.execute("""
        INSERT INTO exam_answers
            (candidate_id, session_id, question_no,
             selected_option, marked_for_review, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE
            selected_option = VALUES(selected_option),
            marked_for_review = VALUES(marked_for_review),
            updated_at = VALUES(updated_at)
    """, (
        candidate_id, exam_session_id, question_no,
        selected, 1 if marked else 0, datetime.now().isoformat()
    ))


@app.route("/save-answer", methods=["POST"])
def save_answer():

    if "candidate_id" not in session or "exam_session_id" not in session:
        return {"success": False, "message": "No active exam session"}, 400

    data = request.get_json(silent=True) or {}

    connection = get_db()

    try:
        _store_answer(
            connection,
            session["candidate_id"],
            session["exam_session_id"],
            int(data.get("question_no", 0)),
            data.get("selected"),
            bool(data.get("marked")),
        )
        connection.commit()

    except (ValueError, TypeError) as e:
        connection.rollback()
        return {"success": False, "message": str(e)}, 400

    finally:
        connection.close()

    return {"success": True}


# ------------------------------------------------
# PAUSE / RESUME / SUBMIT EXAM (session lifecycle)
# ------------------------------------------------
@app.route("/pause-exam", methods=["POST"])
def pause_exam():

    if "candidate_id" not in session or "exam_session_id" not in session:
        return {"success": False, "message": "No active exam session"}, 400

    connection = get_db()

    try:
        connection.execute("""
            UPDATE exam_sessions
            SET status = 'paused', paused_at = ?
            WHERE session_id = ?
        """, (datetime.now().isoformat(), session["exam_session_id"]))
        connection.commit()

    finally:
        connection.close()

    return {"success": True, "message": "Exam paused"}


@app.route("/resume-exam", methods=["POST"])
def resume_exam():

    if "candidate_id" not in session or "exam_session_id" not in session:
        return {"success": False, "message": "No active exam session"}, 400

    connection = get_db()

    try:
        connection.execute("""
            UPDATE exam_sessions
            SET status = 'in_progress', resumed_at = ?
            WHERE session_id = ?
        """, (datetime.now().isoformat(), session["exam_session_id"]))
        connection.commit()

    finally:
        connection.close()

    return {"success": True, "message": "Exam resumed"}


@app.route("/submit-exam", methods=["POST"])
def submit_exam():

    # --------------------------------------------------
    # 1. Check candidate login and active exam session
    # --------------------------------------------------

    if (
        "candidate_id" not in session
        or "exam_session_id" not in session
    ):
        return {
            "success": False,
            "message": "No active exam session"
        }, 400


    candidate_id = session["candidate_id"]

    exam_session_id = session["exam_session_id"]


    # --------------------------------------------------
    # 2. Record exam submission time
    # --------------------------------------------------

    submitted_at = datetime.now().isoformat()

    payload = request.get_json(silent=True) or {}


    connection = get_db()

    try:

        # Final sync of the answers held in the browser
        for qno, item in (payload.get("answers") or {}).items():
            try:
                _store_answer(
                    connection, candidate_id, exam_session_id,
                    int(qno), (item or {}).get("selected"),
                    bool((item or {}).get("marked"))
                )
            except (ValueError, TypeError):
                continue

        rows = connection.execute("""
            SELECT question_no, selected_option
            FROM exam_answers WHERE session_id = ?
        """, (exam_session_id,)).fetchall()

        exam_score, exam_total = exam_questions.grade(
            {r["question_no"]: r["selected_option"] for r in rows}
        )

        connection.execute("""
            UPDATE exam_sessions
            SET
                status = 'submitted',
                submitted_at = ?,
                score = ?,
                total_questions = ?
            WHERE session_id = ?
            AND candidate_id = ?
        """, (
            submitted_at,
            exam_score,
            exam_total,
            exam_session_id,
            candidate_id
        ))

        connection.commit()

    except Exception as e:

        connection.rollback()

        return {
            "success": False,
            "message": str(e)
        }, 500

    finally:

        connection.close()


    # --------------------------------------------------
    # 3. Close the final open face event
    # --------------------------------------------------

    close_open_face_event(
        candidate_id,
        exam_session_id
    )
      
    # --------------------------------------------------
    # 4. Calculate final integrity score
    # --------------------------------------------------

    result = compute_integrity_score(
        candidate_id,
        exam_session_id
    )
    
    # connection alert to integrity score
    
    create_risk_alert(
        candidate_id=candidate_id,
        session_id=exam_session_id,
        risk_level=result["risk_level"],
        integrity_score=result["integrity_score"]
    )
    
    
    
    # --------------------------------------------------
    # 5. Generate integrity report using AI agent
    # --------------------------------------------------
    # The AI report needs an OpenAI key / network. If it fails, the exam
    # must still be submitted; the invigilator simply sees "no AI report".
    try:
        report = generate_real_integrity_report(
            candidate_id,
            exam_session_id
        )

        save_report_result = save_ai_report(
            candidate_id=candidate_id,
            session_id=exam_session_id,
            report=report
        )

        print("AI-Generated Integrity Report:")
        print(report)
        print("Report saved in database for session:", exam_session_id)

    except Exception as e:
        print("AI report skipped:", e)


    # --------------------------------------------------
    # 5. Remove active exam session
    # --------------------------------------------------

    session.pop(
        "exam_session_id",
        None
    )


    # --------------------------------------------------
    # 6. Return final result
    # --------------------------------------------------

    return {
        "success": True,
        "message": "Exam submitted successfully",

        "exam_score": exam_score,

        "exam_total": exam_total,

        "integrity_score":
            result["integrity_score"],

        "face_presence_ratio":
            result["face_presence_ratio"],

        "event_penalty":
            result["event_penalty"],

        "risk_level":
            result["risk_level"],

        "redirect":
            url_for("dashboard")
    }


# ------------------------------------------------
# FACE MONITORING (webcam frame -> OpenCV Haar Cascade)
# ------------------------------------------------
@app.route("/monitor-face", methods=["POST"])
def monitor_face():

    if "candidate_id" not in session:
        return {"success": False, "message": "Candidate not logged in"}, 401

    candidate_id = session["candidate_id"]
    exam_session_id = session.get("exam_session_id")

    if not exam_session_id:
        return {"success": False, "message": "Exam session not started"}, 400

    image = request.files.get("frame")

    if not image:
        return {"success": False, "message": "No frame received"}, 400

    image_data = image.read()

    face_present = detect_face(image_data)
    current_state = "face_detected" if face_present else "face_absent"

    log_face_state(candidate_id, exam_session_id, current_state)

    return {"success": True, "state": current_state}


# ------------------------------------------------
# BROWSER EVENT LOGGING + RULE-BASED DETECTION
# ------------------------------------------------
@app.route("/log-browser-event", methods=["POST"])
def log_browser_event():

    if "candidate_id" not in session:
        return {"success": False, "message": "Candidate not logged in"}, 401

    candidate_id = session["candidate_id"]
    exam_session_id = session.get("exam_session_id")

    if not exam_session_id:
        return {"success": False, "message": "Exam session not started"}, 400

    data = request.get_json(silent=True)

    if not data:
        return {"success": False, "message": "No event data received"}, 400

    event_type = data.get("event_type")
    details = data.get("details", "")

    if not event_type:
        return {"success": False, "message": "Event type is required"}, 400

    connection = get_db()

    try:
        connection.execute("""
            INSERT INTO browser_events
                (candidate_id, session_id, event_type, event_time, details)
            VALUES (?, ?, ?, ?, ?)
        """, (
            candidate_id,
            exam_session_id,
            event_type,
            datetime.now().isoformat(),
            details,
        ))

        connection.commit()
        
        print("================================")
        print("BROWSER EVENT RECEIVED")
        print("candidate_id:", candidate_id)
        print("session_id:", exam_session_id)
        print("event_type:", event_type)
        print("details:", details)
        print("================================")
        
        screenshot_required = False

        # Run the rule-based suspicious event detection engine
        rule_results = event_detector.evaluate_browser_event(
            connection, candidate_id, exam_session_id, event_type
        )
        
        print("rule_results:", rule_results)
        
        if rule_results:
            create_incident(candidate_id = candidate_id,
                            session_id= exam_session_id,
                            event_type=rule_results["event_type"],
                            description=rule_results["reason"],
                            severity=rule_results["severity"]
                            )
            create_alert(candidate_id = candidate_id,
                         session_id= exam_session_id,
                         alert_type=rule_results["event_type"],
                         message=rule_results["reason"],
                         severity=rule_results["severity"]
            )
            screenshot_required = True

    except Exception as e:
        connection.rollback()
        return {"success": False, "message": str(e)}, 500

    finally:
        connection.close()

    return {"success": True, "message": "Browser event saved", "screenshot_required": screenshot_required}


@app.route("/upload-evidence", methods=["POST"])
def upload_evidence():

    # --------------------------------------------------
    # Check active candidate/session
    # --------------------------------------------------

    if (
        "candidate_id" not in session
        or "exam_session_id" not in session
    ):

        return {
            "success": False,
            "message": "No active exam session"
        }, 400

    # --------------------------------------------------
    # Read JSON
    # --------------------------------------------------

    data = request.get_json(
        silent=True
    )

    if not data:

        return {
            "success": False,
            "message": "No evidence data received"
        }, 400

    image_data = data.get(
        "image"
    )

    if not image_data:

        return {
            "success": False,
            "message": "Screenshot is required"
        }, 400

    try:

        # --------------------------------------------------

        if "," in image_data:

            image_data = image_data.split(
                ",",
                1
            )[1]

        # --------------------------------------------------
        # Base64 → binary bytes
        # --------------------------------------------------

        file_data = base64.b64decode(
            image_data
        )

        if not file_data:

            return {
                "success": False,
                "message": "Screenshot data is empty"
            }, 400

        # --------------------------------------------------
        # Save evidence
        #
        # save_evidence() calculates SHA-256 internally
        # --------------------------------------------------

        result = save_evidence(
            candidate_id=session["candidate_id"],
            session_id=session["exam_session_id"],
            evidence_type="screenshot",
            filename="suspicious_event.jpg",
            mime_type="image/jpeg",
            file_data=file_data
        )

        return {
            "success": True,
            "message": "Screenshot evidence saved",
            "sha256_hash": result["sha256_hash"]
        }

    except Exception as e:

        return {
            "success": False,
            "message": str(e)
        }, 500

@app.route("/verify-evidence/<int:evidence_id>", methods=["GET"])
@invigilator_required
def verify_evidence(evidence_id):

    results = verify_evidence_record(evidence_id)

    if results["message"] == "Evidence not found":
        return {"success": False, "message": "Evidence not found"}, 404

    if results["message"] == "Evidence is invalid":
        return {"success": False, "message": "Evidence is invalid"}, 400

    return {
        "success": True,
        "message": "Evidence is valid",
        "evidence_id": results["evidence_id"],
        "stored_hash": results["stored_hash"],
        "calculated_hash": results["calculated_hash"],
    }, 200


@app.route("/ai-report/<int:candidate_id>/<session_id>", methods=["GET"])
@invigilator_required
def ai_report(candidate_id, session_id):

    result = get_ai_report(
        candidate_id,
        session_id
    )

    if result is None:
        return {
            "success": False,
            "message": "AI report not found"
        }, 404

    return {
        "success": True,
        "report": result
    }


# ------------------------------------------------
# INVIGILATOR: login / dashboard / review
# ------------------------------------------------
@app.route("/invigilator/login", methods=["GET", "POST"])
def invigilator_login():

    if "invigilator_id" in session:
        return redirect(url_for("invigilator_dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db()

        try:
            invigilator = connection.execute(
                "SELECT * FROM invigilators WHERE email = ?", (email,)
            ).fetchone()
        finally:
            connection.close()

        if invigilator and check_password_hash(invigilator["password"], password):
            session.clear()
            session["invigilator_id"] = invigilator["id"]
            session["invigilator_name"] = invigilator["name"]
            return redirect(url_for("invigilator_dashboard"))

        return render_template(
            "invigilator_login.html",
            error="Invalid invigilator email or password."
        )

    return render_template("invigilator_login.html")


@app.route("/invigilator/dashboard")
@invigilator_required
def invigilator_dashboard():

    search = request.args.get("q", "")
    risk = request.args.get("risk", "")
    status = request.args.get("status", "")
    review = request.args.get("review", "")

    sessions, stats = list_sessions_for_review(search, risk, status, review)

    return render_template(
        "invigilator_dashboard.html",
        sessions=sessions,
        stats=stats,
        filters={"q": search, "risk": risk, "status": status, "review": review},
        decisions=REVIEW_DECISIONS,
        invigilator_name=session.get("invigilator_name"),
    )


@app.route("/reviewer/session/<int:candidate_id>/<session_id>")
@app.route("/invigilator/review/<int:candidate_id>/<session_id>")
@invigilator_required
def reviewer_session(candidate_id, session_id):

    summary = get_session_summary(
        candidate_id,
        session_id
    )

    if summary is None:
        return {
            "success": False,
            "message": "Session summary not found"
        }, 404

    return render_template(
        "reviewer_session.html",
        summary=summary,
        decisions=REVIEW_DECISIONS,
        invigilator_name=session.get("invigilator_name"),
        saved=request.args.get("saved"),
    )


@app.route("/invigilator/review/<int:candidate_id>/<session_id>/decision", methods=["POST"])
@invigilator_required
def submit_review(candidate_id, session_id):

    try:
        save_review(
            session["invigilator_id"],
            candidate_id,
            session_id,
            request.form.get("decision", ""),
            request.form.get("notes", ""),
        )
    except ValueError as e:
        return {"success": False, "message": str(e)}, 400

    return redirect(url_for(
        "reviewer_session",
        candidate_id=candidate_id,
        session_id=session_id,
        saved=1
    ))


@app.route("/invigilator/evidence/<int:evidence_id>/image")
@invigilator_required
def evidence_image(evidence_id):

    row = get_evidence(evidence_id)

    if row is None:
        return {"success": False, "message": "Evidence not found"}, 404

    return Response(bytes(row["file_data"]), mimetype=row["mime_type"])


@app.route("/invigilator/logout")
def invigilator_logout():
    session.clear()
    return redirect(url_for("invigilator_login"))


# ------------------------------------------------
# RUN FLASK
# ------------------------------------------------
if __name__ == "__main__":
    app.run(debug=True)
