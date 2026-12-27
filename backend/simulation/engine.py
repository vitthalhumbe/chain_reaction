"""
Deterministic day-loop simulation engine.

Rules implemented (from Simulator.md):
 - One-based days, single factory/warehouse/product topology.
 - Normal active+available supplier policy: place order each day if
   arrival (day + lead_time) is within the horizon.  These are normal cost.
 - Explicit purchase_material actions are emergency commitments.
 - Disruption: supplier_shutdown → effective_cap = floor(normal × (1−severity));
   severity=1 means 0 → new orders blocked that day.  Prior shipments still arrive.
 - Factory breakdown: same severity formula on factory capacity.
 - Demand surge: multiply new demand on affected days, round up.
 - Arrivals land on order_day + lead_time_days (inclusive zero-lead before production).
 - Production = min(factory_cap, strategy_cap, min_bom_floor).
 - Fulfillment priority: priority asc → oldest demand_day → order UUID.
 - All costs are integer paise; Decimal used for fractional intermediates.
 - Emergency committed is cumulative across the whole horizon.
"""
from __future__ import annotations

import copy
from collections import defaultdict
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, localcontext
from uuid import UUID

from schemas.results import DailyResult, Issue, Metrics, SimulationResult
from schemas.simulation import BusinessSnapshot, Disruption
from schemas.strategy import PurchaseMaterial, SetProductionCap, AllocateInventory, Strategy


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

BUDGET_LIMIT = "max_emergency_budget_utilization_pct"


def _scaled(units: int, factor: Decimal, rounding: str) -> int:
    # Keep exact decimal input through the final whole-unit rounding step.
    with localcontext() as ctx:
        ctx.prec = 50
        return int((units * factor).to_integral_value(rounding=rounding))


def _percent(value) -> bool:
    return type(value) in (int, float) and 0 <= value <= 100


def _str(uid: UUID) -> str:
    return str(uid)


def _validate_snapshot(snap: BusinessSnapshot) -> list[Issue]:
    """Lightweight topology check for MVP single-path constraint."""
    issues: list[Issue] = []
    if len(snap.factories) != 1:
        issues.append(Issue(code="UNSUPPORTED_CONFIGURATION", field="factories",
                            message="MVP supports exactly one factory."))
    if len(snap.warehouses) != 1:
        issues.append(Issue(code="UNSUPPORTED_CONFIGURATION", field="warehouses",
                            message="MVP supports exactly one warehouse."))
    if len(snap.products) != 1:
        issues.append(Issue(code="UNSUPPORTED_CONFIGURATION", field="products",
                            message="MVP supports exactly one product."))
    for field in ("materials", "product_materials", "orders"):
        if not getattr(snap, field):
            issues.append(Issue(code="UNSUPPORTED_CONFIGURATION", field=field,
                                message=f"Missing required snapshot data: {field}."))

    groups = ("materials", "products", "warehouses", "suppliers", "factories", "orders", "connections")
    ids = {group: {row.id for row in getattr(snap, group)} for group in groups}
    for group in groups:
        if len(ids[group]) != len(getattr(snap, group)):
            issues.append(Issue(code="INVALID_ID", field=group, message="Duplicate entity ID."))
    references = {"material_id": "materials", "product_id": "products", "warehouse_id": "warehouses"}
    for group in (*groups, "product_materials", "raw_inventory", "finished_inventory"):
        for index, row in enumerate(getattr(snap, group)):
            if row.business_id != snap.business.id:
                issues.append(Issue(code="INVALID_ID", field=f"{group}.{index}.business_id",
                                    message="Entity belongs to a different business."))
            for key, parent in references.items():
                value = getattr(row, key, None)
                if value is not None and value not in ids[parent]:
                    issues.append(Issue(code="INVALID_ID", field=f"{group}.{index}.{key}",
                                        message=f"Unknown {key} in snapshot."))
    for group, keys in (("product_materials", ("product_id", "material_id")),
                        ("raw_inventory", ("warehouse_id", "material_id")),
                        ("finished_inventory", ("warehouse_id", "product_id"))):
        rows = getattr(snap, group)
        if len({tuple(getattr(row, k) for k in keys) for row in rows}) != len(rows):
            issues.append(Issue(code="INVALID_ID", field=group, message="Duplicate item."))
    for index, order in enumerate(snap.orders):
        if order.due_day is not None and order.due_day > snap.business.horizon_days:
            issues.append(Issue(code="INVALID_WINDOW", field=f"orders.{index}.due_day",
                                message="Due day exceeds the simulation horizon.", day=order.due_day))
    constraints = snap.business.constraints
    if constraints.keys() - {BUDGET_LIMIT} or not _percent(constraints.get(BUDGET_LIMIT, 100)):
        issues.append(Issue(code="UNSUPPORTED_CONFIGURATION", field="business.constraints",
                            message=f"Only {BUDGET_LIMIT} from 0 to 100 is supported."))
    objective = snap.business.objective
    if (objective.keys() - {"primary", "secondary", "target_fulfillment_pct"}
            or objective.get("primary", "maximize_fulfillment") != "maximize_fulfillment"
            or objective.get("secondary", "minimize_emergency_spend") != "minimize_emergency_spend"
            or not _percent(objective.get("target_fulfillment_pct", 100))):
        issues.append(Issue(code="UNSUPPORTED_CONFIGURATION", field="business.objective",
                            message="Unsupported fulfillment objective."))
    nodes = {"supplier": "suppliers", "warehouse": "warehouses", "factory": "factories",
             "order": "orders", "customer": "orders"}
    # Edge transport overrides
    for index, conn in enumerate(snap.connections):
        if conn.source_id not in ids[nodes[conn.source_type]] or conn.target_id not in ids[nodes[conn.target_type]]:
            issues.append(Issue(code="INVALID_ID", field=f"connections.{index}",
                                message="Connection endpoint missing from snapshot."))
        if conn.lead_time_days is not None or conn.capacity is not None or conn.cost_minor is not None:
            issues.append(Issue(code="UNSUPPORTED_CONFIGURATION", field="connections",
                                message="Edge transport overrides are not supported in v1."))
            break
    return issues


