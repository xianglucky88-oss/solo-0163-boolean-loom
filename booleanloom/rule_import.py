"""把同变量顺序的已编译规则接入现有节点空间。"""

from .rule_package import load_package


def import_package(manager, data):
    """接入完整发布包，返回各名称在接收管理器中的根。"""
    package = load_package(data)
    if package.order != manager.order:
        raise ValueError('rule package variable order differs from the receiving order')

    reachable = _reachable_nodes(package)
    with manager.construction():
        local = {0: 0, 1: 1}
        for key in sorted(reachable):
            node = package.nodes[key - 2]
            local[key] = manager.make(node.level, local[node.low], local[node.high])
        return {name: local[key] for name, key in package.roots}


def _reachable_nodes(package):
    reachable = set()
    pending = [key for _, key in package.roots]
    while pending:
        key = pending.pop()
        if key < 2 or key in reachable:
            continue
        reachable.add(key)
        node = package.nodes[key - 2]
        pending.extend((node.low, node.high))
    return reachable
