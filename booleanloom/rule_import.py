"""把已校验的规则包原子接入接收管理器，可跨变量顺序重建。

接收端按自己的变量顺序重建决策根：包内节点以源库的变量层记录，重建时
把每个层映射到接收端的同名变量层，并重新做结构约简与唯一化。多条规则
共用的节点（以及旧版包中重复记录的相同结构）在接收端只占一份内部节点。

重建在真实管理器的事务里进行，失败整体回滚：接收端的查询结果与可用
额度在失败后保持原样，随后仍能接入另一个合法包。
"""

from .budget import NodeLimit
from .node import Node
from .rule_package import (
    PackageEncodingError,
    PackageIncompleteError,
    PackageParser,
    PackageRecordError,
    PackageTrailingError,
    RulePackage,
    RulePackageError,
    load_package,
)


class RuleImportError(ValueError):
    """规则包无法整体接入接收管理器。"""

    category = 'rule-import'


class VariableMismatchError(RuleImportError):
    """包内变量集合与接收管理器不同。"""

    category = 'variable-mismatch'


class RebuildLimitError(RuleImportError, NodeLimit):
    """重建所需的内部节点超过接收管理器的剩余额度。"""

    category = 'node-limit'


# 常见拼写别名。
ImportError = RuleImportError
BudgetExceededError = RebuildLimitError
PackageBudgetError = RebuildLimitError
NodeBudgetError = RebuildLimitError


def import_package(manager, data):
    """接入完整或流式规则包，返回各名称在接收管理器中的根。

    ``data`` 可以是完整字节串、文件对象、字节块序列、一个个送来的字节，
    或者已经解析好的 :class:`~booleanloom.rule_package.RulePackage`。

    只有整包读完并校验通过、且所有节点都在额度内重建完成后，新的节点
    才对外可见；任何失败都会让接收管理器的查询结果与可用额度保持导入
    前的状态，随后仍可导入另一个合法包。
    """
    package = data if isinstance(data, RulePackage) else load_package(data)
    return import_validated(manager, package)


def import_validated(manager, package):
    """接入一个已通过格式校验的规则包。"""
    if not isinstance(package, RulePackage):
        raise TypeError('expected a parsed rule package')
    if set(package.order.names) != set(manager.order.names):
        raise VariableMismatchError('rule package variables differ from the receiving order')
    try:
        if package.order == manager.order:
            return _copy_same_order(manager, package)
        return _convert_order(manager, package)
    except RebuildLimitError:
        raise
    except NodeLimit as exc:
        raise RebuildLimitError('decision node budget exhausted') from exc


def import_stream(manager, chunks):
    """便捷入口：逐块送入一条不可重读的字节链路并交付。"""
    receiver = PackageReceiver(manager)
    for chunk in chunks:
        receiver.feed(chunk)
    return receiver.finish()


def _copy_same_order(manager, package):
    """变量顺序相同时按原编号直接重放，唯一表负责共享已有节点。"""
    reachable = _reachable(package)
    mapping = {0: 0, 1: 1}
    with manager.construction():
        for key in sorted(reachable):
            current = package.nodes[key - 2]
            mapping[key] = manager.make(current.level, mapping[current.low], mapping[current.high])
    return {name: mapping[key] for name, key in package.roots}