def _validate_actions(snap: BusinessSnapshot, strategy: Strategy,
                      horizon: int) -> list[Issue]:
    issues: list[Issue] = []
    supplier_ids = {_str(s.id) for s in snap.suppliers}
    material_ids = {_str(m.id) for m in snap.materials}
    factory_ids = {_str(f.id) for f in snap.factories}
    order_ids = {_str(o.id) for o in snap.orders}

    # Track set_production_cap intervals per factory for overlap detection
    cap_intervals: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
    # Track allocate_inventory intervals per order for overlap detection
    alloc_intervals: dict[str, list[tuple[int, int, int]]] = defaultdict(list)

    for idx, action in enumerate(strategy.actions):
        a = action
        # Interval sanity
        if a.end_day < a.start_day or a.end_day > horizon:
            issues.append(Issue(code="INVALID_WINDOW", field=f"actions.{idx}.end_day",
                                message="Action dates must be ordered and inside the simulation horizon.",
                                day=a.start_day, action_index=idx))

        if isinstance(a, PurchaseMaterial):
            if _str(a.supplier_id) not in supplier_ids:
                issues.append(Issue(code="INVALID_ID", field=f"actions.{idx}.supplier_id",
                                    message="Supplier not found in snapshot.", action_index=idx))
                continue
            if _str(a.material_id) not in material_ids:
                issues.append(Issue(code="INVALID_ID", field=f"actions.{idx}.material_id",
                                    message="Material not found in snapshot.", action_index=idx))
                continue
            # Supplier must supply this material
            sup = next(s for s in snap.suppliers if _str(s.id) == _str(a.supplier_id))
            if _str(sup.material_id) != _str(a.material_id):
                issues.append(Issue(code="INVALID_ID", field=f"actions.{idx}.material_id",
                                    message="Supplier does not supply this material.", action_index=idx))
                continue
            if not sup.is_available:
                issues.append(Issue(code="UNAVAILABLE_SUPPLIER", field=f"actions.{idx}.supplier_id",
                                    message="Supplier is not available.", action_index=idx))
                continue
            # Arrival window check: last order_day + lead = must arrive within horizon
            # Orders placed on start_day..end_day; last order = end_day
            last_arrival = a.end_day + sup.lead_time_days
            if last_arrival > horizon:
                issues.append(Issue(code="INVALID_WINDOW", field=f"actions.{idx}.end_day",
                                    message=f"Last order arrives on day {last_arrival}, "
                                            f"beyond horizon {horizon}.",
                                    day=a.end_day, action_index=idx))

        elif isinstance(a, SetProductionCap):
            if _str(a.factory_id) not in factory_ids:
                issues.append(Issue(code="INVALID_ID", field=f"actions.{idx}.factory_id",
                                    message="Factory not found in snapshot.", action_index=idx))
                continue
            # Check overlapping caps for same factory
            fid = _str(a.factory_id)
            for prev_start, prev_end, prev_idx in cap_intervals[fid]:
                if a.start_day <= prev_end and a.end_day >= prev_start:
                    issues.append(Issue(code="CONFLICTING_ACTIONS",
                                        field=f"actions.{idx}.start_day",
                                        message=f"Overlaps set_production_cap at action {prev_idx}.",
                                        day=a.start_day, action_index=idx))
                    break
            cap_intervals[fid].append((a.start_day, a.end_day, idx))

        elif isinstance(a, AllocateInventory):
            if _str(a.order_id) not in order_ids:
                issues.append(Issue(code="INVALID_ID", field=f"actions.{idx}.order_id",
                                    message="Order not found in snapshot.", action_index=idx))
                continue
            oid = _str(a.order_id)
            for prev_start, prev_end, prev_idx in alloc_intervals[oid]:
                if a.start_day <= prev_end and a.end_day >= prev_start:
                    issues.append(Issue(code="CONFLICTING_ACTIONS",
                                        field=f"actions.{idx}.start_day",
                                        message=f"Overlaps allocate_inventory at action {prev_idx}.",
                                        day=a.start_day, action_index=idx))
                    break
            alloc_intervals[oid].append((a.start_day, a.end_day, idx))

        else:
            issues.append(Issue(code="INVALID_ACTION", field=f"actions.{idx}.type",
                                message=f"Unknown action type.", action_index=idx))

    return issues


