"""Recovery artifacts share the transaction that publishes run_completed."""
import json

from backend.database.results import decode_result, insert_result
from schemas.strategy import Candidate, RecoveryResult, Strategy


def save_recovery(db, result: RecoveryResult):
    run_id = str(result.run_id)
    simulation_id = str(result.simulation_id)
    updated = db.execute("""
        UPDATE recovery_runs SET iteration_count=?
        WHERE id=? AND simulation_id=? AND execution_mode='live' AND status='running'
          AND iteration_count<=?
    """, (result.iteration_count, run_id, simulation_id, result.iteration_count))
    if not updated.rowcount:
        raise ValueError("Inconsistent recovery metadata")
    for candidate in result.candidates:
        plan = candidate.strategy.model_dump(mode="json")
        db.execute("""
            INSERT INTO strategies(id,simulation_id,recovery_run_id,name,actions_json,rationale,
                                   source_agents_json,rank,is_feasible)
            VALUES(?,?,?,?,?,?,?,?,?)
        """, (plan["id"], simulation_id, run_id, plan["name"], json.dumps(plan["actions"]),
              plan["rationale"], json.dumps(plan["source_agents"]), candidate.rank,
              candidate.result.is_feasible))
        insert_result(db, simulation_id, "recovery", candidate.result, plan["id"])
    db.execute("""
        INSERT INTO recovery_summaries(recovery_run_id,outcome,best_strategy_id,unmet_objectives_json)
        VALUES(?,?,?,?)
    """, (run_id, result.outcome, str(result.best_strategy_id) if result.best_strategy_id else None,
          json.dumps(result.unmet_objectives)))


def candidates(db, run_id, strategy_id=None):
    rows = db.execute("""
        SELECT s.*, v.metrics_json,v.daily_results_json,v.validation_errors_json,v.assumptions_json
        FROM strategies s JOIN simulation_results v ON v.strategy_id=s.id
        JOIN recovery_runs r ON r.id=s.recovery_run_id
        WHERE r.id=? AND r.status='completed' AND r.execution_mode='live'
          AND (? IS NULL OR s.id=?)
        ORDER BY s.rank IS NULL, s.rank, s.rowid
    """, (run_id, strategy_id, strategy_id))
    return [Candidate(
        strategy=Strategy(id=row["id"], name=row["name"], rationale=row["rationale"],
                          actions=json.loads(row["actions_json"]),
                          source_agents=json.loads(row["source_agents_json"])),
        result=decode_result(row), rank=row["rank"],
    ) for row in rows]


def load_recovery(db, simulation_id, run_id=None):
    row = db.execute("""
        SELECT r.id,r.iteration_count,m.outcome,m.best_strategy_id,m.unmet_objectives_json
        FROM recovery_runs r JOIN recovery_summaries m ON m.recovery_run_id=r.id
        WHERE r.simulation_id=? AND r.status='completed' AND r.execution_mode='live'
          AND (? IS NULL OR r.id=?)
        ORDER BY r.rowid DESC LIMIT 1
    """, (simulation_id, run_id, run_id)).fetchone()
    if row is None:
        return None
    return RecoveryResult(
        run_id=row["id"], simulation_id=simulation_id, iteration_count=row["iteration_count"],
        outcome=row["outcome"], best_strategy_id=row["best_strategy_id"],
        unmet_objectives=json.loads(row["unmet_objectives_json"]), candidates=candidates(db, row["id"]),
    )
