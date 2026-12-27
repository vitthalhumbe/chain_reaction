BEGIN IMMEDIATE;
CREATE TABLE recovery_summaries (
    recovery_run_id TEXT PRIMARY KEY REFERENCES recovery_runs(id) ON DELETE CASCADE,
    outcome TEXT NOT NULL CHECK(outcome IN ('improved','no_improvement','infeasible')),
    best_strategy_id TEXT REFERENCES strategies(id),
    unmet_objectives_json TEXT NOT NULL CHECK(json_valid(unmet_objectives_json)),
    CHECK((outcome='improved') = (best_strategy_id IS NOT NULL))
) STRICT;
CREATE INDEX strategies_by_run ON strategies(recovery_run_id,rank);
CREATE INDEX results_by_strategy ON simulation_results(strategy_id);
CREATE INDEX results_by_scenario ON simulation_results(simulation_id,result_type);
CREATE INDEX runs_by_scenario ON recovery_runs(simulation_id,status,execution_mode);
PRAGMA user_version=3;
COMMIT;
