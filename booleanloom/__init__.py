"""导出公式编译、逻辑运算及精确推断入口。"""

from .abstraction import exists
from .apply import apply
from .compiler import compile_cnf
from .count import cardinality
from .distance import disagreement
from .equivalence import compare
from .evaluate import accepts
from .evidence import restrict
from .literal import Literal
from .manager import Manager
from .marginals import all_marginals
from .negate import complement
from .order import Order
from .posterior import condition
from .profile import statistics
from .support import variables
from .weights import mass
from .witness import find

from .query import Failure, JointQuery, SampleResult, evaluate_sample, joint_query, version_rates
from .reference import reference_sample
from .release import EvidenceVersion, PriorVersion, RuleArchive, RuleVersion
from .shards import Shard
