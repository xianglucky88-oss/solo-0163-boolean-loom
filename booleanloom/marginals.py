"""计算约束和证据成立时每个变量为真的概率。"""

from .apply import apply
from .evidence import event
from .prior import prepare
from .weights import prepared_mass

def all_marginals(manager,root,probabilities,evidence):
    prior = prepare(manager.order,probabilities)
    with manager.construction():
        joint = apply(manager,'and',root,event(manager,evidence))
        normalizer = prepared_mass(manager,joint,prior)
        if not normalizer:
            return None
        return {name:prepared_mass(manager,apply(manager,'and',joint,manager.make(level,0,1)),prior) / normalizer
                for level,name in enumerate(manager.order.names)}
