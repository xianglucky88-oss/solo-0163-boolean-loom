"""读写已编译具名规则的逐行 UTF-8 发布包。

发布包是 JSON Lines：首行为格式标识与变量顺序，随后是节点记录与名称
记录，末行为 ``['end']``。写出端把多条规则共用的可达节点只写一份。

读取端既接受一次给出的完整字节串，也接受按任意边界切分的字节块序列
（切分可以落在多字节字符或转义序列中间），还可以边收边解析。解析期间
只暂存当前尚未结束的那一行原始字节，因此暂存上限由最长记录而不是记录
总数决定。
"""

from dataclasses import dataclass
import json

from .node import Node
from .order import Order


_FORMAT = 'booleanloom-rules-v1'


class RulePackageError(ValueError):
    """规则包不符合 v1 格式契约。"""

    category = 'rule-package'


class PackageEncodingError(RulePackageError):
    """规则包字节不是合法的 UTF-8。"""

    category = 'invalid-utf8'


class PackageRecordError(RulePackageError):
    """某条记录、节点编号或引用不合法。"""

    category = 'invalid-record'


class PackageIncompleteError(RulePackageError):
    """输入在结束记录之前就结束了。"""

    category = 'missing-end'


class PackageTrailingError(RulePackageError):
    """结束记录之后仍有记录或字节。"""

    category = 'trailing-records'


# 常见拼写别名，便于调用方按自己的命名捕获同一失败类别。
InvalidUtf8Error = PackageEncodingError
InvalidRecordError = PackageRecordError
MissingEndError = PackageIncompleteError
TrailingRecordsError = PackageTrailingError


@dataclass(frozen=True)
class RulePackage:
    order: Order
    nodes: tuple[Node, ...]
    roots: tuple[tuple[str, int], ...]


def dump_package(manager, rules):
    """输出具名规则；多条规则共用的可达节点只写一份记录。"""
    records = [[_FORMAT, list(manager.order.names)]]
    ids = {0: 0, 1: 1}
    next_id = 2
    for name, root in rules.items():
        _check_rule_name(name)
        # 子节点先行枚举；已经被更早规则写出的共享节点直接复用编号。
        for source_id in _postorder(manager, root):
            if source_id in ids:
                continue
            current = manager.node(source_id)
            records.append(['node', next_id, current.level, ids[current.low], ids[current.high]])
            ids[source_id] = next_id
            next_id += 1
        records.append(['rule', name, ids[root]])
    records.append(['end'])
    return ''.join(json.dumps(row, separators=(',', ':')) + '\n' for row in records).encode('utf-8')


def load_package(data):
    """读取并校验完整规则包；接受重复结构，返回文件内的节点与名称。

    ``data`` 可以是完整字节串、文件对象或字节块序列。只有看到结束记录
    并且其后没有任何字节，才会返回一个完整的 :class:`RulePackage`。
    """
    parser = PackageParser()
    parser.feed_all(data)
    return parser.finish()


