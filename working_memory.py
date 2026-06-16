import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Set, Callable


@dataclass
class Fact:
    fact_type: str
    attributes: Dict[str, Any] = field(default_factory=dict)
    fact_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def get(self, attr: str, default: Any = None) -> Any:
        return self.attributes.get(attr, default)

    def set(self, attr: str, value: Any):
        self.attributes[attr] = value

    def __hash__(self):
        return hash(self.fact_id)

    def __eq__(self, other):
        if not isinstance(other, Fact):
            return False
        return self.fact_id == other.fact_id

    def __repr__(self):
        return f"Fact({self.fact_type}, id={self.fact_id[:8]}, {self.attributes})"


class WorkingMemory:
    def __init__(self):
        self._facts: Dict[str, Fact] = {}
        self._facts_by_type: Dict[str, Set[str]] = {}
        self._listeners: List[Callable] = []

    def add_listener(self, listener: Callable):
        self._listeners.append(listener)

    def remove_listener(self, listener: Callable):
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _notify(self, event: str, fact: Fact):
        for listener in self._listeners:
            listener(event, fact)

    def assert_fact(self, fact: Fact) -> Fact:
        if fact.fact_id in self._facts:
            return self._facts[fact.fact_id]

        self._facts[fact.fact_id] = fact
        if fact.fact_type not in self._facts_by_type:
            self._facts_by_type[fact.fact_type] = set()
        self._facts_by_type[fact.fact_type].add(fact.fact_id)

        self._notify('assert', fact)
        return fact

    def assert_fact_dict(self, fact_type: str, attributes: Dict[str, Any] = None) -> Fact:
        fact = Fact(fact_type=fact_type, attributes=attributes or {})
        return self.assert_fact(fact)

    def retract_fact(self, fact_id: str) -> Optional[Fact]:
        fact = self._facts.get(fact_id)
        if not fact:
            return None

        del self._facts[fact_id]
        if fact.fact_type in self._facts_by_type:
            self._facts_by_type[fact.fact_type].discard(fact_id)
            if not self._facts_by_type[fact.fact_type]:
                del self._facts_by_type[fact.fact_type]

        self._notify('retract', fact)
        return fact

    def modify_fact(self, fact_id: str, attributes: Dict[str, Any]) -> Optional[Fact]:
        fact = self._facts.get(fact_id)
        if not fact:
            return None

        old_fact = Fact(fact_type=fact.fact_type, attributes=dict(fact.attributes), fact_id=fact.fact_id)

        for key, value in attributes.items():
            fact.attributes[key] = value

        self._notify('retract', old_fact)
        self._notify('assert', fact)

        return fact

    def get_fact(self, fact_id: str) -> Optional[Fact]:
        return self._facts.get(fact_id)

    def get_facts_by_type(self, fact_type: str) -> List[Fact]:
        fact_ids = self._facts_by_type.get(fact_type, set())
        return [self._facts[fid] for fid in fact_ids]

    def get_all_facts(self) -> List[Fact]:
        return list(self._facts.values())

    def get_fact_types(self) -> Set[str]:
        return set(self._facts_by_type.keys())

    def clear(self):
        facts = list(self._facts.values())
        for fact in facts:
            self.retract_fact(fact.fact_id)

    def __contains__(self, fact_id: str) -> bool:
        return fact_id in self._facts

    def __len__(self) -> int:
        return len(self._facts)
