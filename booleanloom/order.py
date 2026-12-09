"""绑定布尔变量名称与固定决策顺序。"""

from dataclasses import dataclass

@dataclass(frozen=True)
class Order:
    names: tuple[str,...]

    def __post_init__(self):
        if (type(self.names) is not tuple or len(self.names) > 64
                or any(not isinstance(n,str) or not n for n in self.names) or len(set(self.names)) != len(self.names)):
            raise ValueError('invalid variable order')

    def level(self, name):
        try:
            return self.names.index(name)
        except ValueError as exc:
            raise ValueError(f'unknown variable {name!r}') from exc
