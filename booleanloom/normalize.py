"""去掉重复文字、永真子句与重复子句。"""

from .literal import Literal

def normalize_cnf(order, clauses):
    clean = set()
    for index, clause in enumerate(clauses):
        if index >= 1024:
            raise ValueError('formula exceeds 1024 clauses')
        literals = set()
        for count, item in enumerate(clause):
            if count >= 256 or not isinstance(item,Literal):
                raise ValueError('invalid literal or clause width')
            literals.add((order.level(item.name), item.positive))
        if not any((i,not sign) in literals for i,sign in literals):
            clean.add(tuple(sorted(literals)))
    return tuple(sorted(clean, key=lambda row: (len(row),row)))
