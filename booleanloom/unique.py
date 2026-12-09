"""合并相同签名并跳过两个分支相同的变量。"""

from .budget import NodeLimit
from .node import Node

def intern(nodes, table, limit, level, low, high):
    if low == high:
        return low
    node = Node(level,low,high)
    if node in table:
        return table[node]
    if len(nodes) - 2 >= limit:
        raise NodeLimit('decision node budget exhausted')
    key = len(nodes)
    table[node] = key
    nodes.append(node)
    return key
