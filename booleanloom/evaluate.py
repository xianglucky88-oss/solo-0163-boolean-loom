"""求某份完整赋值在决策根上的布尔结果。"""

from .assignment import ordered

def accepts(manager,root,assignment):
    manager.require(root)
    bits = ordered(manager.order,assignment)
    while root >= 2:
        node = manager.node(root)
        root = node.high if bits[node.level] else node.low
    return bool(root)
