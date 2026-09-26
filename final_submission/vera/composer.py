"""Deterministic message composition from an approved fact plan."""

from __future__ import annotations

from dataclasses import dataclass

from vera.planner import FactPlan
from vera.templates import render


@dataclass(frozen=True)
class ComposedMessage:
    body: str
    cta: str
    template_name: str
    template_params: tuple[str, ...]
    rationale: str


def compose_from_plan(plan: FactPlan) -> ComposedMessage:
    return ComposedMessage(
        body=render(plan),
        cta=plan.cta,
        template_name=plan.template_name,
        template_params=tuple(fact.value for fact in plan.facts[:5]),
        rationale=plan.rationale,
    )
