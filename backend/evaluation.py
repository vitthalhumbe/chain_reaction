"""Validate the adapter boundary and derive all numerical claims locally."""
from backend.simulation import rank_candidates, simulate
from schemas.recovery import RecoveryContext
from schemas.strategy import Candidate, RecoveryResult


def evaluate(context: RecoveryContext, output: RecoveryResult) -> RecoveryResult:
    if isinstance(output, RecoveryResult):
        output = output.model_dump(mode="json")
    report = RecoveryResult.model_validate(output)
    scenario = context.simulation
    if report.run_id != context.run_id or report.simulation_id != scenario.id:
        raise ValueError("Recovery identifiers do not match the job")
    if len({c.strategy.id for c in report.candidates}) != len(report.candidates):
        raise ValueError("Strategy IDs must be unique")
    if not report.candidates and (report.outcome != "infeasible" or not report.unmet_objectives):
        raise ValueError("Empty searches require an explanation of infeasibility")

    twin = scenario.business_snapshot
    ranked = rank_candidates([
        Candidate(strategy=c.strategy, result=simulate(twin, scenario.disruption, c.strategy))
        for c in report.candidates
    ])
    report.candidates = ranked
    report.best_strategy_id = None
    report.outcome = "infeasible"
    if ranked and ranked[0].rank == 1:
        best = ranked[0]
        metrics = best.result.metrics
        disrupted = context.disrupted.metrics
        report.outcome = "no_improvement"
        if (metrics.total_fulfilled, -metrics.emergency_procurement_cost_minor) > (
                disrupted.total_fulfilled, -disrupted.emergency_procurement_cost_minor):
            report.outcome = "improved"
            report.best_strategy_id = best.strategy.id
            target = twin.business.objective.get("target_fulfillment_pct", 100)
            if metrics.fulfillment_percentage < target and not report.unmet_objectives:
                report.unmet_objectives.append(
                    f"Fulfillment reached {metrics.fulfillment_percentage}% of demand against a {target}% target."
                )
    return report
