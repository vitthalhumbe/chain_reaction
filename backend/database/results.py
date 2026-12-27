"""Persist computed scenarios using the caller's ownership-checked transaction."""
import json
from uuid import uuid4

from schemas.results import SimulationResult, SimulationResultsPair


def has_baseline(db, simulation_id):
    return db.execute("""
        SELECT 1 FROM simulation_results
        WHERE simulation_id=? AND result_type='baseline' AND is_feasible=1
    """, (simulation_id,)).fetchone() is not None


def save_result(db, simulation_id, kind, result):
    # BEGIN IMMEDIATE in owned_simulation serializes replacements. Never touch recovery rows.
    db.execute("DELETE FROM simulation_results WHERE simulation_id=? AND result_type=?",
               (simulation_id, kind))
    insert_result(db, simulation_id, kind, result)


def insert_result(db, simulation_id, kind, result, strategy_id=None):
    data = result.model_dump(mode="json")
    db.execute("""
        INSERT INTO simulation_results
        (id, simulation_id, strategy_id, result_type, metrics_json, daily_results_json,
         is_feasible, validation_errors_json, assumptions_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (str(uuid4()), simulation_id, strategy_id, kind, json.dumps(data["metrics"]),
          json.dumps(data["daily_results"]), result.is_feasible,
          json.dumps(data["validation_errors"]), json.dumps(data["assumptions"])))


def load_pair(db, simulation_id):
    rows = db.execute("""
        SELECT * FROM simulation_results
        WHERE simulation_id=? AND result_type IN ('baseline', 'disrupted')
    """, (simulation_id,))
    values = {}
    for row in rows:
        values[row["result_type"]] = decode_result(row)
    return SimulationResultsPair(**values)


def decode_result(row):
    return SimulationResult(
        is_feasible=bool(row["is_feasible"]),
        metrics=json.loads(row["metrics_json"]),
        daily_results=json.loads(row["daily_results_json"]),
        validation_errors=json.loads(row["validation_errors_json"]),
        assumptions=json.loads(row["assumptions_json"]),
    )
