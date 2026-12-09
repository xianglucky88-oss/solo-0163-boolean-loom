"""精确表示每个变量的独立 Bernoulli 先验。"""

from fractions import Fraction
import re

def prepare(order, probabilities):
    if set(probabilities) != set(order.names):
        raise ValueError('prior must cover the variable order')
    values = []
    for name in order.names:
        value = probabilities[name]
        if type(value) not in (Fraction,int,str) or (isinstance(value,str) and (len(value) > 128 or re.fullmatch(r"[0-9]+(?:/[0-9]+|\.[0-9]+)?",value) is None)):
            raise ValueError('probabilities must be exact rationals')
        try:
            probability = Fraction(value)
        except (ValueError,ZeroDivisionError) as exc:
            raise ValueError(f'invalid prior at {name}') from exc
        if not 0 <= probability <= 1 or probability.denominator.bit_length() > 256:
            raise ValueError('probability outside range or rational budget')
        values.append(probability)
    return tuple(values)
