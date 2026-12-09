"""在当前变量处分解一个根的两个余因子。"""

def split(manager, root, level):
    if manager.level(root) != level:
        return root, root
    node = manager.node(root)
    return node.low, node.high
