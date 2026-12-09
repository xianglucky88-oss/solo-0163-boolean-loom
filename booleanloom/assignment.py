"""将完整赋值校验并按变量顺序绑定。"""

def ordered(order, value):
    if set(value) != set(order.names) or any(type(value[key]) is not bool for key in order.names):
        raise ValueError('assignment must bind each variable to a bool')
    return tuple(value[key] for key in order.names)

def satisfies(clause, assignment):
    return any(assignment[lit.name] == lit.positive for lit in clause)
