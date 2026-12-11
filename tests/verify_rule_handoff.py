"""异序规则包交接的独立验证脚本。

覆盖：
* 多规则共用节点在输出包里只占一份记录；
* 旧版逐规则重复结构的合法包仍可接收；
* 接收端按自己的变量顺序以原名查到与源库一致的判定；
* 逐字节、多字节字符/转义中间、不规则分块交付，交付前不可见；
* 接收端暂存随最长记录受限；
* 各类失败类别稳定，且失败后查询结果与额度不变；
* 额度恰够时交付、不足时完整拒绝。

运行： ``python3 -I tests/verify_rule_handoff.py``
"""

import itertools
import json
import random
import sys

sys.path.insert(0, '/workspace')

from booleanloom import (
    Literal as L,
    Manager,
    Order,
    PackageEncodingError,
    PackageIncompleteError,
    PackageReceiver,
    PackageRecordError,
    PackageTrailingError,
    RebuildLimitError,
    RulePackageError,
    accepts,
    compile_cnf,
    dump_package,
    import_package,
    import_stream,
    load_package,
)

FAILURES = []


def check(condition, message):
    print(('PASS' if condition else 'FAIL'), '-', message)
    if not condition:
        FAILURES.append(message)


def truth(manager, root, names):
    """按变量名归一化的真值表，便于比较不同变量顺序。"""
    table = {}
    for bits in itertools.product((False, True), repeat=len(names)):
        assignment = dict(zip(names, bits))
        table[tuple(sorted(assignment.items()))] = accepts(manager, root, assignment)
    return table


def assignment_table(manager, root, order):
    """按给定变量顺序枚举赋值，返回 {赋值元组: 判定}。"""
    return {bits: accepts(manager, root, dict(zip(order, bits)))
            for bits in itertools.product((False, True), repeat=len(order))}


def raises(kind, operation):
    try:
        operation()
    except kind as exc:
        return exc
    except Exception as exc:  # noqa: BLE001 - 报告错误类别而不是崩溃
        FAILURES.append(f'expected {kind.__name__}, got {type(exc).__name__}: {exc}')
        return None
    FAILURES.append(f'expected {kind.__name__}, nothing raised')
    return None


# --------------------------------------------------------------------------- #
# 1. 共用节点只占一份记录 + 旧版重复结构可接收
# --------------------------------------------------------------------------- #

source = Manager(Order(('a', 'b', 'c')))
clauses = ((L('a'), L('b')), (L('a', False), L('c')))
root = compile_cnf(source, clauses)
package = dump_package(source, {'门限': root, '门限备份': root})

simple = Manager(Order(('a', 'b', 'c')))
simple_root = compile_cnf(simple, ((L('a'),),))
simple_package = dump_package(simple, {'一次': simple_root, '一次备份': simple_root})
check(simple_package.count(b'\n') == 5,
      '同一根的两个名称共用节点记录（1 头 + 1 节点 + 2 名称 + 1 尾）')

# 旧版写法：每条规则各自重写自己的可达节点，结构重复。
legacy = [['booleanloom-rules-v1', ['a', 'b', 'c']]]
next_id = 2
ids_by_rule = []
for name in ('旧甲', '旧乙'):
    ids = {0: 0, 1: 1}
    from booleanloom.walk import postorder
    for source_id in postorder(source, root):
        node = source.node(source_id)
        legacy.append(['node', next_id, node.level, ids[node.low], ids[node.high]])
        ids[source_id] = next_id
        next_id += 1
    legacy.append(['rule', name, ids[root]])
    ids_by_rule.append(ids[root])
legacy.append(['end'])
legacy_bytes = b''.join(json.dumps(row, separators=(',', ':')).encode() + b'\n' for row in legacy)
legacy_parsed = load_package(legacy_bytes)
check(len(legacy_parsed.nodes) > len(load_package(package).nodes),
      '旧版包内存在重复结构，节点记录更多')
check(len({ids_by_rule[0], ids_by_rule[1]}) == 2, '旧版包内两个同名结构使用不同编号')

# --------------------------------------------------------------------------- #
# 2. 异序接收：按接收端顺序查询，判定与源库一致
# --------------------------------------------------------------------------- #

