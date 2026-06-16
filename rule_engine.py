from typing import List, Dict, Any, Optional, Set, Tuple, Callable
from dataclasses import dataclass, field

from dsl_parser import DSLParser, Rule, Condition, Action
from working_memory import WorkingMemory, Fact
from rete_network import ReteNetwork, Token
from agenda_engine import ExecutionEngine, ConflictResolutionStrategy, Agenda, Activation


@dataclass
class LoopDetectionConfig:
    max_iterations: int = 10000
    max_rule_fire_count: int = 1000
    detect_cycles: bool = True
    cycle_history_depth: int = 100


class LoopDetector:
    def __init__(self, config: LoopDetectionConfig = None):
        self.config = config or LoopDetectionConfig()
        self._rule_fire_counts: Dict[str, int] = {}
        self._fire_history: List[Tuple[str, Tuple[str, ...]]] = []
        self._cycle_detected: bool = False
        self._last_cycle_info: str = ""

    def reset(self):
        self._rule_fire_counts = {}
        self._fire_history = []
        self._cycle_detected = False
        self._last_cycle_info = ""

    def check_and_record(self, rule_name: str, fact_ids: Tuple[str, ...]) -> bool:
        if self._cycle_detected:
            return False

        self._rule_fire_counts[rule_name] = self._rule_fire_counts.get(rule_name, 0) + 1

        if self._rule_fire_counts[rule_name] > self.config.max_rule_fire_count:
            self._cycle_detected = True
            self._last_cycle_info = f"Rule '{rule_name}' fired more than {self.config.max_rule_fire_count} times"
            return False

        if self.config.detect_cycles:
            fire_entry = (rule_name, fact_ids)
            if fire_entry in self._fire_history[-self.config.cycle_history_depth:]:
                cycle_start_idx = len(self._fire_history) - self.config.cycle_history_depth
                if cycle_start_idx < 0:
                    cycle_start_idx = 0
                try:
                    found_idx = self._fire_history.index(fire_entry, cycle_start_idx)
                    cycle_len = len(self._fire_history) - found_idx
                    self._cycle_detected = True
                    self._last_cycle_info = (f"Cycle detected: rule '{rule_name}' with same facts "
                                             f"repeats every {cycle_len} firings")
                    return False
                except ValueError:
                    pass

            self._fire_history.append(fire_entry)
            if len(self._fire_history) > self.config.cycle_history_depth * 2:
                self._fire_history = self._fire_history[-self.config.cycle_history_depth:]

        return True

    @property
    def cycle_detected(self) -> bool:
        return self._cycle_detected

    @property
    def last_cycle_info(self) -> str:
        return self._last_cycle_info


