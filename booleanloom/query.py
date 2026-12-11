"""把冻结的发布资料与分批证据合成可离线复算的联合查询。

一次联合查询绑定一对已发布的规则版本 ``left``（旧版）与 ``right``（新版）
以及一份先验版本。查询只读取 :class:`~booleanloom.release.RuleArchive` 中
发布时留存下来的快照和指定工况的证据分片，因此两个规则服务各自换版或离线
都不影响已有查询。每个工况独立成败，坏样本不会牵连同批其他样本。

两种版本各自的变量顺序与节点额度互不干扰：留存资料先在各自的管理器上按
原顺序与原额度验算，再在联合变量序上统一计量。两版共享同一份独立有理先验，
未观测字段按先验边际参与计算。
"""

from dataclasses import dataclass
from fractions import Fraction

from .apply import apply
from .compiler import compile_cnf
from .evidence import event
from .manager import Manager
from .order import Order
from .prior import prepare
from .release import RuleArchive
from .weights import prepared_mass

EVIDENCE_INCOMPLETE = 'evidence_incomplete'
EVIDENCE_CONFLICT = 'evidence_conflict'
RULE_MATERIAL_INCOMPATIBLE = 'rule_material_incompatible'
EVIDENCE_QUALITY_ZERO = 'evidence_quality_zero'

PROBABILITY_KEYS = ('both','new_only','old_only','neither')


@dataclass(frozen=True)
class Failure:
    reason: str
    detail: str

    @property
    def status(self):
        return self.reason

    def as_dict(self):
        return {'status':self.reason,'detail':self.detail}


@dataclass(frozen=True)
class SampleResult:
    condition: str
    evidence_version: str
    left: tuple
    right: tuple
    prior_version: str
    probabilities: dict
    rates: tuple
    quality: Fraction
    observed: tuple
    hidden: tuple

    @property
    def status(self):
        return 'ok'

    def as_dict(self):
        return {'status':'ok',
                'condition':self.condition,
                'evidence_version':self.evidence_version,
                'left':list(self.left),
                'right':list(self.right),
                'prior_version':self.prior_version,
                'probabilities':{key:str(self.probabilities[key]) for key in PROBABILITY_KEYS},
                'rates':[str(rate) for rate in self.rates],
                'evidence_quality':str(self.quality),
                'observed':dict(self.observed),
                'hidden':list(self.hidden)}


@dataclass(frozen=True)
class JointQuery:
    left: tuple
    right: tuple
    prior_version: str
    samples: tuple

    def as_dict(self):
        return {'left':list(self.left),
                'right':list(self.right),
                'prior_version':self.prior_version,
                'samples':[sample.as_dict() for sample in self.samples]}


def failed(reason, detail):
    return Failure(reason,detail)


@dataclass(frozen=True)
class _Prepared:
    snapshots: tuple
    order: Order
    prior: tuple
    observed: dict


def _resolve(archive, left, right, prior_version):
    snapshots = []
    for pair in (left,right):
        if not isinstance(pair,tuple) or len(pair) != 2:
            raise ValueError('a rule version must be a (service, version) pair')
        snapshot = archive.rule(*pair)
        if snapshot is None:
            return None, failed(RULE_MATERIAL_INCOMPATIBLE,
                                f'rule {pair[0]!r} version {pair[1]!r} is not archived')
        snapshots.append(snapshot)
    if prior_version is None or archive.prior(prior_version) is None:
        return None, failed(RULE_MATERIAL_INCOMPATIBLE,
                            f'prior version {prior_version!r} is not archived')
    return tuple(snapshots), None


def _collect(archive, condition, published):
    """按字段取最高修订；仅采纳本证据版声明的字段。"""
    domain = tuple(sorted(published.observed_fields))
    if not domain:
        return {}, None
    active = {}
    for shard in archive.shards_for(condition,published.version):
        for name,value in shard.fields:
            if name not in domain:
                # 属于其他证据版的字段不参与本次联合查询。
                continue
            seen = active.get(name)
            if seen is None or shard.revision > seen[0]:
                active[name] = (shard.revision,value,{value})
            elif shard.revision == seen[0]:
                seen[2].add(value)
    conflicts = sorted(name for name,(_,_,values) in active.items() if len(values) > 1)
    if conflicts:
        return None, failed(EVIDENCE_CONFLICT,'same revision disagrees on '+', '.join(conflicts))
    missing = [name for name in domain if name not in active]
    if missing:
        return None, failed(EVIDENCE_INCOMPLETE,'missing observed fields: '+', '.join(missing))
    return {name:active[name][1] for name in domain}, None


def _compile(snapshot):
    """在保留的变量顺序与节点额度上验算一次留存资料。"""
    manager = Manager(Order(snapshot.order),limit=snapshot.limit)
    return manager, compile_cnf(manager,snapshot.clauses)