for target_names in [('c', 'a', 'b'), ('b', 'c', 'a')]:
    target = Manager(Order(target_names))
    roots = import_package(target, package)
    check(truth(target, roots['门限'], target_names) == truth(source, root, ('a', 'b', 'c')),
          f'接收顺序 {target_names}: 同名判定与源库一致')
    check(roots['门限'] == roots['门限备份'], f'接收顺序 {target_names}: 共用根仍共用')

    legacy_target = Manager(Order(target_names))
    legacy_roots = import_package(legacy_target, legacy_bytes)
    check(truth(legacy_target, legacy_roots['旧甲'], target_names) == truth(source, root, ('a', 'b', 'c')),
          f'接收顺序 {target_names}: 旧版重复结构包判定一致')
    check(legacy_roots['旧甲'] == legacy_roots['旧乙'],
          f'接收顺序 {target_names}: 旧版重复结构在接收端合并为一份')

# 小规则在每种赋值下真值一致。
for pair in [('x', 'y'), ('y', 'x')]:
    small = Manager(Order(pair))
    small_root = compile_cnf(small, ((L('x'),), (L('y', False),)))
    payload = dump_package(small, {'小': small_root})
    reverse = Manager(Order(pair[::-1]))
    reverse_root = import_package(reverse, payload)['小']
    check(truth(reverse, reverse_root, pair[::-1]) == truth(small, small_root, pair),
          f'小规则 {pair}: 每种赋值真值一致')

# --------------------------------------------------------------------------- #
# 3. 分块交付：逐字节、多字节/转义中断、任意不规则分块
# --------------------------------------------------------------------------- #

# 名称含多字节字符，包内以 \\uXXXX 转义写出；切分落点会落在转义内部。
multibyte = dump_package(source, {'门限甲': root, '门限乙': root})

prefix = multibyte.split(b'\n')[0] + b'\n'
boundaries = set()
for i, byte in enumerate(multibyte):
    if byte == 0x5C:  # 反斜杠
        boundaries.update({i + 1, i + 2, i + 5})
position = multibyte.find(b'\n')
while position >= 0:
    boundaries.update({position, position + 1})
    position = multibyte.find(b'\n', position + 1)
boundaries = sorted(b for b in boundaries if 0 < b < len(multibyte))

target = Manager(Order(('c', 'a', 'b')))
receiver = PackageReceiver(target)
for index in range(len(multibyte)):
    receiver.feed(multibyte[index:index + 1])
    if receiver.roots is not None:
        FAILURES.append('逐字节交付时过早可见')
        break
check(receiver.roots is None and target.allocated == 0, '逐字节交付过程中新规则不可见、不占用额度')
streamed = receiver.finish()
check(truth(target, streamed['门限甲'], ('c', 'a', 'b')) == truth(source, root, ('a', 'b', 'c')),
      '逐字节交付完成后判定一致')

# 多字节字符与转义中间：用一段切分点覆盖所有反斜杠周边。（包内为 ASCII 转义，
# 另用显式中文 UTF-8 名称构造真正多字节情形。）
raw_header = json.dumps(['booleanloom-rules-v1', ['a', 'b', 'c']], ensure_ascii=False,
                        separators=(',', ':')).encode()
raw = raw_header + b'\n'
raw += b'["rule","\xe9\x97\xa8\xe9\x99\x90",1]\n["end"]\n'
target = Manager(Order(('c', 'b', 'a')))
receiver = PackageReceiver(target)
for index in range(len(raw)):
    receiver.feed(raw[index:index + 1])
check(receiver.roots is None, '多字节名称逐字节交付时新规则不可见')
check(receiver.finish()['门限'] == 1, '多字节名称逐字节交付成功')

rng = random.Random(20261210)
ok = True
for trial in range(40):
    cuts = sorted(rng.sample(range(1, len(multibyte)), rng.randint(1, 20)))
    target = Manager(Order(('b', 'c', 'a')))
    receiver = PackageReceiver(target)
    start = 0
    for cut in cuts + [len(multibyte)]:
        receiver.feed(multibyte[start:cut])
        start = cut
        if receiver.roots is not None:
            ok = False
    roots = receiver.finish()
    ok = ok and truth(target, roots['门限甲'], ('b', 'c', 'a')) == truth(source, root, ('a', 'b', 'c'))
