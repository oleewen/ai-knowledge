"""Inference provenance records and source-union helpers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from modules.knowledge.ontology.model.terms import Source, unique_sources

Triple = tuple


@dataclass
class InferenceRecord:
    """One inferred triple and the asserted/TBox premises that entail it."""

    triple: Triple
    rule_id: str
    build_id: str
    premises: frozenset[Triple]
    sources: tuple[Source, ...]
    origin: str = "inferred"
    target_quad: Any = None
    premise_quads: tuple[Any, ...] = ()

    def __post_init__(self) -> None:
        if not self.triple:
            raise ValueError("inference target 不能为空")
        if not self.rule_id or not self.build_id:
            raise ValueError("inference rule_id/build_id 不能为空")
        if not self.premises:
            raise ValueError("inference premises 不能为空")
        if not self.sources:
            raise ValueError("inference sources 不能为空")
        if self.origin != "inferred":
            raise ValueError("inference origin 必须为 inferred")
        object.__setattr__(self, "sources", unique_sources(self.sources))


def union_sources(premises: Iterable[Triple], source_map: Mapping[Triple, Iterable[Source]]) -> tuple[Source, ...]:
    """Return the deterministic union of source rows attached to premises."""
    values = []
    for premise in sorted(premises, key=lambda item: item.n3() if hasattr(item, "n3") else repr(item)):
        values.extend(source_map.get(premise, ()))
    return unique_sources(values)
