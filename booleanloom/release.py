"""发布并留存不可变的规则版本、先验版本与证据版本快照。"""

from dataclasses import dataclass
import hashlib

from .budget import check
from .compiler import compile_cnf
from .literal import Literal
from .manager import Manager
from .normalize import normalize_cnf
from .order import Order
from .prior import prepare
from .shards import Shard


def _fingerprint(*parts):
    digest = hashlib.sha256()
    for part in parts:
        digest.update(repr(part).encode('utf-8'))
        digest.update(b'\x1f')
    return digest.hexdigest()


@dataclass(frozen=True)
class RuleVersion:
    service: str
    version: str
    order: tuple
    clauses: tuple
    limit: int
    fingerprint: str

    @property
    def variables(self):
        return frozenset(self.order)


@dataclass(frozen=True)
class PriorVersion:
    version: str
    probabilities: tuple
    fingerprint: str

    @property
    def mapping(self):
        return dict(self.probabilities)

    def covers(self, names):
        return set(names) <= {name for name,_ in self.probabilities}


@dataclass(frozen=True)
class EvidenceVersion:
    version: str
    observed_fields: tuple
    fingerprint: str


class RuleArchive:
    """查询方可长期留存的发布快照，不依赖任何在线规则服务。"""

    def __init__(self):
        self._rules = {}
        self._priors = {}
        self._evidence = {}
        self._shards = {}

    def publish_rule(self, service, version, order, clauses, limit=10_000):
        if not isinstance(service,str) or not service or not isinstance(version,str) or not version:
            raise ValueError('service and version must be non-empty strings')
        ordered = Order(tuple(order))
        check(limit)
        normalized = normalize_cnf(ordered,clauses)
        canonical = tuple(tuple(Literal(ordered.names[level],positive) for level,positive in row)
                          for row in normalized)
        # 按该服务自己的变量顺序与节点额度验证发布资料可用。
        compile_cnf(Manager(ordered,limit=limit),canonical)
        fingerprint = _fingerprint('rule',service,version,ordered.names,canonical,limit)
        snapshot = RuleVersion(service,version,ordered.names,canonical,limit,fingerprint)
        key = (service,version)
        existing = self._rules.get(key)
        if existing is not None:
            if existing.fingerprint != fingerprint:
                raise ValueError(f'rule version {key!r} already published with different material')
            return existing
        self._rules[key] = snapshot
        return snapshot

    def publish_prior(self, version, probabilities):
        if not isinstance(version,str) or not version:
            raise ValueError('prior version must be a non-empty string')
        if not hasattr(probabilities,'keys'):
            raise ValueError('prior must map variable names to probabilities')
        names = tuple(sorted(probabilities))
        values = prepare(Order(names),probabilities)
        pairs = tuple((name,value) for name,value in zip(names,values))
        fingerprint = _fingerprint('prior',version,pairs)
        snapshot = PriorVersion(version,pairs,fingerprint)
        existing = self._priors.get(version)
        if existing is not None:
            if existing.fingerprint != fingerprint:
                raise ValueError(f'prior version {version!r} already published with different material')
            return existing
        self._priors[version] = snapshot
        return snapshot

    def publish_evidence_version(self, version, observed_fields):
        if not isinstance(version,str) or not version:
            raise ValueError('evidence version must be a non-empty string')
        fields = tuple(sorted(set(observed_fields)))
        if any(not isinstance(name,str) or not name for name in fields):
            raise ValueError('observed fields must be non-empty strings')
        fingerprint = _fingerprint('evidence',version,fields)
        snapshot = EvidenceVersion(version,fields,fingerprint)
        existing = self._evidence.get(version)
        if existing is not None:
            if existing.fingerprint != fingerprint:
                raise ValueError(f'evidence version {version!r} already published with different material')
            return existing
        self._evidence[version] = snapshot
        return snapshot

    def add_shard(self, shard):
        if not isinstance(shard,Shard):
            raise ValueError('expected a Shard')
        self._shards[(shard.condition,shard.evidence_version,shard.revision,shard.fields)] = shard

    def add_shards(self, shards):
        for shard in shards:
            self.add_shard(shard)

    def rule(self, service, version):
        return self._rules.get((service,version))

    def prior(self, version):
        return self._priors.get(version)

    def evidence_version(self, version):
        return self._evidence.get(version)

    def shards_for(self, condition, evidence_version):
        rows = [shard for (name,version,revision,fields),shard in self._shards.items()
                if name == condition and version == evidence_version]
        return tuple(sorted(rows,key=lambda shard:(shard.revision,shard.fields)))

    def shard(self, condition, evidence_version, revision, fields):
        return self.add_shard(Shard(condition,evidence_version,revision,fields))

    def replica(self):
        """构造共享同样不可变快照与分片的另一复算端。"""
        other = RuleArchive()
        other._rules = dict(self._rules)
        other._priors = dict(self._priors)
        other._evidence = dict(self._evidence)
        other._shards = dict(self._shards)
        return other
