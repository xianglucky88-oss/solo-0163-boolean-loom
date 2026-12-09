"""由规范文字序构造一条析取子句。"""

def disjunction(manager, literals):
    root = 0
    for level,positive in reversed(literals):
        root = manager.make(level,root,1) if positive else manager.make(level,1,root)
    return root
