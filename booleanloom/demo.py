"""提供可手算的约束、假设和等价性示例。"""

from fractions import Fraction
from . import (Literal as L, Manager, Order, accepts, all_marginals, cardinality, compare, compile_cnf, condition,
               disagreement, dump_package, exists, find, import_package, import_stream, load_package, mass,
               restrict, statistics, variables)
from .budget import NodeLimit
from .enumerate_small import outcomes

CLAUSES = ((L('a'),L('b')),(L('a',False),L('c')))
PRIOR = {'a':'1/2','b':'1/3','c':'1/4'}

def fixture():
    manager = Manager(Order(('a','b','c')))
    return manager,compile_cnf(manager,CLAUSES)

def reject(operation, kind=ValueError):
    try:
        operation()
    except kind as exc:
        return str(exc)
    raise AssertionError('expected rejection')

def compile_case():
    m,r = fixture()
    truth = list(outcomes(m.order,CLAUSES))
    assert all(accepts(m,r,a)==expected for a,expected in truth)
    short = Manager(m.order,limit=1)
    rejected = reject(lambda: compile_cnf(short,CLAUSES),NodeLimit)
    assert short.allocated == 0 and compile_cnf(short,((L('a'),),)) == 2
    return {'assignments':len(truth),'matched':True,'budget_error':rejected}

def weighted_case():
    m,r = fixture()
    p = mass(m,r,PRIOR)
    assert p == Fraction(7,24)
    return {'mass':str(p),'invalid_prior':reject(lambda: mass(m,r,{'a':0,'b':0,'c':2}))}

def condition_case():
    m,r = fixture()
    result = condition(m,r,PRIOR,{'a':True})
    zero = condition(m,r,{**PRIOR,'a':0},{'a':True})
    assert result.value == Fraction(1,4) and not zero.evidence and zero.value is None
    return {'joint':str(result.joint),'posterior':str(result.value),'undefined':zero.value}

def marginals_case():
    m,r = fixture()
    values = all_marginals(m,r,PRIOR,{'a':False})
    assert values == {'a':0,'b':1,'c':Fraction(1,4)}
    assert all_marginals(m,0,PRIOR,{}) is None
    return {'marginals':{k:str(v) for k,v in values.items()}}

def evidence_case():
    m,r = fixture()
    observed = restrict(m,r,{'a':False})
    assert variables(m,observed) == ('b',) and cardinality(m,observed) == 4
    return {'support':variables(m,observed),'invalid':reject(lambda: restrict(m,r,{'d':True}))}

def equivalence_case():
    m,r = fixture()
    other = compile_cnf(m,((L('a'),L('b')),))
    counter = compare(m,r,other)
    assert counter == {'a':True,'b':False,'c':False} and compare(m,r,compile_cnf(m,reversed(CLAUSES))) is None
    return {'counterexample':counter}

def count_case():
    m,r = fixture()
    assert cardinality(m,r) == 4 and cardinality(m,1) == 8
    return {'count':cardinality(m,r),'full_count':cardinality(m,1),'false_count':cardinality(m,0)}

def witness_case():
    m,r = fixture()
    witness = find(m,r)
    assert witness == {'a':False,'b':True,'c':False} and accepts(m,r,witness) and find(m,0) is None
    return {'witness':witness,'unsatisfiable':None}

def abstract_case():
    m,r = fixture()
    projection = exists(m,r,('a',))
    assert variables(m,projection) == ('b','c') and cardinality(m,projection) == 6
    return {'support':variables(m,projection),'count':cardinality(m,projection)}

def profile_case():
    m,r = fixture()
    same = compile_cnf(m,reversed(CLAUSES))
    result = statistics(m,[r,same])
    assert r == same and result['per_root'] == (3,3) and result['union'] == 3
    return result

def distance_case():
    m,r = fixture()
    other = compile_cnf(m,((L('a'),L('b')),))
    actual = disagreement(m,r,other,PRIOR)
    assert actual == Fraction(3,8)
    return {'mass':str(actual),'invalid_root':reject(lambda: compare(m,r,99999))}

def evaluate_case():
    m,r = fixture()
    result = find(m,r)
    assert accepts(m,r,result)
    return {'accepted':True,'missing':reject(lambda: accepts(m,r,{'a':True}))}

def package_case():
    m,r = fixture()
    package = dump_package(m,{'门限':r,'门限备份':r})
    parsed = load_package(package)
    target = Manager(Order(('c','a','b')))
    roots = import_package(target,package)
    assert roots['门限']==roots['门限备份']
    assert all(accepts(target,roots['门限'],a)==expected for a,expected in outcomes(m.order,CLAUSES))
    # 同一个包逐字节交付，交付前新规则不可见。
    streamed = Manager(Order(('b','c','a')))
    stream_roots = import_stream(streamed, (package[i:i+1] for i in range(len(package))))
    assert all(accepts(streamed,stream_roots['门限'],a)==expected for a,expected in outcomes(m.order,CLAUSES))
    return {'rules':sorted(roots),'package_records':package.count(b'\n'),
            'source_nodes':m.allocated,'received_nodes':target.allocated}

CASES = dict(compile=compile_case,weighted=weighted_case,condition=condition_case,marginals=marginals_case,
             evidence=evidence_case,equivalence=equivalence_case,count=count_case,witness=witness_case,
             abstract=abstract_case,profile=profile_case,distance=distance_case,evaluate=evaluate_case,
             package=package_case)
