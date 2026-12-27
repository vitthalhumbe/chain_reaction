"""Deterministic candidate strategy builder.

Combines validated specialist proposals into bounded, deduplicated Strategy
objects (<= max_candidates_per_iter per iteration) with fresh UUIDs.
"""
from __future__ import annotations

from typing import Any
from uuid import uuid4

from backend.agents.validation import (
    action_signature,
    validate_logistics_proposal,
    validate_procurement_proposal,
    validate_production_proposal,
)
from schemas.simulation import BusinessSnapshot
from schemas.strategy import (
    Action,
    Agent,
    PurchaseMaterial,
    Strategy,
)


def _source_agents(
    has_purchases: bool,
    has_prod: bool,
    has_logistics: bool,
) -> list[Agent]:
    agents: list[Agent] = ["orchestrator"]
    if has_purchases:
        agents.append("procurement")
    if has_prod:
        agents.append("production")
    if has_logistics:
        agents.append("logistics")
    agents.append("finance")
    return agents


def build_candidates(
    snap: BusinessSnapshot,
    disruption: dict[str, Any] | None,
    procurement_proposal: dict[str, Any] | None,
    production_proposal: dict[str, Any] | None,
    logistics_proposal: dict[str, Any] | None,
    *,
    iteration: int,
    max_candidates: int = 5,
    seen_signatures: set[str] | None = None,
) -> tuple[list[Strategy], list[str], set[str]]:
    """Build up to `max_candidates` distinct Strategy objects from proposals."""
    seen = set(seen_signatures or ())
    suppliers = {s.id: s for s in snap.suppliers}

    p_actions, p_errors = validate_procurement_proposal(snap, disruption, procurement_proposal)
    m_actions, m_errors = validate_production_proposal(snap, disruption, production_proposal)
    l_actions, l_errors = validate_logistics_proposal(snap, logistics_proposal)
    validation_errors = p_errors + m_errors + l_errors

    strategies: list[Strategy] = []

    def _add(name: str, actions: list[Action], rationale: str, agents: list[Agent]) -> None:
        if len(strategies) >= max_candidates:
            return
        sig = action_signature(actions)
        if sig in seen:
            return
        seen.add(sig)
        strategies.append(
            Strategy(
                id=uuid4(),
                name=name[:120],
                actions=actions,
                rationale=rationale.strip() or "Agent-proposed recovery strategy.",
                source_agents=agents,
            )
        )

    # 1. Primary combined strategy from all validated specialist proposals
    combined_actions: list[Action] = [*p_actions, *m_actions, *l_actions]
    if combined_actions:
        sup_names = ", ".join(
            dict.fromkeys(suppliers[a.supplier_id].name for a in p_actions if a.supplier_id in suppliers)
        )
        base_name = (
            f"Iter {iteration}: Recovery ({sup_names})" if sup_names else f"Iter {iteration}: Operational Recovery"
        )
        rationale_parts = [
            (procurement_proposal or {}).get("reasoning", ""),
            (production_proposal or {}).get("reasoning", ""),
            (logistics_proposal or {}).get("reasoning", ""),
        ]
        rationale = " ".join(part.strip() for part in rationale_parts if part and part.strip())
        _add(
            base_name,
            combined_actions,
            rationale or "Combined specialist recovery proposal.",
            _source_agents(bool(p_actions), bool(m_actions), bool(l_actions)),
        )

    # 2. If procurement proposed multiple suppliers, offer cost-tradeoff single-supplier
    #    variants strictly using the LLM's own proposed PurchaseMaterial actions.
    if len(p_actions) > 1:
        sorted_purchases: list[PurchaseMaterial] = sorted(
            p_actions,
            key=lambda a: (suppliers[a.supplier_id].unit_cost_minor if a.supplier_id in suppliers else 0),
        )
        for purchase in sorted_purchases:
            sup_name = suppliers[purchase.supplier_id].name if purchase.supplier_id in suppliers else "supplier"
            _add(
                f"Iter {iteration}: Supplier {sup_name} Only",
                [purchase, *m_actions, *l_actions],
                f"Lower-spend single-supplier option using {sup_name} from the procurement proposal.",
                _source_agents(True, bool(m_actions), bool(l_actions)),
            )

    # 3. If procurement returned actions AND production/logistics added caps/overrides,
    #    also evaluate pure procurement (no extra caps) to guard against overly restrictive caps.
    if p_actions and (m_actions or l_actions):
        sup_names = ", ".join(
            dict.fromkeys(suppliers[a.supplier_id].name for a in p_actions if a.supplier_id in suppliers)
        )
        _add(
            f"Iter {iteration}: Sourcing Only ({sup_names})",
            [*p_actions],
            "Emergency sourcing without additional production caps or priority overrides.",
            _source_agents(True, False, False),
        )

    return strategies, validation_errors, seen
