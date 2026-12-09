"""在证据事件下计算条件质量并区分零分母。"""

from dataclasses import dataclass
from fractions import Fraction
from .apply import apply
from .evidence import event
from .prior import prepare
from .weights import prepared_mass

@dataclass(frozen=True)
class Conditional:
    joint: Fraction
    evidence: Fraction

    @property
    def value(self):
        return self.joint / self.evidence if self.evidence else None

def condition(manager,root,probabilities,evidence):
    prior = prepare(manager.order,probabilities)
    with manager.construction():
        facts = event(manager,evidence)
        joint = apply(manager,'and',root,facts)
        return Conditional(prepared_mass(manager,joint,prior),prepared_mass(manager,facts,prior))
