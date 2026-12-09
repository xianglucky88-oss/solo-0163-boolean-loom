"""读写已编译具名规则的完整发布包。"""

from dataclasses import dataclass
import json

from .node import Node
from .order import Order
from .walk import postorder


_FORMAT = 'booleanloom-rules-v1'


@dataclass(frozen=True)
class RulePackage:
    order: Order
    nodes: tuple[Node, ...]
    roots: tuple[tuple[str, int], ...]


def dump_package(manager, rules):
    """按映射顺序输出规则。每条规则写出自己的可达节点。"""
    records = [[_FORMAT, list(manager.order.names)]]
    next_id = 2
    for name, root in rules.items():
        _check_rule_name(name)
        ids = {0: 0, 1: 1}
        for source_id in postorder(manager, root):
            node = manager.node(source_id)
            records.append(['node', next_id, node.level, ids[node.low], ids[node.high]])
            ids[source_id] = next_id
            next_id += 1
        records.append(['rule', name, ids[root]])
    records.append(['end'])
    return ''.join(json.dumps(row, separators=(',', ':')) + '\n' for row in records).encode('utf-8')


def load_package(data):
    """校验完整的 UTF-8 发布包，并按文件内编号还原节点和名称。"""
    if not isinstance(data, bytes) or not data.endswith(b'\n'):
        raise ValueError('expected a complete rule package')
    lines = data.split(b'\n')
    return _read_package(_decode_record(line) for line in lines[:-1])


def _decode_record(line):
    try:
        record = json.loads(line.decode('utf-8'))
    except (ValueError, RecursionError) as exc:
        raise ValueError('invalid rule package record') from exc
    if not isinstance(record, list) or not record:
        raise ValueError('invalid rule package record')
    return record


def _read_package(records):
    header = next(records, None)
    if header is None or len(header) != 2 or header[0] != _FORMAT or not isinstance(header[1], list):
        raise ValueError('invalid rule package header')
    order = Order(tuple(header[1]))
    nodes = []
    roots = {}
    for record in records:
        if record == ['end']:
            if next(records, None) is not None:
                raise ValueError('records after rule package end')
            return RulePackage(order, tuple(nodes), tuple(roots.items()))
        kind = record[0]
        if kind == 'node' and len(record) == 5:
            nodes.append(_read_node(order, nodes, record))
        elif kind == 'rule' and len(record) == 3:
            _, name, root = record
            _check_rule_name(name)
            _check_reference(root, len(nodes) + 2)
            if name in roots:
                raise ValueError('duplicate rule name')
            roots[name] = root
        else:
            raise ValueError('unknown rule package record')
    raise ValueError('missing rule package end')


def _read_node(order, nodes, record):
    _, key, level, low, high = record
    next_id = len(nodes) + 2
    if type(key) is not int or key != next_id:
        raise ValueError('invalid rule node number')
    if type(level) is not int or not 0 <= level < len(order.names):
        raise ValueError('invalid rule node level')
    for child in (low, high):
        _check_reference(child, next_id)
        if child >= 2 and nodes[child - 2].level <= level:
            raise ValueError('rule branches violate variable order')
    return Node(level, low, high)


def _check_reference(key, next_id):
    if type(key) is not int or not 0 <= key < next_id:
        raise ValueError('unknown rule node')


def _check_rule_name(name):
    if not isinstance(name, str) or not name:
        raise ValueError('invalid rule name')
