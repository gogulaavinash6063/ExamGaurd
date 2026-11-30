import os

import pymysql
from pymysql.cursors import Cursor, DictCursor
from werkzeug.security import generate_password_hash

# ------------------------------------------------------------
# MYSQL CONNECTION SETTINGS
# ------------------------------------------------------------
# Put your real MySQL root password in the MYSQL_PASSWORD environment
# variable (recommended) or replace the "****" default below.
#   Windows (cmd):   set MYSQL_PASSWORD=yourpassword
#   Windows (PS):    $env:MYSQL_PASSWORD="yourpassword"
#   Linux / macOS:   export MYSQL_PASSWORD=yourpassword
MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "examguard")

# Default invigilator account created on first run (change after login).
DEFAULT_INVIGILATOR_NAME = "Chief Invigilator"
DEFAULT_INVIGILATOR_EMAIL = "invigilator@examguard.com"
DEFAULT_INVIGILATOR_PASSWORD = "invigilator123"


# ------------------------------------------------------------
# SMALL COMPATIBILITY LAYER
# ------------------------------------------------------------
# The rest of the project was written against sqlite3 style calls:
#     connection.execute("... WHERE id = ?", (x,)).fetchone()["col"]
# This wrapper keeps that API on top of PyMySQL so no other module
# has to change: it converts "?" placeholders to "%s" and returns
# dict rows (row["col"] and dict(row) both keep working).
def _translate(sql):
    return sql.replace("%", "%%").replace("?", "%s")


class _CursorProxy:
    """Cursor handed to pandas.read_sql_query (tuple rows, "?" aware)."""

    def __init__(self, cursor):
        self._cursor = cursor

    def execute(self, sql, params=None):
        if not params:
            return self._cursor.execute(sql)
        return self._cursor.execute(_translate(sql), params)

    def __getattr__(self, name):
        return getattr(self._cursor, name)


class Connection:

    def __init__(self, raw):
        self._raw = raw

    def execute(self, sql, params=()):
        cursor = self._raw.cursor(DictCursor)
        if params:
            cursor.execute(_translate(sql), params)
        else:
            cursor.execute(sql)
        return cursor

    def cursor(self):
        return _CursorProxy(self._raw.cursor(Cursor))

    def commit(self):
        self._raw.commit()

    def rollback(self):
        self._raw.rollback()

    def close(self):
        try:
            self._raw.close()
        except Exception:
            pass


def _connect(with_database=True):
    return pymysql.connect(
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DATABASE if with_database else None,
        charset="utf8mb4",
        autocommit=False,
    )


def get_db():
    """Open a connection to the ExamGuard MySQL database."""
    return Connection(_connect())


def _create_database_if_missing():
    raw = _connect(with_database=False)
    try:
        with raw.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{MYSQL_DATABASE}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        raw.commit()
    finally:
        raw.close()


