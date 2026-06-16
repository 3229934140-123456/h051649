#!/usr/bin/env python3

from rule_engine import RuleEngine
from dsl_parser import DSLParser
from working_memory import WorkingMemory, Fact
from rete_network import ReteNetwork
from agenda_engine import ConflictResolutionStrategy


def demo_basic_rules():
    print("=" * 60)
    print("Demo 1: 基础规则匹配")
    print("=" * 60)

    dsl = '''
rule "adult_check"
    when
        Person(age >= 18)
    then
        print "Found an adult person"
end

rule "teen_check"
    when
        Person(age < 18, age >= 13)
    then
        print "Found a teenager"
end
'''

    engine = RuleEngine()
    engine.load_rules(dsl)

    print("\n加载规则:")
    for rule in engine.get_rules():
        print(f"  - {rule.name}: {len(rule.conditions)} 个条件")
        for cond in rule.conditions:
            print(f"    * {cond.fact_type}: {cond.constraints}")

    print("\n断言事实: Person(age=25)")
    engine.assert_fact("Person", {"name": "Alice", "age": 25})

    print("\n断言事实: Person(age=15)")
    engine.assert_fact("Person", {"name": "Bob", "age": 15})

    print("\n运行规则引擎...")
    steps = engine.run()
    print(f"执行了 {steps} 步")

    print("\n工作内存中的事实:")
    engine.print_facts()

    print()


def demo_chain_triggering():
    print("=" * 60)
    print("Demo 2: 链式触发 (规则链)")
    print("=" * 60)

    dsl = '''
rule "detect_high_value"
    salience 10
    when
        $order : Order(amount > 1000)
    then
        insert HighValueOrder(order_id: "O001", amount: 1500)
        print "High value order detected"
end

rule "apply_vip_discount"
    salience 5
    when
        HighValueOrder()
        $cust : Customer(level == "VIP")
    then
        insert Discount(type: "VIP", amount: 0.2)
        print "Applying VIP discount for high value order"
end

rule "send_promotion"
    salience 1
    when
        Discount()
    then
        print "Promotion will be sent to customer"
end
'''

    engine = RuleEngine()
    engine.load_rules(dsl)

    print("\n初始事实:")
    engine.assert_fact("Order", {"id": "O001", "amount": 1500, "customer_id": "C001"})
    engine.assert_fact("Customer", {"id": "C001", "name": "Alice", "level": "VIP"})

    engine.print_facts()

    print("\n运行规则引擎 (链式触发)...")
    steps = engine.run()
    print(f"执行了 {steps} 步")

    print("\n最终工作内存:")
    engine.print_facts()

    print("\n触发日志:")
    for i, entry in enumerate(engine.get_firing_log()):
        print(f"  步骤 {i}: 规则 {entry['rule']}")

    print()


def demo_conflict_resolution():
    print("=" * 60)
    print("Demo 3: 冲突消解策略 (优先级)")
    print("=" * 60)

    dsl = '''
rule "rule_low_priority"
    salience 1
    when
        TestFact(value > 0)
    then
        print "Low priority rule fired"
end

rule "rule_medium_priority"
    salience 5
    when
        TestFact(value > 0)
    then
        print "Medium priority rule fired"
end

rule "rule_high_priority"
    salience 10
    when
        TestFact(value > 0)
    then
        print "High priority rule fired"
end
'''

    engine = RuleEngine(strategy=ConflictResolutionStrategy.SALIENCE)
    engine.load_rules(dsl)

    print("\n使用 SALIENCE 策略 - 高优先级规则先执行")
    engine.assert_fact("TestFact", {"value": 42})

    print("运行规则引擎...")
    steps = engine.run()
    print(f"执行了 {steps} 步")

    print("\n执行顺序:")
    for i, entry in enumerate(engine.get_firing_log()):
        print(f"  {i+1}. {entry['rule']}")

    print()


def demo_modify_and_retract():
    print("=" * 60)
    print("Demo 4: 修改与撤回事实")
    print("=" * 60)

    dsl = '''
rule "promote_to_senior"
    when
        $emp : Employee(years >= 5, level == "Junior")
    then
        modify $emp (level: "Senior", salary: 80000)
        print "Promoted employee to Senior"
end

rule "senior_bonus"
    when
        Employee(level == "Senior")
    then
        print "Senior employee detected - bonus eligible"
end
'''

    engine = RuleEngine()
    engine.load_rules(dsl)

    print("\n初始事实:")
    emp = engine.assert_fact("Employee", {"name": "Charlie", "level": "Junior", "years": 6, "salary": 50000})
    print(f"  {emp}")

    print("\n运行规则引擎...")
    steps = engine.run()
    print(f"执行了 {steps} 步")

    print("\n修改后事实:")
    engine.print_facts()

    print()