class PackageParser:
    """流式解析并校验规则包。

    ``feed`` 接受任意长度的字节块，块边界可以落在多字节字符、转义序列
    或记录中间。每个完整行立即解析校验；除当前未结束的一行外不保留原始
    字节。第一次发现的格式错误会被记录，后续字节被丢弃，``finish`` 时
    统一抛出，因此半途失败不会留下半包状态。
    """

    def __init__(self):
        self.order = None
        self.nodes = []
        self.roots = {}
        self.ended = False
        self._partial = bytearray()
        self._error = None

    def feed(self, chunk):
        """送入下一段字节；整数值视为一字节。"""
        if self._error is not None:
            return
        try:
            self._feed(as_bytes(chunk))
        except RulePackageError as exc:
            self._error = exc

    update = feed
    write = feed
    push = feed

    def feed_all(self, data):
        """把完整字节串、文件对象或字节块序列全部送入。"""
        for chunk in _chunks(data):
            self.feed(chunk)

    feed_stream = feed_all

    def feed_line(self, line):
        """送入一条不含换行的完整记录。"""
        if self._error is not None:
            return
        try:
            self._accept(line)
        except RulePackageError as exc:
            self._error = exc

    def finish(self):
        """结束输入并返回整包；未正常结束或结束之后仍有字节即失败。"""
        if self._error is not None:
            raise self._error
        if self._partial:
            # 仍有未换行的残行：结束记录没有按格式完成，归入“结束记录缺失”。
            if self.ended:
                raise PackageTrailingError('records after rule package end')
            raise PackageIncompleteError('missing rule package end')
        if not self.ended:
            raise PackageIncompleteError('missing rule package end')
        return RulePackage(self.order, tuple(self.nodes), tuple(self.roots.items()))

    @property
    def buffered_bytes(self):
        """当前尚未成行的原始字节数（不含已解析记录）。"""
        return len(self._partial)

    def _feed(self, data):
        start = 0
        while True:
            index = data.find(b'\n', start)
            if index < 0:
                if start < len(data):
                    self._partial.extend(data[start:])
                return
            if self._partial:
                self._partial.extend(data[start:index])
                line = bytes(self._partial)
                self._partial.clear()
            else:
                line = data[start:index]
            self._accept(line)
            start = index + 1

    def _accept(self, line):
        if self.ended:
            raise PackageTrailingError('records after rule package end')
        record = _decode_record(line)
        if self.order is None:
            self.order = _read_header(record)
            return
        if record == ['end']:
            self.ended = True
            return
        kind = record[0]
        if kind == 'node' and len(record) == 5:
            self.nodes.append(_read_node(self.order, self.nodes, record))
        elif kind == 'rule' and len(record) == 3:
            _, name, root = record
            _check_rule_name(name)
            _check_reference(root, len(self.nodes) + 2)
            if name in self.roots:
                raise PackageRecordError('duplicate rule name')
            self.roots[name] = root
        else:
            raise PackageRecordError('unknown rule package record')


Scanner = PackageParser


def as_bytes(chunk):
    """把一段输入统一为字节；字符串按 UTF-8 编码，字节值整数视为一字节。"""
    if isinstance(chunk, (bytes, bytearray, memoryview)):
        return bytes(chunk)
    if isinstance(chunk, str):
        return chunk.encode('utf-8')
    if type(chunk) is int and 0 <= chunk <= 255:
        return bytes((chunk,))
    raise RulePackageError('rule package chunks must be bytes')


def _chunks(data):
    """把完整字节串、文件对象或分块序列统一成字节块迭代器。"""
    if isinstance(data, RulePackage):
        raise TypeError('expected a rule package byte stream, not a parsed package')
    if isinstance(data, (str, bytes, bytearray, memoryview)):
        yield as_bytes(data)
        return
    read = getattr(data, 'read', None)
    if callable(read):
        while True:
            chunk = read(65536)
            if not chunk:
                return
            yield as_bytes(chunk)
        return
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise RulePackageError('expected a complete rule package or a byte stream') from exc
    for chunk in iterator:
        yield as_bytes(chunk)


def _decode_record(line):
    try:
        text = line.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise PackageEncodingError('invalid rule package record: invalid UTF-8') from exc
    try:
        record = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise PackageRecordError('invalid rule package record') from exc
    if not isinstance(record, list) or not record:
        raise PackageRecordError('invalid rule package record')
    return record


def _read_header(record):
    if len(record) != 2 or record[0] != _FORMAT or not isinstance(record[1], list):
        raise PackageRecordError('invalid rule package header')
    try:
        return Order(tuple(record[1]))
    except ValueError as exc:
        raise PackageRecordError('invalid rule package header') from exc


def _read_node(order, nodes, record):
    _, key, level, low, high = record
    next_id = len(nodes) + 2
    if type(key) is not int or key != next_id:
        raise PackageRecordError('invalid rule node number')
    if type(level) is not int or not 0 <= level < len(order.names):
        raise PackageRecordError('invalid rule node level')
    for child in (low, high):
        _check_reference(child, next_id)
        if child >= 2 and nodes[child - 2].level <= level:
            raise PackageRecordError('rule branches violate variable order')
    return Node(level, low, high)


def _check_reference(key, next_id):
    if type(key) is not int or not 0 <= key < next_id:
        raise PackageRecordError('unknown rule node')


def _check_rule_name(name):
    if not isinstance(name, str) or not name:
        raise PackageRecordError('invalid rule name')


def _postorder(manager, root):
    from .walk import postorder

    return postorder(manager, root)
