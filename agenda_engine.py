import heapq
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Set, Tuple
from enum import Enum

from dsl_parser import Rule, Action
from rete_network import ReteNetwork, Token, TerminalNode
from working_memory import WorkingMemory, Fact


class ConflictResolutionStrategy(Enum):
    SALIENCE = "salience"
    LIFO = "lifo"
    FIFO = "fifo"
    RANDOM = "random"
    COMPLEXITY = "complexity"
    RECENCY = "recency"


@dataclass(order=True)
class Activation:
    sort_key: Tuple = field(compare=True)
    rule: Rule = field(compare=False)
    token: Token = field(compare=False)
    activation_id: int = field(compare=False, default=0)
    timestamp: float = field(compare=False, default=0.0)

    def __init__(self, rule: Rule, token: Token, strategy: ConflictResolutionStrategy,
                 activation_id: int = 0, timestamp: float = 0.0):
        self.rule = rule
        self.token = token
        self.activation_id = activation_id
        self.timestamp = timestamp
        self.sort_key = self._compute_sort_key(strategy)

    def _compute_sort_key(self, strategy: ConflictResolutionStrategy) -> Tuple:
        if strategy == ConflictResolutionStrategy.SALIENCE:
            return (-self.rule.salience, self.activation_id)
        elif strategy == ConflictResolutionStrategy.LIFO:
            return (-self.activation_id,)
        elif strategy == ConflictResolutionStrategy.FIFO:
            return (self.activation_id,)
        elif strategy == ConflictResolutionStrategy.RECENCY:
            return (-self.timestamp, -self.rule.salience, self.activation_id)
        elif strategy == ConflictResolutionStrategy.COMPLEXITY:
            return (-len(self.rule.conditions), -self.rule.salience, self.activation_id)
        else:
            return (self.activation_id,)

    def __eq__(self, other):
        if not isinstance(other, Activation):
            return False
        return self.rule.name == other.rule.name and self.token == other.token

    def __hash__(self):
        return hash((self.rule.name, tuple(f.fact_id for f in self.token.facts)))

    def get_fact_ids(self) -> Tuple[str, ...]:
        return tuple(f.fact_id for f in self.token.facts)


class Agenda:
    def __init__(self, strategy: ConflictResolutionStrategy = ConflictResolutionStrategy.SALIENCE):
        self.strategy = strategy
        self._activations: List[Activation] = []
        self._activation_set: Set[Activation] = set()
        self._counter = 0
        self._fired_set: Set[Tuple[str, Tuple[str, ...]]] = set()
        self._no_loop_fired: Dict[str, Set[Tuple[str, ...]]] = {}

    def add_activation(self, rule: Rule, token: Token, timestamp: float = 0.0):
        fact_ids = tuple(f.fact_id for f in token.facts)
        key = (rule.name, fact_ids)

        if key in self._fired_set:
            return

        if rule.no_loop:
            if rule.name in self._no_loop_fired:
                if fact_ids in self._no_loop_fired[rule.name]:
                    return

        activation = Activation(
            rule=rule,
            token=token,
            strategy=self.strategy,
            activation_id=self._counter,
            timestamp=timestamp
        )

        if activation in self._activation_set:
            return

        self._activation_set.add(activation)
        heapq.heappush(self._activations, activation)
        self._counter += 1

    def remove_activation(self, rule_name: str, token: Token):
        to_remove = []
        for act in self._activations:
            if act.rule.name == rule_name and act.token == token:
                to_remove.append(act)

        for act in to_remove:
            self._activation_set.discard(act)

        self._rebuild_heap()

    def _rebuild_heap(self):
        valid = [a for a in self._activations if a in self._activation_set]
        self._activations = valid
        heapq.heapify(self._activations)

    def pop_next(self) -> Optional[Activation]:
        while self._activations:
            activation = heapq.heappop(self._activations)
            if activation in self._activation_set:
                self._activation_set.remove(activation)

                fact_ids = activation.get_fact_ids()
                key = (activation.rule.name, fact_ids)
                self._fired_set.add(key)

                if activation.rule.no_loop:
                    if activation.rule.name not in self._no_loop_fired:
                        self._no_loop_fired[activation.rule.name] = set()
                    self._no_loop_fired[activation.rule.name].add(fact_ids)

                return activation
        return None

    def peek(self) -> Optional[Activation]:
        while self._activations:
            if self._activations[0] in self._activation_set:
                return self._activations[0]
            heapq.heappop(self._activations)
        return None

    def clear(self):
        self._activations = []
        self._activation_set = set()
        self._counter = 0
        self._fired_set = set()
        self._no_loop_fired = {}

    def clear_fired_for_fact(self, fact_id: str):
        to_remove = set()
        for (rule_name, fact_ids) in self._fired_set:
            if fact_id in fact_ids:
                to_remove.add((rule_name, fact_ids))
        for key in to_remove:
            self._fired_set.discard(key)

        for rule_name in self._no_loop_fired:
            to_remove_fids = set()
            for fact_ids in self._no_loop_fired[rule_name]:
                if fact_id in fact_ids:
                    to_remove_fids.add(fact_ids)
            for fids in to_remove_fids:
                self._no_loop_fired[rule_name].discard(fids)

    def remove_activations_for_fact(self, fact_id: str):
        to_remove = []
        for act in self._activations:
            if fact_id in act.get_fact_ids():
                to_remove.append(act)

        for act in to_remove:
            self._activation_set.discard(act)

        if to_remove:
            self._rebuild_heap()

    def size(self) -> int:
        return len(self._activation_set)

    def is_empty(self) -> bool:
        return len(self._activation_set) == 0

    def get_activations(self) -> List[Activation]:
        return list(self._activation_set)

    def get_fired_count(self) -> int:
        return len(self._fired_set)


