"""Run changes and their corresponding public events commit in the same transaction."""
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException

from backend.database.connection import connect
from backend.database.strategies import save_recovery
from schemas.recovery import Run

ACTIVE = ("queued", "running")
MESSAGES = {
    "queued": "Job queued", "running": "Job started", "completed": "Job completed",
    "cancelled": "Job cancelled", "TIMEOUT": "Job exceeded its time limit",
    "INTERRUPTED": "Worker stopped before completion", "RUN_FAILED": "Job execution failed",
    "EVENT_LIMIT": "Job exceeded its event budget",
}


class EventLimit(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def append(db, run_id, kind, message, payload, agent=None):
    sequence = db.execute(
        "SELECT coalesce(max(sequence_number),0)+1 FROM execution_events WHERE recovery_run_id=?",
        (run_id,),
    ).fetchone()[0]
    db.execute("""
        INSERT INTO execution_events
            (recovery_run_id,sequence_number,event_type,message,payload_json,agent_name,created_at)
        VALUES (?,?,?,?,?,?,?)
    """, (run_id, sequence, kind, message, payload, agent, now()))


def owned(db, workspace, run_id):
    row = db.execute("""
        SELECT r.*, (SELECT coalesce(max(sequence_number),0) FROM execution_events
                     WHERE recovery_run_id=r.id) AS last_sequence
        FROM recovery_runs r JOIN simulations s ON s.id=r.simulation_id
        JOIN businesses b ON b.id=s.business_id WHERE r.id=? AND b.workspace_id=?
    """, (run_id, workspace)).fetchone()
    if not row:
        raise HTTPException(404, "Recovery run not found")
    return Run(run_id=run_id, events_url=f"/api/v1/recovery-runs/{run_id}/events", **dict(row))


def read(path, workspace, run_id):
    with connect(path) as db:
        return owned(db, workspace, run_id)


def enqueue(settings, workspace, simulation_id, mode, available):
    with connect(settings.database_path) as db:
        db.execute("BEGIN IMMEDIATE")
        sim = db.execute("""
            SELECT s.status,s.disruption_json FROM simulations s JOIN businesses b ON b.id=s.business_id
            WHERE s.id=? AND b.workspace_id=?
        """, (simulation_id, workspace)).fetchone()
        if not sim:
            raise HTTPException(404, "Simulation not found")
        if not available:
            raise HTTPException(503, "Live recovery is not configured")
        if mode == "live" and (not sim["disruption_json"] or db.execute("""
            SELECT count(DISTINCT result_type) FROM simulation_results
            WHERE simulation_id=? AND result_type IN ('baseline','disrupted') AND is_feasible=1
        """, (simulation_id,)).fetchone()[0] != 2):
            raise HTTPException(409, "Run the baseline and disruption before recovery")
        if sim["status"].lower() in ("pending", "queued", "running") or sim["status"].lower().endswith("_running"):
            raise HTTPException(409, "Simulation is active")
        active = db.execute("""
            SELECT r.simulation_id, b.workspace_id FROM recovery_runs r
            JOIN simulations s ON s.id=r.simulation_id JOIN businesses b ON b.id=s.business_id
            WHERE r.status IN ('queued','running')
        """).fetchall()
        if any(row["simulation_id"] == simulation_id for row in active):
            raise HTTPException(409, "Recovery already active for this simulation")
        if len(active) >= settings.job_queue_size + 1 or any(row["workspace_id"] == workspace for row in active):
            raise HTTPException(429, "Recovery capacity reached", headers={"Retry-After": "5"})
        run_id = str(uuid4())
        db.execute("""
            INSERT INTO recovery_runs(id,simulation_id,status,execution_mode) VALUES(?,?,'queued',?)
        """, (run_id, simulation_id, mode))
        append(db, run_id, "run_queued", MESSAGES["queued"], json.dumps({"execution_mode": mode}))
        return owned(db, workspace, run_id)


def claim(path):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""
            SELECT r.id AS run_id,r.execution_mode,s.* FROM recovery_runs r
            JOIN simulations s ON s.id=r.simulation_id WHERE r.status='queued'
            ORDER BY r.rowid LIMIT 1
        """).fetchone()
        if not row:
            return None
        db.execute("UPDATE recovery_runs SET status='running', started_at=? WHERE id=?", (now(), row["run_id"]))
        append(db, row["run_id"], "run_started", MESSAGES["running"], "{}")
        return dict(row)


def is_running(path, run_id):
    with connect(path) as db:
        return db.execute("SELECT 1 FROM recovery_runs WHERE id=? AND status='running'",
                          (run_id,)).fetchone() is not None


def progress(path, run_id, event, limit):
    payload = json.dumps(event.payload, allow_nan=False, separators=(",", ":"))
    if len(payload) > 8192:
        raise EventLimit
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM recovery_runs WHERE id=? AND status='running'", (run_id,)).fetchone():
            return False
        count = db.execute("SELECT max(sequence_number) FROM execution_events WHERE recovery_run_id=?",
                           (run_id,)).fetchone()[0]
        if count >= limit + 2:
            raise EventLimit
        if event.event_type == "iteration_started":
            result = db.execute("""
                UPDATE recovery_runs SET iteration_count=iteration_count+1 WHERE id=? AND iteration_count<3
            """, (run_id,))
            if not result.rowcount:
                raise EventLimit
        append(db, run_id, event.event_type, event.message, payload, event.agent_name)
        return True


def transition(db, run_id, status, code=None):
    message = MESSAGES[code or status]
    result = db.execute("""
        UPDATE recovery_runs SET status=?,completed_at=?,error_code=?,error_message=?
        WHERE id=? AND status IN ('queued','running')
    """, (status, now(), code, message if code else None, run_id))
    if result.rowcount:
        append(db, run_id, "run_" + status, message, json.dumps({"error_code": code} if code else {}))
    return bool(result.rowcount)


def finish(path, run_id, status, code=None, report=None):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if report is not None and status == "completed":
            if not db.execute("SELECT 1 FROM recovery_runs WHERE id=? AND status='running'",
                              (run_id,)).fetchone():
                return  # cancellation won the race
            if str(report.run_id) != run_id:
                raise ValueError("Wrong run")
            save_recovery(db, report)
        transition(db, run_id, status, code)


def cancel(path, workspace, run_id):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        owned(db, workspace, run_id)
        if not transition(db, run_id, "cancelled"):
            raise HTTPException(409, "Run already finished")
        return owned(db, workspace, run_id)


def interrupt(path):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        for row in db.execute("SELECT id FROM recovery_runs WHERE status IN ('queued','running')").fetchall():
            transition(db, row["id"], "failed", "INTERRUPTED")


def events(path, workspace, run_id, after):
    # A consistent read prevents closing the stream before its terminal event is read.
    with connect(path) as db:
        db.execute("BEGIN")
        run = owned(db, workspace, run_id)
        rows = db.execute("""
            SELECT sequence_number, event_type, message, agent_name, payload_json, created_at
            FROM execution_events WHERE recovery_run_id=? AND sequence_number>?
            ORDER BY sequence_number LIMIT 32
        """, (run_id, after)).fetchall()
        return run, [dict(row) for row in rows]
