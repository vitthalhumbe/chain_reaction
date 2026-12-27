"""Per-location stock and deterministic routing for a frozen business."""
from collections import Counter, defaultdict

from schemas.engine_result import Issue, WarehouseStock
from schemas.simulation import BusinessSnapshot


class Warehouses:
    def __init__(self, snap: BusinessSnapshot):
        self.locations = {w.id: w for w in sorted(snap.warehouses, key=lambda w: w.id)}
        self.raw = defaultdict(Counter)
        self.finished = defaultdict(Counter)
        self.used = Counter()
        for rows, stock, key in ((snap.raw_inventory, self.raw, "material_id"),
                                 (snap.finished_inventory, self.finished, "product_id")):
            for row in rows:
                stock[row.warehouse_id][str(getattr(row, key))] += row.quantity
                self.used[row.warehouse_id] += row.quantity

        # Routes are specific to an endpoint and cargo. Missing links imply shared access.
        routes = defaultdict(set)
        for edge in snap.connections:
            cargo = str(edge.material_id or edge.product_id)
            if edge.target_type == "warehouse" and edge.source_type in ("supplier", "factory"):
                routes[edge.source_type, edge.source_id, cargo].add(edge.target_id)
            elif edge.source_type == "warehouse" and edge.target_type in ("factory", "order", "customer"):
                role = "input" if edge.target_type == "factory" else "order"
                routes[role, edge.target_id, cargo].add(edge.source_id)
        self.routes = {key: tuple(sorted(ids)) for key, ids in routes.items()}
        self.all_ids = tuple(self.locations)

    def route(self, role, entity, cargo):
        return self.routes.get((role, entity, cargo), self.all_ids)

    def space(self, wid, requested):
        limit = self.locations[wid].storage_limit
        return requested if limit is None else min(requested, max(0, limit - self.used[wid]))

    def opening_error(self):
        for wid, warehouse in self.locations.items():
            if warehouse.storage_limit is not None and self.used[wid] > warehouse.storage_limit:
                return Issue(code="STORAGE_EXCEEDED", field="warehouse.storage_limit", day=1,
                             message=f"Opening inventory exceeds capacity at {warehouse.name}.")
        return None

    def receive(self, shipments, suppliers, day):
        deliveries = []
        for sid, qty in shipments.items():
            supplier = suppliers[sid]
            mid = str(supplier.material_id)
            destinations = self.route("supplier", supplier.id, mid)
            deliveries.append((len(destinations), sid, destinations, mid, qty))
        # Give the least flexible shipments first choice of space.
        for _, sid, destinations, mid, qty in sorted(deliveries):
            for wid in destinations:
                amount = self.space(wid, qty)
                self.raw[wid][mid] += amount
                self.used[wid] += amount
                qty -= amount
                if not qty:
                    break
            if qty:
                return Issue(code="STORAGE_EXCEEDED", field="warehouse.storage_limit", day=day,
                             message=f"Insufficient storage for {suppliers[sid].name} on day {day}.")

    def withdraw(self, stock, sources, item, qty):
        remaining = qty
        for wid in sources:
            amount = min(remaining, stock[wid][item])
            stock[wid][item] -= amount
            self.used[wid] -= amount
            remaining -= amount
            if not remaining:
                break
        return qty - remaining

    def manufacture(self, factory, pid, recipe, requested, destinations):
        """Consume from output sites first so released space can hold finished goods."""
        if not requested or not destinations:
            return 0
        sources = {}
        units = requested
        # Each local input frees one slot. If fewer local inputs exist than
        # outputs, the difference must fit in previously free slots.
        output_sites = set(destinations)
        room = sum(self.space(wid, requested) for wid in destinations)
        for mid, required in recipe.items():
            allowed = self.route("input", factory.id, mid)
            local = [w for w in allowed if w in output_sites]
            sources[mid] = local + [w for w in allowed if w not in output_sites]
            room += sum(self.raw[w][mid] for w in local)
            units = min(units, sum(self.raw[w][mid] for w in allowed) // required)
        units = min(units, room)
        if units:
            for mid, required in recipe.items():
                self.withdraw(self.raw, sources[mid], mid, units * required)
            remaining = units
            for wid in destinations:
                amount = self.space(wid, remaining)
                self.finished[wid][pid] += amount
                self.used[wid] += amount
                remaining -= amount
                if not remaining:
                    break
        return units

    def snapshot(self):
        return {str(wid): WarehouseStock(raw_inventory=dict(+self.raw[wid]),
                                         finished_inventory=dict(+self.finished[wid]))
                for wid in self.locations}
