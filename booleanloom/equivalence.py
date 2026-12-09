"""比较两个决策根并从对称差集输出反例。"""

from .apply import apply
from .witness import find

def compare(manager,left,right):
    return find(manager, apply(manager,'xor',left,right))