def demo_loop_detection():
    print("=" * 60)
    print("Demo 5: 循环检测与 no-loop")
    print("=" * 60)

    dsl = '''
rule "increment_counter"
    no-loop
    when
        $c : Counter(value < 10)
    then
        modify $c (value: 10)
        print "Counter incremented (no-loop prevents re-trigger)"
end
'''

    engine = RuleEngine()
    engine.load_rules(dsl)

    print("\n断言事实: Counter(value=1)")
    engine.assert_fact("Counter", {"value": 1})

    print("运行规则引擎 (带 no-loop 保护)...")
    steps = engine.run(max_steps=100)
    print(f"执行了 {steps} 步")

    print("\n最终状态:")
    engine.print_facts()

    print("\n--- Ping-Pong 链式触发测试 ---")

    engine2 = RuleEngine()
    dsl2 = '''
rule "ping_to_pong"
    when
        Ping()
    then
        retract $ping
        insert Pong(source: "ping")
        print "Ping -> Pong"
end

rule "pong_to_ping"
    when
        Pong()
    then
        retract $pong
        insert Ping(source: "pong")
        print "Pong -> Ping"
end
'''
    engine2.load_rules(dsl2)
    engine2.set_max_iterations(10)

    engine2.assert_fact("Ping", {})

    print("\n运行规则 (限制10次迭代)...")
    steps = engine2.run()
    print(f"执行了 {steps} 步后停止")

    print()


def demo_rete_network_visualization():
    print("=" * 60)
    print("Demo 6: Rete 网络结构展示")
    print("=" * 60)

    dsl = '''
rule "rule1"
    when
        Person(age > 18, city == "Beijing")
        Order(amount > 100)
    then
        print "Rule 1 matched"
end

rule "rule2"
    when
        Person(age > 18)
        Customer(status == "active")
    then
        print "Rule 2 matched"
end
'''

    engine = RuleEngine()
    engine.load_rules(dsl)

    print("\nRete 网络结构 (断言事实前):")
    engine.print_network()

    print("\n断言事实: Person(age=25, city='Beijing')")
    engine.assert_fact("Person", {"name": "Alice", "age": 25, "city": "Beijing"})

    print("\nRete 网络结构 (断言事实后):")
    engine.print_network()

    print(f"\n当前匹配数: {len(engine.get_matches())}")

    print("\n断言更多事实...")
    engine.assert_fact("Order", {"id": "O1", "amount": 200})
    engine.assert_fact("Customer", {"id": "C1", "status": "active", "name": "Bob"})

    print(f"当前匹配数: {len(engine.get_matches())}")
    for rule, token in engine.get_matches():
        print(f"  - {rule.name}: {[f.fact_type for f in token.facts]}")

    print()


def demo_join_conditions():
    print("=" * 60)
    print("Demo 7: Join 条件 - 多事实关联匹配")
    print("=" * 60)

    dsl = '''
rule "customer_large_order"
    when
        $cust : Customer()
        $order : Order(customer_id == $cust.id, amount > 500)
    then
        print "Large order found for customer"
end
'''

    engine = RuleEngine()
    engine.load_rules(dsl)

    print("\n断言多个事实:")
    engine.assert_fact("Customer", {"id": "C1", "name": "Alice"})
    engine.assert_fact("Customer", {"id": "C2", "name": "Bob"})
    engine.assert_fact("Order", {"id": "O1", "customer_id": "C1", "amount": 300})
    engine.assert_fact("Order", {"id": "O2", "customer_id": "C1", "amount": 600})
    engine.assert_fact("Order", {"id": "O3", "customer_id": "C2", "amount": 1000})

    engine.print_facts()

    print("\n运行规则引擎...")
    steps = engine.run()
    print(f"执行了 {steps} 步")

    print(f"\n匹配的规则-事实组合: {len(engine.get_matches())}")
    print("预期: 2 个匹配 (C1+O2, C2+O3)")

    print()


def main():
    print("\n" + "#" * 60)
    print("# 规则引擎系统 - 完整演示")
    print("# Rete 算法实现 + DSL 解析 + 链式触发")
    print("#" * 60 + "\n")

    demos = [
        ("Demo 1: 基础规则匹配", demo_basic_rules),
        ("Demo 2: 链式触发", demo_chain_triggering),
        ("Demo 3: 冲突消解策略", demo_conflict_resolution),
        ("Demo 4: 修改与撤回事实", demo_modify_and_retract),
        ("Demo 5: 循环检测", demo_loop_detection),
        ("Demo 6: Rete 网络结构", demo_rete_network_visualization),
        ("Demo 7: Join 条件匹配", demo_join_conditions),
    ]

    for name, func in demos:
        try:
            func()
        except Exception as e:
            print(f"\n{name} 出错: {e}")
            import traceback
            traceback.print_exc()
            print()

    print("#" * 60)
    print("# 所有演示完成")
    print("#" * 60)


if __name__ == "__main__":
    main()
