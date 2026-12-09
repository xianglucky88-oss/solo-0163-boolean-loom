"""消去指定变量并保留所有可延伸的外部赋值。"""

from functools import cache
from .apply import apply

def exists(manager,root,names):
    levels = {manager.order.level(name) for name in names}

    @cache
    def fold(key):
        node = manager.node(key)
        if node is None:
            return key
        low,high = fold(node.low),fold(node.high)
        return apply(manager,'or',low,high) if node.level in levels else manager.make(node.level,low,high)

    with manager.construction():
        return fold(root)
