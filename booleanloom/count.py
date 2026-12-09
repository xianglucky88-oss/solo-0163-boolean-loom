"""计数完整域上的满足赋值并处理跳过的变量。"""

from .walk import postorder

def cardinality(manager,root):
    totals = {0:0,1:1}
    for key in postorder(manager,root):
        node = manager.node(key)
        totals[key] = sum(totals[child] << (manager.level(child) - node.level - 1)
                          for child in (node.low,node.high))
    return totals[root] << manager.level(root)
