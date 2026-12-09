"""沿原有变量顺序翻转终端结果。"""

from .apply import apply

def complement(manager, root):
    return apply(manager,'xor',root,1)