check(ok, '40 组不规则分块：交付前不可见，交付后判定一致')

# 分块序列直接交给 import_stream / import_package。
target = Manager(Order(('a', 'c', 'b')))
chunks = (multibyte[index:index + 1] for index in range(len(multibyte)))
stream_roots = import_stream(target, chunks)
check(stream_roots['门限甲'] == import_package(Manager(Order(('a', 'c', 'b'))), multibyte)['门限甲'],
      'import_stream 与整包导入结果一致')

# --------------------------------------------------------------------------- #
# 4. 暂存随最长记录受限
# --------------------------------------------------------------------------- #

big_source = Manager(Order(tuple(f'v{i}' for i in range(6))))
big_rules = {}
for i in range(200):
    big_rules[f'r{i:03d}'] = compile_cnf(big_source, ((L(f'v{i % 6}'), L(f'v{(i + 1) % 6}')),))
big_package = dump_package(big_source, big_rules)
parser = PackageReceiver(Manager(Order(tuple(f'v{i}' for i in range(6)))))
longest = max(len(line) for line in big_package.split(b'\n'))
peak = 0
for index in range(0, len(big_package), 7):
    parser.feed(big_package[index:index + 7])
    peak = max(peak, parser.buffered_bytes)
check(peak <= longest + 7, f'暂存峰值 {peak} 不超过最长记录 {longest}+块长')
check(len(big_package) > 40 * longest, '包字节总量远大于暂存上限')

# --------------------------------------------------------------------------- #
# 5. 失败类别与失败后状态
# --------------------------------------------------------------------------- #

categories = {
    '非法 UTF-8': (b'["booleanloom-rules-v1",["a","b"]]\n\xc3\x28\n["end"]\n', PackageEncodingError),
    '错误记录': (b'["booleanloom-rules-v1",["a","b"]]\n["nope"]\n["end"]\n', PackageRecordError),
    '错误引用': (b'["booleanloom-rules-v1",["a","b"]]\n["rule","x",7]\n["end"]\n', PackageRecordError),
    '结束缺失': (b'["booleanloom-rules-v1",["a","b"]]\n["node",2,0,0,1]\n', PackageIncompleteError),
    '结束后多余': (package + b'["rule","z",1]\n', PackageTrailingError),
    '仅末尾格式错误': (package[:-len(b'["end"]\n')] + b'["e', PackageIncompleteError),
}

receiver_manager = Manager(Order(('b', 'a', 'c')))
existing_root = compile_cnf(receiver_manager, ((L('b'), L('a')),))
before_alloc = receiver_manager.allocated
before_truth = truth(receiver_manager, existing_root, ('b', 'a', 'c'))

for label, (data, kind) in categories.items():
    for mode in ('bulk', 'byte', 'chunk5'):
        manager = Manager(Order(('b', 'a', 'c')))
        manager_root = compile_cnf(manager, ((L('b'), L('a')),))
        allocated = manager.allocated
        try:
            if mode == 'bulk':
                import_package(manager, data)
            elif mode == 'byte':
                import_stream(manager, (bytes([value]) for value in data))
            else:
                import_stream(manager, (data[index:index + 5] for index in range(0, len(data), 5)))
            FAILURES.append(f'{label}/{mode}: 未失败')
        except kind as exc:
            if not isinstance(exc, RulePackageError):
                FAILURES.append(f'{label}/{mode}: 类别不是 RulePackageError')
            if not isinstance(getattr(exc, 'category', ''), str):
                FAILURES.append(f'{label}/{mode}: 缺少稳定类别')
        except Exception as exc:  # noqa: BLE001
            FAILURES.append(f'{label}/{mode}: 错误类别 {type(exc).__name__}')
        if manager.allocated != allocated:
            FAILURES.append(f'{label}/{mode}: 失败后额度改变')
        if truth(manager, manager_root, ('b', 'a', 'c')) != before_truth:
            FAILURES.append(f'{label}/{mode}: 失败后既有查询结果改变')
check(not FAILURES, '全部失败类别稳定，且失败后额度不变')

