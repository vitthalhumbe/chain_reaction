"""
Shared fixtures for simulation tests.
All data is loaded from the canonical fixture JSON — no network, no database.
"""
import json
import pathlib
import pytest

from schemas.simulation import BusinessSnapshot, Simulation
from schemas.strategy import Strategy

FIXTURE_DIR = pathlib.Path(__file__).parent / "fixtures"

# ---------------------------------------------------------------------------
# IDs (stable across the synthetic furniture fixture)
# ---------------------------------------------------------------------------
BIZ_ID   = "00000000-0000-4000-8000-000000000001"
MAT_ID   = "00000000-0000-4000-8000-000000000002"
SUP_A    = "00000000-0000-4000-8000-000000000003"
SUP_B    = "00000000-0000-4000-8000-000000000004"
SUP_C    = "00000000-0000-4000-8000-000000000005"
PROD_ID  = "00000000-0000-4000-8000-000000000006"
FACT_ID  = "00000000-0000-4000-8000-000000000007"
WH_ID    = "00000000-0000-4000-8000-000000000008"
ORDER_ID = "00000000-0000-4000-8000-000000000009"
SIM_ID   = "00000000-0000-4000-8000-000000000011"
STRAT_BC = "00000000-0000-4000-8000-000000000012"
STRAT_B  = "00000000-0000-4000-8000-000000000020"  # B-only candidate UUID


@pytest.fixture(scope="session")
def simulation_dict():
    path = FIXTURE_DIR / "simulation.json"
    return json.loads(path.read_text())


@pytest.fixture(scope="session")
def strategy_dict():
    path = FIXTURE_DIR / "strategy_bc.json"
    return json.loads(path.read_text())


@pytest.fixture(scope="session")
def simulation(simulation_dict):
    return Simulation.model_validate(simulation_dict)


@pytest.fixture(scope="session")
def snapshot(simulation):
    return simulation.business_snapshot


@pytest.fixture(scope="session")
def disruption(simulation):
    return simulation.disruption


@pytest.fixture(scope="session")
def strategy_bc(strategy_dict):
    return Strategy.model_validate(strategy_dict)


@pytest.fixture(scope="session")
def strategy_b_only(strategy_dict):
    """Single-action strategy using only supplier B."""
    d = dict(strategy_dict)
    d["id"] = STRAT_B
    d["name"] = "B only"
    d["actions"] = [strategy_dict["actions"][0]]  # first action = B
    return Strategy.model_validate(d)
