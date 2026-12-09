"""为小公式提供有界真值表参照。"""

from itertools import product
from .assignment import satisfies

def outcomes(order,clauses):
    if len(order.names) > 12:
        raise ValueError('truth table limit is 12 variables')
    clauses = tuple(tuple(row) for row in clauses)
    for bits in product((False,True), repeat=len(order.names)):
        record = dict(zip(order.names,bits))
        yield record, all(satisfies(clause,record) for clause in clauses)
