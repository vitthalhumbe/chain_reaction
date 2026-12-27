"""Deterministic, scoped domain tools for the five ChainReaction AI agents.

Every numerical fact consumed by an agent comes from these pure Python tools
operating on the frozen BusinessSnapshot and deterministic SimulationResult.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, localcontext
from typing import Any

from schemas.engine_result import SimulationResult
from schemas.simulation import BusinessSnapshot, Disruption, ScenarioDisruption
from schemas.strategy import Candidate

BUDGET_LIMIT_KEY = "max_emergency_budget_utilization_pct"


def _scaled(units: int, factor: Decimal, rounding: str) -> int:
    with localcontext() as ctx:
        ctx.prec = 50
        return int((units * factor).to_integral_value(rounding=rounding))


def _disruption_events(disruption: dict[str, Any] | None) -> list[Disruption]:
    if not disruption:
        return []
    parsed = ScenarioDisruption.model_validate(disruption)
    return [parsed, *parsed.additional]


def _disruption_effects(disruption: dict[str, Any] | None) -> dict[str, dict[tuple[str, int], Decimal]]:
    effects: dict[str, dict[tuple[str, int], Decimal]] = {
        "supplier_shutdown": {},
        "factory_breakdown": {},
        "demand_surge": {},
    }
    for event in _disruption_events(disruption):
        schedule = effects[event.type]
        factor = Decimal(str(event.multiplier if event.type == "demand_surge" else event.severity))
        for day in range(event.start_day, event.start_day + event.duration_days):
            key = (str(event.target_id), day)
            schedule[key] = max(schedule.get(key, Decimal(0)), factor)
    return effects


def _effective_capacity(base_cap: int, effects_map: dict[tuple[str, int], Decimal], entity_id: str, day: int) -> int:
    severity = effects_map.get((entity_id, day))
    if not severity:
        return base_cap
    return _scaled(base_cap, Decimal(1) - severity, ROUND_FLOOR)


def get_budget_ceiling_minor(snap: BusinessSnapshot) -> int:
    percent = Decimal(str(snap.business.constraints.get(BUDGET_LIMIT_KEY, 100)))
    return _scaled(snap.business.emergency_budget_minor, percent / Decimal(100), ROUND_FLOOR)


def _inr(minor: int) -> float:
    return round(minor / 100, 2)


# ---------------------------------------------------------------------------
# Orchestrator tools
# ---------------------------------------------------------------------------

def get_business_state(business_data: dict[str, Any]) -> dict[str, Any]:
    snap = BusinessSnapshot.model_validate(business_data)
    budget_ceiling = get_budget_ceiling_minor(snap)
    target = float(snap.business.objective.get("target_fulfillment_pct", 100))
    return {
        "business_id": str(snap.business.id),
        "name": snap.business.name,
        "horizon_days": snap.business.horizon_days,
        "currency": snap.business.currency,
        "emergency_budget_minor": snap.business.emergency_budget_minor,
        "emergency_budget_ceiling_minor": budget_ceiling,
        "emergency_budget_ceiling_inr": _inr(budget_ceiling),
        "target_fulfillment_pct": target,
        "counts": {
            "materials": len(snap.materials),
            "suppliers": len(snap.suppliers),
            "products": len(snap.products),
            "factories": len(snap.factories),
            "warehouses": len(snap.warehouses),
            "orders": len(snap.orders),
        },
    }


def analyze_dependencies(business_data: dict[str, Any], disruption: dict[str, Any] | None) -> dict[str, Any]:
    snap = BusinessSnapshot.model_validate(business_data)
    events = _disruption_events(disruption)
    effects = _disruption_effects(disruption)
    horizon = snap.business.horizon_days

    suppliers_by_id = {str(s.id): s for s in snap.suppliers}
    factories_by_id = {str(f.id): f for f in snap.factories}
    orders_by_id = {str(o.id): o for o in snap.orders}
    materials_by_id = {str(m.id): m for m in snap.materials}
    products_by_id = {str(p.id): p for p in snap.products}

    bom_by_product: dict[str, list[tuple[str, int]]] = defaultdict(list)
    products_by_material: dict[str, set[str]] = defaultdict(set)
    for item in snap.product_materials:
        bom_by_product[str(item.product_id)].append((str(item.material_id), item.units_required))
        products_by_material[str(item.material_id)].add(str(item.product_id))

    affected_suppliers: set[str] = set()
    affected_materials: set[str] = set()
    affected_factories: set[str] = set()
    affected_products: set[str] = set()
    affected_orders: set[str] = set()
    event_summaries: list[dict[str, Any]] = []

    for event in events:
        tid = str(event.target_id)
        end_day = min(horizon, event.start_day + event.duration_days - 1)
        summary: dict[str, Any] = {
            "type": event.type,
            "target_id": tid,
            "start_day": event.start_day,
            "end_day": end_day,
            "duration_days": event.duration_days,
        }
        if event.type == "supplier_shutdown":
            summary["severity"] = event.severity
            if tid in suppliers_by_id:
                sup = suppliers_by_id[tid]
                mid = str(sup.material_id)
                affected_suppliers.add(tid)
                affected_materials.add(mid)
                summary["target_name"] = sup.name
                summary["material_name"] = materials_by_id[mid].name if mid in materials_by_id else mid
                for pid in products_by_material.get(mid, ()):
                    affected_products.add(pid)
                    for fac in snap.factories:
                        if str(fac.product_id) == pid:
                            affected_factories.add(str(fac.id))
                    for order in snap.orders:
                        if str(order.product_id) == pid:
                            affected_orders.add(str(order.id))
        elif event.type == "factory_breakdown":
            summary["severity"] = event.severity
            if tid in factories_by_id:
                fac = factories_by_id[tid]
                pid = str(fac.product_id)
                affected_factories.add(tid)
                affected_products.add(pid)
                summary["target_name"] = fac.name
                for mid, _ in bom_by_product.get(pid, ()):
                    affected_materials.add(mid)
                for order in snap.orders:
                    if str(order.product_id) == pid:
                        affected_orders.add(str(order.id))
        elif event.type == "demand_surge":
            summary["multiplier"] = event.multiplier
            if tid in orders_by_id:
                order = orders_by_id[tid]
                pid = str(order.product_id)
                affected_orders.add(tid)
                affected_products.add(pid)
                summary["target_name"] = order.name
                for mid, _ in bom_by_product.get(pid, ()):
                    affected_materials.add(mid)
                for fac in snap.factories:
                    if str(fac.product_id) == pid:
                        affected_factories.add(str(fac.id))
        event_summaries.append(summary)

    # Calculate total material demand across horizon (including demand surges)
    total_material_needed: dict[str, int] = defaultdict(int)
    for order in snap.orders:
        oid = str(order.id)
        pid = str(order.product_id)
        for day in range(1, horizon + 1):
            if order.demand_type == "once" and day != order.due_day:
                continue
            if order.due_day is not None and day > order.due_day:
                continue
            qty = order.quantity
            mult = effects["demand_surge"].get((oid, day))
            if mult:
                qty = _scaled(qty, mult, ROUND_CEILING)
            for mid, per_unit in bom_by_product.get(pid, ()):
                total_material_needed[mid] += qty * per_unit

    opening_raw: dict[str, int] = defaultdict(int)
    for row in snap.raw_inventory:
        opening_raw[str(row.material_id)] += row.quantity

    opening_finished: dict[str, int] = defaultdict(int)
    for row in snap.finished_inventory:
        opening_finished[str(row.product_id)] += row.quantity

    # Expected normal supplier arrivals within horizon (under disruption)
    normal_arrivals: dict[str, int] = defaultdict(int)
    for sup in snap.suppliers:
        if not (sup.is_active and sup.is_available):
            continue
        sid = str(sup.id)
        mid = str(sup.material_id)
        for order_day in range(1, horizon + 1):
            if order_day + sup.lead_time_days > horizon:
                continue
            cap = _effective_capacity(sup.capacity_per_day, effects["supplier_shutdown"], sid, order_day)
            normal_arrivals[mid] += cap

    material_shortages: dict[str, int] = {}
    for mid, required in total_material_needed.items():
        # Approximate finished stock credit via BOM
        covered_by_finished = 0
        for pid in products_by_material.get(mid, ()):
            for b_mid, per_unit in bom_by_product.get(pid, ()):
                if b_mid == mid:
                    covered_by_finished += opening_finished.get(pid, 0) * per_unit
        available = opening_raw.get(mid, 0) + normal_arrivals.get(mid, 0) + covered_by_finished
        shortage = max(0, required - available)
        if shortage > 0 or mid in affected_materials:
            material_shortages[mid] = shortage

    # Check if any alternative available supplier has spare emergency capacity within horizon
    has_spare_supply = False
    for sup in snap.suppliers:
        if not sup.is_available:
            continue
        max_order_day = horizon - sup.lead_time_days
        if max_order_day < 1:
            continue
        sid = str(sup.id)
        for day in range(1, max_order_day + 1):
            eff_cap = _effective_capacity(sup.capacity_per_day, effects["supplier_shutdown"], sid, day)
            normal_used = eff_cap if sup.is_active else 0
            if eff_cap - normal_used > 0:
                has_spare_supply = True
                break
        if has_spare_supply:
            break

    return {
        "events": event_summaries,
        "affected_suppliers": sorted(affected_suppliers),
        "affected_materials": [
            {"id": mid, "name": materials_by_id[mid].name if mid in materials_by_id else mid}
            for mid in sorted(affected_materials)
        ],
        "affected_factories": sorted(affected_factories),
        "affected_products": [
            {"id": pid, "name": products_by_id[pid].name if pid in products_by_id else pid}
            for pid in sorted(affected_products)
        ],
        "affected_orders": sorted(affected_orders),
        "material_shortages": material_shortages,
        "total_material_needed": dict(total_material_needed),
        "opening_raw_inventory": dict(opening_raw),
        "opening_finished_inventory": dict(opening_finished),
        "normal_arrivals_under_disruption": dict(normal_arrivals),
        "has_spare_supply": has_spare_supply,
    }


def compare_strategies(candidates: list[Candidate]) -> list[dict[str, Any]]:
    rows = []
    for cand in candidates:
        m = cand.result.metrics
        rows.append({
            "strategy_id": str(cand.strategy.id),
            "name": cand.strategy.name,
            "rank": cand.rank,
            "is_feasible": cand.result.is_feasible,
            "total_fulfilled": m.total_fulfilled if m else None,
            "fulfillment_percentage": m.fulfillment_percentage if m else None,
            "emergency_cost_minor": m.emergency_procurement_cost_minor if m else None,
            "emergency_cost_inr": _inr(m.emergency_procurement_cost_minor) if m else None,
            "remaining_budget_minor": m.remaining_budget_minor if m else None,
            "error_count": len(cand.result.validation_errors),
        })
    return rows


# ---------------------------------------------------------------------------
# Procurement tools
# ---------------------------------------------------------------------------

def find_suppliers(
    business_data: dict[str, Any],
    disruption: dict[str, Any] | None,
    material_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    snap = BusinessSnapshot.model_validate(business_data)
    effects = _disruption_effects(disruption)
    horizon = snap.business.horizon_days
    mat_names = {str(m.id): m.name for m in snap.materials}
    wanted = set(material_ids) if material_ids else {str(m.id) for m in snap.materials}

    options: list[dict[str, Any]] = []
    for sup in snap.suppliers:
        mid = str(sup.material_id)
        if mid not in wanted:
            continue
        sid = str(sup.id)
        max_order_day = horizon - sup.lead_time_days
        spare_by_day: dict[int, int] = {}
        for day in range(1, max(0, max_order_day) + 1):
            eff_cap = _effective_capacity(sup.capacity_per_day, effects["supplier_shutdown"], sid, day)
            normal_used = eff_cap if (sup.is_active and sup.is_available) else 0
            spare = max(0, eff_cap - normal_used)
            if spare > 0:
                spare_by_day[day] = spare

        options.append({
            "supplier_id": sid,
            "name": sup.name,
            "material_id": mid,
            "material_name": mat_names.get(mid, mid),
            "is_available": sup.is_available,
            "is_active": sup.is_active,
            "capacity_per_day": sup.capacity_per_day,
            "unit_cost_minor": sup.unit_cost_minor,
            "unit_cost_inr": _inr(sup.unit_cost_minor),
            "lead_time_days": sup.lead_time_days,
            "max_order_day": max_order_day,
            "first_arrival_if_ordered_day_1": 1 + sup.lead_time_days if max_order_day >= 1 else None,
            "spare_capacity_days": list(spare_by_day.keys()),
            "total_spare_units": sum(spare_by_day.values()),
            "max_cost_at_full_spare_minor": sum(spare_by_day.values()) * sup.unit_cost_minor,
            "max_cost_at_full_spare_inr": _inr(sum(spare_by_day.values()) * sup.unit_cost_minor),
            "can_order_emergency": bool(sup.is_available and max_order_day >= 1 and spare_by_day),
        })

    # Cheapest available alternatives first
    options.sort(key=lambda o: (not o["can_order_emergency"], o["is_active"], o["unit_cost_minor"], o["lead_time_days"]))
    return options


def check_supplier_capacity(
    business_data: dict[str, Any],
    disruption: dict[str, Any] | None,
    supplier_id: str,
    start_day: int,
    end_day: int,
) -> dict[str, Any]:
    snap = BusinessSnapshot.model_validate(business_data)
    effects = _disruption_effects(disruption)
    sup = next((s for s in snap.suppliers if str(s.id) == supplier_id), None)
    if sup is None:
        return {"found": False, "available_by_day": {}}
    by_day = {}
    for day in range(start_day, end_day + 1):
        eff = _effective_capacity(sup.capacity_per_day, effects["supplier_shutdown"], supplier_id, day)
        normal_used = eff if (sup.is_active and sup.is_available) else 0
        by_day[day] = max(0, eff - normal_used) if sup.is_available else 0
    return {"found": True, "supplier_name": sup.name, "available_by_day": by_day}


def calculate_procurement_cost(unit_cost_minor: int, quantity_per_day: int, start_day: int, end_day: int) -> dict[str, Any]:
    days = max(0, end_day - start_day + 1)
    total_units = quantity_per_day * days
    total_minor = total_units * unit_cost_minor
    return {
        "order_days": days,
        "total_units": total_units,
        "total_cost_minor": total_minor,
        "total_cost_inr": _inr(total_minor),
    }


def estimate_delivery_time(order_day: int, lead_time_days: int, horizon_days: int) -> dict[str, Any]:
    arrival_day = order_day + lead_time_days
    return {"order_day": order_day, "arrival_day": arrival_day, "within_horizon": arrival_day <= horizon_days}


# ---------------------------------------------------------------------------
# Production tools
# ---------------------------------------------------------------------------

def get_production_capacity(business_data: dict[str, Any], disruption: dict[str, Any] | None) -> list[dict[str, Any]]:
    snap = BusinessSnapshot.model_validate(business_data)
    effects = _disruption_effects(disruption)
    horizon = snap.business.horizon_days
    prod_names = {str(p.id): p.name for p in snap.products}
    rows = []
    for fac in snap.factories:
        fid = str(fac.id)
        daily_caps = {
            day: _effective_capacity(fac.capacity_per_day, effects["factory_breakdown"], fid, day)
            for day in range(1, horizon + 1)
        }
        rows.append({
            "factory_id": fid,
            "name": fac.name,
            "product_id": str(fac.product_id),
            "product_name": prod_names.get(str(fac.product_id), str(fac.product_id)),
            "nominal_capacity_per_day": fac.capacity_per_day,
            "operating_cost_minor": fac.operating_cost_minor,
            "effective_capacity_by_day": daily_caps,
            "total_effective_capacity": sum(daily_caps.values()),
        })
    return rows


def get_material_requirements(business_data: dict[str, Any]) -> list[dict[str, Any]]:
    snap = BusinessSnapshot.model_validate(business_data)
    prod_names = {str(p.id): p.name for p in snap.products}
    mat_names = {str(m.id): m.name for m in snap.materials}
    return [
        {
            "product_id": str(item.product_id),
            "product_name": prod_names.get(str(item.product_id), str(item.product_id)),
            "material_id": str(item.material_id),
            "material_name": mat_names.get(str(item.material_id), str(item.material_id)),
            "units_required": item.units_required,
        }
        for item in snap.product_materials
    ]


def calculate_max_output(
    business_data: dict[str, Any],
    disruption: dict[str, Any] | None,
    purchases: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    snap = BusinessSnapshot.model_validate(business_data)
    effects = _disruption_effects(disruption)
    horizon = snap.business.horizon_days
    suppliers_by_id = {str(s.id): s for s in snap.suppliers}

    arrivals_by_day: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for sup in snap.suppliers:
        if not (sup.is_active and sup.is_available):
            continue
        sid = str(sup.id)
        for day in range(1, horizon + 1):
            if day + sup.lead_time_days <= horizon:
                qty = _effective_capacity(sup.capacity_per_day, effects["supplier_shutdown"], sid, day)
                if qty:
                    arrivals_by_day[day + sup.lead_time_days][str(sup.material_id)] += qty

    for order in purchases or []:
        sup = suppliers_by_id.get(str(order.get("supplier_id", "")))
        if not sup:
            continue
        start = int(order.get("start_day", 1))
        end = int(order.get("end_day", start))
        qty = int(order.get("quantity_per_day", 0))
        for day in range(start, end + 1):
            arrival = day + sup.lead_time_days
            if 1 <= arrival <= horizon and qty > 0:
                arrivals_by_day[arrival][str(sup.material_id)] += qty

    raw_stock: dict[str, int] = defaultdict(int)
    for row in snap.raw_inventory:
        raw_stock[str(row.material_id)] += row.quantity

    total_by_day: dict[int, dict[str, int]] = {}
    for day in range(1, horizon + 1):
        for mid, qty in arrivals_by_day[day].items():
            raw_stock[mid] += qty
        total_by_day[day] = dict(arrivals_by_day[day])

    return {
        "projected_arrivals_by_day": total_by_day,
        "cumulative_material_available": dict(raw_stock),
    }


def generate_production_schedule(
    business_data: dict[str, Any],
    disruption: dict[str, Any] | None,
    purchases: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "capacities": get_production_capacity(business_data, disruption),
        "bom": get_material_requirements(business_data),
        "supply_projection": calculate_max_output(business_data, disruption, purchases),
    }


# ---------------------------------------------------------------------------
# Logistics tools
# ---------------------------------------------------------------------------

def get_inventory(business_data: dict[str, Any]) -> dict[str, Any]:
    snap = BusinessSnapshot.model_validate(business_data)
    raw: dict[str, int] = defaultdict(int)
    finished: dict[str, int] = defaultdict(int)
    for r in snap.raw_inventory:
        raw[str(r.material_id)] += r.quantity
    for f in snap.finished_inventory:
        finished[str(f.product_id)] += f.quantity
    return {"raw": dict(raw), "finished": dict(finished)}


def get_pending_orders(business_data: dict[str, Any], disruption: dict[str, Any] | None) -> list[dict[str, Any]]:
    snap = BusinessSnapshot.model_validate(business_data)
    effects = _disruption_effects(disruption)
    horizon = snap.business.horizon_days
    prod_names = {str(p.id): p.name for p in snap.products}
    rows = []
    for order in sorted(snap.orders, key=lambda o: (o.priority, o.due_day or 999, str(o.id))):
        oid = str(order.id)
        total_qty = 0
        for day in range(1, horizon + 1):
            if order.demand_type == "once" and day != order.due_day:
                continue
            if order.due_day is not None and day > order.due_day:
                continue
            q = order.quantity
            mult = effects["demand_surge"].get((oid, day))
            if mult:
                q = _scaled(q, mult, ROUND_CEILING)
            total_qty += q
        rows.append({
            "order_id": oid,
            "name": order.name,
            "product_id": str(order.product_id),
            "product_name": prod_names.get(str(order.product_id), str(order.product_id)),
            "demand_type": order.demand_type,
            "quantity_per_event": order.quantity,
            "total_horizon_demand": total_qty,
            "due_day": order.due_day,
            "priority": order.priority,
        })
    return rows


def allocate_inventory(business_data: dict[str, Any], disruption: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "inventory": get_inventory(business_data),
        "orders": get_pending_orders(business_data, disruption),
    }


def estimate_delivery_delays(disrupted_result: dict[str, Any] | None) -> dict[str, Any]:
    if not disrupted_result or not disrupted_result.get("metrics"):
        return {"final_backlog": 0, "delayed_order_ids": []}
    daily = disrupted_result.get("daily_results", [])
    last_backlog = daily[-1].get("backlog", {}) if daily else {}
    return {
        "final_backlog": disrupted_result["metrics"].get("final_backlog", 0),
        "delayed_order_ids": sorted(k for k, v in last_backlog.items() if v > 0),
    }


# ---------------------------------------------------------------------------
# Finance tools (deterministic source of truth)
# ---------------------------------------------------------------------------

def calculate_total_cost(result: SimulationResult) -> dict[str, Any]:
    m = result.metrics
    if not m:
        return {"total_cost_minor": 0, "total_cost_inr": 0.0}
    return {
        "normal_procurement_cost_minor": m.normal_procurement_cost_minor,
        "emergency_procurement_cost_minor": m.emergency_procurement_cost_minor,
        "operating_cost_minor": m.operating_cost_minor,
        "total_cost_minor": m.total_cost_minor,
        "total_cost_inr": _inr(m.total_cost_minor),
    }


def calculate_revenue(result: SimulationResult) -> dict[str, Any]:
    m = result.metrics
    if not m:
        return {"gross_revenue_minor": 0, "gross_revenue_inr": 0.0}
    return {
        "gross_revenue_minor": m.gross_revenue_minor,
        "gross_revenue_inr": _inr(m.gross_revenue_minor),
    }


def estimate_profit(result: SimulationResult) -> dict[str, Any]:
    m = result.metrics
    if not m:
        return {"gross_minus_total_cost_minor": 0, "gross_minus_total_cost_inr": 0.0}
    margin = m.gross_revenue_minor - m.total_cost_minor
    return {
        "gross_minus_total_cost_minor": margin,
        "gross_minus_total_cost_inr": _inr(margin),
        "note": "Gross revenue minus simulated procurement and operating costs (excludes unmodeled overhead).",
    }


def validate_budget(business_data: dict[str, Any], result: SimulationResult) -> dict[str, Any]:
    snap = BusinessSnapshot.model_validate(business_data)
    ceiling = get_budget_ceiling_minor(snap)
    if not result.is_feasible or not result.metrics:
        budget_errors = [e.message for e in result.validation_errors if e.code == "BUDGET_EXCEEDED"]
        return {
            "budget_feasible": len(budget_errors) == 0 and result.is_feasible,
            "emergency_budget_ceiling_minor": ceiling,
            "emergency_budget_ceiling_inr": _inr(ceiling),
            "emergency_spend_minor": None,
            "remaining_budget_minor": None,
            "errors": budget_errors,
        }
    spend = result.metrics.emergency_procurement_cost_minor
    remaining = ceiling - spend
    return {
        "budget_feasible": spend <= ceiling,
        "emergency_budget_ceiling_minor": ceiling,
        "emergency_budget_ceiling_inr": _inr(ceiling),
        "emergency_spend_minor": spend,
        "emergency_spend_inr": _inr(spend),
        "remaining_budget_minor": remaining,
        "remaining_budget_inr": _inr(remaining),
        "utilization_pct": round((spend / ceiling) * 100, 2) if ceiling > 0 else (0.0 if spend == 0 else 100.0),
        "errors": [] if spend <= ceiling else [f"Emergency spend {spend} paise exceeds ceiling {ceiling} paise."],
    }
