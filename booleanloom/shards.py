"""按工况与证据版分批补充的不可变观测分片。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Shard:
    condition: str
    evidence_version: str
    revision: int
    fields: tuple

    def __post_init__(self):
        if not isinstance(self.condition,str) or not self.condition:
            raise ValueError('condition must be a non-empty string')
        if not isinstance(self.evidence_version,str) or not self.evidence_version:
            raise ValueError('evidence version must be a non-empty string')
        if type(self.revision) is not int or self.revision < 1:
            raise ValueError('revision must be a positive integer')
        if not hasattr(self.fields,'items'):
            raise ValueError('shard fields must map names to bools')
        pairs = []
        for name,value in self.fields.items():
            if not isinstance(name,str) or not name:
                raise ValueError('field names must be non-empty strings')
            if type(value) is not bool:
                raise ValueError('shard values must be bool')
            pairs.append((name,value))
        object.__setattr__(self,'fields',tuple(sorted(pairs)))