# 失败后合法包仍可完成交接。
recovered = Manager(Order(('b', 'a', 'c')))
try:
    import_package(recovered, categories['结束后多余'][0])
except PackageTrailingError:
    pass
valid = dump_package(source, {'门限': root})
roots = import_package(recovered, valid)
check(truth(recovered, roots['门限'], ('b', 'a', 'c')) == truth(source, root, ('a', 'b', 'c')),
      '失败后合法包仍可完成交接且判定与源库一致')

# --------------------------------------------------------------------------- #
# 6. 额度：恰够交付、不足完整拒绝
# --------------------------------------------------------------------------- #

order = ('c', 'a', 'b')

def minimal_limit(data, prebuild=()):
    def build(limit):
        manager = Manager(Order(order), limit=limit)
        for clause in prebuild:
            compile_cnf(manager, clause)
        return manager

    low, high = 0, 200
    while low < high:
        middle = (low + high) // 2
        try:
            import_package(build(middle), data)
            high = middle
        except RebuildLimitError:
            low = middle + 1
    return low


needed = minimal_limit(package)
constructed = Manager(Order(order), limit=needed)
import_package(constructed, package)
check(constructed.allocated == needed, f'额度恰为 {needed} 时交付成功且用满')
tight = Manager(Order(order), limit=needed - 1)
raises(RebuildLimitError, lambda: import_package(tight, package))
check(tight.allocated == 0, '额度不足时完整拒绝且不留下节点')

# 已有节点之外的实际新增量：接收端自己先编译同一公式，导入不再新增节点。
prebuilt = Manager(Order(order))
local_root = compile_cnf(prebuilt, clauses)
before = prebuilt.allocated
roots = import_package(prebuilt, package)
check(prebuilt.allocated == before and roots['门限'] == local_root,
      '已有同形节点时只按实际新增量计额度（此处为零）')

# 附带了部分既有节点的额度恰够情形。
prebuild_clause = ((L('c'), L('a')),)
existing = Manager(Order(order))
compile_cnf(existing, prebuild_clause)
existing_count = existing.allocated
needed_with = minimal_limit(package, (prebuild_clause,))
check(needed_with >= existing_count, '带既有节点时最小总额度不低于既有量')
check(needed_with - existing_count <= needed, '带既有节点时可复用的节点降低了新增需求')
full = Manager(Order(order), limit=needed_with)
compile_cnf(full, prebuild_clause)
import_package(full, package)
check(full.allocated <= needed_with, '带既有节点时额度恰够也能交付')
short = Manager(Order(order), limit=needed_with - 1)
compile_cnf(short, prebuild_clause)
raises(RebuildLimitError, lambda: import_package(short, package))
check(short.allocated == existing_count, '带既有节点且额度不足时回滚到导入前状态')

# --------------------------------------------------------------------------- #
# 7. 组合随机：不同子句、不同顺序、不同分块
# --------------------------------------------------------------------------- #

rng = random.Random(7)
names = ('a', 'b', 'c', 'd')
random_ok = True
for trial in range(60):
    src = Manager(Order(names))
    rules = {}
    for rule_index in range(rng.randint(1, 3)):
        clause_set = tuple(
            tuple(L(rng.choice(names), rng.random() < 0.5) for _ in range(rng.randint(1, 3)))
            for _ in range(rng.randint(1, 5)))
        rules[f'r{rule_index}'] = compile_cnf(src, clause_set)
    payload = dump_package(src, rules)
    permuted = list(names)
    rng.shuffle(permuted)
    receiver_manager = Manager(Order(tuple(permuted)))
    receiver = PackageReceiver(receiver_manager)
    start = 0
    while start < len(payload):
        step = rng.randint(1, 9)
        receiver.feed(payload[start:start + step])
        start += step
        if receiver.roots is not None:
            random_ok = False
    roots = receiver.finish()
    for name, source_root in rules.items():
        if truth(receiver_manager, roots[name], tuple(permuted)) != truth(src, source_root, names):
            random_ok = False
check(random_ok, '60 组随机规则与顺序：分块交付后判定全部一致')

print()
if FAILURES:
    print(f'{len(FAILURES)} 项失败')
    for item in FAILURES[:20]:
        print(' -', item)
    sys.exit(1)
print('全部检查通过')
