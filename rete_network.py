from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Set, Tuple
from working_memory import Fact, WorkingMemory
from dsl_parser import Rule, Condition


@dataclass
class Token:
    facts: Tuple[Fact, ...] = field(default_factory=tuple)
    parent: Optional['Token'] = None

    def __hash__(self):
        return hash(tuple(f.fact_id for f in self.facts))

    def __eq__(self, other):
        if not isinstance(other, Token):
            return False
        return tuple(f.fact_id for f in self.facts) == tuple(f.fact_id for f in other.facts)

    def extend(self, fact: Fact) -> 'Token':
        return Token(facts=self.facts + (fact,), parent=self)

    def __repr__(self):
        return f"Token([{', '.join(f.fact_type for f in self.facts)}])"


class ReteNode:
    def __init__(self):
        self.children: List['ReteNode'] = []

    def add_child(self, child: 'ReteNode'):
        self.children.append(child)

    def right_activate(self, fact: Fact):
        pass

    def left_activate(self, token: Token):
        pass

    def right_retract(self, fact: Fact):
        pass

    def left_retract(self, token: Token):
        pass


class AlphaNode(ReteNode):
    def __init__(self, fact_type: str = None, attribute: str = None, operator: str = None, value: Any = None):
        super().__init__()
        self.fact_type = fact_type
        self.attribute = attribute
        self.operator = operator
        self.value = value
        self.items: Set[Fact] = set()

    def matches(self, fact: Fact) -> bool:
        if self.fact_type is not None and fact.fact_type != self.fact_type:
            return False

        if self.attribute is None:
            return True

        if self.attribute not in fact.attributes:
            return False

        fact_val = fact.attributes[self.attribute]

        try:
            if self.operator == '==':
                return fact_val == self.value
            elif self.operator == '!=':
                return fact_val != self.value
            elif self.operator == '>':
                return fact_val > self.value
            elif self.operator == '<':
                return fact_val < self.value
            elif self.operator == '>=':
                return fact_val >= self.value
            elif self.operator == '<=':
                return fact_val <= self.value
        except (TypeError, ValueError):
            return False

        return False

    def right_activate(self, fact: Fact):
        if self.matches(fact):
            self.items.add(fact)
            for child in self.children:
                child.right_activate(fact)

    def right_retract(self, fact: Fact):
        if fact in self.items:
            self.items.remove(fact)
            for child in self.children:
                child.right_retract(fact)

    def __repr__(self):
        if self.attribute is None:
            return f"AlphaNode({self.fact_type})"
        return f"AlphaNode({self.fact_type}.{self.attribute} {self.operator} {self.value})"


class BetaNode(ReteNode):
    def __init__(self):
        super().__init__()
        self.left_memory: Set[Token] = set()
        self.right_memory: Set[Fact] = set()
        self.output_tokens: Set[Token] = set()

    def left_activate(self, token: Token):
        if token in self.left_memory:
            return
        self.left_memory.add(token)
        for fact in self.right_memory:
            if self._check_join(token, fact):
                new_token = token.extend(fact)
                self._propagate_output(new_token)

    def right_activate(self, fact: Fact):
        if fact in self.right_memory:
            return
        self.right_memory.add(fact)
        for token in self.left_memory:
            if self._check_join(token, fact):
                new_token = token.extend(fact)
                self._propagate_output(new_token)

    def _check_join(self, token: Token, fact: Fact) -> bool:
        return True

    def _propagate_output(self, token: Token):
        if token in self.output_tokens:
            return
        self.output_tokens.add(token)
        for child in self.children:
            child.left_activate(token)

    def left_retract(self, token: Token):
        if token not in self.left_memory:
            return
        self.left_memory.remove(token)
        to_remove = []
        for fact in self.right_memory:
            if self._check_join(token, fact):
                removed_token = token.extend(fact)
                to_remove.append(removed_token)
        for rt in to_remove:
            self._retract_output(rt)

    def right_retract(self, fact: Fact):
        if fact not in self.right_memory:
            return
        self.right_memory.remove(fact)
        to_remove = []
        for token in self.left_memory:
            if self._check_join(token, fact):
                removed_token = token.extend(fact)
                to_remove.append(removed_token)
        for rt in to_remove:
            self._retract_output(rt)

    def _retract_output(self, token: Token):
        if token in self.output_tokens:
            self.output_tokens.remove(token)
            for child in self.children:
                child.left_retract(token)


