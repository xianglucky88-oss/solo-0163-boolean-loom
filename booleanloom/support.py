"""返回真正参与一个布尔函数判定的变量集。"""

from .walk import postorder

def variables(manager,root):
    levels = {manager.node(key).level for key in postorder(manager,root)}
    return tuple(name for i,name in enumerate(manager.order.names) if i in levels)
