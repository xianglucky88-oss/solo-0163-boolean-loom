"""按变量顺序构造确定性的最小满足赋值。"""

def find(manager,root):
    manager.require(root)
    if root == 0:
        return None
    result = dict.fromkeys(manager.order.names,False)
    while root >= 2:
        node = manager.node(root)
        if node.low:
            root = node.low
        else:
            result[manager.order.names[node.level]] = True
            root = node.high
    return result
