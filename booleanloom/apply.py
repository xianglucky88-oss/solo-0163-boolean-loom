"""用缓存化有序 Apply 构造可共享的二元组合。"""

from functools import cache
from .budget import NodeLimit
from .cofactor import split
from .truth import operation

def apply(manager, operator, left, right):
    fn = operation(operator)
    manager.require(left)
    manager.require(right)

    visits = 0

    @cache
    def combine(a,b):
        nonlocal visits
        visits += 1
        if visits > 250_000:
            raise NodeLimit('decision pair budget exhausted')
        if a < 2 and b < 2:
            return fn(a,b)
        if a == b:
            return 0 if operator == 'xor' else a
        if operator == 'and' and (a == 0 or b == 0):
            return 0
        if operator == 'or' and (a == 1 or b == 1):
            return 1
        level = min(manager.level(a),manager.level(b))
        a0,a1 = split(manager,a,level)
        b0,b1 = split(manager,b,level)
        return manager.make(level,combine(*sorted((a0,b0))),combine(*sorted((a1,b1))))

    with manager.construction():
        return combine(*sorted((left,right)))
