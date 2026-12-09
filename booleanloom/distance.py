"""计算两个约束判定不一致的先验质量。"""

from .apply import apply
from .weights import mass

def disagreement(manager,left,right,probabilities):
    with manager.construction():
        return mass(manager,apply(manager,'xor',left,right),probabilities)
