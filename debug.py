from rule_engine import RuleEngine
from dsl_parser import DSLParser
from working_memory import WorkingMemory, Fact
from rete_network import ReteNetwork

dsl = '''
rule "adult_check"
    when
        Person(age >= 18)
    then
        print(message: "Found an adult person")
end
'''

print("=== 诊断: 单条件规则 ===")
print()

print("1. 解析 DSL...")
parser = DSLParser()
rules = parser.parse(dsl)
print(f"   解析到 {len(rules)} 条规则")
for r in rules:
    print(f"   - {r.name}: {len(r.conditions)} 条件")
    for cond in r.conditions:
        print(f"     * {cond.fact_type}: {cond.constraints}")

print()
print("2. 构建 Rete 网络...")
wm = WorkingMemory()
rete = ReteNetwork()
rete.build_network(rules)
rete.connect_working_memory(wm)

print(f"   Type nodes: {list(rete.type_nodes.keys())}")
print(f"   Terminal nodes: {len(rete.terminal_nodes)}")
for t in rete.terminal_nodes:
    print(f"     - {t.rule.name}: {len(t.matches)} matches")

print()
print("3. 断言事实...")
fact = wm.assert_fact_dict("Person", {"name": "Alice", "age": 25})
print(f"   断言了: {fact}")

print()
print("4. 检查 Rete 网络状态...")
for name, node in rete.type_nodes.items():
    print(f"   {node}")
    print(f"     items: {len(node.items)} facts")
    for child in node.children:
        print(f"     child: {child}")
        if hasattr(child, 'items'):
            print(f"       items: {len(child.items)}")
        if hasattr(child, 'right_memory'):
            print(f"       right_memory: {len(child.right_memory)}")
        if hasattr(child, 'left_memory'):
            print(f"       left_memory: {len(child.left_memory)}")
        if hasattr(child, 'output_tokens'):
            print(f"       output_tokens: {len(child.output_tokens)}")
        for grandchild in child.children:
            print(f"       grandchild: {grandchild}")
            if hasattr(grandchild, 'matches'):
                print(f"         matches: {len(grandchild.matches)}")

print()
print("5. 获取所有匹配...")
matches = rete.get_matches()
print(f"   匹配数: {len(matches)}")
for rule, token in matches:
    print(f"   - {rule.name}: {token}")

print()
print("6. 检查终端节点...")
for t in rete.terminal_nodes:
    print(f"   {t.rule.name}: {len(t.matches)} matches")
    for token in t.matches:
        print(f"     {token}")
