"""汇总一个根在独立先验下的精确质量。"""

from fractions import Fraction
from .prior import prepare
from .walk import postorder

def prepared_mass(manager,root,prior):
    values = {0:Fraction(0),1:Fraction(1)}
    for key in postorder(manager,root):
        node = manager.node(key)
        rate = prior[node.level]
        values[key] = (1-rate)*values[node.low] + rate*values[node.high]
    return values[root]

def mass(manager,root,probabilities):
    return prepared_mass(manager,root,prepare(manager.order,probabilities))
