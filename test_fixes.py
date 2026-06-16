from rule_engine import RuleEngine
from working_memory import Fact

SEP = "=" * 68


def run_demo_1_retract_cleans_agenda():
    print(SEP)
    print("Demo 1: 撤回事实后清理议程中的未执行激活")
    print(SEP)
    print("场景: 两条规则都匹配同一个事实。高优先级规则撤回该事实,")
    print("      低优先级规则不应该再被执行。")
    print()

    engine = RuleEngine()

    dsl = '''
    rule "high_priority_retract"
        salience 100
    when
        $p : Person(age >= 18)
    then
        print "High priority: retracting adult person"
        retract $p
    end

    rule "low_priority_should_not_run"
        salience 10
    when
        Person(age >= 18)
    then
        print "Low priority: this should NOT be printed!"
    end
    '''

    print("加载规则:")
    rules = engine.load_rules(dsl)
    for r in rules:
        print(f"  - {r.name} (salience={r.salience})")
    print()

    print("断言事实: Person(age=25, name='Alice')")
    engine.assert_fact("Person", {"name": "Alice", "age": 25})
    print()

    print("规则匹配情况 (运行前):")
    matches = engine.get_matches()
    print(f"  已匹配 {len(matches)} 条规则激活")
    for rule, token in matches:
        print(f"    - {rule.name} 匹配事实: {[f.fact_type for f in token.facts]}")
    print()

    print("运行规则引擎...")
    steps = engine.run()
    print()

    print(f"执行了 {steps} 步")
    print()

    firing_log = engine.get_firing_log()
    print("执行的规则:")
    for entry in firing_log:
        print(f"  - {entry['rule']}")
    print()

    if steps == 1 and firing_log[0]['rule'] == "high_priority_retract":
        print("✅ 验收通过: 只有高优先级规则执行了,低优先级规则被正确跳过")
    else:
        print("❌ 验收失败: 预期只执行 1 条规则 (high_priority_retract)")
    print()
    print()


def run_demo_2_load_order_consistency():
    print(SEP)
    print("Demo 2: 规则加载顺序一致性（先规则 vs 先事实）")
    print(SEP)
    print("场景: 相同的事实和规则,不管是先加载规则还是先录入事实,")
    print("      最终触发的规则数量应该一致。")
    print()

    dsl = '''
    rule "detect_adult"
    when
        Person(age >= 18)
    then
        print "Found an adult"
    end

    rule "detect_teen"
    when
        Person(age < 18, age >= 13)
    then
        print "Found a teenager"
    end

    rule "detect_child"
    when
        Person(age < 13)
    then
        print "Found a child"
    end
    '''

    facts = [
        ("Person", {"name": "Alice", "age": 25}),
        ("Person", {"name": "Bob", "age": 15}),
        ("Person", {"name": "Charlie", "age": 8}),
    ]

    print("--- 方式 A: 先加载规则,后录入事实 ---")
    engine_a = RuleEngine()
    engine_a.load_rules(dsl)
    for ftype, fattrs in facts:
        engine_a.assert_fact(ftype, fattrs)
    steps_a = engine_a.run()
    log_a = engine_a.get_firing_log()
    print(f"  触发规则数: {steps_a}")
    for e in log_a:
        print(f"    - {e['rule']}")
    print()

    print("--- 方式 B: 先录入事实,后加载规则 ---")
    engine_b = RuleEngine()
    for ftype, fattrs in facts:
        engine_b.assert_fact(ftype, fattrs)
    engine_b.load_rules(dsl)
    steps_b = engine_b.run()
    log_b = engine_b.get_firing_log()
    print(f"  触发规则数: {steps_b}")
    for e in log_b:
        print(f"    - {e['rule']}")
    print()

    rules_a = sorted([e['rule'] for e in log_a])
    rules_b = sorted([e['rule'] for e in log_b])

    if steps_a == steps_b and rules_a == rules_b:
        print(f"✅ 验收通过: 两种方式都触发了 {steps_a} 条规则,结果一致")
    else:
        print(f"❌ 验收失败: 方式A触发 {steps_a} 条, 方式B触发 {steps_b} 条")
    print()
    print()


def run_demo_3_action_var_resolution():
    print(SEP)
    print("Demo 3: 动作中变量字段引用解析为真实值")
    print(SEP)
    print("场景: insert/modify 动作中使用 $var.attr 引用匹配事实的字段,")
    print("      生成的新事实里应该是具体的值,不是变量占位符。")
    print()

    engine = RuleEngine()

    dsl = '''
    rule "create_order_result"
    when
        $cust : Customer(status == "active")
        $order : Order(amount > 100, customer_id == $cust.id)
    then
        print "Creating OrderResult with real IDs..."
        insert OrderResult(
            order_id: $order.id,
            customer_id: $cust.id,
            order_amount: $order.amount,
            customer_name: $cust.name
        )
    end
    '''

    engine.load_rules(dsl)

    print("断言事实:")
    cust = engine.assert_fact("Customer", {"id": "C001", "name": "Alice", "status": "active"})
    order = engine.assert_fact("Order", {"id": "O001", "customer_id": "C001", "amount": 250})
    print(f"  - Customer(id='{cust.attributes['id']}', name='{cust.attributes['name']}')")
    print(f"  - Order(id='{order.attributes['id']}', amount={order.attributes['amount']})")
    print()

    print("运行规则引擎...")
    steps = engine.run()
    print(f"执行了 {steps} 步")
    print()

    print("工作内存中的 OrderResult 事实:")
    results = engine.get_facts_by_type("OrderResult")
    for r in results:
        print(f"  - {r}")
        print(f"    各字段值:")
        for k, v in r.attributes.items():
            is_var_tuple = isinstance(v, tuple) and len(v) >= 2 and v[0] in ('var', 'var_attr')
            status = "❌ 仍是变量占位!" if is_var_tuple else "✅ 已解析为真实值"
            print(f"      {k} = {repr(v)}  {status}")
    print()

    if results:
        r = results[0]
        all_resolved = all(
            not (isinstance(v, tuple) and len(v) >= 2 and v[0] in ('var', 'var_attr'))
            for v in r.attributes.values()
        )
        id_ok = r.attributes.get('order_id') == 'O001'
        cust_ok = r.attributes.get('customer_id') == 'C001'
        amount_ok = r.attributes.get('order_amount') == 250
        name_ok = r.attributes.get('customer_name') == 'Alice'

        if all_resolved and id_ok and cust_ok and amount_ok and name_ok:
            print("✅ 验收通过: 所有字段都正确解析为真实值")
        else:
            print("❌ 验收失败: 部分字段未解析或值不正确")
    else:
        print("❌ 验收失败: 没有生成 OrderResult 事实")
    print()
    print()


if __name__ == '__main__':
    print()
    print("#" * 68)
    print("# 规则引擎 - 三项修复验收测试")
    print("#" * 68)
    print()

    run_demo_1_retract_cleans_agenda()
    run_demo_2_load_order_consistency()
    run_demo_3_action_var_resolution()

    print("#" * 68)
    print("# 全部测试完成")
    print("#" * 68)
