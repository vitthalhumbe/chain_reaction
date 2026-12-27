from uuid import UUID

import pytest

from backend.simulation import simulate
from schemas.entities import Connection
from schemas.simulation import Disruption


@pytest.fixture
def network(snapshot):
    twin = snapshot.model_copy(deep=True)
    twin.business.horizon_days = 1
    twin.raw_inventory[0].quantity = 0
    first = twin.warehouses[0]
    first.storage_limit = 40
    twin.warehouses.append(first.model_copy(update={"id": UUID(int=2**127), "name": "East", "storage_limit": 60}))
    twin.suppliers[0].lead_time_days = 0
    return twin


def link(twin, source, target, material=True):
    cargo = {"material_id": twin.materials[0].id} if material else {"product_id": twin.products[0].id}
    twin.connections.append(Connection(
        business_id=twin.business.id, id=UUID(int=500 + len(twin.connections)),
        source_type=source[0], source_id=source[1].id,
        target_type=target[0], target_id=target[1].id, **cargo))


def test_split_delivery_and_factory_access(network):
    first, second = network.warehouses
    link(network, ("warehouse", second), ("factory", network.factories[0]))
    result = simulate(network)
    day = result.daily_results[0]
    assert result.metrics.total_fulfilled == 60
    assert day.raw_inventory == {str(network.materials[0].id): 40}
    assert day.warehouse_inventory[str(first.id)].raw_inventory == day.raw_inventory
    assert day.warehouse_inventory[str(second.id)].raw_inventory == {}
    assert sum(day.arrivals.values()) == 100
    network.warehouses.reverse()
    assert simulate(network) == result


def test_opening_stock_cannot_borrow_another_warehouse_limit(network):
    network.raw_inventory[0].quantity = 41
    network.suppliers.clear()
    assert simulate(network).validation_errors[0].code == "STORAGE_EXCEEDED"


def test_routed_shipment_cannot_spill_outside_route(network):
    link(network, ("supplier", network.suppliers[0]), ("warehouse", network.warehouses[0]))
    assert simulate(network).validation_errors[0].code == "STORAGE_EXCEEDED"


def test_output_and_customer_access(network):
    first, second = network.warehouses
    first.storage_limit = 100
    second.storage_limit = 30
    link(network, ("supplier", network.suppliers[0]), ("warehouse", first))
    link(network, ("factory", network.factories[0]), ("warehouse", second), False)
    link(network, ("warehouse", first), ("customer", network.orders[0]), False)
    assert simulate(network).metrics.total_fulfilled == 0
    link(network, ("warehouse", second), ("customer", network.orders[0]), False)
    day = simulate(network).daily_results[0]
    assert sum(day.fulfillment.values()) == 30
    assert sum(day.raw_inventory.values()) == 70


def test_overlapping_events_use_strongest_effect(network):
    events = [Disruption(type="supplier_shutdown", target_id=network.suppliers[0].id,
                         severity=value, start_day=1, duration_days=1) for value in (.6, .3)]
    result = simulate(network, events)
    assert result.metrics.total_fulfilled == 40
    assert result == simulate(network, events[::-1])


def test_multiple_warehouses_with_emergency_orders(snapshot, disruption, strategy_bc):
    twin = snapshot.model_copy(deep=True)
    first = twin.warehouses[0]
    first.storage_limit = 200
    second = first.model_copy(update={"id": UUID(int=900), "name": "Emergency"})
    twin.warehouses.append(second)
    for supplier in twin.suppliers[1:]:
        link(twin, ("supplier", supplier), ("warehouse", second))
    assert simulate(twin, disruption, strategy_bc).metrics == simulate(snapshot, disruption, strategy_bc).metrics
