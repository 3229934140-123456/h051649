import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional


@dataclass
class Condition:
    fact_type: str
    constraints: List = field(default_factory=list)
    variable: Optional[str] = None


@dataclass
class Action:
    action_type: str
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Rule:
    name: str
    conditions: List[Condition] = field(default_factory=list)
    actions: List[Action] = field(default_factory=list)
    priority: int = 0
    salience: int = 0
    no_loop: bool = False


class DSLParser:
    def __init__(self):
        self.rules: List[Rule] = []

    def parse(self, dsl_text: str) -> List[Rule]:
        self.rules = []
        rule_blocks = self._split_rules(dsl_text)
        for block in rule_blocks:
            rule = self._parse_rule(block)
            if rule:
                self.rules.append(rule)
        return self.rules

    def _split_rules(self, text: str) -> List[str]:
        blocks = []
        current = []
        depth = 0
        in_rule = False

        for line in text.split('\n'):
            stripped = line.strip()
            if stripped.startswith('rule'):
                in_rule = True
                depth = 0
                current = [line]
            elif in_rule:
                if '{' in stripped:
                    depth += stripped.count('{')
                if '}' in stripped:
                    depth -= stripped.count('}')
                current.append(line)
                if depth <= 0 and 'end' in stripped:
                    blocks.append('\n'.join(current))
                    in_rule = False
                    current = []

        if current and in_rule:
            blocks.append('\n'.join(current))

        return blocks

    def _parse_rule(self, block: str) -> Optional[Rule]:
        lines = [l.strip() for l in block.split('\n') if l.strip()]

        name_match = re.match(r'rule\s+"(.+)"', lines[0])
        if not name_match:
            name_match = re.match(r'rule\s+(\w+)', lines[0])
        if not name_match:
            return None
        rule_name = name_match.group(1)

        rule = Rule(name=rule_name)

        in_when = False
        in_then = False
        when_lines = []
        then_lines = []

        for line in lines[1:]:
            if line == 'when':
                in_when = True
                in_then = False
                continue
            elif line == 'then':
                in_when = False
                in_then = True
                continue
            elif line == 'end':
                break

            if in_when and line != '{':
                when_lines.append(line)
            elif in_then and line != '{':
                then_lines.append(line)

        rule.conditions = self._parse_conditions(when_lines)
        rule.actions = self._parse_actions(then_lines)
        self._parse_rule_properties(lines, rule)

        return rule

    def _parse_conditions(self, lines: List[str]) -> List[Condition]:
        conditions = []
        current_fact = None

        for line in lines:
            line = line.strip().rstrip(';').rstrip(',')
            if not line or line == '{' or line == '}':
                continue

            fact_match = re.match(r'(\$?\w+)\s*:\s*(\w+)\s*\(', line)
            if fact_match:
                if current_fact:
                    conditions.append(current_fact)
                variable = fact_match.group(1)
                fact_type = fact_match.group(2)
                current_fact = Condition(fact_type=fact_type, variable=variable)
                line = line[fact_match.end():].rstrip(')')
                if line:
                    constraints = self._parse_constraint_line(line)
                    current_fact.constraints.extend(constraints)
                continue

            paren_match = re.match(r'(\w+)\s*\(', line)
            if paren_match:
                if current_fact:
                    conditions.append(current_fact)
                fact_type = paren_match.group(1)
                current_fact = Condition(fact_type=fact_type)
                line = line[paren_match.end():].rstrip(')')
                if line:
                    constraints = self._parse_constraint_line(line)
                    current_fact.constraints.extend(constraints)
                continue

            if current_fact and ':' in line:
                constraints = self._parse_constraint_line(line)
                current_fact.constraints.extend(constraints)

        if current_fact:
            conditions.append(current_fact)

        return conditions

    def _parse_constraint_line(self, line: str) -> List:
        constraints = []
        parts = [p.strip() for p in line.split(',') if p.strip()]
        for part in parts:
            if '>=' in part:
                key, val = part.split('>=', 1)
                constraints.append((key.strip(), '>=', self._parse_value(val.strip())))
            elif '<=' in part:
                key, val = part.split('<=', 1)
                constraints.append((key.strip(), '<=', self._parse_value(val.strip())))
            elif '==' in part:
                key, val = part.split('==', 1)
                constraints.append((key.strip(), '==', self._parse_value(val.strip())))
            elif '!=' in part:
                key, val = part.split('!=', 1)
                constraints.append((key.strip(), '!=', self._parse_value(val.strip())))
            elif '>' in part:
                key, val = part.split('>', 1)
                constraints.append((key.strip(), '>', self._parse_value(val.strip())))
            elif '<' in part:
                key, val = part.split('<', 1)
                constraints.append((key.strip(), '<', self._parse_value(val.strip())))
            elif ':' in part:
                key, val = part.split(':', 1)
                constraints.append((key.strip(), '==', self._parse_value(val.strip())))
        return constraints

    def _parse_value(self, val_str: str) -> Any:
        val_str = val_str.strip()
        if val_str.startswith('"') and val_str.endswith('"'):
            return val_str[1:-1]
        if val_str.startswith("'") and val_str.endswith("'"):
            return val_str[1:-1]
        if val_str.lower() == 'true':
            return True
        if val_str.lower() == 'false':
            return False
        if val_str.startswith('$'):
            if '.' in val_str:
                var_name, attr_name = val_str.split('.', 1)
                return ('var_attr', var_name, attr_name)
            return ('var', val_str)
        try:
            if '.' in val_str:
                return float(val_str)
            return int(val_str)
        except ValueError:
            return val_str

    def _parse_actions(self, lines: List[str]) -> List[Action]:
        actions = []
        i = 0
        while i < len(lines):
            line = lines[i].strip().rstrip(';')
            i += 1
            if not line or line == '{' or line == '}':
                continue

            open_parens = line.count('(') - line.count(')')
            while open_parens > 0 and i < len(lines):
                next_line = lines[i].strip().rstrip(';')
                line = line + ' ' + next_line
                open_parens += next_line.count('(') - next_line.count(')')
                i += 1

            func_match = re.match(r'(\w+)\s*\((.*)\)\s*$', line)
            if func_match:
                action_type = func_match.group(1)
                if action_type in ('insert', 'assert', 'assert_fact', 'modify', 'retract', 'print', 'println', 'log', 'halt'):
                    pass
                else:
                    params_str = func_match.group(2)
                    params = self._parse_action_params(params_str)
                    actions.append(Action(action_type=action_type, params=params))
                    continue

            insert_match = re.match(r'insert\s+(\w+)\s*\((.*)\)\s*$', line)
            if insert_match:
                fact_type = insert_match.group(1)
                attrs_str = insert_match.group(2)
                constraints = self._parse_constraint_line(attrs_str)
                attrs = {}
                for attr, op, val in constraints:
                    if op == '==':
                        attrs[attr] = val
                actions.append(Action(action_type='insert', params={
                    'fact_type': fact_type,
                    'attributes': attrs
                }))
                continue

            insert_fact_match = re.match(r'insert\s+fact\s*:\s*(\w+)\s*\((.*)\)\s*$', line)
            if insert_fact_match:
                fact_type = insert_fact_match.group(1)
                attrs_str = insert_fact_match.group(2)
                constraints = self._parse_constraint_line(attrs_str)
                attrs = {}
                for attr, op, val in constraints:
                    if op == '==':
                        attrs[attr] = val
                actions.append(Action(action_type='insert', params={
                    'fact_type': fact_type,
                    'attributes': attrs
                }))
                continue

            modify_match = re.match(r'modify\s+(\$?\w+)\s*\((.*)\)\s*$', line)
            if modify_match:
                var = modify_match.group(1)
                attrs_str = modify_match.group(2)
                constraints = self._parse_constraint_line(attrs_str)
                attrs = {}
                for attr, op, val in constraints:
                    attrs[attr] = (op, val)
                actions.append(Action(action_type='modify', params={'variable': var, 'attributes': attrs}))
                continue

            retract_match = re.match(r'retract\s+(\$?\w+)\s*$', line)
            if retract_match:
                var = retract_match.group(1)
                actions.append(Action(action_type='retract', params={'variable': var}))
                continue

            print_match = re.match(r'(?:println|print|log)\s+(.+)', line)
            if print_match:
                msg = print_match.group(1).strip()
                if (msg.startswith('"') and msg.endswith('"')) or (msg.startswith("'") and msg.endswith("'")):
                    msg = msg[1:-1]
                actions.append(Action(action_type='print', params={'message': msg}))
                continue

        return actions

    def _parse_action_params(self, params_str: str) -> Dict[str, Any]:
        params = {}
        if not params_str.strip():
            return params
        parts = [p.strip() for p in params_str.split(',') if p.strip()]
        for part in parts:
            if ':' in part:
                key, val = part.split(':', 1)
                params[key.strip()] = self._parse_value(val.strip())
            elif '=' in part:
                key, val = part.split('=', 1)
                params[key.strip()] = self._parse_value(val.strip())
        return params

    def _parse_rule_properties(self, lines: List[str], rule: Rule):
        for line in lines:
            line = line.strip().rstrip(';')
            if line.startswith('salience'):
                val = line.split()[1]
                try:
                    rule.salience = int(val)
                    rule.priority = int(val)
                except ValueError:
                    pass
            elif line.startswith('priority'):
                val = line.split()[1]
                try:
                    rule.priority = int(val)
                    rule.salience = int(val)
                except ValueError:
                    pass
            elif line.startswith('no-loop') or line.startswith('no_loop'):
                rule.no_loop = True
