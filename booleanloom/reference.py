"""用集中枚举真值表复算联合查询的精确参考。

参考实现不依赖决策图，直接在 ``left`` 与 ``right`` 涉及的变量并集上枚举
全部赋值，按同一份有理先验累加质量。证据字段也按发布规则独立归并，用于
核对逐样本的四项概率、证据质量与观测字段。
"""

from fractions import Fraction
from itertools import product

from .assignment import satisfies
from .query import (EVIDENCE_CONFLICT, EVIDENCE_INCOMPLETE, Failure, evaluate_sample, failed)


def _truth(snapshot, record):
    return all(satisfies(clause,record) for clause in snapshot.clauses)


def _observed(archive, condition, published):
    """独立归并：每个字段取最高修订，同修订取值不一致即冲突。"""
    domain = set(published.observed_fields)
    best = {}
    for shard in archive.shards_for(condition,published.version):
        for name,value in shard.fields:
            if name not in domain:
                continue
            revision, previous = best.get(name,(-1,None))
            if shard.revision > revision:
                best[name] = (shard.revision,value)
            elif shard.revision == revision and value != previous:
                return None, failed(EVIDENCE_CONFLICT,f'same revision disagrees on {name}')
    missing = sorted(domain - set(best))
    if missing:
        return None, failed(EVIDENCE_INCOMPLETE,'missing observed fields: '+', '.join(missing))
    return {name:best[name][1] for name in domain}, None


def reference_sample(archive, condition, evidence_version, left, right, prior_version, limit=20):
    """返回 (四项条件概率, 证据质量)；样本失败时返回同一 :class:`Failure`。"""
    checked = evaluate_sample(archive,condition,evidence_version,left,right,prior_version)
    if isinstance(checked,Failure):
        return checked
    published = archive.evidence_version(evidence_version)
    observed, failure = _observed(archive,condition,published)
    if failure is not None:
        raise AssertionError(f'reference evidence assembly failed: {failure.detail}')
    if dict(checked.observed) != observed:
        raise AssertionError('decision-diagram evidence differs from direct shard assembly')
    snapshots = [archive.rule(*pair) for pair in (left,right)]
    prior = archive.prior(prior_version).mapping
    names = tuple(sorted(set(observed).union(*(snapshot.variables for snapshot in snapshots))))
    if len(names) > limit:
        raise ValueError('reference enumeration limit exceeded')
    rates = [prior[name] for name in names]
    totals = {'both':Fraction(0),'new_only':Fraction(0),'old_only':Fraction(0),'neither':Fraction(0)}
    quality = Fraction(0)
    for bits in product((False,True),repeat=len(names)):
        record = dict(zip(names,bits))
        if any(record[name] != value for name,value in observed.items()):
            continue
        weight = Fraction(1)
        for rate,bit in zip(rates,bits):
            weight *= rate if bit else 1 - rate
        if weight == 0:
            continue
        quality += weight
        old = _truth(snapshots[0],record)
        new = _truth(snapshots[1],record)
        key = 'both' if old and new else 'new_only' if new else 'old_only' if old else 'neither'
        totals[key] += weight
    if quality == 0:
        return checked
    return ({key:value / quality for key,value in totals.items()},quality)


def reference_batch(archive, conditions, left, right, prior_version, limit=20):
    """逐样本返回参考值，与联合查询样本一一对应。"""
    return [reference_sample(archive,condition,evidence_version,left,right,prior_version,limit)
            for condition,evidence_version in conditions]


def check_batch(query, archive, conditions, left, right, prior_version, limit=20):
    """逐样本核对联合查询与集中精确参考，失败即抛出 ``AssertionError``。"""
    if query.left != left or query.right != right or query.prior_version != prior_version:
        raise AssertionError('query does not carry the pinned pair of rule versions and prior')
    for sample, expected in zip(query.samples,reference_batch(archive,conditions,left,right,prior_version,limit)):
        if isinstance(sample,Failure) or isinstance(expected,Failure):
            if not isinstance(sample,Failure) or not isinstance(expected,Failure):
                raise AssertionError('failure classification differs from reference')
            if sample.reason != expected.reason:
                raise AssertionError(f'{sample.reason} != {expected.reason}')
            continue
        if sample.probabilities != expected[0] or sample.quality != expected[1]:
            raise AssertionError('joint probabilities or evidence quality differ from reference')
        rates = (expected[0]['both'] + expected[0]['old_only'],
                 expected[0]['both'] + expected[0]['new_only'])
        if sample.rates != rates:
            raise AssertionError('per-version pass rates differ from reference marginals')
        if (sample.left,sample.right,sample.prior_version) != (left,right,prior_version):
            raise AssertionError('sample version binding differs from query')
    return True
