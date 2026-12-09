"""持有一个变量序对应的节点空间和构建事务。"""

from contextlib import contextmanager
from . import budget
from .order import Order
from .unique import intern

class Manager:
    def __init__(self, order, limit=10_000):
        if not isinstance(order,Order):
            raise ValueError('expected a variable order')
        budget.check(limit)
        self._order = order
        self._limit = limit
        self._nodes = [None,None]
        self._unique = {}

    @property
    def order(self):
        return self._order

    @property
    def allocated(self):
        return len(self._nodes) - 2

    def require(self, root):
        if type(root) is not int or not 0 <= root < len(self._nodes):
            raise ValueError('unknown decision root')

    def node(self, root):
        self.require(root)
        return self._nodes[root]

    def level(self, root):
        node = self.node(root)
        return len(self.order.names) if node is None else node.level

    def make(self, level, low, high):
        if type(level) is not int or not 0 <= level < min(self.level(low),self.level(high)):
            raise ValueError('decision branches violate variable order')
        return intern(self._nodes,self._unique,self._limit,level,low,high)

    @contextmanager
    def construction(self):
        checkpoint = len(self._nodes)
        try:
            yield
        except BaseException:
            for node in self._nodes[checkpoint:]:
                del self._unique[node]
            del self._nodes[checkpoint:]
            raise
