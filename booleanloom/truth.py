"""计算二元布尔算子的终端真值。"""

from operator import and_, or_, xor

OPERATORS = {'and':and_,'or':or_,'xor':xor}

def operation(name):
    if name not in OPERATORS:
        raise ValueError('unknown Boolean operation')
    return OPERATORS[name]