class RuleEngine:
    def __init__(self, strategy: ConflictResolutionStrategy = ConflictResolutionStrategy.SALIENCE,
                 loop_config: LoopDetectionConfig = None):
        self.parser = DSLParser()
        self.wm = WorkingMemory()
        self.rete = ReteNetwork()
        self.engine = ExecutionEngine(self.wm, self.rete, strategy=strategy)
        self.loop_detector = LoopDetector(loop_config or LoopDetectionConfig())

        self._rules: List[Rule] = []
        self._firing_callbacks: List[Callable] = []

        self._setup_firing_hook()

    def _setup_firing_hook(self):
        pass

    def load_rules(self, dsl_text: str) -> List[Rule]:
        self._rules = self.parser.parse(dsl_text)
        self._rebuild_network()
        return self._rules

    def load_rules_from_file(self, file_path: str) -> List[Rule]:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        return self.load_rules(content)

    def _rebuild_network(self):
        current_strategy = self.engine.agenda.strategy if hasattr(self, 'engine') else ConflictResolutionStrategy.SALIENCE

        self.rete = ReteNetwork()
        self.rete.build_network(self._rules)
        self.engine = ExecutionEngine(self.wm, self.rete, strategy=current_strategy)

        existing_facts = self.wm.get_all_facts()
        for fact in existing_facts:
            self.rete.assert_fact(fact)

    def assert_fact(self, fact_type: str, attributes: Dict[str, Any] = None) -> Fact:
        return self.wm.assert_fact_dict(fact_type, attributes or {})

    def assert_facts(self, facts: List[Tuple[str, Dict[str, Any]]]) -> List[Fact]:
        result = []
        for fact_type, attrs in facts:
            result.append(self.assert_fact(fact_type, attrs))
        return result

    def retract_fact(self, fact_id: str) -> Optional[Fact]:
        return self.wm.retract_fact(fact_id)

    def modify_fact(self, fact_id: str, attributes: Dict[str, Any]) -> Optional[Fact]:
        return self.wm.modify_fact(fact_id, attributes)

    def get_facts(self) -> List[Fact]:
        return self.wm.get_all_facts()

    def get_facts_by_type(self, fact_type: str) -> List[Fact]:
        return self.wm.get_facts_by_type(fact_type)

    def register_action(self, name: str, func: callable):
        self.engine.register_action(name, func)

    def add_firing_callback(self, callback: Callable[[Rule, Token], None]):
        self._firing_callbacks.append(callback)

    def run(self, max_steps: int = None) -> int:
        self.loop_detector.reset()
        total_steps = 0

        effective_max = max_steps if max_steps else self.loop_detector.config.max_iterations
        self.engine.set_max_iterations(effective_max)

        def wrapped_run():
            nonlocal total_steps
            steps = 0
            while True:
                self.engine.update_agenda()
                if self.engine.agenda.is_empty():
                    break

                activation = self.engine.agenda.peek()
                if not activation:
                    break

                fact_ids = activation.get_fact_ids()
                if not self.loop_detector.check_and_record(activation.rule.name, fact_ids):
                    print(f"[Loop Detector] {self.loop_detector.last_cycle_info}")
                    print(f"[Loop Detector] Stopping execution to prevent infinite loop")
                    break

                activation = self.engine.agenda.pop_next()
                if not activation:
                    break

                for callback in self._firing_callbacks:
                    try:
                        callback(activation.rule, activation.token)
                    except Exception:
                        pass

                self.engine._fire_rule(activation)
                self.engine._iteration_count += 1
                self.engine._timestamp += 1.0
                steps += 1

                if steps >= effective_max:
                    break

                if self.engine._halted:
                    break

            return steps

        total_steps = wrapped_run()
        return total_steps

    def step(self) -> bool:
        self.engine.update_agenda()
        if self.engine.agenda.is_empty():
            return False

        activation = self.engine.agenda.pop_next()
        if activation:
            for callback in self._firing_callbacks:
                try:
                    callback(activation.rule, activation.token)
                except Exception:
                    pass

            self.engine._fire_rule(activation)
            self.engine._iteration_count += 1
            self.engine._timestamp += 1.0
            return True
        return False

    def get_matches(self) -> List[Tuple[Rule, Token]]:
        return self.rete.get_matches()

    def get_agenda_size(self) -> int:
        self.engine.update_agenda()
        return self.engine.get_activation_count()

    def get_firing_log(self) -> List[Dict[str, Any]]:
        return self.engine.get_firing_log()

    def clear(self):
        self.wm.clear()
        self.engine.reset()
        self.loop_detector.reset()

    def print_network(self):
        self.rete.print_network()

    def print_facts(self):
        print("=== Working Memory ===")
        facts = self.wm.get_all_facts()
        if not facts:
            print("  (empty)")
        for fact in facts:
            print(f"  {fact}")
        print("=======================")

    def set_strategy(self, strategy: ConflictResolutionStrategy):
        self.engine.agenda.strategy = strategy

    def set_max_iterations(self, max_iter: int):
        self.loop_detector.config.max_iterations = max_iter
        self.engine.set_max_iterations(max_iter)

    def get_rules(self) -> List[Rule]:
        return list(self._rules)

    def halt(self):
        self.engine.halt()

    def is_halted(self) -> bool:
        return self.engine._halted