def _convert_order(manager, package):
    """把源顺序上的决策图重建为接收顺序上的约化决策图。"""
    source_names = package.order.names
    target_names = manager.order.names
    nodes = list(package.nodes)
    intern = {}
    support_memo = {}
    restrict_memo = {}
    build_memo = {}

    def source_node(key):
        return nodes[key - 2]

    def support(key):
        """源顺序图上该根实际依赖的源变量层集合（位掩码）。"""
        if key < 2:
            return 0
        cached = support_memo.get(key)
        if cached is not None:
            return cached
        current = source_node(key)
        mask = support(current.low) | support(current.high) | (1 << current.level)
        support_memo[key] = mask
        return mask

    def intern_source(level, low, high):
        """在源编号空间的末尾追加约化节点，供多次限制复用。"""
        if low == high:
            return low
        signature = (level, low, high)
        key = intern.get(signature)
        if key is None:
            key = len(nodes) + 2
            intern[signature] = key
            nodes.append(Node(level, low, high))
        return key

    def restrict(key, level, value):
        """把接收端第 ``level`` 个变量固定为 ``value``。"""
        if key < 2:
            return key
        variable = source_names.index(target_names[level])
        if not (support(key) >> variable) & 1:
            return key
        memo_key = (key, level, value)
        cached = restrict_memo.get(memo_key)
        if cached is not None:
            return cached
        current = source_node(key)
        if current.level == variable:
            result = current.high if value else current.low
        else:
            result = intern_source(current.level,
                                   restrict(current.low, level, value),
                                   restrict(current.high, level, value))
        restrict_memo[memo_key] = result
        return result

    def build(key, level):
        """按接收端层号自顶向下展开，交给管理器的唯一表做约简。"""
        if key < 2:
            return key
        if level >= len(target_names):
            current = source_node(key)
            if current.low != current.high:
                raise RuleImportError('rule package still depends on an unknown variable')
            return build(current.low, level)
        memo_key = (key, level)
        cached = build_memo.get(memo_key)
        if cached is not None:
            return cached
        low = build(restrict(key, level, False), level + 1)
        high = build(restrict(key, level, True), level + 1)
        result = manager.make(level, low, high)
        build_memo[memo_key] = result
        return result

    with manager.construction():
        roots = [(name, build(key, 0)) for name, key in package.roots]
    return dict(roots)


def _reachable(package):
    found = set()
    pending = [key for _, key in package.roots]
    while pending:
        key = pending.pop()
        if key < 2 or key in found:
            continue
        found.add(key)
        current = package.nodes[key - 2]
        pending.extend((current.low, current.high))
    return found


class PackageReceiver:
    """把一条不可重读的字节链路接入接收管理器。

    每次 ``feed`` / ``update`` 只解析已经完整的记录，不触碰管理器；
    ``finish`` 时才整包校验并原子重建。因此在看到结束记录并交付之前，
    新规则不可见，接收端的查询结果与额度也不变。
    """

    def __init__(self, manager):
        self._manager = manager
        self._parser = PackageParser()
        self._roots = None

    def feed(self, chunk):
        """送入下一段字节；切分可以落在多字节字符或转义序列中间。"""
        if self._roots is not None:
            raise RulePackageError('rule package already delivered')
        self._parser.feed(chunk)

    update = feed
    write = feed
    push = feed

    def finish(self):
        """结束输入，整包校验并原子接入；失败时接收端保持原样。"""
        if self._roots is None:
            self._roots = import_validated(self._manager, self._parser.finish())
        return self._roots

    close = finish
    commit = finish
    deliver = finish

    @property
    def roots(self):
        """已交付的名称到本地根映射；未成功交付前为 ``None``。"""
        return self._roots

    @property
    def names(self):
        """已经解析出的规则名称（交付前仅作观察）。"""
        return tuple(self._parser.roots)

    @property
    def buffered_bytes(self):
        """尚未成行的原始字节数；随最长记录而不是记录数增长。"""
        return self._parser.buffered_bytes


# 常见拼写别名。
RuleImporter = PackageReceiver
RuleReceiver = PackageReceiver
PackageImporter = PackageReceiver
StreamingPackageImporter = PackageReceiver

__all__ = [
    'import_package', 'import_validated', 'import_stream', 'PackageReceiver',
    'RuleImportError', 'VariableMismatchError', 'RebuildLimitError',
    'PackageEncodingError', 'PackageRecordError', 'PackageIncompleteError',
    'PackageTrailingError',
]