def _prepare(archive, condition, evidence_version, left, right, prior_version):
    snapshots, failure = _resolve(archive,left,right,prior_version)
    if failure is not None:
        return None, failure
    published = archive.evidence_version(evidence_version)
    if published is None:
        return None, failed(EVIDENCE_INCOMPLETE,
                            f'evidence version {evidence_version!r} was never published')
    observed, failure = _collect(archive,condition,published)
    if failure is not None:
        return None, failure

    prior = archive.prior(prior_version)
    mapping = prior.mapping
    variables = set(observed)
    for snapshot in snapshots:
        variables |= snapshot.variables
    if not variables <= set(mapping):
        return None, failed(RULE_MATERIAL_INCOMPATIBLE,
                            f'prior version {prior_version!r} does not cover every variable')
    order = Order(tuple(sorted(variables)))
    try:
        exact = prepare(order,{name:mapping[name] for name in order.names})
    except ValueError as exc:
        return None, failed(RULE_MATERIAL_INCOMPATIBLE,str(exc))
    try:
        # 原服务的变量顺序与节点额度必须仍然成立，各自独立验算，互不降级。
        for snapshot in snapshots:
            _compile(snapshot)
    except ValueError as exc:
        return None, failed(RULE_MATERIAL_INCOMPATIBLE,str(exc))
    return _Prepared(snapshots,order,exact,observed), None


def _evaluated(prepared):
    """返回 (四格条件概率, 两版独立通过率, 证据质量)。

    四项概率都以证据事件为条件；未观测字段按同一份独立先验边际求和。
    """
    shared = Manager(prepared.order,limit=100_000)
    try:
        roots = tuple(compile_cnf(shared,snapshot.clauses) for snapshot in prepared.snapshots)
        old, new = roots
        with shared.construction():
            facts = event(shared,prepared.observed)
            quality = prepared_mass(shared,facts,prepared.prior)
            if quality == 0:
                return None, None, None
            old_true = apply(shared,'and',old,facts)
            new_true = apply(shared,'and',new,facts)
            old_false = apply(shared,'and',apply(shared,'xor',old,1),facts)
            new_false = apply(shared,'and',apply(shared,'xor',new,1),facts)
            cells = {
                'both':prepared_mass(shared,apply(shared,'and',old_true,new_true),prepared.prior),
                'new_only':prepared_mass(shared,apply(shared,'and',old_false,new_true),prepared.prior),
                'old_only':prepared_mass(shared,apply(shared,'and',old_true,new_false),prepared.prior),
                'neither':prepared_mass(shared,apply(shared,'and',old_false,new_false),prepared.prior),
            }
            rates = (prepared_mass(shared,old_true,prepared.prior) / quality,
                     prepared_mass(shared,new_true,prepared.prior) / quality)
    except ValueError as exc:
        return None, None, exc
    return ({key:value / quality for key,value in cells.items()},rates,quality)


def evaluate_sample(archive, condition, evidence_version, left, right, prior_version):
    """复算一个工况；任何失败只返回该工况自己的 :class:`Failure`。"""
    if not isinstance(archive,RuleArchive):
        raise ValueError('expected a RuleArchive')
    if not isinstance(condition,str) or not condition:
        raise ValueError('condition must be a non-empty string')
    if not isinstance(evidence_version,str) or not evidence_version:
        raise ValueError('evidence version must be a non-empty string')
    if not isinstance(left,tuple) or not isinstance(right,tuple) or left == right:
        raise ValueError('joint query needs a pair of distinct rule versions')

    prepared, failure = _prepare(archive,condition,evidence_version,left,right,prior_version)
    if failure is not None:
        return failure
    probabilities, rates, quality = _evaluated(prepared)
    if isinstance(quality,ValueError):
        return failed(RULE_MATERIAL_INCOMPATIBLE,str(quality))
    if probabilities is None:
        return failed(EVIDENCE_QUALITY_ZERO,'evidence has zero mass under the bound prior')
    hidden = tuple(name for name in prepared.order.names if name not in prepared.observed)
    return SampleResult(condition,evidence_version,left,right,prior_version,probabilities,rates,quality,
                        tuple(sorted(prepared.observed.items())),hidden)


def version_rates(archive, condition, evidence_version, left, right, prior_version):
    """同一工况下两版各自的独立通过率，用于区分联合结果与边际通过率。"""
    if not isinstance(archive,RuleArchive):
        raise ValueError('expected a RuleArchive')
    prepared, failure = _prepare(archive,condition,evidence_version,left,right,prior_version)
    if failure is not None:
        return failure
    probabilities, rates, quality = _evaluated(prepared)
    if isinstance(quality,ValueError):
        return failed(RULE_MATERIAL_INCOMPATIBLE,str(quality))
    if probabilities is None:
        return failed(EVIDENCE_QUALITY_ZERO,'evidence has zero mass under the bound prior')
    return rates


def joint_query(archive, conditions, left, right, prior_version):
    """对一批 ``(工况, 证据版)`` 逐样本复算，返回冻结版本与逐样本结果。

    分片可以任意顺序重送；同一工况只采纳各字段已发布的最高修订，因此已被
    更正替代的旧片不会改变结果，其余工况的失败也不会影响本工况。
    """
    if not isinstance(archive,RuleArchive):
        raise ValueError('expected a RuleArchive')
    if not isinstance(left,tuple) or not isinstance(right,tuple) or left == right:
        raise ValueError('joint query needs a pair of distinct rule versions')
    results = []
    for item in conditions:
        if isinstance(item,str):
            raise ValueError('conditions must be (condition, evidence_version) pairs')
        condition, evidence_version = item
        results.append(evaluate_sample(archive,condition,evidence_version,left,right,prior_version))
    return JointQuery(left,right,prior_version,tuple(results))


replay = joint_query
