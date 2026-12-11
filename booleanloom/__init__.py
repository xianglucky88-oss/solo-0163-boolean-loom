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
from .rational_io import MIN_TRAINABLE_PRIOR, MAX_TRAINABLE_PRIOR, as_fraction, canonical_json, digest
from .batch_core import (
    MissingShardsError,
    VersionConflictError,
    LabelConflictError,
    EvidenceConflictError,
    compute_job,
    compute_bundle,
    run_batch,
    train,
    prepare_job,
    normalize_evidence,
    reconcile_labels,
    LabelRegistry,
    clip_trainable_prior,
    train_weighted_rational_batch,
    merge_evidence_shards,
    merge_label_reports,
    RationalBatchTrainer,
)
from .batch_publication import (
    PublicationLedger,
    TrainingLedger,
    TrainingPublisher,
    load_job_path,
    submit_job,
    run_training_job,
    run_training,
)
from .evidence_delivery import (
    ConditionalNumeric,
    RationalConditionalModel,
    conditional_numeric_with_derivative,
    differentiated_mass,
    build_evidence_packet,
    compile_rule_spec,
)
