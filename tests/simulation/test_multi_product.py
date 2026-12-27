from uuid import UUID

import pytest

from backend.simulation import simulate
from schemas.entities import FinishedInventory
from schemas.simulation import Disruption
from schemas.strategy import AllocateInventory, SetProductionCap

TABLE, PLANT, ORDER = (UUID(int=i) for i in (100, 101, 102))


@pytest.fixture
def twin(snapshot):
    t = snapshot.model_copy(deep=True)
    t.business.horizon_days = 1
    t.raw_inventory[0].quantity = 100
    t.products.append(t.products[0].model_copy(update={
        "id": TABLE, "name": "Table", "selling_price_minor": 120000,
    }))
    t.product_materials.append(t.product_materials[0].model_copy(update={"product_id": TABLE, "units_required": 2}))
    t.factories.append(t.factories[0].model_copy(update={
        "id": PLANT, "name": "Tables", "product_id": TABLE, "capacity_per_day": 50, "operating_cost_minor": 10,
    }))
    t.orders.append(t.orders[0].model_copy(update={
        "id": ORDER, "product_id": TABLE, "quantity": 20, "priority": 2,
    }))
    return t


def test_shared_input_priority_and_stable_order(twin, strategy_bc):
    chair = str(twin.products[0].id)
    assert simulate(twin).daily_results[0].production == {chair: 100}
    priority = AllocateInventory(type="allocate_inventory", order_id=ORDER, priority=0, start_day=1, end_day=1)
    strategy = strategy_bc.model_copy(update={"actions": [priority]})
    result = simulate(twin, strategy=strategy)
    assert result.daily_results[0].production == {chair: 60, str(TABLE): 20}
    assert result.metrics.operating_cost_minor == 200
    for collection in (twin.factories, twin.products, twin.orders, twin.product_materials):
        collection.reverse()
    assert simulate(twin, strategy=strategy) == result


def test_finished_goods_are_product_specific(twin):
    twin.raw_inventory[0].quantity = 0
    twin.finished_inventory.append(FinishedInventory(
        business_id=twin.business.id, warehouse_id=twin.warehouses[0].id, product_id=TABLE, quantity=30))
    result = simulate(twin)
    day = result.daily_results[0]
    assert day.production == {}
    assert day.fulfillment == {str(ORDER): 20}
    assert day.finished_inventory == {str(TABLE): 10}
    assert day.backlog == {str(twin.orders[0].id): 100}
    assert result.metrics.gross_revenue_minor == 2400000
    assert result.metrics.operating_cost_minor == 0


def test_same_product_cost_and_targeted_limits(snapshot, strategy_bc):
    t = snapshot.model_copy(deep=True)
    t.business.horizon_days = 1
    t.raw_inventory[0].quantity = 110
    first = t.factories[0]
    first.operating_cost_minor = 20
    t.factories.append(first.model_copy(update={"id": PLANT, "capacity_per_day": 50, "operating_cost_minor": 5}))
    result = simulate(t)
    assert result.metrics.operating_cost_minor == 50 * 5 + 60 * 20
    disruption = Disruption(type="factory_breakdown", target_id=first.id, start_day=1, duration_days=1, severity=.5)
    cap = SetProductionCap(type="set_production_cap", factory_id=PLANT, daily_cap=15, start_day=1, end_day=1)
    combined = simulate(t, disruption, strategy_bc.model_copy(update={"actions": [cap]}))
    assert combined.metrics.total_fulfilled == 65
    assert combined.metrics.operating_cost_minor == 50 * 20 + 15 * 5


def test_missing_second_recipe_is_rejected(twin):
    twin.product_materials.pop()
    result = simulate(twin)
    assert not result.is_feasible
    assert result.validation_errors[0].field == "product_materials"


def test_missing_input_on_one_line_does_not_block_other_product(twin):
    extra = twin.materials[0].model_copy(update={"id": UUID(int=110), "name": "Fasteners"})
    twin.materials.append(extra)
    twin.product_materials.append(twin.product_materials[0].model_copy(update={"material_id": extra.id}))
    result = simulate(twin)
    assert result.daily_results[0].production == {str(TABLE): 20}
    assert sum(result.daily_results[0].raw_inventory.values()) == 60


def test_multiple_sites_materials_products_and_orders(twin):
    extra = twin.materials[0].model_copy(update={"id": UUID(int=111), "name": "Glue"})
    twin.materials.append(extra)
    twin.product_materials.append(twin.product_materials[0].model_copy(update={"material_id": extra.id}))
    east = twin.warehouses[0].model_copy(update={"id": UUID(int=112), "name": "East", "storage_limit": 60})
    twin.warehouses.append(east)
    twin.raw_inventory.append(twin.raw_inventory[0].model_copy(update={
        "warehouse_id": east.id, "material_id": extra.id, "quantity": 60}))
    day = simulate(twin).daily_results[0]
    assert day.production == {str(twin.products[0].id): 60, str(TABLE): 20}
    assert sum(day.fulfillment.values()) == 80
    assert not day.raw_inventory and not day.finished_inventory
    assert len(day.warehouse_inventory) == 2
