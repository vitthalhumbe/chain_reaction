"""Deterministic validation of LLM agent proposals and candidate strategies.

Rejects unknown IDs, unavailable suppliers, horizon/arrival violations,
overlapping action windows, capacity overruns, and budget breaches BEFORE
accepting or ranking any strategy.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import UUID

from backend.agents.tools import (
    _disruption_effects,
    _effective_capacity,
    get_budget_ceiling_minor,
)
from schemas.simulation import BusinessSnapshot
from schemas.strategy import (
    Action,
    AllocateInventory,
    PurchaseMaterial,
    SetProductionCap,
    Strategy,
)


def _parse_uuid(value: str) -> UUID | None:
    try:
        return UUID(str(value).strip())
    except (ValueError, AttributeError, TypeError):
        return None


def validate_procurement_proposal(
    snap: BusinessSnapshot,
    disruption: dict[str, Any] | None,
    proposal: dict[str, Any] | None,
) -> tuple[list[PurchaseMaterial], list[str]]:
    """Convert raw ProcurementProposal dict into validated PurchaseMaterial actions."""
    if not proposal:
        return [], []
    horizon = snap.business.horizon_days
    effects = _disruption_effects(disruption)
    budget_ceiling = get_budget_ceiling_minor(snap)
    suppliers = {s.id: s for s in snap.suppliers}
    materials = {m.id for m in snap.materials}

    # Pre-fill normal active supplier daily usage
    daily_used: dict[tuple[UUID, int], int] = defaultdict(int)
    for sup in snap.suppliers:
        if not (sup.is_active and sup.is_available):
            continue
        for day in range(1, horizon + 1):
            if day + sup.lead_time_days <= horizon:
                daily_used[(sup.id, day)] = _effective_capacity(
                    sup.capacity_per_day, effects["supplier_shutdown"], str(sup.id), day
                )

    actions: list[PurchaseMaterial] = []
    errors: list[str] = []
    total_committed = 0

    for idx, raw in enumerate(proposal.get("purchases", [])):
        sid = _parse_uuid(raw.get("supplier_id", ""))
        mid = _parse_uuid(raw.get("material_id", ""))
        if sid is None or sid not in suppliers:
            errors.append(f"Procurement action {idx}: unknown supplier_id '{raw.get('supplier_id')}'.")
            continue
        sup = suppliers[sid]
        if mid is None or mid not in materials or sup.material_id != mid:
            errors.append(f"Procurement action {idx}: material_id does not match supplier {sup.name}.")
            continue
        if not sup.is_available:
            errors.append(f"Procurement action {idx}: supplier {sup.name} is unavailable.")
            continue

        try:
            qty = int(raw["quantity_per_day"])
            start_day = int(raw["start_day"])
            end_day = int(raw["end_day"])
        except (KeyError, ValueError, TypeError):
            errors.append(f"Procurement action {idx}: invalid quantity or day range.")
            continue

        if qty <= 0:
            errors.append(f"Procurement action {idx}: quantity_per_day must be positive.")
            continue
        if start_day < 1 or end_day < start_day or end_day > horizon:
            errors.append(f"Procurement action {idx}: day range {start_day}-{end_day} outside horizon 1-{horizon}.")
            continue
        if end_day + sup.lead_time_days > horizon:
            errors.append(
                f"Procurement action {idx}: supplier {sup.name} order on day {end_day} arrives on day "
                f"{end_day + sup.lead_time_days}, past horizon {horizon}."
            )
            continue

        cap_error = False
        for day in range(start_day, end_day + 1):
            eff_cap = _effective_capacity(sup.capacity_per_day, effects["supplier_shutdown"], str(sup.id), day)
            if daily_used[(sid, day)] + qty > eff_cap:
                errors.append(
                    f"Procurement action {idx}: supplier {sup.name} day {day} exceeds capacity "
                    f"({daily_used[(sid, day)] + qty} > {eff_cap})."
                )
                cap_error = True
                break
        if cap_error:
            continue

        action_cost = qty * (end_day - start_day + 1) * sup.unit_cost_minor
        if total_committed + action_cost > budget_ceiling:
            errors.append(
                f"Procurement action {idx}: emergency cost {total_committed + action_cost} paise "
                f"exceeds budget ceiling {budget_ceiling} paise."
            )
            continue

        for day in range(start_day, end_day + 1):
            daily_used[(sid, day)] += qty
        total_committed += action_cost
        actions.append(
            PurchaseMaterial(
                type="purchase_material",
                supplier_id=sid,
                material_id=mid,
                quantity_per_day=qty,
                start_day=start_day,
                end_day=end_day,
            )
        )

    return actions, errors


def validate_production_proposal(
    snap: BusinessSnapshot,
    disruption: dict[str, Any] | None,
    proposal: dict[str, Any] | None,
) -> tuple[list[SetProductionCap], list[str]]:
    """Convert raw ProductionProposal dict into validated SetProductionCap actions."""
    if not proposal:
        return [], []
    horizon = snap.business.horizon_days
    effects = _disruption_effects(disruption)
    factories = {f.id: f for f in snap.factories}
    seen_ranges: dict[UUID, list[tuple[int, int]]] = defaultdict(list)

    actions: list[SetProductionCap] = []
    errors: list[str] = []

    for idx, raw in enumerate(proposal.get("adjustments", [])):
        fid = _parse_uuid(raw.get("factory_id", ""))
        if fid is None or fid not in factories:
            errors.append(f"Production action {idx}: unknown factory_id '{raw.get('factory_id')}'.")
            continue
        fac = factories[fid]
        try:
            daily_cap = int(raw["daily_cap"])
            start_day = int(raw["start_day"])
            end_day = int(raw["end_day"])
        except (KeyError, ValueError, TypeError):
            errors.append(f"Production action {idx}: invalid daily_cap or day range.")
            continue
        if daily_cap < 0 or start_day < 1 or end_day < start_day or end_day > horizon:
            errors.append(f"Production action {idx}: invalid cap or day window ({start_day}-{end_day}).")
            continue
        max_eff = max(
            _effective_capacity(fac.capacity_per_day, effects["factory_breakdown"], str(fid), day)
            for day in range(start_day, end_day + 1)
        )
        if daily_cap > max_eff:
            errors.append(
                f"Production action {idx}: daily_cap {daily_cap} exceeds effective capacity {max_eff} for {fac.name}."
            )
            continue
        if any(start_day <= prev_end and end_day >= prev_start for prev_start, prev_end in seen_ranges[fid]):
            errors.append(f"Production action {idx}: overlapping window for factory {fac.name}.")
            continue
        seen_ranges[fid].append((start_day, end_day))
        actions.append(
            SetProductionCap(
                type="set_production_cap",
                factory_id=fid,
                daily_cap=daily_cap,
                start_day=start_day,
                end_day=end_day,
            )
        )

    return actions, errors


def validate_logistics_proposal(
    snap: BusinessSnapshot,
    proposal: dict[str, Any] | None,
) -> tuple[list[AllocateInventory], list[str]]:
    """Convert raw LogisticsProposal dict into validated AllocateInventory actions."""
    if not proposal:
        return [], []
    horizon = snap.business.horizon_days
    order_ids = {o.id for o in snap.orders}
    seen_ranges: dict[UUID, list[tuple[int, int]]] = defaultdict(list)

    actions: list[AllocateInventory] = []
    errors: list[str] = []

    for idx, raw in enumerate(proposal.get("allocations", [])):
        oid = _parse_uuid(raw.get("order_id", ""))
        if oid is None or oid not in order_ids:
            errors.append(f"Logistics action {idx}: unknown order_id '{raw.get('order_id')}'.")
            continue
        try:
            priority = int(raw["priority"])
            start_day = int(raw["start_day"])
            end_day = int(raw["end_day"])
        except (KeyError, ValueError, TypeError):
            errors.append(f"Logistics action {idx}: invalid priority or day range.")
            continue
        if priority < 0 or start_day < 1 or end_day < start_day or end_day > horizon:
            errors.append(f"Logistics action {idx}: invalid priority or day window ({start_day}-{end_day}).")
            continue
        if any(start_day <= prev_end and end_day >= prev_start for prev_start, prev_end in seen_ranges[oid]):
            errors.append(f"Logistics action {idx}: overlapping window for order {oid}.")
            continue
        seen_ranges[oid].append((start_day, end_day))
        actions.append(
            AllocateInventory(
                type="allocate_inventory",
                order_id=oid,
                priority=priority,
                start_day=start_day,
                end_day=end_day,
            )
        )

    return actions, errors


def validate_strategy_actions(
    snap: BusinessSnapshot,
    disruption: dict[str, Any] | None,
    strategy: Strategy,
) -> list[str]:
    """Structural + business rule validation for a constructed Strategy."""
    purchases_raw = [a.model_dump(mode="json") for a in strategy.actions if isinstance(a, PurchaseMaterial)]
    prod_raw = [a.model_dump(mode="json") for a in strategy.actions if isinstance(a, SetProductionCap)]
    log_raw = [a.model_dump(mode="json") for a in strategy.actions if isinstance(a, AllocateInventory)]

    _, p_err = validate_procurement_proposal(snap, disruption, {"purchases": purchases_raw})
    _, m_err = validate_production_proposal(snap, disruption, {"adjustments": prod_raw})
    _, l_err = validate_logistics_proposal(snap, {"allocations": log_raw})
    return p_err + m_err + l_err


def action_signature(actions: list[Action]) -> str:
    """Deterministic signature to deduplicate identical candidate strategies."""
    parts = sorted(str(a.model_dump(mode="json")) for a in actions)
    return "|".join(parts)
