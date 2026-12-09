"""从输入 CNF 构造不可变的规范决策根。"""

from .apply import apply
from .clause import disjunction
from .normalize import normalize_cnf

def compile_cnf(manager, clauses):
    normalized = normalize_cnf(manager.order,clauses)
    with manager.construction():
        root = 1
        for literals in normalized:
            root = apply(manager,'and',root,disjunction(manager,literals))
            if root == 0:
                break
        return root