class JoinNode(BetaNode):
    def __init__(self, join_conditions: Dict[str, Tuple[str, Any]] = None,
                 variable_bindings: Dict[str, int] = None):
        super().__init__()
        self.join_conditions = join_conditions or {}
        self.variable_bindings = variable_bindings or {}

    def _check_join(self, token: Token, fact: Fact) -> bool:
        if not self.join_conditions:
            return True

        for attr, (op, expected) in self.join_conditions.items():
            if attr not in fact.attributes:
                return False

            actual = fact.attributes[attr]

            if isinstance(expected, tuple) and len(expected) >= 2 and expected[0] in ('var', 'var_attr'):
                if expected[0] == 'var_attr':
                    var_name = f"{expected[1]}.{expected[2]}"
                else:
                    var_name = expected[1]
                var_value = self._resolve_variable(var_name, token)
                if var_value is None:
                    continue
                expected = var_value

            try:
                if op == '==':
                    if actual != expected:
                        return False
                elif op == '!=':
                    if actual == expected:
                        return False
                elif op == '>':
                    if actual <= expected:
                        return False
                elif op == '<':
                    if actual >= expected:
                        return False
                elif op == '>=':
                    if actual < expected:
                        return False
                elif op == '<=':
                    if actual > expected:
                        return False
            except (TypeError, ValueError):
                return False

        return True

    def _resolve_variable(self, var_name: str, token: Token) -> Any:
        if not var_name.startswith('$'):
            return None

        clean_name = var_name
        attr_name = None

        if '.' in var_name:
            parts = var_name.split('.', 1)
            clean_name = parts[0]
            attr_name = parts[1]

        fact_index = None
        if clean_name in self.variable_bindings:
            fact_index = self.variable_bindings[clean_name]

        if fact_index is not None and fact_index < len(token.facts):
            fact = token.facts[fact_index]
            if attr_name:
                return fact.attributes.get(attr_name)
            else:
                return fact

        for fact in token.facts:
            if fact.fact_type.lower() == clean_name[1:]:
                if attr_name:
                    return fact.attributes.get(attr_name)
                else:
                    return fact

            for attr, val in fact.attributes.items():
                if attr == clean_name[1:]:
                    return val

        return None

    def __repr__(self):
        return f"JoinNode(conditions={len(self.join_conditions)})"


class TerminalNode(ReteNode):
    def __init__(self, rule: Rule, variable_bindings: Dict[str, int] = None):
        super().__init__()
        self.rule = rule
        self.variable_bindings = variable_bindings or {}
        self.matches: Set[Token] = set()

    def left_activate(self, token: Token):
        if len(token.facts) == len(self.rule.conditions):
            self.matches.add(token)

    def left_retract(self, token: Token):
        self.matches.discard(token)

    def __repr__(self):
        return f"TerminalNode(rule={self.rule.name}, matches={len(self.matches)})"


