from rule_engine import RuleEngine
from agenda_engine import ConflictResolutionStrategy

dsl = '''
rule "adult_check"
    when
        Person(age >= 18)
    then
        print(message: "Found an adult person")
end
'''

print("=== 诊断: RuleEngine 执行 ===")
print()

engine = RuleEngine(strategy=ConflictResolutionStrategy.SALIENCE)
rules = engine.load_rules(dsl)
print(f"加载了 {len(rules)} 条规则")

print()
print("断言事实...")
fact = engine.assert_fact("Person", {"name": "Alice", "age": 25})
print(f"  {fact}")

print()
print("检查匹配数...")
matches = engine.get_matches()
print(f"  {len(matches)} 个匹配")
for rule, token in matches:
    print(f"  - {rule.name}: {token}")

print()
print("检查议程大小...")
agenda_size = engine.get_agenda_size()
print(f"  议程大小: {agenda_size}")

print()
print("运行引擎...")
steps = engine.run(max_steps=10)
print(f"  执行了 {steps} 步")

print()
print("检查 firing log...")
log = engine.get_firing_log()
print(f"  {len(log)} 条日志")
for entry in log:
    print(f"  - {entry}")