# ------------------------------------------------------------
# SCHEMA
# ------------------------------------------------------------
# Timestamps are stored as ISO-8601 strings (VARCHAR) exactly as the
# application already writes them with datetime.now().isoformat().
SCHEMA = [

    """
    CREATE TABLE IF NOT EXISTS candidates (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(150) NOT NULL,
        email VARCHAR(190) NOT NULL UNIQUE,
        password VARCHAR(255) NOT NULL,
        photo VARCHAR(255),
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS invigilators (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(150) NOT NULL,
        email VARCHAR(190) NOT NULL UNIQUE,
        password VARCHAR(255) NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS exam_sessions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL UNIQUE,
        status VARCHAR(20) NOT NULL DEFAULT 'in_progress',
        started_at VARCHAR(40) NOT NULL,
        paused_at VARCHAR(40),
        resumed_at VARCHAR(40),
        submitted_at VARCHAR(40),
        score INT,
        total_questions INT,
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS exam_answers (
        id INT AUTO_INCREMENT PRIMARY KEY,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL,
        question_no INT NOT NULL,
        selected_option VARCHAR(5),
        marked_for_review TINYINT(1) NOT NULL DEFAULT 0,
        updated_at VARCHAR(40) NOT NULL,
        UNIQUE KEY uq_session_question (session_id, question_no),
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS face_events (
        id INT AUTO_INCREMENT PRIMARY KEY,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL,
        event_type VARCHAR(60) NOT NULL,
        started_at VARCHAR(40) NOT NULL,
        ended_at VARCHAR(40),
        duration_seconds DOUBLE,
        INDEX idx_face_session (session_id),
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS browser_events (
        id INT AUTO_INCREMENT PRIMARY KEY,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL,
        event_type VARCHAR(60) NOT NULL,
        event_time VARCHAR(40) NOT NULL,
        details TEXT,
        INDEX idx_browser_session (session_id),
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS suspicious_events (
        id INT AUTO_INCREMENT PRIMARY KEY,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL,
        event_type VARCHAR(60) NOT NULL,
        reason TEXT NOT NULL,
        event_time VARCHAR(40) NOT NULL,
        severity VARCHAR(20) NOT NULL,
        INDEX idx_susp_session (session_id),
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS integrity_scores (
        id INT AUTO_INCREMENT PRIMARY KEY,
        session_id VARCHAR(64) NOT NULL UNIQUE,
        candidate_id INT NOT NULL,
        event_penalty DOUBLE NOT NULL,
        face_presence_ratio DOUBLE NOT NULL,
        integrity_score DOUBLE NOT NULL,
        risk_level VARCHAR(20) NOT NULL,
        computed_at VARCHAR(40) NOT NULL,
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS alerts (
        id INT AUTO_INCREMENT PRIMARY KEY,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL,
        alert_type VARCHAR(80) NOT NULL,
        message TEXT NOT NULL,
        severity VARCHAR(20) NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'open',
        created_at VARCHAR(40) NOT NULL,
        INDEX idx_alert_session (session_id),
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS incident_logs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL,
        event_type VARCHAR(80) NOT NULL,
        description TEXT NOT NULL,
        severity VARCHAR(20) NOT NULL,
        event_time VARCHAR(40) NOT NULL,
        created_at VARCHAR(40) NOT NULL,
        INDEX idx_incident_session (session_id),
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS evidence (
        id INT AUTO_INCREMENT PRIMARY KEY,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL,
        evidence_type VARCHAR(40) NOT NULL,
        filename VARCHAR(255),
        mime_type VARCHAR(80) NOT NULL,
        file_data LONGBLOB NOT NULL,
        sha256_hash VARCHAR(64) NOT NULL,
        created_at VARCHAR(40) NOT NULL,
        INDEX idx_evidence_session (session_id),
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    """
    CREATE TABLE IF NOT EXISTS ai_reports (
        id INT AUTO_INCREMENT PRIMARY KEY,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL,
        report LONGTEXT NOT NULL,
        created_at VARCHAR(40) NOT NULL,
        INDEX idx_report_session (session_id),
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,

    # Invigilator's review decision for one candidate session
    """
    CREATE TABLE IF NOT EXISTS session_reviews (
        id INT AUTO_INCREMENT PRIMARY KEY,
        invigilator_id INT NOT NULL,
        candidate_id INT NOT NULL,
        session_id VARCHAR(64) NOT NULL,
        decision VARCHAR(30) NOT NULL,
        notes TEXT,
        reviewed_at VARCHAR(40) NOT NULL,
        INDEX idx_review_session (session_id),
        FOREIGN KEY (invigilator_id) REFERENCES invigilators(id),
        FOREIGN KEY (candidate_id) REFERENCES candidates(id)
    ) ENGINE=InnoDB
    """,
]


def init_db():
    """Create the database and every table the platform needs."""

    _create_database_if_missing()

    connection = get_db()

    try:
        for statement in SCHEMA:
            connection.execute(statement)

        # Seed a default invigilator account the first time only.
        existing = connection.execute(
            "SELECT id FROM invigilators WHERE email = ?",
            (DEFAULT_INVIGILATOR_EMAIL,)
        ).fetchone()

        if not existing:
            connection.execute(
                "INSERT INTO invigilators (name, email, password) VALUES (?, ?, ?)",
                (
                    DEFAULT_INVIGILATOR_NAME,
                    DEFAULT_INVIGILATOR_EMAIL,
                    generate_password_hash(DEFAULT_INVIGILATOR_PASSWORD),
                ),
            )

        connection.commit()

    finally:
        connection.close()
