"""将局部证据编码成事件或代入函数。"""

from functools import cache

def bind(order, evidence):
    if any(type(value) is not bool for value in evidence.values()):
        raise ValueError('evidence values must be bool')
    return {order.level(name):value for name,value in evidence.items()}

def event(manager,evidence):
    root = 1
    with manager.construction():
        for level,value in sorted(bind(manager.order,evidence).items(),reverse=True):
            root = manager.make(level,0,root) if value else manager.make(level,root,0)
    return root

def restrict(manager,root,evidence):
    fixed = bind(manager.order,evidence)

    @cache
    def fold(key):
        node = manager.node(key)
        if node is None:
            return key
        if node.level in fixed:
            return fold(node.high if fixed[node.level] else node.low)
        return manager.make(node.level,fold(node.low),fold(node.high))

    with manager.construction():
        return fold(root)
