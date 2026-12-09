"""报告根集合各自及合并后可达决策节点数。"""

from .walk import postorder

def statistics(manager,roots):
    subgraphs = [set(postorder(manager,root)) for root in roots]
    return {'per_root':tuple(map(len,subgraphs)), 'union':len(set().union(*subgraphs)), 'allocated':manager.allocated}
