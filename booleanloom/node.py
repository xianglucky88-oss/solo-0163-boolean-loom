"""表示非终端决策节点及两条有序分支。"""

from dataclasses import dataclass

@dataclass(frozen=True)
class Node:
    level: int
    low: int
    high: int
