"""约束单个决策管理器的非终端节点上限。"""

class NodeLimit(ValueError):
    pass

def check(limit):
    if type(limit) is not int or not 0 <= limit <= 100_000:
        raise ValueError('node limit must be in [0, 100000]')