class ReteNetwork:
    def __init__(self):
        self.root = ReteNode()
        self.type_nodes: Dict[str, AlphaNode] = {}
        self.terminal_nodes: List[TerminalNode] = []
        self._working_memory: Optional[WorkingMemory] = None

    def connect_working_memory(self, wm: WorkingMemory):
        self._working_memory = wm
        wm.add_listener(self._on_wm_event)

    def _on_wm_event(self, event: str, fact: Fact):
        if event == 'assert':
            self.assert_fact(fact)
        elif event == 'retract':
            self.retract_fact(fact)

    def assert_fact(self, fact: Fact):
        type_node = self.type_nodes.get(fact.fact_type)
        if type_node:
            type_node.right_activate(fact)

    def retract_fact(self, fact: Fact):
        type_node = self.type_nodes.get(fact.fact_type)
        if type_node:
            type_node.right_retract(fact)

    def build_network(self, rules: List[Rule]):
        for rule in rules:
            self._add_rule(rule)

    def _add_rule(self, rule: Rule):
        if not rule.conditions:
            return

        variable_bindings = {}
        current_beta = None

        for idx, condition in enumerate(rule.conditions):
            alpha_chain = self._build_alpha_chain(condition)

            if idx == 0:
                beta_node = JoinNode(variable_bindings=dict(variable_bindings))
                dummy_token = Token()
                beta_node.left_memory.add(dummy_token)
                alpha_chain.add_child(beta_node)
                current_beta = beta_node
            else:
                join_conds = self._extract_join_conditions(condition, idx, rule.conditions[:idx])
                join_node = JoinNode(
                    join_conditions=join_conds,
                    variable_bindings=dict(variable_bindings)
                )
                current_beta.add_child(join_node)
                alpha_chain.add_child(join_node)
                current_beta = join_node

            if condition.variable:
                variable_bindings[condition.variable] = idx

        terminal = TerminalNode(rule=rule, variable_bindings=variable_bindings)
        if current_beta:
            current_beta.add_child(terminal)

        self.terminal_nodes.append(terminal)

    def _build_alpha_chain(self, condition: Condition) -> AlphaNode:
        fact_type = condition.fact_type

        if fact_type not in self.type_nodes:
            type_node = AlphaNode(fact_type=fact_type)
            self.type_nodes[fact_type] = type_node

        current = self.type_nodes[fact_type]

        if not condition.constraints:
            return current

        for attr, op, val in condition.constraints:
            if isinstance(val, tuple) and len(val) >= 2 and val[0] in ('var', 'var_attr'):
                continue

            found = False
            for child in current.children:
                if (isinstance(child, AlphaNode) and
                    child.attribute == attr and
                    child.operator == op and
                    child.value == val):
                    current = child
                    found = True
                    break

            if not found:
                new_alpha = AlphaNode(
                    fact_type=fact_type,
                    attribute=attr,
                    operator=op,
                    value=val
                )
                current.add_child(new_alpha)
                current = new_alpha

        return current

    def _extract_join_conditions(self, condition: Condition, current_idx: int,
                                 prev_conditions: List[Condition]) -> Dict[str, Tuple[str, Any]]:
        join_conds = {}
        for attr, op, val in condition.constraints:
            if isinstance(val, tuple) and len(val) >= 2 and val[0] in ('var', 'var_attr'):
                join_conds[attr] = (op, val)
        return join_conds

    def get_matches(self) -> List[Tuple[Rule, Token]]:
        matches = []
        for terminal in self.terminal_nodes:
            for token in terminal.matches:
                matches.append((terminal.rule, token))
        return matches

    def get_rule_matches(self, rule_name: str) -> List[Token]:
        for terminal in self.terminal_nodes:
            if terminal.rule.name == rule_name:
                return list(terminal.matches)
        return []

    def print_network(self):
        print("=== Rete Network ===")
        print(f"Type nodes ({len(self.type_nodes)}):")
        for name, node in self.type_nodes.items():
            self._print_alpha_tree(node, indent=2)
        print(f"\nTerminal nodes ({len(self.terminal_nodes)}):")
        for node in self.terminal_nodes:
            print(f"  {node}")
        print("====================")

    def _print_alpha_tree(self, node: AlphaNode, indent: int = 0):
        prefix = ' ' * indent
        print(f"{prefix}{node} [{len(node.items)} facts]")
        for child in node.children:
            if isinstance(child, AlphaNode):
                self._print_alpha_tree(child, indent + 2)
            elif isinstance(child, JoinNode):
                print(f"{prefix}  -> {child} [left:{len(child.left_memory)}, right:{len(child.right_memory)}, out:{len(child.output_tokens)}]")