class ExecutionEngine:
    def __init__(self, wm: WorkingMemory, rete: ReteNetwork,
                 strategy: ConflictResolutionStrategy = ConflictResolutionStrategy.SALIENCE):
        self.wm = wm
        self.rete = rete
        self.agenda = Agenda(strategy=strategy)
        self._custom_actions: Dict[str, callable] = {}
        self._max_iterations = 10000
        self._iteration_count = 0
        self._firing_log: List[Dict[str, Any]] = []
        self._timestamp = 0.0
        self._halted = False

        rete.connect_working_memory(wm)
        wm.add_listener(self._on_working_memory_change)

    def _on_working_memory_change(self, event: str, fact: Fact):
        if event == 'retract':
            self.agenda.clear_fired_for_fact(fact.fact_id)
            self.agenda.remove_activations_for_fact(fact.fact_id)

    def register_action(self, name: str, func: callable):
        self._custom_actions[name] = func

    def set_max_iterations(self, max_iter: int):
        self._max_iterations = max_iter

    def get_firing_log(self) -> List[Dict[str, Any]]:
        return list(self._firing_log)

    def halt(self):
        self._halted = True

    def reset(self):
        self._halted = False
        self._iteration_count = 0
        self._firing_log = []
        self._timestamp = 0.0
        self.agenda.clear()

    def update_agenda(self):
        matches = self.rete.get_matches()

        for rule, token in matches:
            self.agenda.add_activation(rule, token, self._timestamp)

    def run(self, max_steps: int = None) -> int:
        self._iteration_count = 0
        self._halted = False
        max_iter = max_steps if max_steps else self._max_iterations

        self.update_agenda()

        while not self.agenda.is_empty() and self._iteration_count < max_iter and not self._halted:
            activation = self.agenda.pop_next()
            if not activation:
                break

            self._fire_rule(activation)
            self._iteration_count += 1
            self._timestamp += 1.0

            self.update_agenda()

        return self._iteration_count

    def step(self) -> bool:
        self.update_agenda()
        if self.agenda.is_empty():
            return False

        activation = self.agenda.pop_next()
        if activation:
            self._fire_rule(activation)
            self._iteration_count += 1
            self._timestamp += 1.0
            return True
        return False

    def _fire_rule(self, activation: Activation):
        rule = activation.rule
        token = activation.token

        var_bindings = self._build_variable_bindings(rule, token)

        log_entry = {
            'rule': rule.name,
            'facts': [f.fact_id for f in token.facts],
            'fact_details': [
                {'type': f.fact_type, 'id': f.fact_id, 'attrs': dict(f.attributes)}
                for f in token.facts
            ],
            'iteration': self._iteration_count,
            'actions': []
        }

        for action in rule.actions:
            result = self._execute_action(action, var_bindings, rule)
            log_entry['actions'].append(result)

        self._firing_log.append(log_entry)

    def _build_variable_bindings(self, rule: Rule, token: Token) -> Dict[str, Fact]:
        bindings = {}
        for i, condition in enumerate(rule.conditions):
            if condition.variable and i < len(token.facts):
                bindings[condition.variable] = token.facts[i]
        return bindings

    def _execute_action(self, action: Action, bindings: Dict[str, Fact], rule: Rule) -> Dict[str, Any]:
        action_type = action.action_type
        params = action.params

        result = {'action': action_type, 'success': True}

        if action_type in ('insert', 'assert', 'assert_fact'):
            result = self._action_insert(params, bindings)
        elif action_type == 'retract':
            result = self._action_retract(params, bindings)
        elif action_type == 'modify':
            result = self._action_modify(params, bindings)
        elif action_type in ('print', 'println', 'log'):
            result = self._action_print(params, bindings)
        elif action_type == 'halt':
            self.halt()
            result['message'] = 'Execution halted'
        elif action_type in self._custom_actions:
            result = self._custom_actions[action_type](params, bindings, self.wm, rule)
        else:
            result['success'] = False
            result['message'] = f'Unknown action: {action_type}'

        return result

    def _action_insert(self, params: Dict[str, Any], bindings: Dict[str, Fact]) -> Dict[str, Any]:
        result = {'action': 'insert', 'success': True}

        if 'fact' in params:
            fact_str = str(params['fact'])
            fact_type, attrs = self._parse_fact_string(fact_str, bindings)
            fact = self.wm.assert_fact_dict(fact_type, attrs)
            result['fact_id'] = fact.fact_id
            result['fact_type'] = fact_type
            result['attributes'] = attrs
        elif 'fact_type' in params:
            fact_type = params['fact_type']
            attrs = params.get('attributes', {})
            resolved_attrs = self._resolve_attributes(attrs, bindings)
            fact = self.wm.assert_fact_dict(fact_type, resolved_attrs)
            result['fact_id'] = fact.fact_id
            result['fact_type'] = fact_type

        return result

    def _action_retract(self, params: Dict[str, Any], bindings: Dict[str, Fact]) -> Dict[str, Any]:
        result = {'action': 'retract', 'success': True}

        var_name = params.get('variable', '')
        if var_name in bindings:
            fact = bindings[var_name]
            self.wm.retract_fact(fact.fact_id)
            result['fact_id'] = fact.fact_id
        else:
            result['success'] = False
            result['message'] = f'Variable not found: {var_name}'

        return result

    def _action_modify(self, params: Dict[str, Any], bindings: Dict[str, Fact]) -> Dict[str, Any]:
        result = {'action': 'modify', 'success': True}

        var_name = params.get('variable', '')
        if var_name in bindings:
            fact = bindings[var_name]
            attributes = params.get('attributes', {})
            resolved = {}
            for attr, val in attributes.items():
                if isinstance(val, tuple):
                    if len(val) == 2 and val[0] == 'var':
                        var_val = val[1]
                        if var_val in bindings:
                            resolved[attr] = bindings[var_val].attributes.get(attr)
                        else:
                            resolved[attr] = val
                    elif len(val) == 3 and val[0] == 'var_attr':
                        _, src_var, src_attr = val
                        if src_var in bindings:
                            resolved[attr] = bindings[src_var].attributes.get(src_attr)
                        else:
                            resolved[attr] = val
                    elif len(val) == 2:
                        op, real_val = val
                        if isinstance(real_val, tuple) and len(real_val) == 3 and real_val[0] == 'var_attr':
                            _, src_var, src_attr = real_val
                            if src_var in bindings:
                                resolved[attr] = bindings[src_var].attributes.get(src_attr)
                            else:
                                resolved[attr] = real_val
                        else:
                            resolved[attr] = real_val
                    else:
                        resolved[attr] = val
                else:
                    resolved[attr] = val
            self.wm.modify_fact(fact.fact_id, resolved)
            result['fact_id'] = fact.fact_id
            result['modified_attrs'] = resolved
        else:
            result['success'] = False
            result['message'] = f'Variable not found: {var_name}'

        return result

    def _action_print(self, params: Dict[str, Any], bindings: Dict[str, Fact]) -> Dict[str, Any]:
        result = {'action': 'print', 'success': True}
        message = params.get('message', '') or params.get('text', '') or params.get('msg', '')

        for var_name, fact in bindings.items():
            placeholder = f'{{{var_name}}}'
            if placeholder in message:
                message = message.replace(placeholder, str(fact.attributes))

            simple_var = f'${var_name[1:]}' if var_name.startswith('$') else f'${var_name}'
            if simple_var in message:
                message = message.replace(simple_var, str(fact.attributes))

        result['message'] = message
        print(f"[Rule] {message}")
        return result

    def _parse_fact_string(self, fact_str: str, bindings: Dict[str, Fact]) -> Tuple[str, Dict[str, Any]]:
        import re

        fact_str = fact_str.strip()
        paren_match = re.match(r'(\w+)\s*\((.*)\)', fact_str)
        if paren_match:
            fact_type = paren_match.group(1)
            attrs_str = paren_match.group(2)
            attrs = {}
            if attrs_str.strip():
                parts = self._split_attrs(attrs_str)
                for part in parts:
                    if ':' in part:
                        key, val = part.split(':', 1)
                        key = key.strip()
                        val = val.strip()
                        attrs[key] = self._parse_value(val, bindings)
                    elif '=' in part:
                        key, val = part.split('=', 1)
                        key = key.strip()
                        val = val.strip()
                        attrs[key] = self._parse_value(val, bindings)
            return fact_type, attrs

        return fact_str, {}

    def _split_attrs(self, s: str) -> List[str]:
        parts = []
        depth = 0
        current = []
        for char in s:
            if char == ',' and depth == 0:
                parts.append(''.join(current).strip())
                current = []
            else:
                if char in '([{':
                    depth += 1
                elif char in ')]}':
                    depth -= 1
                current.append(char)
        if current:
            parts.append(''.join(current).strip())
        return parts

    def _parse_value(self, val_str: str, bindings: Dict[str, Fact]) -> Any:
        val_str = val_str.strip()
        if val_str.startswith('"') and val_str.endswith('"'):
            return val_str[1:-1]
        if val_str.startswith("'") and val_str.endswith("'"):
            return val_str[1:-1]
        if val_str.lower() == 'true':
            return True
        if val_str.lower() == 'false':
            return False
        if val_str in bindings:
            return bindings[val_str]
        if val_str.startswith('$'):
            if '.' in val_str:
                var_name, attr_name = val_str.split('.', 1)
                if var_name in bindings:
                    return bindings[var_name].attributes.get(attr_name)
                return val_str
            if val_str in bindings:
                return bindings[val_str]
        try:
            if '.' in val_str:
                return float(val_str)
            return int(val_str)
        except ValueError:
            return val_str

    def _resolve_attributes(self, attrs: Dict[str, Any], bindings: Dict[str, Fact]) -> Dict[str, Any]:
        resolved = {}
        for key, val in attrs.items():
            if isinstance(val, tuple) and len(val) == 2 and val[0] == 'var':
                var_name = val[1]
                if var_name in bindings:
                    resolved[key] = bindings[var_name]
                else:
                    resolved[key] = val
            elif isinstance(val, tuple) and len(val) == 3 and val[0] == 'var_attr':
                _, var_name, attr_name = val
                if var_name in bindings:
                    resolved[key] = bindings[var_name].attributes.get(attr_name)
                else:
                    resolved[key] = val
            else:
                resolved[key] = val
        return resolved

    def get_activation_count(self) -> int:
        return self.agenda.size()

    def get_fired_count(self) -> int:
        return self.agenda.get_fired_count()
