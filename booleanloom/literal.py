"""验证并绑定具有正负方向的具名文字。"""

from dataclasses import dataclass

@dataclass(frozen=True)
class Literal:
    name: str
    positive: bool = True

    def __post_init__(self):
        if not isinstance(self.name,str) or not self.name or type(self.positive) is not bool:
            raise ValueError('invalid literal')
