"""以子节点先行顺序枚举可达的非终端节点。"""

def postorder(manager,root):
    manager.require(root)
    seen = {0,1}
    pending = [(root,False)]
    while pending:
        key, ready = pending.pop()
        if ready:
            yield key
        elif key not in seen:
            seen.add(key)
            node = manager.node(key)
            pending.extend(((key,True),(node.high,False),(node.low,False)))
