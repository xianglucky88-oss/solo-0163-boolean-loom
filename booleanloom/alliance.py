"""可手算的联合查询示例：两版边际通过率相同但联合结果不同。"""

from fractions import Fraction

from .literal import Literal as L
from .query import evaluate_sample, joint_query
from .reference import reference_sample
from .release import RuleArchive

PRIOR = {'a':'1/2','b':'1/3','c':'1/4','d':'0'}

# 旧版要求 (a or b) and (not a or c)；新版要求 (a or b) and (b or c)。
OLD = ((L('a'),L('b')),(L('a',False),L('c')))
NEW = ((L('a'),L('b')),(L('b',False),L('c')))


def archive():
    """发布两版规则、一份先验与两个证据版，并补充分片。"""
    store = RuleArchive()
    store.publish_rule('station','2024.1',('a','b','c'),OLD)
    store.publish_rule('model','2025.3',('c','a','b'),NEW)
    store.publish_prior('p-2024',PRIOR)
    store.publish_evidence_version('ev-a',('a','b'))
    store.publish_evidence_version('ev-b',('b','c'))
    store.publish_evidence_version('ev-zero',('d',))
    # 同一工况分批补充：同一字段由更高修订覆盖。
    store.shard('case-1','ev-a',1,{'a':True})
    store.shard('case-1','ev-a',2,{'b':True})
    # 另一工况只补了证据版要求的字段之一，保持未齐。
    store.shard('case-2','ev-a',1,{'a':True})
    # 工况带其他证据版的字段，不参与 ev-a 的联合查询。
    store.shard('case-3','ev-a',1,{'a':True,'b':False,'c':True})
    # 同修订号但取值冲突。
    store.shard('case-4','ev-a',1,{'a':True,'b':True})
    store.shard('case-4','ev-a',1,{'a':False})
    # 已齐但证据质量为零：先验把 d 压到 0，而本证据版要求观测 d。
    store.shard('case-5','ev-zero',1,{'d':True})
    return store


def joint_case():
    store = archive()
    left, right = ('station','2024.1'), ('model','2025.3')
    held = store.replica()
    batch = joint_query(held,[('case-1','ev-a'),('case-2','ev-a'),('case-3','ev-a'),
                              ('case-4','ev-a'),('case-5','ev-zero')],left,right,'p-2024')
    first = batch.samples[0]
    assert first.probabilities == {'both':Fraction(1,4),'new_only':Fraction(0),
                                   'old_only':Fraction(0),'neither':Fraction(3,4)}
    assert first.rates == (Fraction(1,4),Fraction(1,4))
    assert batch.samples[2].probabilities != first.probabilities
    assert first.quality == Fraction(1,6) and first.observed == (('a',True),('b',True))
    assert batch.samples[1].reason == 'evidence_incomplete'
    assert batch.samples[2].status == 'ok'
    assert batch.samples[3].reason == 'evidence_conflict'
    assert batch.samples[4].reason == 'evidence_quality_zero'
    return {'probabilities':{k:str(v) for k,v in first.probabilities.items()},
            'rates':[str(rate) for rate in first.rates],
            'evidence_quality':str(first.quality),
            'failures':[getattr(sample,'reason','ok') for sample in batch.samples[1:]]}


def topology_case():
    """两版边际通过率相同，但联合四格并不平凡。"""
    store = RuleArchive()
    store.publish_rule('station','2024.1',('a','b'),((L('a'),L('b')),))
    store.publish_rule('model','2025.3',('b','a'),((L('a',False),L('b')),))
    store.publish_prior('p-1',{'a':'1/2','b':'1/2'})
    store.publish_evidence_version('ev-a',())
    store.shard('all','ev-a',1,{})
    left, right = ('station','2024.1'), ('model','2025.3')
    result = evaluate_sample(store,'all','ev-a',left,right,'p-1')
    reference,quality = reference_sample(store,'all','ev-a',left,right,'p-1')
    assert result.probabilities == reference and result.quality == quality
    return {'probabilities':{k:str(v) for k,v in result.probabilities.items()},
            'rates':[str(rate) for rate in result.rates]}


def replay_case():
    """改变分片顺序、重送旧片、换复算端都收敛到同一结果。"""
    store = archive()
    left, right = ('station','2024.1'), ('model','2025.3')
    base = joint_query(store,[('case-1','ev-a')],left,right,'p-2024')
    shuffled = RuleArchive()
    shuffled.publish_rule('station','2024.1',('a','b','c'),OLD)
    shuffled.publish_rule('model','2025.3',('c','a','b'),NEW)
    shuffled.publish_prior('p-2024',PRIOR)
    shuffled.publish_evidence_version('ev-a',('a','b'))
    shuffled.shard('case-1','ev-a',2,{'b':True})
    shuffled.shard('case-1','ev-a',2,{'a':True})
    shuffled.shard('case-1','ev-a',1,{'a':False})
    again = joint_query(shuffled,[('case-1','ev-a')],left,right,'p-2024')
    assert again.as_dict() == base.as_dict()
    return {'stable':True,'probabilities':base.as_dict()['samples'][0]['probabilities']}


CASES = dict(joint=joint_case,topology=topology_case,replay=replay_case)