def _validate_disruption(snap: BusinessSnapshot, disruption: Disruption) -> list[Issue]:
    issues: list[Issue] = []
    horizon = snap.business.horizon_days
    final_day = disruption.start_day + disruption.duration_days - 1
    if final_day > horizon:
        issues.append(Issue(code="INVALID_WINDOW", field="disruption.duration_days",
                            message=f"Disruption ends on day {final_day}, beyond horizon {horizon}."))

    tid = _str(disruption.target_id)
    if disruption.type == "supplier_shutdown":
        if not any(_str(s.id) == tid for s in snap.suppliers):
            issues.append(Issue(code="INVALID_ID", field="disruption.target_id",
                                message="Supplier not found in snapshot."))
    elif disruption.type == "factory_breakdown":
        if not any(_str(f.id) == tid for f in snap.factories):
            issues.append(Issue(code="INVALID_ID", field="disruption.target_id",
                                message="Factory not found in snapshot."))
    elif disruption.type == "demand_surge":
        if not any(_str(o.id) == tid for o in snap.orders):
            issues.append(Issue(code="INVALID_ID", field="disruption.target_id",
                                message="Order not found in snapshot."))
    return issues


# ---------------------------------------------------------------------------
# Core simulation
# ---------------------------------------------------------------------------

def simulate(
    business: BusinessSnapshot,
    disruption: Disruption | None = None,
    strategy: Strategy | None = None,
) -> SimulationResult:
    """
    Pure deterministic simulation.  Never mutates inputs.
    Returns SimulationResult with is_feasible=False and validation_errors on
    invalid inputs; returns a fully populated feasible result otherwise.
    """
    # Work on deep copies to guarantee immutability of inputs
    snap = copy.deepcopy(business)
    dis = copy.deepcopy(disruption)
    strat = copy.deepcopy(strategy)

    assumptions: list[str] = []
    validation_errors: list[Issue] = []

    # --- snapshot topology check ---
    topo_issues = _validate_snapshot(snap)
    if topo_issues:
        return SimulationResult(is_feasible=False, validation_errors=topo_issues,
                                assumptions=assumptions)

    # --- disruption validation ---
    if dis is not None:
        d_issues = _validate_disruption(snap, dis)
        if d_issues:
            return SimulationResult(is_feasible=False, validation_errors=d_issues,
                                    assumptions=assumptions)

    # --- action validation ---
    horizon = snap.business.horizon_days
    if strat is not None:
        a_issues = _validate_actions(snap, strat, horizon)
        if a_issues:
            return SimulationResult(is_feasible=False, validation_errors=a_issues,
                                    assumptions=assumptions)

    # --- build indexes ---
    factory = snap.factories[0]
    warehouse = snap.warehouses[0]
    product = snap.products[0]
    pid = _str(product.id)

    suppliers_by_id = {_str(s.id): s for s in snap.suppliers}

    # BOM: material_id -> units_required
    bom: dict[str, int] = {}
    for item in snap.product_materials:
        if _str(item.product_id) == pid:
            bom[_str(item.material_id)] = item.units_required

    orders_by_id = {_str(o.id): o for o in snap.orders}

    # Initial inventory (mutable copies)
    raw_stock: dict[str, int] = defaultdict(int)
    for ri in snap.raw_inventory:
        raw_stock[_str(ri.material_id)] += ri.quantity

    finished_stock: dict[str, int] = defaultdict(int)
    for fi in snap.finished_inventory:
        finished_stock[_str(fi.product_id)] += fi.quantity

    # --- pre-compute disruption affected-day sets ---
    shutdown_days: set[int] = set()   # days supplier is shut down
    shutdown_supplier_id: str | None = None
    breakdown_days: set[int] = set()
    surge_order_id: str | None = None
    surge_multiplier = Decimal(1)
    shutdown_factor = breakdown_factor = Decimal(1)
    surge_days: set[int] = set()

    if dis is not None:
        start = dis.start_day
        end = dis.start_day + dis.duration_days - 1
        affected = set(range(start, end + 1))
        if dis.type == "supplier_shutdown":
            shutdown_supplier_id = _str(dis.target_id)
            shutdown_days = affected
            shutdown_factor = 1 - Decimal(str(dis.severity))
        elif dis.type == "factory_breakdown":
            breakdown_days = affected
            breakdown_factor = 1 - Decimal(str(dis.severity))
        elif dis.type == "demand_surge":
            surge_order_id = _str(dis.target_id)
            surge_multiplier = Decimal(str(dis.multiplier))
            surge_days = affected

    # --- pre-compute strategy overrides ---
    # production caps per factory per day
    prod_cap_by_day: dict[int, int] = {}  # day -> cap (applies to our single factory)
    # priority overrides per order per day
    priority_override: dict[str, dict[int, int]] = defaultdict(dict)  # order_id -> day -> priority
    # Keep original indices so even identical purchase actions have distinct issue paths.
    purchases: list[tuple[int, int, PurchaseMaterial]] = []
    if strat is not None:
        for index, action in enumerate(strat.actions):
            if isinstance(action, PurchaseMaterial):
                for d in range(action.start_day, action.end_day + 1):
                    purchases.append((d, index, action))
            elif isinstance(action, SetProductionCap):
                for d in range(action.start_day, action.end_day + 1):
                    prod_cap_by_day[d] = action.daily_cap
            elif isinstance(action, AllocateInventory):
                for d in range(action.start_day, action.end_day + 1):
                    priority_override[_str(action.order_id)][d] = action.priority

    # --- normal supplier policy ---
    # Active + available suppliers place orders each day if arrival within horizon.
    # Key: (order_day, supplier_id) -> quantity.  Normal purchases only.
    normal_schedule: dict[tuple[int, str], int] = {}
    for sup in snap.suppliers:
        sid = _str(sup.id)
        if not (sup.is_active and sup.is_available):
            continue
        for order_day in range(1, horizon + 1):
            arrival = order_day + sup.lead_time_days
            if arrival > horizon:
                continue
            # On shutdown days, effective capacity is floor(cap * (1-severity))
            if sid == shutdown_supplier_id and order_day in shutdown_days:
                eff = _scaled(sup.capacity_per_day, shutdown_factor, ROUND_FLOOR)
                if eff <= 0:
                    continue
                qty = eff
            else:
                qty = sup.capacity_per_day
            normal_schedule[(order_day, sid)] = qty

    # Pre-compute normal procurement cost (booked at order placement)
    normal_cost_by_day: dict[int, int] = defaultdict(int)
    for (order_day, sid), qty in normal_schedule.items():
        sup = suppliers_by_id[sid]
        normal_cost_by_day[order_day] += qty * sup.unit_cost_minor

    arrivals_by_day: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for (order_day, sid), qty in normal_schedule.items():
        sup = suppliers_by_id[sid]
        arrivals_by_day[order_day + sup.lead_time_days][_str(sup.material_id)] += qty

    budget = snap.business.emergency_budget_minor
    percent = Decimal(str(snap.business.constraints.get(BUDGET_LIMIT, 100)))
    limit = _scaled(budget, percent / 100, ROUND_FLOOR)
    emergency_cost_by_day: dict[int, int] = defaultdict(int)
    total_emergency_committed = 0
    combined = defaultdict(int, normal_schedule)
    for day, index, action in sorted(purchases, key=lambda entry: entry[:2]):
        sid = _str(action.supplier_id)
        sup = suppliers_by_id[sid]
        capacity = sup.capacity_per_day
        if sid == shutdown_supplier_id and day in shutdown_days:
            capacity = _scaled(capacity, shutdown_factor, ROUND_FLOOR)
        combined[day, sid] += action.quantity_per_day
        cost = action.quantity_per_day * sup.unit_cost_minor
        total_emergency_committed += cost
        if combined[day, sid] > capacity or total_emergency_committed > limit:
            over_capacity = combined[day, sid] > capacity
            issue = Issue(
                code="CAPACITY_EXCEEDED" if over_capacity else "BUDGET_EXCEEDED",
                field=f"actions.{index}.quantity_per_day", day=day, action_index=index,
                message=(f"Combined purchases exceed supplier capacity {capacity}."
                         if over_capacity else f"Emergency commitments exceed {limit} paise."),
            )
            return SimulationResult(is_feasible=False, validation_errors=[issue])
        emergency_cost_by_day[day] += cost
        arrivals_by_day[day + sup.lead_time_days][_str(action.material_id)] += action.quantity_per_day

    # Preserve the creation day of each demand batch, including partially served batches.
    pending: list[tuple[int, str, int]] = []
    pending_demand: dict[str, int] = defaultdict(int)
    # --- day loop ---
    daily_results: list[DailyResult] = []
    cumulative_emergency_committed = 0

    total_demand_units = 0
    total_fulfilled_units = 0
    total_gross_revenue = 0
    total_normal_cost = 0
    total_emergency_cost = 0
    total_operating_cost = 0

    for day in range(1, horizon + 1):
        # ---- 1. Arrivals ----
        day_arrivals: dict[str, int] = dict(arrivals_by_day.get(day, {}))
        for mid, qty in day_arrivals.items():
            raw_stock[mid] += qty

        # ---- 2. Warehouse capacity check after raw arrivals ----
        if warehouse.storage_limit is not None:
            total_stored = sum(raw_stock.values()) + sum(finished_stock.values())
            if total_stored > warehouse.storage_limit:
                validation_errors.append(Issue(
                    code="STORAGE_EXCEEDED",
                    field="warehouse.storage_limit",
                    message=f"Warehouse capacity exceeded on day {day}.",
                    day=day,
                ))
                return SimulationResult(is_feasible=False, validation_errors=validation_errors,
                                        assumptions=assumptions)

        # ---- 3. Production ----
        # Effective factory capacity
        if dis is not None and dis.type == "factory_breakdown" and day in breakdown_days:
            eff_factory_cap = _scaled(factory.capacity_per_day, breakdown_factor, ROUND_FLOOR)
        else:
            eff_factory_cap = factory.capacity_per_day

        # Strategy production cap
        if day in prod_cap_by_day:
            eff_factory_cap = min(eff_factory_cap, prod_cap_by_day[day])

        # BOM constraint: how many units can we make from available raw stock
        bom_cap = eff_factory_cap
        for mid, units_req in bom.items():
            available = raw_stock.get(mid, 0)
            if units_req > 0:
                bom_cap = min(bom_cap, available // units_req)

        produced = max(0, bom_cap)

        # Consume materials
        for mid, units_req in bom.items():
            raw_stock[mid] = raw_stock.get(mid, 0) - produced * units_req
            if raw_stock[mid] < 0:
                # Should never happen given the floor calc above
                validation_errors.append(Issue(
                    code="INSUFFICIENT_STOCK", field=f"raw_inventory.{mid}",
                    message=f"Negative raw inventory on day {day}.", day=day,
                ))
                return SimulationResult(is_feasible=False, validation_errors=validation_errors,
                                        assumptions=assumptions)

        finished_stock[pid] = finished_stock.get(pid, 0) + produced
        operating_cost_day = produced * factory.operating_cost_minor

        # Warehouse check after production
        if warehouse.storage_limit is not None:
            total_stored = sum(raw_stock.values()) + sum(finished_stock.values())
            if total_stored > warehouse.storage_limit:
                validation_errors.append(Issue(
                    code="STORAGE_EXCEEDED", field="warehouse.storage_limit",
                    message=f"Warehouse capacity exceeded after production on day {day}.",
                    day=day,
                ))
                return SimulationResult(is_feasible=False, validation_errors=validation_errors,
                                        assumptions=assumptions)

        # ---- 4. New demand ----
        new_demand: dict[str, int] = {}
        for order in snap.orders:
            oid = _str(order.id)
            if order.demand_type == "once" and day != order.due_day:
                continue
            if order.due_day is not None and day > order.due_day:
                continue
            qty = order.quantity
            if oid == surge_order_id and day in surge_days:
                qty = _scaled(qty, surge_multiplier, ROUND_CEILING)
            new_demand[oid] = qty
            total_demand_units += qty
            pending.append((day, oid, qty))
            pending_demand[oid] += qty

        # Rank outstanding batches, not entire orders. Today's demand cannot skip older work.
        def priority(batch: tuple[int, str, int]) -> tuple[int, int, str]:
            created, oid, _ = batch
            return priority_override[oid].get(day, orders_by_id[oid].priority), created, oid

        day_fulfillment: dict[str, int] = defaultdict(int)
        if finished_stock[pid]:
            remaining = []
            for created, oid, qty in sorted(pending, key=priority):
                served = min(finished_stock[pid], qty)
                finished_stock[pid] -= served
                pending_demand[oid] -= served
                day_fulfillment[oid] += served
                if served < qty:
                    remaining.append((created, oid, qty - served))
            pending = remaining
        fulfilled_today = sum(day_fulfillment.values())
        day_gross_revenue = fulfilled_today * product.selling_price_minor
        total_fulfilled_units += fulfilled_today
        total_gross_revenue += day_gross_revenue
        day_backlog = {oid: qty for oid, qty in pending_demand.items() if qty}

        # ---- 7. Costs for this day ----
        normal_cost_day = normal_cost_by_day.get(day, 0)
        emerg_cost_day = emergency_cost_by_day.get(day, 0)
        cumulative_emergency_committed += emerg_cost_day

        total_normal_cost += normal_cost_day
        total_emergency_cost += emerg_cost_day
        total_operating_cost += operating_cost_day

        # ---- 8. Record daily result ----
        daily_results.append(DailyResult(
            day=day,
            arrivals={k: v for k, v in day_arrivals.items() if v},
            raw_inventory={k: v for k, v in raw_stock.items() if v},
            finished_inventory={pid: finished_stock.get(pid, 0)} if finished_stock.get(pid, 0) else {},
            production={pid: produced} if produced else {},
            demand={k: v for k, v in new_demand.items() if v},
            fulfillment={k: v for k, v in day_fulfillment.items() if v},
            backlog={k: v for k, v in day_backlog.items() if v},
            gross_revenue_minor=day_gross_revenue,
            normal_procurement_cost_minor=normal_cost_day,
            emergency_procurement_cost_minor=emerg_cost_day,
            operating_cost_minor=operating_cost_day,
            emergency_committed_minor=cumulative_emergency_committed,
        ))

    # ---- Metrics ----
    # Zero demand edge case
    if total_demand_units == 0:
        fulfillment_pct = 100.0
        assumptions.append("No demand was placed during this simulation; fulfillment reported as 100%.")
    else:
        # Round half-up to 2 decimal places
        raw_pct = Decimal(str(100 * total_fulfilled_units)) / Decimal(str(total_demand_units))
        fulfillment_pct = float(raw_pct.quantize(Decimal("0.01"), rounding="ROUND_HALF_UP"))

    final_backlog = sum(pending_demand.values())
    total_cost = total_normal_cost + total_emergency_cost + total_operating_cost
    remaining_budget = budget - total_emergency_committed

    # Standard assumptions
    assumptions += [
        "Normal active supplier policy: orders placed each day for arrivals within the horizon.",
        f"Horizon: {horizon} days. Lead-time convention: arrival_day = order_day + lead_time_days.",
        "Emergency committed costs are booked at order placement; arrivals carry no additional cost.",
        f"Emergency commitment ceiling: {limit} paise ({percent}% of budget).",
        "Storage limit applies to combined raw and finished unit counts.",
    ]
    if strat is None or not any(isinstance(a, PurchaseMaterial) for a in strat.actions):
        assumptions.append("No emergency procurement actions in this scenario.")

    metrics = Metrics(
        total_demand=total_demand_units,
        total_fulfilled=total_fulfilled_units,
        fulfillment_percentage=fulfillment_pct,
        final_backlog=final_backlog,
        gross_revenue_minor=total_gross_revenue,
        normal_procurement_cost_minor=total_normal_cost,
        emergency_procurement_cost_minor=total_emergency_cost,
        operating_cost_minor=total_operating_cost,
        total_cost_minor=total_cost,
        remaining_budget_minor=remaining_budget,
    )

    return SimulationResult(
        is_feasible=True,
        metrics=metrics,
        daily_results=daily_results,
        validation_errors=[],
        assumptions=assumptions,
    )
